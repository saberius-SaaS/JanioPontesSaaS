"""Serviço de DRE em formato contábil (hierarquia analítica -> sintética -> grupo, saldo anterior/D/C/atual e PDF)."""
from __future__ import annotations

import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.financeiro_gerencial import (
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
except ImportError:
    SimpleDocTemplate = None


def _pertence_grupo_3(codigo: Optional[str]) -> bool:
    """Retorna True se o código da conta pertence ao grupo 30000000 (Resultado)."""
    return (codigo or "").strip().startswith("3")


def _inferir_pai_por_codigo(codigo: str, cid: str, por_codigo: Dict[str, str]) -> Optional[str]:
    """Infere o conta_pai_id pelo código (com pontos ou numérico com zeros à direita)."""
    cod = (codigo or "").strip()
    if not cod:
        return None
    if "." in cod:
        partes = cod.split(".")
        while len(partes) > 1:
            partes.pop()
            cand = ".".join(partes)
            if cand in por_codigo and por_codigo[cand] != cid:
                return por_codigo[cand]
    elif cod.isdigit() and len(cod) >= 2:
        stripped = cod.rstrip("0")
        for tam in range(len(stripped) - 1, 0, -1):
            cand = stripped[:tam].ljust(len(cod), "0")
            if cand in por_codigo and por_codigo[cand] != cid:
                return por_codigo[cand]
    return None


def _codigo_sort_key(codigo: str) -> Tuple:
    """Ordena códigos contábeis numericamente por segmento (ex.: 3.1.2 < 3.1.10)."""
    partes = []
    for seg in (codigo or "").split("."):
        s = seg.strip()
        if s.isdigit():
            partes.append((0, int(s), ""))
        else:
            partes.append((1, 0, s))
    return tuple(partes)


def _formatar_brl(valor: float) -> str:
    """Formata número no padrão brasileiro sem símbolo R$."""
    s = f"{abs(valor):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _dc_label(valor: float, natureza: str) -> str:
    """Retorna 'C', 'D' ou '' conforme sinal e natureza da conta."""
    if abs(valor) < 0.005:
        return ""
    if natureza == "credora":
        return "C" if valor > 0 else "D"
    return "D" if valor > 0 else "C"


def _agregar_movimentos(
    db: Session,
    tenant_id: UUID,
    campo_data,
    data_inicio: date,
    data_fim: date,
) -> Tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, float]]]:
    """Agrega débitos (saída) e créditos (entrada) no período anterior e no período atual."""
    anterior: Dict[str, Dict[str, float]] = defaultdict(lambda: {"debito": 0.0, "credito": 0.0})
    atual: Dict[str, Dict[str, float]] = defaultdict(lambda: {"debito": 0.0, "credito": 0.0})

    def _acumular(rows, destino):
        for plano_id, mov_tipo, total in rows:
            if not plano_id:
                continue
            val = float(total or 0)
            key = str(plano_id)
            if mov_tipo == "entrada":
                destino[key]["credito"] += val
            else:
                destino[key]["debito"] += val

    # Diretos - anterior
    q_dir_ant = (
        db.query(
            FinanceiroMovimentacao.plano_conta_id,
            FinanceiroMovimentacao.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacao.valor), 0),
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.isnot(None),
            campo_data < data_inicio,
        )
        .group_by(FinanceiroMovimentacao.plano_conta_id, FinanceiroMovimentacao.tipo)
        .all()
    )
    _acumular(q_dir_ant, anterior)

    # Rateio - anterior
    q_rat_ant = (
        db.query(
            FinanceiroMovimentacaoClassificacao.plano_conta_id,
            FinanceiroMovimentacao.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0),
        )
        .join(
            FinanceiroMovimentacao,
            FinanceiroMovimentacaoClassificacao.movimentacao_id == FinanceiroMovimentacao.id,
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data < data_inicio,
        )
        .group_by(FinanceiroMovimentacaoClassificacao.plano_conta_id, FinanceiroMovimentacao.tipo)
        .all()
    )
    _acumular(q_rat_ant, anterior)

    # Diretos - período atual
    q_dir_atu = (
        db.query(
            FinanceiroMovimentacao.plano_conta_id,
            FinanceiroMovimentacao.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacao.valor), 0),
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.isnot(None),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(FinanceiroMovimentacao.plano_conta_id, FinanceiroMovimentacao.tipo)
        .all()
    )
    _acumular(q_dir_atu, atual)

    # Rateio - período atual
    q_rat_atu = (
        db.query(
            FinanceiroMovimentacaoClassificacao.plano_conta_id,
            FinanceiroMovimentacao.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0),
        )
        .join(
            FinanceiroMovimentacao,
            FinanceiroMovimentacaoClassificacao.movimentacao_id == FinanceiroMovimentacao.id,
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(FinanceiroMovimentacaoClassificacao.plano_conta_id, FinanceiroMovimentacao.tipo)
        .all()
    )
    _acumular(q_rat_atu, atual)

    return anterior, atual


