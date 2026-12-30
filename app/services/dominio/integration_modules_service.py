"""
Integração com CFO Virtual (BalanceteAnalise), Reforma Tributária e Relatório PDF (Marco 3).
"""
from decimal import Decimal
import io
from typing import Any, Dict, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.balancete import BalanceteAnalise
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAuditAchado,
    DominioContabilSaldo,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.planejamento_tributario import DadosPlanejamentoInput, PlanejamentoTributarioService

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
except ImportError:
    A4 = None
    canvas = None


def alimentar_cfo_e_reforma_por_dominio(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    competencia: str,
    usuario_email: str,
) -> Dict[str, Any]:
    """Popula BalanceteAnalise (CFO Virtual) e ClienteDossieReforma a partir do Domínio."""
    cliente = (
        db.execute(select(Cliente).where(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id))
        .scalars()
        .first()
    )
    if not cliente:
        raise ValueError("Cliente não encontrado.")

    saldos = (
        db.execute(
            select(DominioContabilSaldo).where(
                DominioContabilSaldo.tenant_id == tenant_id,
                DominioContabilSaldo.cliente_id == cliente_id,
                DominioContabilSaldo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    resumos = (
        db.execute(
            select(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    folhas = (
        db.execute(
            select(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.cliente_id == cliente_id,
                DominioFolhaResumo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )

    receita_bruta = sum(
        (Decimal(str(s.creditos or 0)) - Decimal(str(s.debitos or 0)))
        for s in saldos
        if s.grupo_canonico == "RECEITA_BRUTA"
    )
    if receita_bruta <= 0 and resumos:
        receita_bruta = sum(
            Decimal(str(r.valor_contabil or 0))
            for r in resumos
            if (r.tipo_op or "").upper() in ("SAIDA", "SERVICO", "SERVICO_RETENCAO")
        )

    saldo_caixa = sum(
        Decimal(str(s.saldo_atual or 0))
        for s in saldos
        if s.grupo_canonico == "CAIXA_EQUIVALENTES"
    )
    despesas_pessoal = sum(Decimal(str(f.total_proventos or 0)) for f in folhas)

    bal = (
        db.execute(
            select(BalanceteAnalise).where(
                BalanceteAnalise.tenant_id == tenant_id,
                BalanceteAnalise.cliente_id == cliente_id,
                BalanceteAnalise.mes_ano == competencia,
            )
        )
        .scalars()
        .first()
    )
    if not bal:
        bal = BalanceteAnalise(
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            mes_ano=competencia,
        )
        db.add(bal)
    bal.receita_bruta = receita_bruta
    bal.despesas_pessoal = despesas_pessoal
    bal.saldo_caixa = saldo_caixa

    fat_serv = sum(
        Decimal(str(r.valor_contabil or 0))
        for r in resumos
        if (r.tipo_op or "").upper() in ("SERVICO", "SERVICO_RETENCAO")
    )
    fat_prod = sum(
        Decimal(str(r.valor_contabil or 0))
        for r in resumos
        if (r.tipo_op or "").upper() == "SAIDA"
    )

    dossie = (
        db.execute(
            select(ClienteDossieReforma).where(
                ClienteDossieReforma.tenant_id == tenant_id,
                ClienteDossieReforma.cliente_id == cliente_id,
            )
        )
        .scalars()
        .first()
    )
    if not dossie:
        dossie = ClienteDossieReforma(
            tenant_id=tenant_id,
            cliente_id=cliente_id,
        )
        db.add(dossie)
    dossie.regime_apurado = cliente.regime
    dossie.competencia_base = competencia
    dossie.faturamento_anual_total = receita_bruta * Decimal("12")
    dossie.faturamento_servicos = fat_serv * Decimal("12")
    dossie.faturamento_produtos = fat_prod * Decimal("12")
    dossie.despesas_folha_salarios = despesas_pessoal * Decimal("12")
    dossie.atualizado_por = f"{usuario_email} (Domínio)"

    oportunidade: Optional[Dict[str, Any]] = None
    if receita_bruta > 0:
        rec_anual = float(receita_bruta * Decimal("12"))
        folha_anual = float(despesas_pessoal * Decimal("12"))
        tipo_ativ = "COMERCIO" if float(fat_prod) >= float(fat_serv) else "SERVICOS_GERAIS"
        dados_plan = DadosPlanejamentoInput(
            receita_bruta_anual=rec_anual,
            despesas_pessoal_anual=folha_anual,
            regime_atual=cliente.regime,
            tipo_atividade=tipo_ativ,
        )
        rel_plan = PlanejamentoTributarioService.gerar_relatorio_comparativo(dados_plan)
        reg_atual_norm = (cliente.regime or "").upper().replace("_", " ").strip()
        reg_rec_norm = (rel_plan.regime_recomendado or "").upper().replace("_", " ").strip()
        if (
            rel_plan.economia_anual_estimada >= 1000.0
            and reg_rec_norm
            and reg_rec_norm != reg_atual_norm
        ):
            oportunidade = {
                "regime_atual": cliente.regime,
                "regime_recomendado": rel_plan.regime_recomendado,
                "economia_anual_estimada": round(float(rel_plan.economia_anual_estimada), 2),
                "percentual_economia": round(float(rel_plan.percentual_economia), 2),
                "alerta_estrategico": rel_plan.alerta_estrategico,
            }
            achado_op = (
                db.execute(
                    select(DominioAuditAchado).where(
                        DominioAuditAchado.tenant_id == tenant_id,
                        DominioAuditAchado.cliente_id == cliente_id,
                        DominioAuditAchado.competencia == competencia,
                        DominioAuditAchado.regra_codigo == "INTEL_OPORTUNIDADE_TRIBUTARIA",
                    )
                )
                .scalars()
                .first()
            )
            explicacao_op = {
                "titulo": f"Oportunidade Tributária: {rel_plan.regime_recomendado}",
                "acao_recomendada": rel_plan.alerta_estrategico,
                "departamento": "FISCAL",
                "regime_atual": cliente.regime,
                "regime_recomendado": rel_plan.regime_recomendado,
            }
            if achado_op:
                achado_op.impacto_financeiro_estimado = rel_plan.economia_anual_estimada
                achado_op.explicacao_tecnica_json = explicacao_op
                achado_op.evidencia_docs_json = [oportunidade]
                achado_op.status = "ABERTO"
            else:
                db.add(
                    DominioAuditAchado(
                        tenant_id=tenant_id,
                        cliente_id=cliente_id,
                        regra_codigo="INTEL_OPORTUNIDADE_TRIBUTARIA",
                        severidade="ALTO",
                        competencia=competencia,
                        impacto_financeiro_estimado=rel_plan.economia_anual_estimada,
                        explicacao_tecnica_json=explicacao_op,
                        evidencia_docs_json=[oportunidade],
                        status="ABERTO",
                    )
                )

    db.commit()
    return {
        "cliente_id": str(cliente_id),
        "competencia": competencia,
        "receita_bruta_mes": float(receita_bruta),
        "despesas_pessoal_mes": float(despesas_pessoal),
        "saldo_caixa": float(saldo_caixa),
        "oportunidade_tributaria": oportunidade,
    }


def executar_inteligencia_continua_lote(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    competencia: str,
    usuario_email: str,
) -> Dict[str, Any]:
    """
    Alimenta continuamente CFO Virtual, Reforma Tributária e Planejamento Tributário
    para empresas vinculadas cuja competência não possua achados CRITICO abertos.
    """
    vinculos = (
        db.execute(select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    processadas = 0
    ignoradas_criticas = 0
    oportunidades = 0
    economia_total = 0.0

    for v in vinculos:
        critico_aberto = (
            db.execute(
                select(DominioAuditAchado).where(
                    DominioAuditAchado.tenant_id == tenant_id,
                    DominioAuditAchado.cliente_id == v.cliente_id,
                    DominioAuditAchado.competencia == competencia,
                    DominioAuditAchado.severidade == "CRITICO",
                    DominioAuditAchado.status == "ABERTO",
                )
            )
            .scalars()
            .first()
        )
        if critico_aberto:
            ignoradas_criticas += 1
            continue

        tem_dados = (
            db.execute(
                select(DominioFiscalResumoTributario.id).where(
                    DominioFiscalResumoTributario.tenant_id == tenant_id,
                    DominioFiscalResumoTributario.cliente_id == v.cliente_id,
                    DominioFiscalResumoTributario.competencia == competencia,
                )
            ).first()
            or db.execute(
                select(DominioContabilSaldo.id).where(
                    DominioContabilSaldo.tenant_id == tenant_id,
                    DominioContabilSaldo.cliente_id == v.cliente_id,
                    DominioContabilSaldo.competencia == competencia,
                )
            ).first()
        )
        if not tem_dados:
            continue

        res = alimentar_cfo_e_reforma_por_dominio(
            db,
            tenant_id=tenant_id,
            cliente_id=v.cliente_id,
            competencia=competencia,
            usuario_email=usuario_email,
        )
        processadas += 1
        op = res.get("oportunidade_tributaria")
        if op:
            oportunidades += 1
            economia_total += float(op.get("economia_anual_estimada") or 0)

    return {
        "competencia": competencia,
        "empresas_processadas": processadas,
        "empresas_ignoradas_criticas": ignoradas_criticas,
        "oportunidades_identificadas": oportunidades,
        "economia_total_estimada": round(economia_total, 2),
    }


def gerar_relatorio_auditoria_pdf(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    competencia: str,
    departamento: Optional[str] = None,
) -> bytes:
    """Facade para o Relatório Executivo de Auditoria Preventiva em PDF (ReportLab Platypus)."""
    from app.services.dominio.audit_report_pdf import gerar_relatorio_auditoria_pdf as _gerar_pdf

    return _gerar_pdf(
        db,
        tenant_id=tenant_id,
        competencia=competencia,
        departamento=departamento,
    )
