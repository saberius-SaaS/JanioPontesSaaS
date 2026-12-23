"""Serviço de Relatórios Gerenciais: Visão Consolidada, DRE Detalhada, Fluxo de Caixa e Aging."""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroTitulo
from app.models.financeiro_gerencial import (
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)
from app.services.financeiro.movimentacoes_service import calcular_saldos_contas


def _pertence_grupo_3(codigo: Optional[str]) -> bool:
    """Retorna True se o código da conta pertence ao grupo 3000000 (Resultado)."""
    return (codigo or "").strip().startswith("3")


def obter_visao_consolidada(db: Session, tenant_id: UUID) -> Dict:
    """Retorna indicadores consolidados do negócio: saldos por banco, receber/pagar e pendências."""
    bancos = calcular_saldos_contas(db=db, tenant_id=tenant_id)
    saldo_total = round(sum(b["saldo_atual"] for b in bancos), 2)
    total_pendentes_classif = sum(b["pendentes_classificacao"] for b in bancos)

    titulos_abertos = (
        db.query(
            FinanceiroTitulo.natureza,
            func.coalesce(func.sum(FinanceiroTitulo.valor), 0).label("total"),
            func.count(FinanceiroTitulo.id).label("qtd"),
        )
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.status.in_(["aberto", "vencido"]),
        )
        .group_by(FinanceiroTitulo.natureza)
        .all()
    )
    receber_aberto = 0.0
    pagar_aberto = 0.0
    for row in titulos_abertos:
        if row.natureza == "pagar":
            pagar_aberto = float(row.total or 0)
        else:
            receber_aberto = float(row.total or 0)

    hoje = agora_br().date()
    inicio_mes = hoje.replace(day=1)
    from app.services.financeiro.dre_contabil_service import gerar_dre_contabil

    dre_mes = gerar_dre_contabil(
        db=db,
        tenant_id=tenant_id,
        data_inicio=inicio_mes,
        data_fim=hoje,
        regime="competencia",
        ocultar_zeradas=True,
    )

    return {
        "saldo_consolidado": saldo_total,
        "bancos": bancos,
        "receber_em_aberto": round(receber_aberto, 2),
        "pagar_em_aberto": round(pagar_aberto, 2),
        "pendentes_classificacao": int(total_pendentes_classif),
        "resultado_mes": dre_mes["resumo"]["resultado_liquido"],
        "receita_mes": dre_mes["resumo"]["receita_bruta"],
    }