def gerar_dre_contabil(
    db: Session,
    tenant_id: UUID,
    data_inicio: date,
    data_fim: date,
    regime: str = "competencia",
    ocultar_zeradas: bool = True,
) -> Dict:
    """Gera DRE em formato contábil com hierarquia analítica -> sintética -> grupo."""
    campo_data = (
        FinanceiroMovimentacao.data_competencia
        if regime == "competencia"
        else FinanceiroMovimentacao.data_caixa
    )

    contas = (
        db.query(FinanceiroPlanoConta)
        .filter(FinanceiroPlanoConta.tenant_id == tenant_id)
        .all()
    )
    anterior_map, atual_map = _agregar_movimentos(db, tenant_id, campo_data, data_inicio, data_fim)

    # Indexa contas e tenta inferir pai pelo código caso conta_pai_id seja nulo
    por_id: Dict[str, FinanceiroPlanoConta] = {str(c.id): c for c in contas}
    por_codigo: Dict[str, str] = {c.codigo.strip(): str(c.id) for c in contas if c.codigo}
    pai_de: Dict[str, Optional[str]] = {}
    filhos: Dict[str, List[str]] = defaultdict(list)

    for c in contas:
        cid = str(c.id)
        pid = str(c.conta_pai_id) if c.conta_pai_id and str(c.conta_pai_id) in por_id else None
        if not pid and c.codigo:
            pid = _inferir_pai_por_codigo(c.codigo, cid, por_codigo)
        pai_de[cid] = pid
        if pid:
            filhos[pid].append(cid)

    # Valores próprios das contas (folhas ou com lançamento direto)
    saldos: Dict[str, Dict[str, float]] = {}
    for cid, c in por_id.items():
        ant = anterior_map.get(cid, {"debito": 0.0, "credito": 0.0})
        atu = atual_map.get(cid, {"debito": 0.0, "credito": 0.0})
        nat = (c.natureza or "devedora").lower()
        saldo_ant = (ant["credito"] - ant["debito"]) if nat == "credora" else (ant["debito"] - ant["credito"])
        deb = atu["debito"]
        cred = atu["credito"]
        saldo_atu = saldo_ant + (cred - deb) if nat == "credora" else saldo_ant + (deb - cred)
        saldos[cid] = {
            "saldo_anterior": saldo_ant,
            "debito": deb,
            "credito": cred,
            "saldo_atual": saldo_atu,
        }

    # Roll-up recursivo de baixo para cima (analíticas -> sintéticas -> grupos)
    visitados = set()

    def _rollup(cid: str) -> Dict[str, float]:
        if cid in visitados:
            return saldos[cid]
        visitados.add(cid)
        s = saldos[cid]
        for fid in filhos.get(cid, []):
            fs = _rollup(fid)
            s["saldo_anterior"] += fs["saldo_anterior"]
            s["debito"] += fs["debito"]
            s["credito"] += fs["credito"]
            s["saldo_atual"] += fs["saldo_atual"]
        return s

    raizes = sorted([cid for cid, pid in pai_de.items() if pid is None], key=lambda x: _codigo_sort_key(por_id[x].codigo))
    for rid in raizes:
        _rollup(rid)

    # Resumo gerencial do período (somente grupo 30000000 e valores próprios para não duplicar sintéticas)
    grupos_periodo: Dict[str, float] = defaultdict(float)
    for cid, c in por_id.items():
        if not _pertence_grupo_3(c.codigo):
            continue
        atu = atual_map.get(cid, {"debito": 0.0, "credito": 0.0})
        if c.tipo == "receita":
            grupos_periodo["receita"] += atu["credito"] - atu["debito"]
        else:
            grupos_periodo[c.tipo] += atu["debito"] - atu["credito"]

    receita_bruta = round(grupos_periodo.get("receita", 0.0), 2)
    deducoes = round(grupos_periodo.get("deducao", 0.0), 2)
    receita_liquida = round(receita_bruta - deducoes, 2)
    custos = round(grupos_periodo.get("custo", 0.0), 2)
    despesas = round(grupos_periodo.get("despesa", 0.0), 2)
    impostos = round(grupos_periodo.get("imposto", 0.0), 2)
    resultado_liquido = round(receita_liquida - custos - despesas - impostos, 2)

    linhas: List[Dict] = []

    def _emitir(cid: str, nivel: int):
        c = por_id[cid]
        s = saldos[cid]
        sa = round(s["saldo_anterior"], 2)
        deb = round(s["debito"], 2)
        cred = round(s["credito"], 2)
        sat = round(s["saldo_atual"], 2)
        tem_valor = any(abs(v) >= 0.005 for v in (sa, deb, cred, sat))
        if ocultar_zeradas and not tem_valor:
            return
        is_sintetica = (not bool(c.aceita_lancamento)) or bool(filhos.get(cid))
        nat = (c.natureza or "devedora").lower()
        linhas.append(
            {
                "plano_conta_id": cid,
                "codigo": c.codigo,
                "nome": c.nome,
                "tipo": c.tipo,
                "natureza": nat,
                "nivel": nivel,
                "is_sintetica": is_sintetica,
                "saldo_anterior": sa,
                "dc_anterior": _dc_label(sa, nat),
                "debito": deb,
                "credito": cred,
                "saldo_atual": sat,
                "dc_atual": _dc_label(sat, nat),
            }
        )
        for fid in sorted(filhos.get(cid, []), key=lambda x: _codigo_sort_key(por_id[x].codigo)):
            _emitir(fid, nivel + 1)

    for rid in raizes:
        _emitir(rid, 0)

    # Totais gerais das movimentações do período (evita duplicação somando apenas valores próprios)
    total_debitos = round(sum(v["debito"] for v in atual_map.values()), 2)
    total_creditos = round(sum(v["credito"] for v in atual_map.values()), 2)

    return {
        "regime": regime,
        "periodo": {"inicio": data_inicio.isoformat(), "fim": data_fim.isoformat()},
        "totais": {
            "debito": total_debitos,
            "credito": total_creditos,
        },
        "resumo": {
            "receita_bruta": receita_bruta,
            "deducoes": deducoes,
            "receita_liquida": receita_liquida,
            "custos": custos,
            "despesas": despesas,
            "impostos": impostos,
            "resultado_liquido": resultado_liquido,
        },
        "linhas": linhas,
    }


