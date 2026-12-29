"""
Gerador Executivo de Relatório PDF de Auditoria Preventiva Domínio (ReportLab Platypus).
Agrupado por Empresa (Cliente), filtrável por Departamento (FISCAL, CONTABIL, TRABALHISTA)
e com detalhamento completo dos documentos fiscais relacionados.
"""
from decimal import Decimal
import io
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.cliente import Cliente
from app.models.dominio import DominioAuditAchado, DominioEmpresaVinculo, DominioFiscalDocumento
from app.services.dominio.audit_engine import inferir_departamento_regra
from app.services.dominio.audit_report_pdf_layout import (
    build_empresa_header,
    build_indice_empresas_table,
    build_styles as _styles,
    draw_chrome as _draw_chrome,
    fmt_brl as _fmt_brl,
    make_p as _p,
)

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        KeepTogether,
        PageBreak,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
except ImportError:  # pragma: no cover
    colors = None
    A4 = None
    mm = None
    KeepTogether = None
    PageBreak = None
    SimpleDocTemplate = None
    Spacer = None
    Table = None
    TableStyle = None

DEPARTAMENTOS_VALIDOS = ("FISCAL", "CONTABIL", "TRABALHISTA")


def _normalizar_depto(departamento: Optional[str]) -> Optional[str]:
    if not departamento:
        return None
    dep = departamento.strip().upper()
    if dep in ("TODOS", "ALL", ""):
        return None
    if dep in ("DP", "PESSOAL", "FOLHA"):
        return "TRABALHISTA"
    return dep if dep in DEPARTAMENTOS_VALIDOS else None


def _departamento_achado(achado: DominioAuditAchado) -> str:
    exp = achado.explicacao_tecnica_json or {}
    dep = str(exp.get("departamento") or "").upper()
    if dep in DEPARTAMENTOS_VALIDOS:
        return dep
    return inferir_departamento_regra(achado.regra_codigo)


def _doc_to_dict(d: DominioFiscalDocumento) -> Dict[str, Any]:
    return {
        "numero_nf": d.numero_nf,
        "serie": d.serie,
        "modelo_doc": d.modelo_doc,
        "data_emissao": d.data_emissao,
        "chave_nfe": d.chave_nfe,
        "cancelada": d.cancelada,
        "cnpj_participante": d.cnpj_participante,
        "nome_participante": d.nome_participante,
        "uf": d.uf,
        "cfop": d.cfop,
        "cst": d.cst_csosn,
        "ncm": d.ncm,
        "valor_contabil": float(d.valor_contabil or 0),
        "valor_icms": float(d.valor_icms or 0),
    }


def _match_docs_para_linha(
    linha: Dict[str, Any],
    docs_db: List[DominioFiscalDocumento],
) -> List[Dict[str, Any]]:
    """Retorna os documentos fiscais associados a uma linha agregada de evidência."""
    docs_ev = linha.get("documentos")
    if isinstance(docs_ev, list) and docs_ev:
        return docs_ev
    if not docs_db:
        return []
    cfop = str(linha.get("cfop") or "").strip()
    cst = str(linha.get("cst") or linha.get("cst_csosn") or "").strip()
    ncm = str(linha.get("ncm") or "").strip()
    if not cfop:
        return []
    matched = [
        _doc_to_dict(d)
        for d in docs_db
        if (d.cfop or "").strip() == cfop
        and (not cst or (d.cst_csosn or "").strip() == cst)
        and (not ncm or (d.ncm or "").strip() == ncm)
    ]
    if not matched and ncm:
        matched = [
            _doc_to_dict(d)
            for d in docs_db
            if (d.cfop or "").strip() == cfop and (not cst or (d.cst_csosn or "").strip() == cst)
        ]
    return matched


def _formatar_numeros_docs(docs: List[Dict[str, Any]], qtd_docs: Any) -> str:
    """Formata os números das NFs relacionadas para exibição na tabela resumo."""
    vistos: set[str] = set()
    numeros: List[str] = []
    for d in docs:
        nf = str(d.get("numero_nf") or "").strip()
        if not nf:
            continue
        serie = str(d.get("serie") or "").strip()
        label = f"{nf}/{serie}" if serie else nf
        if label not in vistos:
            vistos.add(label)
            numeros.append(label)
    if numeros:
        return ", ".join(numeros[:12]) + (f" (+{len(numeros) - 12})" if len(numeros) > 12 else "")
    if qtd_docs is not None and str(qtd_docs).strip() not in ("", "0", "-"):
        return f"Pendente Q09 ({qtd_docs} doc(s))"
    return "-"