def gerar_dre_detalhada(
    db: Session,
    tenant_id: UUID,
    data_inicio: date,
    data_fim: date,
    regime: str = "competencia",
) -> Dict:
    """Gera DRE detalhada por conta do Plano de Contas com Análise Vertical e pendências."""
    campo_data = (
        FinanceiroMovimentacao.data_competencia
        if regime == "competencia"
        else FinanceiroMovimentacao.data_caixa
    )
    rows = (
        db.query(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacao.valor), 0).label("total"),
        )
        .join(FinanceiroPlanoConta, FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
        )
        .order_by(FinanceiroPlanoConta.codigo.asc())
        .all()
    )

    rows_rateio = (
        db.query(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
            func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0).label("total"),
        )
        .join(
            FinanceiroMovimentacao,
            FinanceiroMovimentacaoClassificacao.movimentacao_id == FinanceiroMovimentacao.id,
        )
        .join(
            FinanceiroPlanoConta,
            FinanceiroMovimentacaoClassificacao.plano_conta_id == FinanceiroPlanoConta.id,
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .group_by(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
        )
        .all()
    )

    sub_rat = (
        db.query(
            FinanceiroMovimentacaoClassificacao.movimentacao_id.label("mov_id"),
            func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0).label("soma_rat"),
        )
        .filter(FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id)
        .group_by(FinanceiroMovimentacaoClassificacao.movimentacao_id)
        .subquery()
    )
    nao_classificadas = (
        db.query(func.count(FinanceiroMovimentacao.id))
        .outerjoin(sub_rat, FinanceiroMovimentacao.id == sub_rat.c.mov_id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
            func.coalesce(sub_rat.c.soma_rat, 0) < (FinanceiroMovimentacao.valor - Decimal("0.01")),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
        .scalar()
        or 0
    )

    grupos: Dict[str, float] = defaultdict(float)
    por_conta: Dict[str, Dict] = {}
    for r in list(rows) + list(rows_rateio):
        if not _pertence_grupo_3(r.codigo):
            continue
        val = float(r.total or 0)
        grupos[r.tipo] += val
        plano_id = getattr(r, "id", None)
        chave = str(plano_id) if plano_id else f"{r.codigo}:{r.nome}"
        if chave not in por_conta:
            por_conta[chave] = {
                "plano_conta_id": str(plano_id) if plano_id else None,
                "codigo": r.codigo,
                "nome": r.nome,
                "tipo": r.tipo,
                "valor": 0.0,
            }
        por_conta[chave]["valor"] = round(por_conta[chave]["valor"] + val, 2)

    linhas_raw: List[Dict] = sorted(por_conta.values(), key=lambda x: x["codigo"])

    receita_bruta = round(grupos.get("receita", 0.0), 2)
    deducoes = round(grupos.get("deducao", 0.0), 2)
    receita_liquida = round(receita_bruta - deducoes, 2)
    custos = round(grupos.get("custo", 0.0), 2)
    despesas = round(grupos.get("despesa", 0.0), 2)
    impostos = round(grupos.get("imposto", 0.0), 2)
    resultado_liquido = round(receita_liquida - custos - despesas - impostos, 2)

    base_av = receita_liquida if receita_liquida > 0 else receita_bruta
    linhas = []
    for item in linhas_raw:
        av = round((item["valor"] / base_av) * 100, 1) if base_av > 0 else 0.0
        linhas.append({**item, "av_percent": av})

    return {
        "regime": regime,
        "periodo": {"inicio": data_inicio.isoformat(), "fim": data_fim.isoformat()},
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
        "nao_classificadas": int(nao_classificadas),
    }


def gerar_fluxo_caixa(
    db: Session,
    tenant_id: UUID,
    data_inicio: date,
    data_fim: date,
    conta_bancaria_id: Optional[UUID] = None,
    agrupamento: str = "diario",
) -> Dict:
    """Gera Fluxo de Caixa (diário ou mensal) combinando Realizado e Previsto."""
    bancos = calcular_saldos_contas(db=db, tenant_id=tenant_id)
    if conta_bancaria_id:
        bancos_filtrados = [b for b in bancos if b["id"] == str(conta_bancaria_id)]
        saldo_atual_ref = sum(b["saldo_atual"] for b in bancos_filtrados)
    else:
        saldo_atual_ref = sum(b["saldo_atual"] for b in bancos)

    q_mov = db.query(FinanceiroMovimentacao).filter(
        FinanceiroMovimentacao.tenant_id == tenant_id,
        FinanceiroMovimentacao.data_competencia >= data_inicio,
        FinanceiroMovimentacao.data_competencia <= data_fim,
    )
    if conta_bancaria_id:
        q_mov = q_mov.filter(
            FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
        )
    else:
        q_mov = q_mov.filter(FinanceiroMovimentacao.afeta_resultado.is_(True))

    q_tit = db.query(FinanceiroTitulo).filter(
        FinanceiroTitulo.tenant_id == tenant_id,
        FinanceiroTitulo.status.in_(["aberto", "vencido"]),
        FinanceiroTitulo.data_vencimento >= data_inicio,
        FinanceiroTitulo.data_vencimento <= data_fim,
    )
    if conta_bancaria_id:
        q_tit = q_tit.filter(FinanceiroTitulo.conta_bancaria_id == conta_bancaria_id)

    por_dia: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"real_in": 0.0, "real_out": 0.0, "prev_in": 0.0, "prev_out": 0.0}
    )

    for m in q_mov.all():
        d_base = m.data_caixa or m.data_competencia
        d_ref = d_base.strftime("%Y-%m") if agrupamento == "mensal" else d_base.isoformat()
        val = float(m.valor or 0)
        if m.tipo == "entrada":
            por_dia[d_ref]["real_in"] += val
        else:
            por_dia[d_ref]["real_out"] += val

    for t in q_tit.all():
        d_ref = t.data_vencimento.strftime("%Y-%m") if agrupamento == "mensal" else t.data_vencimento.isoformat()
        val = float(t.valor or 0)
        if getattr(t, "natureza", "receber") == "pagar":
            por_dia[d_ref]["prev_out"] += val
        else:
            por_dia[d_ref]["prev_in"] += val

    dias_ordenados = sorted(por_dia.keys())
    saldo_proj = float(saldo_atual_ref)
    linhas: List[Dict] = []
    tot_real_in = tot_real_out = tot_prev_in = tot_prev_out = 0.0

    for d_str in dias_ordenados:
        item = por_dia[d_str]
        net_prev = item["prev_in"] - item["prev_out"]
        saldo_proj = round(saldo_proj + net_prev, 2)
        tot_real_in += item["real_in"]
        tot_real_out += item["real_out"]
        tot_prev_in += item["prev_in"]
        tot_prev_out += item["prev_out"]
        linhas.append(
            {
                "data": d_str,
                "realizado_entradas": round(item["real_in"], 2),
                "realizado_saidas": round(item["real_out"], 2),
                "previsto_entradas": round(item["prev_in"], 2),
                "previsto_saidas": round(item["prev_out"], 2),
                "saldo_projetado": saldo_proj,
            }
        )

    return {
        "agrupamento": agrupamento,
        "saldo_atual_base": round(saldo_atual_ref, 2),
        "totais": {
            "realizado_entradas": round(tot_real_in, 2),
            "realizado_saidas": round(tot_real_out, 2),
            "previsto_entradas": round(tot_prev_in, 2),
            "previsto_saidas": round(tot_prev_out, 2),
            "saldo_final_projetado": round(saldo_proj, 2),
        },
        "dias": linhas,
    }


