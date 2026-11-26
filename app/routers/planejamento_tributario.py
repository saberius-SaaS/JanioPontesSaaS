"""
Roteador da API de Planejamento e Comparativo Tributário.
Acesso estritamente restrito a administradores (ADMIN e MASTER).
Suporta apuração simultânea de dois anos (Ano Atual vs Ano Seguinte Simulado na Reforma Tributária).
"""
import uuid
import re
import unicodedata
from typing import Optional, Dict, Any, List, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.database import get_db
from app.api.deps import require_login
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.balancete import BalanceteAnalise
from app.models.reforma_tributaria import ClienteDossieReforma
from app.schemas.planejamento_tributario import (
    SubmodalidadesTrimestraisInput,
    SimularComparativoManualInput
)
from app.services.planejamento_tributario import (
    PlanejamentoTributarioService,
    LucroRealSubmodalidadesEngine,
    DadosPlanejamentoInput,
    BalanceteTrimestralInput,
    RelatorioComparativoResult,
    RelatorioComparativoEvolutivoResult
)
from app.services.planejamento_tributario.pdf import ComparativoPdfGenerator

router = APIRouter(prefix="/api/planejamento-tributario", tags=["Planejamento Tributário"])


def _exigir_admin(current_user: Usuario) -> None:
    if not current_user or current_user.nivel not in ("ADMIN", "MASTER"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores."
        )


def _determinar_tipo_atividade(cnae: Optional[str], razao_social: Optional[str]) -> str:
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


def _serializar_relatorio(relatorio: RelatorioComparativoResult) -> Dict[str, Any]:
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


