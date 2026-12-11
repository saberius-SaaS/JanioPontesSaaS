"""
Integração com CFO Virtual (BalanceteAnalise), Reforma Tributária e Relatório PDF (Marco 3).
"""
from decimal import Decimal
import io
from typing import Any, Dict
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.balancete import BalanceteAnalise
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAuditAchado,
    DominioContabilSaldo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.reforma_tributaria import ClienteDossieReforma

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
            if (r.tipo_op or "").upper() in ("SAIDA", "SERVICO")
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
        if (r.tipo_op or "").upper() == "SERVICO"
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

    db.commit()
    return {
        "cliente_id": str(cliente_id),
        "competencia": competencia,
        "receita_bruta_mes": float(receita_bruta),
        "despesas_pessoal_mes": float(despesas_pessoal),
        "saldo_caixa": float(saldo_caixa),
    }


def gerar_relatorio_auditoria_pdf(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    competencia: str,
) -> bytes:
    """Gera Relatório Executivo de Auditoria Preventiva em PDF (ReportLab)."""
    if canvas is None or A4 is None:
        raise RuntimeError("ReportLab não disponível neste ambiente.")

    achados = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 50

    c.setFont("Helvetica-Bold", 14)
    c.drawString(45, y, f"Janio Pontes Contabilidade — Auditoria Domínio ({competencia})")
    y -= 24
    c.setFont("Helvetica", 10)
    c.drawString(45, y, f"Total de achados registrados: {len(achados)}")
    y -= 24

    for a in achados:
        if y < 70:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)
        titulo = (a.explicacao_tecnica_json or {}).get("titulo", a.regra_codigo)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(45, y, f"[{a.severidade}] [{a.status}] {a.regra_codigo} — R$ {float(a.impacto_financeiro_estimado or 0):.2f}")
        y -= 14
        c.setFont("Helvetica", 9)
        c.drawString(55, y, str(titulo)[:95])
        y -= 18

    c.save()
    return buf.getvalue()