def gerar_aging_inadimplencia(db: Session, tenant_id: UUID, data_referencia: Optional[date] = None) -> Dict:
    """Agrupa títulos a receber vencidos por faixa de atraso (1-15, 16-30, 31-60, +60 dias)."""
    hoje = data_referencia or agora_br().date()
    rows = (
        db.query(FinanceiroTitulo, Cliente.cliente)
        .outerjoin(Cliente, FinanceiroTitulo.cliente_id == Cliente.id)
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.natureza == "receber",
            FinanceiroTitulo.status.in_(["aberto", "vencido"]),
            FinanceiroTitulo.data_vencimento < hoje,
        )
        .order_by(FinanceiroTitulo.data_vencimento.asc())
        .all()
    )

    faixas = {"1_15": 0.0, "16_30": 0.0, "31_60": 0.0, "mais_60": 0.0}
    itens: List[Dict] = []
    for tit, cli_nome in rows:
        dias = (hoje - tit.data_vencimento).days
        val = float(tit.valor or 0)
        if dias <= 15:
            faixas["1_15"] += val
        elif dias <= 30:
            faixas["16_30"] += val
        elif dias <= 60:
            faixas["31_60"] += val
        else:
            faixas["mais_60"] += val

        itens.append(
            {
                "id": str(tit.id),
                "parte_nome": cli_nome or getattr(tit, "fornecedor_nome", None) or "-",
                "numero_documento": tit.numero_documento or "-",
                "data_vencimento": tit.data_vencimento.isoformat(),
                "dias_atraso": dias,
                "valor": round(val, 2),
            }
        )

    faixas_round = {k: round(v, 2) for k, v in faixas.items()}
    return {
        "data_referencia": hoje.isoformat(),
        "total_vencido": round(sum(faixas_round.values()), 2),
        "quantidade": len(itens),
        "faixas": faixas_round,
        "itens": itens,
    }


def exportar_dre_csv(dre_data: Dict) -> str:
    """Serializa o resultado da DRE Detalhada para CSV separado por ponto-e-vírgula."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Codigo", "Conta", "Grupo", "Valor (R$)", "AV (%)"])
    for ln in dre_data.get("linhas", []):
        writer.writerow([ln["codigo"], ln["nome"], ln["tipo"], f"{ln['valor']:.2f}", f"{ln['av_percent']:.1f}"])
    res = dre_data.get("resumo", {})
    writer.writerow([])
    writer.writerow(["", "Receita Bruta", "", f"{res.get('receita_bruta', 0):.2f}", ""])
    writer.writerow(["", "(-) Deducoes", "", f"{res.get('deducoes', 0):.2f}", ""])
    writer.writerow(["", "Receita Liquida", "", f"{res.get('receita_liquida', 0):.2f}", ""])
    writer.writerow(["", "(-) Custos", "", f"{res.get('custos', 0):.2f}", ""])
    writer.writerow(["", "(-) Despesas", "", f"{res.get('despesas', 0):.2f}", ""])
    writer.writerow(["", "(-) Impostos", "", f"{res.get('impostos', 0):.2f}", ""])
    writer.writerow(["", "Resultado Liquido", "", f"{res.get('resultado_liquido', 0):.2f}", ""])
    return buf.getvalue()
