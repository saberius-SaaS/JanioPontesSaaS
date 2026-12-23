"""Serviço de Análise de Comportamento do Negócio (Contratos, Faturamento, Churn, Cohort, ABC e Saúde)."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models import Cliente
from app.models.financeiro import FinanceiroContrato, FinanceiroNFSe, FinanceiroTitulo
from app.services.financeiro.auditoria_nao_faturados_service import auditar_contratos_nao_faturados


SALARIO_MINIMO_POR_ANO: dict[int, float] = {
    2020: 1045.00,
    2021: 1100.00,
    2022: 1212.00,
    2023: 1320.00,
    2024: 1412.00,
    2025: 1518.00,
    2026: 1621.00,
}


def _salario_minimo_ano(
    ano: int,
    override_atual: float | None = None,
    ano_atual: int | None = None,
    overrides_por_ano: dict[int, float] | None = None,
) -> float:
    if overrides_por_ano and ano in overrides_por_ano and overrides_por_ano[ano] > 0:
        return float(overrides_por_ano[ano])
    if override_atual and override_atual > 0 and ano_atual is not None and ano == ano_atual:
        return float(override_atual)
    if ano in SALARIO_MINIMO_POR_ANO:
        return SALARIO_MINIMO_POR_ANO[ano]
    if ano > max(SALARIO_MINIMO_POR_ANO):
        return SALARIO_MINIMO_POR_ANO[max(SALARIO_MINIMO_POR_ANO)]
    return SALARIO_MINIMO_POR_ANO[min(SALARIO_MINIMO_POR_ANO)]


def _ultimo_dia_mes(ano: int, mes: int) -> date:
    return date(ano, mes, calendar.monthrange(ano, mes)[1])


def _primeiro_dia_mes(ano: int, mes: int) -> date:
    return date(ano, mes, 1)


def _subtrair_meses(ano: int, mes: int, qtd: int) -> tuple[int, int]:
    total = (ano * 12 + (mes - 1)) - qtd
    return total // 12, (total % 12) + 1


def _somar_meses(ano: int, mes: int, qtd: int) -> tuple[int, int]:
    total = (ano * 12 + (mes - 1)) + qtd
    return total // 12, (total % 12) + 1


def _contrato_ativo_no_fechamento(c: FinanceiroContrato, fim_mes: date) -> bool:
    """Determina se o contrato estava vigente no fechamento do mês informado."""
    hoje = agora_br().date()
    eh_mes_atual_ou_futuro = fim_mes >= _primeiro_dia_mes(hoje.year, hoje.month)
    status = (c.status or "").strip().lower()
    esta_ativo = status in ("ativo", "vigente")

    if c.vigencia_inicio and c.vigencia_inicio > fim_mes:
        return False

    if c.vigencia_fim and c.vigencia_fim <= fim_mes:
        return False

    if eh_mes_atual_ou_futuro:
        return esta_ativo

    if not c.vigencia_inicio or not c.vigencia_fim:
        return esta_ativo
    return True


def _contrato_iniciado_no_mes(c: FinanceiroContrato, ini_mes: date, fim_mes: date) -> bool:
    return bool(c.vigencia_inicio and ini_mes <= c.vigencia_inicio <= fim_mes)


def _contrato_encerrado_no_mes(c: FinanceiroContrato, ini_mes: date, fim_mes: date) -> bool:
    return bool(c.vigencia_fim and ini_mes <= c.vigencia_fim <= fim_mes)


def _variacao_pct(atual: float, anterior: float) -> float:
    if not anterior:
        return 0.0
    return round(((atual - anterior) / abs(anterior)) * 100.0, 1)


def gerar_analise_comportamento(
    db: Session,
    tenant_id: UUID,
    meses_evolucao: int = 24,
    anos_mapa: int = 3,
    salario_minimo: float | None = None,
    salarios_minimos_por_ano: dict[int, float] | None = None,
) -> dict[str, Any]:
    """Consolida KPIs, evolução mensal, mapa anual, waterfall, cohort, curva ABC e saúde de contratos."""
    hoje = agora_br().date()
    meses_evolucao = max(6, min(60, int(meses_evolucao or 24)))
    anos_mapa = max(3, min(5, int(anos_mapa or 3)))

    contratos: list[FinanceiroContrato] = (
        db.query(FinanceiroContrato)
        .filter(FinanceiroContrato.tenant_id == tenant_id)
        .all()
    )
    clientes_rows = (
        db.query(Cliente.id, Cliente.cliente, Cliente.regime)
        .filter(Cliente.tenant_id == tenant_id)
        .all()
    )
    clientes_map: dict[UUID, str] = {cl.id: (cl.cliente or "Sem nome") for cl in clientes_rows}
    clientes_regime_map: dict[UUID, str] = {
        cl.id: ((cl.regime or "").strip().upper() or "NÃO INFORMADO")
        for cl in clientes_rows
    }
    titulos: list[FinanceiroTitulo] = (
        db.query(FinanceiroTitulo)
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.natureza == "receber",
        )
        .all()
    )

    nfses: list[FinanceiroNFSe] = (
        db.query(FinanceiroNFSe)
        .filter(FinanceiroNFSe.tenant_id == tenant_id)
        .all()
    )

    # Faturamento realizado = NFS-e emitidas na Omie (por data_emissao)
    # Fallback para documentos de cobrança emitidos (FinanceiroTitulo receber não cancelado) quando não houver NFS-e no mês
    fat_nfse: dict[tuple[int, int], float] = defaultdict(float)
    for nf in nfses:
        st_nf = (nf.status or "").strip().lower()
        if st_nf in ("cancelada", "cancelado", "inutilizada"):
            continue
        if nf.data_emissao:
            fat_nfse[(nf.data_emissao.year, nf.data_emissao.month)] += float(nf.valor or 0)

    fat_emitido_titulos: dict[tuple[int, int], float] = defaultdict(float)
    fat_previsto: dict[tuple[int, int], float] = defaultdict(float)
    inadimplencia_mes: dict[tuple[int, int], float] = defaultdict(float)
    atrasos_por_cliente: dict[UUID, dict[str, Any]] = defaultdict(
        lambda: {"qtd_atrasados": 0, "valor_atrasado": 0.0, "maior_atraso_dias": 0}
    )

    for t in titulos:
        status = (t.status or "").strip().lower()
        if status == "cancelado":
            continue
        valor = float(t.valor or 0)

        if t.data_vencimento:
            chave_venc = (t.data_vencimento.year, t.data_vencimento.month)
            fat_previsto[chave_venc] += valor
            fat_emitido_titulos[chave_venc] += valor
            if status not in ("pago", "liquidado", "recebido", "baixado") and t.data_vencimento < hoje:
                inadimplencia_mes[chave_venc] += valor
                if t.cliente_id:
                    info = atrasos_por_cliente[t.cliente_id]
                    info["qtd_atrasados"] += 1
                    info["valor_atrasado"] += valor
                    dias = (hoje - t.data_vencimento).days
                    if dias > info["maior_atraso_dias"]:
                        info["maior_atraso_dias"] = dias

    fat_realizado: dict[tuple[int, int], float] = {}
    for ch in set(fat_nfse.keys()) | set(fat_emitido_titulos.keys()):
        fat_realizado[ch] = fat_nfse[ch] if fat_nfse.get(ch, 0) > 0 else fat_emitido_titulos.get(ch, 0.0)

    def calcular_mes(ano: int, mes: int) -> dict[str, Any]:
        ini = _primeiro_dia_mes(ano, mes)
        fim = _ultimo_dia_mes(ano, mes)
        ativos_list = [c for c in contratos if _contrato_ativo_no_fechamento(c, fim)]
        novos_list = [c for c in contratos if _contrato_iniciado_no_mes(c, ini, fim)]
        enc_list = [c for c in contratos if _contrato_encerrado_no_mes(c, ini, fim)]

        ano_ant, mes_ant = _subtrair_meses(ano, mes, 1)
        fim_ant = _ultimo_dia_mes(ano_ant, mes_ant)
        ativos_ant = [c for c in contratos if _contrato_ativo_no_fechamento(c, fim_ant)]

        mrr = round(sum(float(c.valor_mensal or 0) for c in ativos_list), 2)
        mrr_novos = round(sum(float(c.valor_mensal or 0) for c in novos_list), 2)
        mrr_enc = round(sum(float(c.valor_mensal or 0) for c in enc_list), 2)
        mrr_ant = round(sum(float(c.valor_mensal or 0) for c in ativos_ant), 2)

        qtd_base = len(ativos_ant)
        churn_logo_pct = round((len(enc_list) / qtd_base) * 100.0, 2) if qtd_base > 0 else 0.0
        churn_rev_pct = round((mrr_enc / mrr_ant) * 100.0, 2) if mrr_ant > 0 else 0.0

        chave = (ano, mes)
        return {
            "ano": ano,
            "mes": mes,
            "label": f"{mes:02d}/{ano}",
            "ativos": len(ativos_list),
            "novos": len(novos_list),
            "encerrados": len(enc_list),
            "mrr": mrr,
            "mrr_novos": mrr_novos,
            "mrr_encerrados": mrr_enc,
            "net_new_mrr": round(mrr_novos - mrr_enc, 2),
            "ticket_medio": round(mrr / len(ativos_list), 2) if ativos_list else 0.0,
            "churn_logo_pct": churn_logo_pct,
            "churn_revenue_pct": churn_rev_pct,
            "faturamento_realizado": round(fat_realizado.get(chave, 0.0), 2),
            "faturamento_previsto": round(fat_previsto.get(chave, 0.0), 2),
            "inadimplencia": round(inadimplencia_mes.get(chave, 0.0), 2),
        }

    # 1. KPIs Executivos (mês atual vs anterior vs mesmo mês ano anterior)
    atual = calcular_mes(hoje.year, hoje.month)
    ano_ant, mes_ant = _subtrair_meses(hoje.year, hoje.month, 1)
    anterior = calcular_mes(ano_ant, mes_ant)
    yoy = calcular_mes(hoje.year - 1, hoje.month)

    # LTV estimado = ticket médio / (churn mensal médio últimos 12m, se > 0)
    ultimos_12 = [calcular_mes(*_subtrair_meses(hoje.year, hoje.month, i)) for i in range(11, -1, -1)]
    churn_medio_12 = sum(m["churn_logo_pct"] for m in ultimos_12) / 12.0
    ltv_estimado = round(atual["ticket_medio"] / (churn_medio_12 / 100.0), 2) if churn_medio_12 > 0 else 0.0

    kpis = {
        **atual,
        "ltv_estimado": ltv_estimado,
        "churn_medio_12m_pct": round(churn_medio_12, 2),
        "variacoes": {
            "mrr_mom_pct": _variacao_pct(atual["mrr"], anterior["mrr"]),
            "mrr_yoy_pct": _variacao_pct(atual["mrr"], yoy["mrr"]),
            "ativos_mom": atual["ativos"] - anterior["ativos"],
            "ativos_yoy": atual["ativos"] - yoy["ativos"],
            "faturamento_mom_pct": _variacao_pct(
                atual["faturamento_realizado"], anterior["faturamento_realizado"]
            ),
            "faturamento_yoy_pct": _variacao_pct(
                atual["faturamento_realizado"], yoy["faturamento_realizado"]
            ),
        },
        "anterior": {
            "label": anterior["label"],
            "mrr": anterior["mrr"],
            "ativos": anterior["ativos"],
            "faturamento_realizado": anterior["faturamento_realizado"],
        },
        "yoy": {
            "label": yoy["label"],
            "mrr": yoy["mrr"],
            "ativos": yoy["ativos"],
            "faturamento_realizado": yoy["faturamento_realizado"],
        },
    }

    # 2. Evolução Mensal (últimos N meses)
    evolucao_mensal = [
        calcular_mes(*_subtrair_meses(hoje.year, hoje.month, i))
        for i in range(meses_evolucao - 1, -1, -1)
    ]

    # 3. Mapa Anual (últimos N anos × 12 meses)
    anos_lista = list(range(hoje.year - anos_mapa + 1, hoje.year + 1))
    mapa_anual = []
    for ano in anos_lista:
        meses_dados = []
        for m in range(1, 13):
            if ano == hoje.year and m > hoje.month:
                meses_dados.append(None)
            else:
                meses_dados.append(calcular_mes(ano, m))
        realizados = [d for d in meses_dados if d is not None]
        mapa_anual.append({
            "ano": ano,
            "meses": meses_dados,
            "totais": {
                "novos": sum(d["novos"] for d in realizados),
                "encerrados": sum(d["encerrados"] for d in realizados),
                "saldo_contratos": sum(d["novos"] - d["encerrados"] for d in realizados),
                "ativos_fim": realizados[-1]["ativos"] if realizados else 0,
                "mrr_fim": realizados[-1]["mrr"] if realizados else 0.0,
                "faturamento_realizado": round(sum(d["faturamento_realizado"] for d in realizados), 2),
                "churn_medio_pct": round(
                    sum(d["churn_logo_pct"] for d in realizados) / len(realizados), 2
                ) if realizados else 0.0,
            },
        })

    # 4. Waterfall de MRR (últimos 12 meses)
    base_ini_12 = ultimos_12[0]["mrr"] - ultimos_12[0]["net_new_mrr"]
    total_novos_12 = round(sum(m["mrr_novos"] for m in ultimos_12), 2)
    total_enc_12 = round(sum(m["mrr_encerrados"] for m in ultimos_12), 2)
    waterfall_mrr = {
        "periodo": f"{ultimos_12[0]['label']} a {ultimos_12[-1]['label']}",
        "base_inicial": round(max(0.0, base_ini_12), 2),
        "novos_mrr": total_novos_12,
        "encerrados_mrr": total_enc_12,
        "base_final": atual["mrr"],
        "net_new_mrr": round(total_novos_12 - total_enc_12, 2),
    }

    # 5. Cohort de Retenção por Safra Anual (últimos 5 anos)
    horizontes = [3, 6, 12, 24, 36]
    cohorts = []
    for ano_safra in range(hoje.year - 4, hoje.year + 1):
        contratos_safra = [
            c for c in contratos
            if c.vigencia_inicio and c.vigencia_inicio.year == ano_safra
        ]
        qtd_safra = len(contratos_safra)
        if qtd_safra == 0:
            continue
        retencao = {}
        for h in horizontes:
            retidos = 0
            elegiveis = 0
            for c in contratos_safra:
                alvo_ano, alvo_mes = _somar_meses(c.vigencia_inicio.year, c.vigencia_inicio.month, h)
                alvo_fim = _ultimo_dia_mes(alvo_ano, alvo_mes)
                if alvo_fim > hoje:
                    continue
                elegiveis += 1
                if _contrato_ativo_no_fechamento(c, alvo_fim):
                    retidos += 1
            retencao[f"m{h}"] = round((retidos / elegiveis) * 100.0, 1) if elegiveis > 0 else None
        cohorts.append({
            "safra": str(ano_safra),
            "contratos_iniciais": qtd_safra,
            "retencao": retencao,
        })

    # 6. Concentração de Carteira (Curva ABC / Top 10 clientes ativos)
    fim_atual = _ultimo_dia_mes(hoje.year, hoje.month)
    mrr_por_cliente: dict[UUID, dict[str, Any]] = defaultdict(
        lambda: {"valor_mensal": 0.0, "qtd_contratos": 0}
    )
    for c in contratos:
        if _contrato_ativo_no_fechamento(c, fim_atual):
            mrr_por_cliente[c.cliente_id]["valor_mensal"] += float(c.valor_mensal or 0)
            mrr_por_cliente[c.cliente_id]["qtd_contratos"] += 1

    ranking = sorted(
        [
            {
                "cliente_id": str(cid),
                "cliente_nome": clientes_map.get(cid, "Cliente"),
                "valor_mensal": round(info["valor_mensal"], 2),
                "qtd_contratos": info["qtd_contratos"],
            }
            for cid, info in mrr_por_cliente.items()
        ],
        key=lambda x: x["valor_mensal"],
        reverse=True,
    )
    mrr_total_ativos = atual["mrr"] or sum(r["valor_mensal"] for r in ranking)
    acumulado = 0.0
    top10 = []
    for item in ranking[:10]:
        pct = round((item["valor_mensal"] / mrr_total_ativos) * 100.0, 1) if mrr_total_ativos > 0 else 0.0
        acumulado += pct
        top10.append({**item, "participacao_pct": pct, "acumulado_pct": round(min(100.0, acumulado), 1)})

    top5_pct = round(sum(r["participacao_pct"] for r in top10[:5]), 1)
    top10_pct = round(sum(r["participacao_pct"] for r in top10), 1)
    curva_abc = {
        "total_clientes_ativos": len(ranking),
        "top5_pct": top5_pct,
        "top10_pct": top10_pct,
        "nivel_risco": "alto" if top5_pct >= 50 else ("medio" if top5_pct >= 30 else "baixo"),
        "top10": top10,
    }

    # 7. Saúde dos Contratos (risco de cancelamento por inadimplência recorrente)
    saude_lista = []
    for cid, info in mrr_por_cliente.items():
        atr = atrasos_por_cliente.get(cid)
        if not atr or atr["qtd_atrasados"] == 0:
            continue
        risco = "alto" if (atr["qtd_atrasados"] >= 2 or atr["maior_atraso_dias"] >= 30) else "medio"
        saude_lista.append({
            "cliente_id": str(cid),
            "cliente_nome": clientes_map.get(cid, "Cliente"),
            "valor_mensal": round(info["valor_mensal"], 2),
            "qtd_atrasados": atr["qtd_atrasados"],
            "valor_atrasado": round(atr["valor_atrasado"], 2),
            "maior_atraso_dias": atr["maior_atraso_dias"],
            "risco": risco,
        })
    saude_lista.sort(key=lambda x: (0 if x["risco"] == "alto" else 1, -x["valor_atrasado"]))

    # 8. Quadro em Salários Mínimos (ativos, entradas e perdas)
    overrides_sm = {
        int(k): float(v)
        for k, v in (salarios_minimos_por_ano or {}).items()
        if v is not None and float(v) > 0
    }
    sm_atual = _salario_minimo_ano(hoje.year, salario_minimo, hoje.year, overrides_sm)
    tabela_sm = {**SALARIO_MINIMO_POR_ANO, **overrides_sm}
    linhas_sm = []
    for item in evolucao_mensal:
        sm_ref = _salario_minimo_ano(item["ano"], salario_minimo, hoje.year, overrides_sm)
        mrr_sm = round(item["mrr"] / sm_ref, 2) if sm_ref > 0 else 0.0
        entradas_sm = round(item["mrr_novos"] / sm_ref, 2) if sm_ref > 0 else 0.0
        perdas_sm = round(item["mrr_encerrados"] / sm_ref, 2) if sm_ref > 0 else 0.0
        linhas_sm.append({
            "label": item["label"],
            "ano": item["ano"],
            "mes": item["mes"],
            "sm_referencia": sm_ref,
            "ativos": item["ativos"],
            "mrr": item["mrr"],
            "mrr_sm": mrr_sm,
            "novos": item["novos"],
            "entradas_sm": entradas_sm,
            "encerrados": item["encerrados"],
            "perdas_sm": perdas_sm,
            "saldo_sm": round(entradas_sm - perdas_sm, 2),
        })

    # 9. Contratos ativos por Regime Tributário (R$ e Salários Mínimos)
    por_regime_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"qtd_contratos": 0, "valor_mensal": 0.0})
    for c in contratos:
        if _contrato_ativo_no_fechamento(c, fim_atual):
            reg = clientes_regime_map.get(c.cliente_id, "NÃO INFORMADO")
            por_regime_agg[reg]["qtd_contratos"] += 1
            por_regime_agg[reg]["valor_mensal"] += float(c.valor_mensal or 0)

    total_mrr_reg = sum(v["valor_mensal"] for v in por_regime_agg.values())
    por_regime = sorted(
        [
            {
                "regime": reg,
                "qtd_contratos": info["qtd_contratos"],
                "valor_mensal": round(info["valor_mensal"], 2),
                "valor_sm": round(info["valor_mensal"] / sm_atual, 2) if sm_atual > 0 else 0.0,
                "ticket_medio": round(info["valor_mensal"] / info["qtd_contratos"], 2) if info["qtd_contratos"] > 0 else 0.0,
                "participacao_pct": round((info["valor_mensal"] / total_mrr_reg) * 100.0, 1) if total_mrr_reg > 0 else 0.0,
            }
            for reg, info in por_regime_agg.items()
        ],
        key=lambda x: x["valor_mensal"],
        reverse=True,
    )

    # 10. Auditoria de Contratos Não Faturados (últimos 6 meses)
    auditoria_nao_faturados = auditar_contratos_nao_faturados(
        hoje=hoje,
        contratos=contratos,
        titulos=titulos,
        nfses=nfses,
        clientes_map=clientes_map,
        contrato_ativo_fn=_contrato_ativo_no_fechamento,
        meses_auditoria=6,
    )

    return {
        "referencia": hoje.isoformat(),
        "kpis": kpis,
        "evolucao_mensal": evolucao_mensal,
        "mapa_anual": mapa_anual,
        "waterfall_mrr": waterfall_mrr,
        "cohorts": cohorts,
        "curva_abc": curva_abc,
        "saude_contratos": saude_lista[:20],
        "por_regime": por_regime,
        "auditoria_nao_faturados": auditoria_nao_faturados,
        "quadro_salarios_minimos": {
            "salario_minimo_atual": sm_atual,
            "tabela_sm": {str(k): float(v) for k, v in sorted(tabela_sm.items())},
            "linhas": list(reversed(linhas_sm)),
        },
    }
