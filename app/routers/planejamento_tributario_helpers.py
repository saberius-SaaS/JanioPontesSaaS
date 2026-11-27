"""
Serviços auxiliares e extratores de dados financeiros para o módulo de Planejamento Tributário.
"""
import re
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.cliente import Cliente
from app.models.balancete import BalanceteAnalise
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.planejamento_tributario import (
    DadosPlanejamentoInput,
    RelatorioComparativoResult
)


def determinar_tipo_atividade(cnae: Optional[str], razao_social: Optional[str] = None) -> str:
    """Determina o tipo de atividade para fins de margem de presunção e regras tributárias."""
    if not cnae:
        return "SERVICOS_GERAIS"
    cnae_digitos = re.sub(r"\D", "", str(cnae).strip())
    if len(cnae_digitos) >= 2:
        divisao = int(cnae_digitos[:2])
        if 45 <= divisao <= 47:
            return "COMERCIO"
        if 10 <= divisao <= 33:
            return "INDUSTRIA"
        if divisao in (62, 63, 69, 70, 71, 72, 73, 74, 86):
            if cnae_digitos.startswith("691"):
                return "SERVICOS_ANEXO_IV"
            return "SERVICOS_INTELECTUAIS"
    return "SERVICOS_GERAIS"


def serializar_relatorio(relatorio: RelatorioComparativoResult) -> Dict[str, Any]:
    """Converte o resultado do comparativo em dicionário JSON serializável."""
    return {
        "ano_vigencia": relatorio.ano_vigencia,
        "cenarios": {
            regime_k: {
                "regime": c.regime,
                "elegivel": c.elegivel,
                "motivo_inelegibilidade": c.motivo_inelegibilidade,
                "faturamento_base": c.faturamento_base,
                "tributos_sobre_faturamento": c.tributos_sobre_faturamento,
                "irpj": c.irpj,
                "csll": c.csll,
                "inss_patronal_folha": c.inss_patronal_folha,
                "total_tributos": c.total_tributos,
                "aliquota_efetiva": c.aliquota_efetiva,
                "ano_vigencia": c.ano_vigencia,
                "detalhes": c.detalhes
            }
            for regime_k, c in relatorio.cenarios.items()
        },
        "resultado": {
            "regime_recomendado": relatorio.regime_recomendado,
            "economia_anual_estimada": relatorio.economia_anual_estimada,
            "percentual_economia": relatorio.percentual_economia,
            "alerta_estrategico": relatorio.alerta_estrategico,
            "solicitar_balancetes_trimestrais": relatorio.solicitar_balancetes_trimestrais,
            "orientacao_balancetes_trimestrais": relatorio.orientacao_balancetes_trimestrais
        }
    }