def exportar_dre_contabil_pdf(dados: Dict, titulo_empresa: str = "Janio Pontes SaaS") -> bytes:
    """Exporta a DRE Contábil para PDF em paisagem (ReportLab)."""
    if SimpleDocTemplate is None:
        raise RuntimeError("Biblioteca reportlab não disponível neste ambiente.")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "DreTitulo",
        parent=styles["Title"],
        fontSize=14,
        leading=17,
        spaceAfter=2,
        textColor=colors.HexColor("#0f172a"),
    )
    st_sub = ParagraphStyle(
        "DreSub",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )

    periodo = dados.get("periodo", {})
    regime = dados.get("regime", "competencia").capitalize()
    story = [
        Paragraph(f"DRE Contábil — {titulo_empresa}", st_titulo),
        Paragraph(
            f"Período: {periodo.get('inicio', '')} a {periodo.get('fim', '')} | Regime: {regime} | Valores em R$",
            st_sub,
        ),
        Spacer(1, 8),
    ]

    cabecalho = [["Código", "Conta Contábil", "Tipo", "Saldo Anterior", "Débito", "Crédito", "Saldo Atual"]]
    rows = list(cabecalho)
    estilos_linhas = []

    for idx, ln in enumerate(dados.get("linhas", []), start=1):
        indent = "   " * min(ln.get("nivel", 0), 5)
        sa_txt = f"{_formatar_brl(ln['saldo_anterior'])} {ln['dc_anterior']}".strip()
        sat_txt = f"{_formatar_brl(ln['saldo_atual'])} {ln['dc_atual']}".strip()
        rows.append([
            ln["codigo"],
            f"{indent}{ln['nome']}"[:68],
            (ln.get("tipo") or "").upper()[:10],
            sa_txt,
            _formatar_brl(ln["debito"]) if ln["debito"] else "-",
            _formatar_brl(ln["credito"]) if ln["credito"] else "-",
            sat_txt,
        ])
        if ln.get("is_sintetica"):
            bg = "#e2e8f0" if ln.get("nivel", 0) == 0 else "#f1f5f9"
            estilos_linhas.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(bg)))
            estilos_linhas.append(("FONTNAME", (0, idx), (-1, idx), "Helvetica-Bold"))

    tot = dados.get("totais", {})
    idx_tot = len(rows)
    rows.append([
        "",
        "TOTAIS DO PERÍODO (DÉBITO / CRÉDITO)",
        "",
        "",
        _formatar_brl(tot.get("debito", 0.0)),
        _formatar_brl(tot.get("credito", 0.0)),
        "",
    ])
    estilos_linhas.append(("BACKGROUND", (0, idx_tot), (-1, idx_tot), colors.HexColor("#0f172a")))
    estilos_linhas.append(("TEXTCOLOR", (0, idx_tot), (-1, idx_tot), colors.white))
    estilos_linhas.append(("FONTNAME", (0, idx_tot), (-1, idx_tot), "Helvetica-Bold"))

    col_widths = [26 * mm, 108 * mm, 24 * mm, 30 * mm, 26 * mm, 26 * mm, 30 * mm]
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    base_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    tbl.setStyle(TableStyle(base_style + estilos_linhas))
    story.append(tbl)

    res = dados.get("resumo", {})
    story.append(Spacer(1, 10))
    res_rows = [
        ["Resumo do Resultado do Período", "Valor (R$)"],
        ["Receita Bruta", _formatar_brl(res.get("receita_bruta", 0.0))],
        ["(-) Deduções", _formatar_brl(res.get("deducoes", 0.0))],
        ["(=) Receita Líquida", _formatar_brl(res.get("receita_liquida", 0.0))],
        ["(-) Custos", _formatar_brl(res.get("custos", 0.0))],
        ["(-) Despesas", _formatar_brl(res.get("despesas", 0.0))],
        ["(-) Impostos", _formatar_brl(res.get("impostos", 0.0))],
        ["(=) Resultado Líquido", _formatar_brl(res.get("resultado_liquido", 0.0))],
    ]
    res_tbl = Table(res_rows, colWidths=[90 * mm, 38 * mm], hAlign="RIGHT")
    res_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
            ]
        )
    )
    story.append(res_tbl)

    doc.build(story)
    return buf.getvalue()