def _extrair_dados_financeiros_cliente(
    cliente: Cliente,
    dossie: Optional[ClienteDossieReforma],
    db: Session,
    tenant_id: Any,
    ano_atual: int
) -> Tuple[Optional[DadosPlanejamentoInput], Dict[str, Any]]:
    """Extrai e consolida receita, folha, custos e deduções do dossiê ou balancetes."""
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
        despesas_op = float(compl.get("despesas_operacionais", 0.0))
        lucro_contabil = float(compl["lucro_liquido_contabil"]) if compl.get("lucro_liquido_contabil") is not None else None
        prejuizo_anterior = float(compl.get("prejuizo_acumulado_anterior", 0.0))

        for rel in (dossie.relatorios_anexados or []):
            de = rel.get("dados_extraidos") or {}
            if despesas_op == 0.0 and de.get("despesas_operacionais"):
                despesas_op = float(de["despesas_operacionais"])
            if lucro_contabil is None and de.get("lucro_liquido_contabil") is not None:
                lucro_contabil = float(de["lucro_liquido_contabil"])
            if prejuizo_anterior == 0.0 and de.get("prejuizo_acumulado_anterior"):
                prejuizo_anterior = float(de["prejuizo_acumulado_anterior"])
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

    cnae_cliente = dossie.cnae_principal if (dossie and dossie.cnae_principal) else getattr(cliente, "cnae", None)
    tipo_atividade = _determinar_tipo_atividade(cnae_cliente, cliente.cliente)

    meta = {
        "origem_dados": origem_dados,
        "rec_anual": rec_anual,
        "folha_anual": folha_anual,
        "cmv_anual": cmv_anual,
        "despesas_op": despesas_op,
        "lucro_contabil": lucro_contabil,
        "cnae_cliente": cnae_cliente,
        "tipo_atividade": tipo_atividade,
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


@router.get("/{cliente_id}/comparativo")
async def obter_comparativo_tributario(
    cliente_id: str,
    ano_atual: int = Query(2026, ge=2024, le=2035),
    ano_seguinte: int = Query(2027, ge=2024, le=2035),
    crescimento_pct: float = Query(0.0, ge=-50.0, le=100.0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Gera o comparativo em dois quadros: Ano Atual vs Ano Seguinte Simulado (Reforma Tributária).
    Acesso estritamente restrito a ADMINs e MASTERs.
    """
    _exigir_admin(current_user)

    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == c_uuid, Cliente.tenant_id == current_user.tenant_id)
    ).scalars().first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    dados_input, meta = _extrair_dados_financeiros_cliente(
        cliente, dossie, db, current_user.tenant_id, ano_atual
    )

    if not dados_input or meta["rec_anual"] <= 0:
        return {
            "status": "SEM_DADOS",
            "mensagem": "Nenhum balancete ou relatório com faturamento foi localizado para este cliente. Poste o balancete na coleta para gerar o comparativo.",
            "cliente": {
                "id": str(cliente.id),
                "razao_social": cliente.cliente,
                "cnpj": cliente.cnpj,
                "regime_cadastrado": cliente.regime
            }
        }

    evolutivo: RelatorioComparativoEvolutivoResult = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados_input,
        ano_atual=ano_atual,
        ano_seguinte=ano_seguinte,
        crescimento_receita_pct=crescimento_pct
    )

    quadro_atual_dict = _serializar_relatorio(evolutivo.quadro_ano_atual)
    quadro_seguinte_dict = _serializar_relatorio(evolutivo.quadro_ano_seguinte)

    return {
        "status": "SUCESSO",
        "origem_dados": meta["origem_dados"],
        "cliente": {
            "id": str(cliente.id),
            "razao_social": cliente.cliente,
            "cnpj": cliente.cnpj,
            "regime_cadastrado": cliente.regime,
            "tipo_atividade": meta["tipo_atividade"],
            "cnae": meta["cnae_cliente"]
        },
        "dados_base": {
            "receita_bruta_anual": meta["rec_anual"],
            "despesas_pessoal_anual": meta["folha_anual"],
            "cmv_csp_anual": meta["cmv_anual"],
            "lucro_liquido_contabil": meta["lucro_contabil"],
            "fator_r": evolutivo.quadro_ano_atual.fator_r,
            "diagnostico_fator_r": evolutivo.quadro_ano_atual.diagnostico_fator_r
        },
        "cenarios": quadro_atual_dict["cenarios"],
        "resultado": quadro_atual_dict["resultado"],
        "quadro_ano_atual": quadro_atual_dict,
        "quadro_ano_seguinte": quadro_seguinte_dict,
        "analise_evolutiva": {
            "ano_atual": evolutivo.ano_atual,
            "ano_seguinte": evolutivo.ano_seguinte,
            "crescimento_receita_pct": evolutivo.crescimento_receita_pct,
            "houve_virada_regime": evolutivo.houve_virada_regime,
            "regime_atual_vencedor": evolutivo.regime_atual_vencedor,
            "regime_seguinte_vencedor": evolutivo.regime_seguinte_vencedor,
            "diferenca_economia_evolucao": evolutivo.diferenca_economia_evolucao,
            "diagnostico_transicao": evolutivo.diagnostico_transicao
        }
    }


@router.get("/{cliente_id}/parecer-pdf")
async def baixar_parecer_pdf(
    cliente_id: str,
    ano_atual: int = Query(2026, ge=2024, le=2035),
    ano_seguinte: int = Query(2027, ge=2024, le=2035),
    crescimento_pct: float = Query(0.0, ge=-50.0, le=100.0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    """
    Gera e faz download do Parecer Técnico em PDF com o Comparativo de Regimes Tributários.
    Layout executivo para entrega institucional ao cliente (CFO Virtual).
    """
    _exigir_admin(current_user)

    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == c_uuid, Cliente.tenant_id == current_user.tenant_id)
    ).scalars().first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    dossie = db.execute(
        select(ClienteDossieReforma).where(ClienteDossieReforma.cliente_id == c_uuid)
    ).scalars().first()

    dados_input, meta = _extrair_dados_financeiros_cliente(
        cliente, dossie, db, current_user.tenant_id, ano_atual
    )

    if not dados_input or meta["rec_anual"] <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nenhum dado de faturamento ou balancete localizado para este cliente. "
                   "Poste o balancete na coleta para gerar o parecer em PDF."
        )

    evolutivo = PlanejamentoTributarioService.gerar_comparativo_dois_anos(
        dados=dados_input,
        ano_atual=ano_atual,
        ano_seguinte=ano_seguinte,
        crescimento_receita_pct=crescimento_pct
    )

    pdf_buffer = ComparativoPdfGenerator.gerar_parecer_pdf(
        razao_social=cliente.cliente or "Empresa",
        cnpj=cliente.cnpj or "Não informado",
        regime_atual=cliente.regime,
        tipo_atividade=meta["tipo_atividade"],
        cnae=meta["cnae_cliente"],
        receita_bruta=meta["rec_anual"],
        folha_anual=meta["folha_anual"],
        fator_r=evolutivo.quadro_ano_atual.fator_r,
        evolutivo=evolutivo
    )

    razao_ascii = unicodedata.normalize('NFKD', cliente.cliente or 'empresa').encode('ASCII', 'ignore').decode('ASCII')
    razao_limpa = re.sub(r'[^a-zA-Z0-9_-]', '_', razao_ascii.lower())[:25]
    filename = f"parecer_comparativo_regimes_{razao_limpa}_{ano_atual}_{ano_seguinte}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'}
    )



@router.post("/{cliente_id}/submodalidades-trimestrais")
async def analisar_submodalidades_trimestrais(
    cliente_id: str,
    payload: SubmodalidadesTrimestraisInput,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    _exigir_admin(current_user)

    try:
        c_uuid = uuid.UUID(cliente_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de cliente inválido.")

    cliente = db.execute(
        select(Cliente).where(Cliente.id == c_uuid, Cliente.tenant_id == current_user.tenant_id)
    ).scalars().first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    trimestres_inputs = [
        BalanceteTrimestralInput(
            trimestre=t.trimestre,
            receita_bruta=t.receita_bruta,
            cmv_csp=t.cmv_csp,
            despesas_pessoal=t.despesas_pessoal,
            despesas_operacionais=t.despesas_operacionais,
            lucro_liquido_contabil=t.lucro_liquido_contabil
        )
        for t in payload.trimestres
    ]

    resultado = LucroRealSubmodalidadesEngine.analisar(
        trimestres=trimestres_inputs,
        tipo_atividade=payload.tipo_atividade or "SERVICOS_GERAIS",
        aliquota_iss=payload.aliquota_iss or 0.05,
        aliquota_icms_efetiva=payload.aliquota_icms_efetiva or 0.04,
        aliquota_cpp_patronal=payload.aliquota_cpp_patronal or 0.288,
        prejuizo_acumulado_anterior=payload.prejuizo_acumulado_anterior or 0.0
    )

    return {
        "status": "SUCESSO",
        "cliente_id": str(cliente.id),
        "modalidade_recomendada": resultado.modalidade_recomendada,
        "total_trimestral": resultado.total_trimestral,
        "total_anual_estimativa": resultado.total_anual_estimativa,
        "diferenca_economia": resultado.diferenca_economia,
        "houve_prejuizo_trimestral": resultado.houve_prejuizo_trimestral,
        "impacto_trava_30_pct": resultado.impacto_trava_30_pct,
        "justificativa_tecnica": resultado.justificativa_tecnica,
        "detalhes_por_trimestre": resultado.trimestres_detalhes
    }


@router.post("/simulacao-rapida")
async def simulacao_rapida(
    payload: SimularComparativoManualInput,
    current_user: Usuario = Depends(require_login)
):
    _exigir_admin(current_user)

    dados = DadosPlanejamentoInput(
        receita_bruta_anual=payload.receita_bruta_anual,
        despesas_pessoal_anual=payload.despesas_pessoal_anual,
        cmv_csp_anual=payload.cmv_csp_anual,
        despesas_operacionais_anual=payload.despesas_operacionais_anual,
        lucro_liquido_contabil=payload.lucro_liquido_contabil,
        tributos_pagos_atual=payload.tributos_pagos_atual,
        regime_atual=payload.regime_atual,
        tipo_atividade=payload.tipo_atividade,
        aliquota_iss=payload.aliquota_iss,
        aliquota_icms_efetiva=payload.aliquota_icms_efetiva,
        prejuizo_acumulado_anterior=payload.prejuizo_acumulado_anterior
    )

    relatorio = PlanejamentoTributarioService.gerar_relatorio_comparativo(dados)

    return {
        "status": "SUCESSO",
        "dados_base": {
            "receita_bruta_anual": payload.receita_bruta_anual,
            "despesas_pessoal_anual": payload.despesas_pessoal_anual,
            "fator_r": relatorio.fator_r,
            "diagnostico_fator_r": relatorio.diagnostico_fator_r
        },
        "cenarios": {
            k: {
                "regime": v.regime,
                "elegivel": v.elegivel,
                "total_tributos": v.total_tributos,
                "aliquota_efetiva": v.aliquota_efetiva,
                "detalhes": v.detalhes
            }
            for k, v in relatorio.cenarios.items()
        },
        "resultado": {
            "regime_recomendado": relatorio.regime_recomendado,
            "economia_anual_estimada": relatorio.economia_anual_estimada,
            "percentual_economia": relatorio.percentual_economia,
            "alerta_estrategico": relatorio.alerta_estrategico,
            "solicitar_balancetes_trimestrais": relatorio.solicitar_balancetes_trimestrais
        }
    }
