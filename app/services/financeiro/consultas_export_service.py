"""Serviço de Consultas Financeiras Unificadas e Exportação (CSV, XLSX e PDF)."""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroTitulo
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)
from app.services.financeiro.classificacao_rateio_service import (
    buscar_mapa_classificacoes_movs,
    calcular_status_classificacao,
)

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill
except ImportError:
    openpyxl = None

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:
    SimpleDocTemplate = None


def consultar_lancamentos_unificados(
    db: Session,
    tenant_id: UUID,
    escopo: str = "ambos",
    cliente_id: Optional[UUID] = None,
    fornecedor_id: Optional[UUID] = None,
    plano_conta_id: Optional[UUID] = None,
    conta_bancaria_id: Optional[UUID] = None,
    status: Optional[str] = None,
    data_inicio: Optional[date] = None,
    data_fim: Optional[date] = None,
    busca: Optional[str] = None,
    limit: int = 300,
) -> Dict:
    """Consulta unificada combinando Movimentações Bancárias e Títulos (Pagar/Receber)."""
    itens: List[Dict] = []

    if escopo in ("ambos", "movimentacoes") and not fornecedor_id:
        q_mov = (
            db.query(
                FinanceiroMovimentacao,
                FinanceiroContaBancaria.nome.label("conta_nome"),
                FinanceiroPlanoConta.codigo.label("plano_cod"),
                FinanceiroPlanoConta.nome.label("plano_nome"),
                Cliente.cliente.label("cli_nome"),
            )
            .join(FinanceiroContaBancaria, FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id)
            .outerjoin(FinanceiroPlanoConta, FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id)
            .outerjoin(Cliente, FinanceiroMovimentacao.cliente_id == Cliente.id)
            .filter(FinanceiroMovimentacao.tenant_id == tenant_id)
        )
        if cliente_id:
            q_mov = q_mov.filter(FinanceiroMovimentacao.cliente_id == cliente_id)
        if plano_conta_id:
            sub_pid = (
                db.query(FinanceiroMovimentacaoClassificacao.movimentacao_id)
                .filter(
                    FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id,
                    FinanceiroMovimentacaoClassificacao.plano_conta_id == plano_conta_id,
                )
            )
            q_mov = q_mov.filter(
                or_(
                    FinanceiroMovimentacao.plano_conta_id == plano_conta_id,
                    FinanceiroMovimentacao.id.in_(sub_pid),
                )
            )
        if conta_bancaria_id:
            q_mov = q_mov.filter(FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id)
        if data_inicio:
            q_mov = q_mov.filter(FinanceiroMovimentacao.data_competencia >= data_inicio)
        if data_fim:
            q_mov = q_mov.filter(FinanceiroMovimentacao.data_competencia <= data_fim)
        if status == "conciliado":
            q_mov = q_mov.filter(FinanceiroMovimentacao.conciliado.is_(True))
        elif status == "pendente_classificacao":
            q_mov = q_mov.filter(
                FinanceiroMovimentacao.afeta_resultado.is_(True),
                FinanceiroMovimentacao.plano_conta_id.is_(None),
            )
        elif status == "transferencia":
            q_mov = q_mov.filter(FinanceiroMovimentacao.afeta_resultado.is_(False))
        elif status in ("aberto", "vencido", "cancelado", "em_aberto"):
            q_mov = q_mov.filter(False)
        if busca and busca.strip():
            termo = f"%{busca.strip()}%"
            q_mov = q_mov.filter(or_(FinanceiroMovimentacao.descricao.ilike(termo), Cliente.cliente.ilike(termo)))

        rows_mov = q_mov.order_by(FinanceiroMovimentacao.data_competencia.desc()).limit(limit).all()
        mapa_rat = buscar_mapa_classificacoes_movs(db, tenant_id, [m.id for m, *_ in rows_mov])
        for m, conta_nome, p_cod, p_nome, cli_nome in rows_mov:
            st_mov = "transferencia" if not m.afeta_resultado else ("conciliado" if m.conciliado else "extrato")
            itens_rat = mapa_rat.get(m.id, [])
            if p_cod:
                plano_lbl = f"{p_cod} - {p_nome}"
            elif itens_rat:
                st_cls = calcular_status_classificacao(bool(m.afeta_resultado), float(m.valor or 0), m.plano_conta_id, itens_rat)
                if st_cls["classificacao_status"] == "completa":
                    plano_lbl = f"Rateio ({len(itens_rat)} contas)"
                else:
                    plano_lbl = f"Parcial (R$ {st_cls['valor_classificado']:.2f} / R$ {float(m.valor or 0):.2f})"
            else:
                plano_lbl = "Sem classificação"
            itens.append(
                {
                    "id": str(m.id),
                    "registro_tipo": "movimentacao",
                    "data": m.data_competencia.isoformat() if m.data_competencia else "",
                    "natureza_tipo": m.tipo,
                    "parte_nome": cli_nome or "-",
                    "plano_label": plano_lbl,
                    "conta_nome": conta_nome or "-",
                    "descricao": m.descricao or "-",
                    "documento": m.origem.upper(),
                    "valor": round(float(m.valor or 0), 2),
                    "status": st_mov,
                }
            )

    if escopo in ("ambos", "titulos"):
        q_tit = (
            db.query(
                FinanceiroTitulo,
                Cliente.cliente.label("cli_nome"),
                FinanceiroPlanoConta.codigo.label("plano_cod"),
                FinanceiroPlanoConta.nome.label("plano_nome"),
                FinanceiroContaBancaria.nome.label("conta_nome"),
            )
            .outerjoin(Cliente, FinanceiroTitulo.cliente_id == Cliente.id)
            .outerjoin(FinanceiroPlanoConta, FinanceiroTitulo.plano_conta_id == FinanceiroPlanoConta.id)
            .outerjoin(FinanceiroContaBancaria, FinanceiroTitulo.conta_bancaria_id == FinanceiroContaBancaria.id)
            .filter(FinanceiroTitulo.tenant_id == tenant_id)
        )
        if cliente_id:
            q_tit = q_tit.filter(FinanceiroTitulo.cliente_id == cliente_id)
        if fornecedor_id:
            q_tit = q_tit.filter(FinanceiroTitulo.fornecedor_id == fornecedor_id)
        if plano_conta_id:
            q_tit = q_tit.filter(FinanceiroTitulo.plano_conta_id == plano_conta_id)
        if conta_bancaria_id:
            q_tit = q_tit.filter(FinanceiroTitulo.conta_bancaria_id == conta_bancaria_id)
        if data_inicio:
            q_tit = q_tit.filter(FinanceiroTitulo.data_vencimento >= data_inicio)
        if data_fim:
            q_tit = q_tit.filter(FinanceiroTitulo.data_vencimento <= data_fim)
        if status and status != "todos":
            if status == "em_aberto":
                q_tit = q_tit.filter(FinanceiroTitulo.status.in_(["aberto", "vencido"]))
            elif status in ("aberto", "vencido", "pago", "cancelado"):
                q_tit = q_tit.filter(FinanceiroTitulo.status == status)
            elif status in ("conciliado", "pendente_classificacao", "transferencia"):
                q_tit = q_tit.filter(False)
        if busca and busca.strip():
            termo = f"%{busca.strip()}%"
            q_tit = q_tit.filter(
                or_(
                    Cliente.cliente.ilike(termo),
                    FinanceiroTitulo.fornecedor_nome.ilike(termo),
                    FinanceiroTitulo.descricao.ilike(termo),
                    FinanceiroTitulo.numero_documento.ilike(termo),
                )
            )

        for t, cli_nome, p_cod, p_nome, conta_nome in q_tit.order_by(FinanceiroTitulo.data_vencimento.desc()).limit(limit).all():
            nat = getattr(t, "natureza", "receber") or "receber"
            itens.append(
                {
                    "id": str(t.id),
                    "registro_tipo": "titulo",
                    "data": t.data_vencimento.isoformat() if t.data_vencimento else "",
                    "natureza_tipo": "entrada" if nat == "receber" else "saida",
                    "parte_nome": cli_nome or getattr(t, "fornecedor_nome", None) or "-",
                    "plano_label": f"{p_cod} - {p_nome}" if p_cod else "Sem classificação",
                    "conta_nome": conta_nome or "-",
                    "descricao": getattr(t, "descricao", None) or f"Título {nat}",
                    "documento": t.numero_documento or "-",
                    "valor": round(float(t.valor or 0), 2),
                    "status": t.status,
                }
            )

    itens.sort(key=lambda x: x["data"] or "", reverse=True)
    itens = itens[:limit]
    total_entradas = round(sum(i["valor"] for i in itens if i["natureza_tipo"] == "entrada"), 2)
    total_saidas = round(sum(i["valor"] for i in itens if i["natureza_tipo"] == "saida"), 2)

    return {
        "resumo": {
            "total_entradas": total_entradas,
            "total_saidas": total_saidas,
            "saldo_liquido": round(total_entradas - total_saidas, 2),
            "quantidade": len(itens),
        },
        "itens": itens,
    }