def _build_evidencias_tables(
    evidencias: List[Dict[str, Any]],
    docs_db: List[DominioFiscalDocumento],
    st: Dict[str, Any],
) -> List[Any]:
    elems: List[Any] = []
    docs_lista: List[Dict[str, Any]] = []
    resumo_linhas: List[Dict[str, Any]] = []

    for ev in evidencias:
        if isinstance(ev, dict):
            if isinstance(ev.get("documentos"), list):
                docs_lista.extend(ev["documentos"])
            resumo_linhas.append(ev)

    if not docs_lista and docs_db and resumo_linhas:
        chaves = {
            (str(r.get("cfop") or "").strip(), str(r.get("cst") or r.get("cst_csosn") or "").strip())
            for r in resumo_linhas
            if r.get("cfop")
        }
        docs_lista = [_doc_to_dict(d) for d in docs_db if ((d.cfop or "").strip(), (d.cst_csosn or "").strip()) in chaves]

    if resumo_linhas:
        first = resumo_linhas[0]
        if "cfop" in first or "cst" in first:
            rows = [[_p("CFOP", st["th"]), _p("CST/CSOSN", st["th"]), _p("NCM", st["th"]), _p("Nº Docs Fiscais", st["th"]), _p("Valor Contábil", st["th"])]]
            for r in resumo_linhas[:15]:
                matched_docs = _match_docs_para_linha(r, docs_db)
                docs_str = _formatar_numeros_docs(matched_docs, r.get("qtd_docs"))
                rows.append([
                    _p(r.get("cfop") or "-", st["td"]),
                    _p(r.get("cst") or r.get("cst_csosn") or "-", st["td"]),
                    _p(r.get("ncm") or "-", st["td"]),
                    _p(docs_str, st["td"]),
                    _p(_fmt_brl(r.get("valor_contabil")), st["td"]),
                ])
            t_res = Table(rows, colWidths=[18 * mm, 22 * mm, 26 * mm, 82 * mm, 34 * mm], repeatRows=1)
            t_res.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            elems.append(t_res)
            elems.append(Spacer(1, 2.5 * mm))
        else:
            kv_rows = [[_p("Indicador / Parâmetro Auditado", st["th"]), _p("Valor Apurado", st["th"])]]
            for r in resumo_linhas[:10]:
                for k, v in r.items():
                    if k == "documentos":
                        continue
                    val_str = _fmt_brl(v) if isinstance(v, (int, float)) and "qtd" not in k and "pct" not in k else str(v)
                    kv_rows.append([_p(k.replace("_", " ").upper(), st["td"]), _p(val_str, st["td"])])
            if len(kv_rows) > 1:
                t_kv = Table(kv_rows, colWidths=[70 * mm, 112 * mm], repeatRows=1)
                t_kv.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                elems.append(t_kv)
                elems.append(Spacer(1, 2.5 * mm))

    if docs_lista:
        elems.append(_p(f"Documentos Fiscais Relacionados ({len(docs_lista)} exibido(s)):", st["small"]))
        elems.append(Spacer(1, 1 * mm))
        doc_rows = [[
            _p("NF / Série", st["th"]),
            _p("Emissão", st["th"]),
            _p("Participante (CNPJ / Razão)", st["th"]),
            _p("CFOP/CST/NCM", st["th"]),
            _p("Valor / ICMS", st["th"]),
            _p("Chave NF-e", st["th"]),
        ]]
        for d in docs_lista[:30]:
            nf_str = f"{d.get('numero_nf') or '-'} / {d.get('serie') or '-'}"
            if d.get("modelo_doc"):
                nf_str += f" (M.{d.get('modelo_doc')})"
            if str(d.get("cancelada") or "").upper() in ("S", "1", "SIM"):
                nf_str += " [CANC]"
            part = f"{d.get('cnpj_participante') or '-'} ({d.get('uf') or '-'})\n{str(d.get('nome_participante') or '-')[:34]}"
            trib = f"{d.get('cfop') or '-'} | CST {d.get('cst') or '-'}\nNCM: {d.get('ncm') or '-'}"
            vals = f"{_fmt_brl(d.get('valor_contabil'))}\nICMS: {_fmt_brl(d.get('valor_icms'))}"
            chave = str(d.get("chave_nfe") or "-")
            chave_fmt = f"{chave[:22]}\n{chave[22:]}" if len(chave) > 22 else chave
            doc_rows.append([
                _p(nf_str, st["td"]),
                _p(str(d.get("data_emissao") or "-")[:10], st["td"]),
                _p(part, st["td"]),
                _p(trib, st["td"]),
                _p(vals, st["td"]),
                _p(chave_fmt, st["td_mono"]),
            ])
        t_docs = Table(
            doc_rows,
            colWidths=[24 * mm, 18 * mm, 46 * mm, 26 * mm, 26 * mm, 42 * mm],
            repeatRows=1,
        )
        t_docs.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        elems.append(t_docs)
    return elems