def extrair_dados_financeiros_cliente(
    cliente: Cliente,
    dossie: Optional[ClienteDossieReforma],
    db: Session,
    tenant_id: Any,
    ano_atual: int
) -> Tuple[Optional[DadosPlanejamentoInput], Dict[str, Any]]:
    """
    Extrai e consolida receita, folha, custos e deduções do dossiê ou balancetes.
    Respeita com prioridade máxima o valor de prejuízo fiscal manual definido pelo usuário.
    """
    rec_anual = 0.0
    folha_anual = 0.0
    cmv_anual = 0.0
    despesas_op = 0.0
    lucro_contabil = None
    tributos_pagos = None
    prejuizo_anterior = 0.0
    origem_dados = "NENHUMA"

    if dossie and (dossie.faturamento_anual_total or 0) > 0:
        rec_anual = float(dossie.faturamento_anual_total)
        folha_anual = float(dossie.despesas_folha_salarios or 0.0)
        cmv_anual = float(dossie.compras_insumos_com_credito or 0.0)
        origem_dados = "DOSSIE_COLETA"

        compl = dossie.dados_complementares or {}
        tot_desp_bal = float(compl.get("total_despesas_balancete", 0.0) or getattr(dossie, "total_despesas_balancete", 0.0) or 0.0)
        outras_desp = float(compl.get("outras_despesas_operacionais", 0.0) or getattr(dossie, "outras_despesas_operacionais", 0.0) or 0.0)
        despesas_op = float(compl.get("despesas_operacionais", 0.0))
        lucro_contabil = float(compl["lucro_liquido_contabil"]) if compl.get("lucro_liquido_contabil") is not None else None
        
        # Prioridade Máxima: se o usuário informou valor manual, sobrepõe qualquer extração de balancetes
        if compl.get("prejuizo_acumulado_manual") is not None:
            prejuizo_anterior = float(compl.get("prejuizo_acumulado_manual", 0.0))
        else:
            prejuizo_anterior = float(compl.get("prejuizo_acumulado_anterior", 0.0))
            for rel in (dossie.relatorios_anexados or []):
                de = rel.get("dados_extraidos") or {}
                if tot_desp_bal == 0.0 and de.get("total_despesas_balancete"):
                    tot_desp_bal = float(de["total_despesas_balancete"])
                if outras_desp == 0.0 and de.get("outras_despesas_operacionais"):
                    outras_desp = float(de["outras_despesas_operacionais"])
                if despesas_op == 0.0 and de.get("despesas_operacionais"):
                    despesas_op = float(de["despesas_operacionais"])
                if lucro_contabil is None and de.get("lucro_liquido_contabil") is not None:
                    lucro_contabil = float(de["lucro_liquido_contabil"])
                if prejuizo_anterior == 0.0 and de.get("prejuizo_acumulado_anterior"):
                    prejuizo_anterior = float(de["prejuizo_acumulado_anterior"])

        # Reconciliação com Parâmetros Contábeis do Modo Avançado:
        # Se despesas_op não estiver explícita, usa outras_despesas_operacionais ou (total_despesas_balancete - CMV - Folha)
        if despesas_op == 0.0:
            if outras_desp > 0.0:
                despesas_op = outras_desp
            elif tot_desp_bal > (cmv_anual + folha_anual):
                despesas_op = round(tot_desp_bal - (cmv_anual + folha_anual), 2)
            elif tot_desp_bal > 0.0:
                despesas_op = tot_desp_bal

        # Se lucro_contabil não foi extraído diretamente mas há total de despesas do balancete, calcula o lucro real
        if lucro_contabil is None and tot_desp_bal > 0.0:
            lucro_contabil = max(0.0, round(rec_anual - tot_desp_bal, 2))
    else:
        balancetes = db.execute(
            select(BalanceteAnalise).where(
                BalanceteAnalise.cliente_id == cliente.id,
                BalanceteAnalise.tenant_id == tenant_id
            ).order_by(BalanceteAnalise.mes_ano.desc()).limit(12)
        ).scalars().all()

        if balancetes:
            origem_dados = "BALANCETES_HISTORICO"
            rec_anual = sum(float(b.receita_bruta or 0.0) for b in balancetes)
            folha_anual = sum(float(b.despesas_pessoal or 0.0) for b in balancetes)
            cmv_anual = sum(float(b.cmv or 0.0) for b in balancetes)
            despesas_op = sum(float(b.despesas_operacionais or 0.0) for b in balancetes)
            lucro_contabil = sum(float(b.lucro_liquido or 0.0) for b in balancetes)
            tributos_pagos = sum(float(b.deducoes_impostos or 0.0) for b in balancetes)

    # Caso balancetes isolados sem dossiê, checar se há dossiê mesmo com faturamento 0 para recuperar prejuízo manual
    if dossie and (dossie.dados_complementares or {}).get("prejuizo_acumulado_manual") is not None:
        prejuizo_anterior = float(dossie.dados_complementares["prejuizo_acumulado_manual"])

    cnae_cliente = dossie.cnae_principal if (dossie and dossie.cnae_principal) else getattr(cliente, "cnae", None)
    tipo_atividade = determinar_tipo_atividade(cnae_cliente, cliente.cliente)

    meta = {
        "origem_dados": origem_dados,
        "rec_anual": rec_anual,
        "folha_anual": folha_anual,
        "cmv_anual": cmv_anual,
        "despesas_op": despesas_op,
        "lucro_contabil": lucro_contabil,
        "cnae_cliente": cnae_cliente,
        "tipo_atividade": tipo_atividade,
        "prejuizo_acumulado_anterior": prejuizo_anterior,
        "prejuizo_acumulado_manual": bool(dossie and (dossie.dados_complementares or {}).get("prejuizo_acumulado_manual") is not None)
    }

    if rec_anual <= 0:
        return None, meta

    aliq_iss = float(dossie.aliquota_iss_atual or 5.0) / 100.0 if (dossie and dossie.aliquota_iss_atual) else 0.05
    aliq_icms = float(dossie.aliquota_icms_media_atual or 4.0) / 100.0 if (dossie and dossie.aliquota_icms_media_atual) else 0.04

    dados_input = DadosPlanejamentoInput(
        receita_bruta_anual=rec_anual,
        despesas_pessoal_anual=folha_anual,
        cmv_csp_anual=cmv_anual,
        despesas_operacionais_anual=despesas_op,
        lucro_liquido_contabil=lucro_contabil,
        tributos_pagos_atual=tributos_pagos,
        regime_atual=cliente.regime,
        tipo_atividade=tipo_atividade,
        aliquota_iss=aliq_iss,
        aliquota_icms_efetiva=aliq_icms,
        ano_vigencia=ano_atual,
        prejuizo_acumulado_anterior=prejuizo_anterior
    )

    return dados_input, meta