def exportar_consulta_csv(resultado: Dict) -> bytes:
    """Exporta resultado da Consulta Unificada para CSV (UTF-8 BOM, separador ';')."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Data", "Tipo", "Natureza", "Cliente/Fornecedor", "Plano de Contas", "Banco", "Documento", "Descricao", "Status", "Valor (R$)"])
    for i in resultado.get("itens", []):
        w.writerow([
            i["data"],
            i["registro_tipo"],
            i["natureza_tipo"],
            i["parte_nome"],
            i["plano_label"],
            i["conta_nome"],
            i["documento"],
            i["descricao"],
            i["status"],
            f"{i['valor']:.2f}",
        ])
    return buf.getvalue().encode("utf-8-sig")


def exportar_consulta_xlsx(resultado: Dict) -> bytes:
    """Exporta resultado da Consulta Unificada para Excel (.xlsx)."""
    if openpyxl is None:
        raise RuntimeError("Biblioteca openpyxl não disponível neste ambiente.")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Consultas Financeiras"
    headers = ["Data", "Tipo", "Natureza", "Cliente / Fornecedor", "Plano de Contas", "Banco", "Documento", "Descrição", "Status", "Valor (R$)"]
    ws.append(headers)

    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for i in resultado.get("itens", []):
        ws.append([
            i["data"],
            i["registro_tipo"].upper(),
            "Entrada" if i["natureza_tipo"] == "entrada" else "Saída",
            i["parte_nome"],
            i["plano_label"],
            i["conta_nome"],
            i["documento"],
            i["descricao"],
            i["status"],
            float(i["valor"]),
        ])
        ws.cell(row=ws.max_row, column=10).number_format = "#,##0.00"

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(42, max(12, max_len + 3))

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def exportar_consulta_pdf(resultado: Dict, titulo_relatorio: str = "Relatório Financeiro Unificado") -> bytes:
    """Exporta resultado da Consulta Unificada para PDF em paisagem (ReportLab)."""
    if SimpleDocTemplate is None:
        raise RuntimeError("Biblioteca reportlab não disponível neste ambiente.")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    res = resultado.get("resumo", {})

    story = [
        Paragraph(titulo_relatorio, styles["Title"]),
        Paragraph(
            f"Registros: {res.get('quantidade', 0)} | Entradas: R$ {res.get('total_entradas', 0):,.2f} | Saídas: R$ {res.get('total_saidas', 0):,.2f} | Saldo Líquido: R$ {res.get('saldo_liquido', 0):,.2f}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    rows = [["Data", "Tipo", "Cliente/Fornecedor", "Plano de Contas", "Banco", "Descrição", "Status", "Valor (R$)"]]
    for i in resultado.get("itens", []):
        rows.append([
            i["data"],
            i["registro_tipo"][:3].upper(),
            (i["parte_nome"] or "-")[:24],
            (i["plano_label"] or "-")[:24],
            (i["conta_nome"] or "-")[:16],
            (i["descricao"] or "-")[:34],
            i["status"],
            f"{'+' if i['natureza_tipo'] == 'entrada' else '-'} {i['valor']:,.2f}",
        ])

    tbl = Table(rows, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    story.append(tbl)
    doc.build(story)
    return buf.getvalue()