def gerar_relatorio_auditoria_pdf(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    competencia: str,
    departamento: Optional[str] = None,
    cliente_id: Optional[uuid.UUID] = None,
) -> bytes:
    """Gera Relatório Executivo de Auditoria Preventiva separado por empresa e departamento."""
    if SimpleDocTemplate is None or A4 is None:
        raise RuntimeError("ReportLab não disponível neste ambiente.")

    depto_filtro = _normalizar_depto(departamento)
    depto_label = depto_filtro or "TODOS (Fiscal, Contábil, Trabalhista)"
    gerado_em = agora_br().strftime("%d/%m/%Y %H:%M BRT")

    achados_stmt = select(DominioAuditAchado).where(
        DominioAuditAchado.tenant_id == tenant_id,
        DominioAuditAchado.competencia == competencia,
        DominioAuditAchado.status == "ABERTO",
    )
    if cliente_id is not None:
        achados_stmt = achados_stmt.where(DominioAuditAchado.cliente_id == cliente_id)
    achados_all = db.execute(achados_stmt).scalars().all()
    achados = [
        a for a in achados_all if depto_filtro is None or _departamento_achado(a) == depto_filtro
    ]

    clientes_stmt = select(Cliente).where(Cliente.tenant_id == tenant_id)
    if cliente_id is not None:
        clientes_stmt = clientes_stmt.where(Cliente.id == cliente_id)
    clientes = {c.id: c for c in db.execute(clientes_stmt).scalars().all()}

    vinculos_stmt = select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
    if cliente_id is not None:
        vinculos_stmt = vinculos_stmt.where(DominioEmpresaVinculo.cliente_id == cliente_id)
    vinculos = {v.cliente_id: v for v in db.execute(vinculos_stmt).scalars().all()}

    docs_stmt = select(DominioFiscalDocumento).where(
        DominioFiscalDocumento.tenant_id == tenant_id,
        DominioFiscalDocumento.competencia == competencia,
    )
    if cliente_id is not None:
        docs_stmt = docs_stmt.where(DominioFiscalDocumento.cliente_id == cliente_id)
    docs_por_cliente: Dict[uuid.UUID, List[DominioFiscalDocumento]] = {}
    for d in db.execute(docs_stmt).scalars().all():
        docs_por_cliente.setdefault(d.cliente_id, []).append(d)

    por_empresa: Dict[uuid.UUID, List[DominioAuditAchado]] = {}
    for a in achados:
        por_empresa.setdefault(a.cliente_id, []).append(a)

    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=23 * mm,
        bottomMargin=17 * mm,
        title=f"Auditoria Domínio {competencia}",
    )

    story: List[Any] = []
    impacto_total = sum(Decimal(str(a.impacto_financeiro_estimado or 0)) for a in achados)
    criticos = sum(1 for a in achados if (a.severidade or "").upper() == "CRITICO")

    story.append(_p(f"Sumário Executivo — Competência {competencia}", st["h1"]))
    story.append(Spacer(1, 2 * mm))

    kpi_table = Table(
        [
            [
                _p("EMPRESAS COM ACHADOS", st["kpi_lbl"]),
                _p("TOTAL DE INCONSISTÊNCIAS", st["kpi_lbl"]),
                _p("ACHADOS CRÍTICOS", st["kpi_lbl"]),
                _p("IMPACTO ESTIMADO", st["kpi_lbl"]),
            ],
            [
                _p(str(len(por_empresa)), st["kpi_val"]),
                _p(str(len(achados)), st["kpi_val"]),
                _p(str(criticos), st["kpi_val"]),
                _p(_fmt_brl(impacto_total), st["kpi_val"]),
            ],
        ],
        colWidths=[45.5 * mm, 45.5 * mm, 45.5 * mm, 45.5 * mm],
    )
    kpi_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 5 * mm))

    if not por_empresa:
        story.append(
            _p(
                "Nenhuma inconsistência encontrada para os filtros selecionados nesta competência.",
                st["body"],
            )
        )
    else:
        empresas_ordenadas = sorted(
            por_empresa.items(),
            key=lambda kv: (clientes.get(kv[0]).cliente if clientes.get(kv[0]) else str(kv[0])),
        )
        resumo_empresas: List[Tuple[str, str, str, str, int, int, Decimal]] = []
        for cliente_id, lista_achados in empresas_ordenadas:
            cli = clientes.get(cliente_id)
            vinc = vinculos.get(cliente_id)
            razao = cli.cliente if cli else f"Cliente {cliente_id}"
            cnpj = (cli.cnpj if cli else None) or (vinc.cnpj if vinc else "-")
            codi_emp = str(vinc.codi_emp) if vinc else "-"
            regime = (cli.regime if cli else None) or (vinc.regime_dominio if vinc else "-")
            crit_emp = sum(1 for a in lista_achados if (a.severidade or "").upper() == "CRITICO")
            imp_emp = sum(Decimal(str(a.impacto_financeiro_estimado or 0)) for a in lista_achados)
            resumo_empresas.append((razao, codi_emp, cnpj, regime, len(lista_achados), crit_emp, imp_emp))

        story.extend(build_indice_empresas_table(resumo_empresas, st))

        for cliente_id, lista_achados in empresas_ordenadas:
            story.append(PageBreak())
            cli = clientes.get(cliente_id)
            vinc = vinculos.get(cliente_id)
            razao = cli.cliente if cli else f"Cliente {cliente_id}"
            cnpj = (cli.cnpj if cli else None) or (vinc.cnpj if vinc else "-")
            codi_emp = vinc.codi_emp if vinc else "-"
            regime = (cli.regime if cli else None) or (vinc.regime_dominio if vinc else "-")
            crit_emp = sum(1 for a in lista_achados if (a.severidade or "").upper() == "CRITICO")
            deptos_emp = sorted({_departamento_achado(a) for a in lista_achados})
            imp_emp = sum(Decimal(str(a.impacto_financeiro_estimado or 0)) for a in lista_achados)

            story.extend(
                build_empresa_header(
                    razao=razao,
                    codi_emp=codi_emp,
                    cnpj=cnpj,
                    regime=regime,
                    qtd_achados=len(lista_achados),
                    qtd_criticos=crit_emp,
                    deptos_label=", ".join(deptos_emp) if deptos_emp else "-",
                    impacto_emp=imp_emp,
                    st=st,
                )
            )

            for a in lista_achados:
                exp = a.explicacao_tecnica_json or {}
                depto = _departamento_achado(a)
                titulo = exp.get("titulo", a.regra_codigo)
                acao = exp.get("acao_recomendada", "Revisar lançamento fiscal/contábil no Domínio Sistemas.")
                sev = (a.severidade or "MEDIO").upper()
                sev_bg = "#FEE2E2" if sev == "CRITICO" else "#FEF3C7"

                bloco: List[Any] = []
                meta = Table(
                    [[
                        _p(f"[{sev}] {depto} • {a.regra_codigo}", st["h2"]),
                        _p(f"Status: {a.status}  |  Impacto: {_fmt_brl(a.impacto_financeiro_estimado)}", st["h2"]),
                    ]],
                    colWidths=[106 * mm, 76 * mm],
                )
                meta.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(sev_bg)),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ]))
                bloco.append(meta)
                bloco.append(Spacer(1, 1.5 * mm))
                bloco.append(_p(f"Inconsistência: {titulo}", st["body"]))
                bloco.append(_p(f"Ação recomendada: {acao}", st["small"]))
                bloco.append(Spacer(1, 2 * mm))
                bloco.extend(
                    _build_evidencias_tables(
                        a.evidencia_docs_json or [],
                        docs_por_cliente.get(cliente_id, []),
                        st,
                    )
                )
                bloco.append(Spacer(1, 4 * mm))
                story.append(KeepTogether(bloco))

    def _on_page(canvas_obj: Any, doc_obj: Any) -> None:
        _draw_chrome(canvas_obj, doc_obj, competencia, depto_label, gerado_em)

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()
