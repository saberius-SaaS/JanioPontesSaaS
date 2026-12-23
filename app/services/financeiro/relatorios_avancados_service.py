"""Serviços de Relatórios Gerenciais Avançados: Atenção Hoje, DRE Comparativa Jan-Dez e Drill-Down."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.timezone import hoje_br
from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroTitulo, OmieSyncLog, OmieWebhookLog
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)


def _pertence_grupo_3(codigo: Optional[str]) -> bool:
    """Retorna True se o código da conta pertence ao grupo 3000000 (Resultado)."""
    return (codigo or "").strip().startswith("3")


def obter_atencao_hoje_e_mes(db: Session, tenant_id: UUID) -> Dict:
    """Retorna fila de pendências prioritárias ('O que precisa da sua atenção hoje') e resumo do mês."""
    hoje = hoje_br()
    inicio_mes = hoje.replace(day=1)
    fim_mes = hoje.replace(day=calendar.monthrange(hoje.year, hoje.month)[1])
    limite_3d = hoje + timedelta(days=3)

    titulos_ativos = (
        db.query(FinanceiroTitulo)
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.status.in_(["aberto", "vencido"]),
        )
        .all()
    )

    vencidos_rec = {"qtd": 0, "valor": 0.0}
    vencidos_pag = {"qtd": 0, "valor": 0.0}
    proximos_rec = {"qtd": 0, "valor": 0.0}
    proximos_pag = {"qtd": 0, "valor": 0.0}
    receber_mes = 0.0
    pagar_mes = 0.0

    for t in titulos_ativos:
        val = float(t.valor or 0)
        nat = getattr(t, "natureza", "receber") or "receber"
        venc = t.data_vencimento
        if not venc:
            continue
        if inicio_mes <= venc <= fim_mes:
            if nat == "pagar":
                pagar_mes += val
            else:
                receber_mes += val
        if venc < hoje:
            alvo = vencidos_pag if nat == "pagar" else vencidos_rec
            alvo["qtd"] += 1
            alvo["valor"] += val
        elif venc <= limite_3d:
            alvo = proximos_pag if nat == "pagar" else proximos_rec
            alvo["qtd"] += 1
            alvo["valor"] += val

    ultimo_sync = (
        db.query(OmieSyncLog)
        .filter(OmieSyncLog.tenant_id == tenant_id)
        .order_by(OmieSyncLog.executado_em.desc())
        .first()
    )
    webhooks_pendentes = (
        db.query(func.count(OmieWebhookLog.id))
        .filter(OmieWebhookLog.processado.is_(False))
        .scalar()
        or 0
    )

    return {
        "resumo_mes": {
            "competencia": hoje.strftime("%m/%Y"),
            "receber_mes": round(receber_mes, 2),
            "pagar_mes": round(pagar_mes, 2),
        },
        "atencao_hoje": {
            "receber_vencidos": {"qtd": vencidos_rec["qtd"], "valor": round(vencidos_rec["valor"], 2)},
            "pagar_vencidos": {"qtd": vencidos_pag["qtd"], "valor": round(vencidos_pag["valor"], 2)},
            "receber_proximos_3d": {"qtd": proximos_rec["qtd"], "valor": round(proximos_rec["valor"], 2)},
            "pagar_proximos_3d": {"qtd": proximos_pag["qtd"], "valor": round(proximos_pag["valor"], 2)},
            "webhooks_pendentes": int(webhooks_pendentes),
            "ultimo_sync": {
                "tipo": ultimo_sync.tipo_sync,
                "status": ultimo_sync.status,
                "executado_em": ultimo_sync.executado_em.isoformat() if ultimo_sync.executado_em else None,
            }
            if ultimo_sync
            else None,
        },
    }


def gerar_dre_comparativa_anual(
    db: Session,
    tenant_id: UUID,
    ano: int,
    regime: str = "competencia",
) -> Dict:
    """Gera DRE comparativa mensal de Janeiro a Dezembro com totais, AV% e IDs para drill-down."""
    inicio = date(ano, 1, 1)
    fim = date(ano, 12, 31)
    campo_data = (
        FinanceiroMovimentacao.data_competencia
        if regime == "competencia"
        else FinanceiroMovimentacao.data_caixa
    )

    movs = (
        db.query(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
            campo_data.label("data_ref"),
            FinanceiroMovimentacao.valor,
        )
        .join(FinanceiroPlanoConta, FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= inicio,
            campo_data <= fim,
        )
        .all()
    )

    movs_rateio = (
        db.query(
            FinanceiroPlanoConta.id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
            FinanceiroPlanoConta.tipo,
            campo_data.label("data_ref"),
            FinanceiroMovimentacaoClassificacao.valor,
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
            campo_data >= inicio,
            campo_data <= fim,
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
    nao_classificadas_ano = (
        db.query(func.count(FinanceiroMovimentacao.id))
        .outerjoin(sub_rat, FinanceiroMovimentacao.id == sub_rat.c.mov_id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
            func.coalesce(sub_rat.c.soma_rat, 0) < (FinanceiroMovimentacao.valor - Decimal("0.01")),
            campo_data >= inicio,
            campo_data <= fim,
        )
        .scalar()
        or 0
    )

    por_conta: Dict[str, Dict] = {}
    grupos_mes: Dict[str, List[float]] = defaultdict(lambda: [0.0] * 12)

    for r in list(movs) + list(movs_rateio):
        if not r.data_ref or not _pertence_grupo_3(r.codigo):
            continue
        mes_idx = r.data_ref.month - 1
        val = float(r.valor or 0)
        key = str(r.id)
        if key not in por_conta:
            por_conta[key] = {
                "plano_conta_id": key,
                "codigo": r.codigo,
                "nome": r.nome,
                "tipo": r.tipo,
                "valores_mensais": [0.0] * 12,
                "total_ano": 0.0,
            }
        por_conta[key]["valores_mensais"][mes_idx] += val
        por_conta[key]["total_ano"] += val
        grupos_mes[r.tipo][mes_idx] += val

    def _arred_lista(vals: List[float]) -> List[float]:
        return [round(v, 2) for v in vals]

    rec_bruta_m = _arred_lista(grupos_mes["receita"])
    deducoes_m = _arred_lista(grupos_mes["deducao"])
    rec_liq_m = [round(rec_bruta_m[i] - deducoes_m[i], 2) for i in range(12)]
    custos_m = _arred_lista(grupos_mes["custo"])
    despesas_m = _arred_lista(grupos_mes["despesa"])
    impostos_m = _arred_lista(grupos_mes["imposto"])
    resultado_m = [
        round(rec_liq_m[i] - custos_m[i] - despesas_m[i] - impostos_m[i], 2) for i in range(12)
    ]

    resumo_anual = {
        "receita_bruta": round(sum(rec_bruta_m), 2),
        "deducoes": round(sum(deducoes_m), 2),
        "receita_liquida": round(sum(rec_liq_m), 2),
        "custos": round(sum(custos_m), 2),
        "despesas": round(sum(despesas_m), 2),
        "impostos": round(sum(impostos_m), 2),
        "resultado_liquido": round(sum(resultado_m), 2),
    }

    base_av = resumo_anual["receita_liquida"] or resumo_anual["receita_bruta"]
    linhas = sorted(por_conta.values(), key=lambda x: x["codigo"])
    for ln in linhas:
        ln["valores_mensais"] = _arred_lista(ln["valores_mensais"])
        ln["total_ano"] = round(ln["total_ano"], 2)
        ln["av_percent"] = round((ln["total_ano"] / base_av) * 100, 1) if base_av > 0 else 0.0

    return {
        "ano": ano,
        "regime": regime,
        "meses": [f"{m:02d}" for m in range(1, 13)],
        "resumo_mensal": {
            "receita_bruta": rec_bruta_m,
            "deducoes": deducoes_m,
            "receita_liquida": rec_liq_m,
            "custos": custos_m,
            "despesas": despesas_m,
            "impostos": impostos_m,
            "resultado_liquido": resultado_m,
        },
        "resumo_anual": resumo_anual,
        "linhas": linhas,
        "nao_classificadas": int(nao_classificadas_ano),
    }


def obter_dre_drilldown(
    db: Session,
    tenant_id: UUID,
    data_inicio: date,
    data_fim: date,
    plano_conta_id: Optional[UUID] = None,
    regime: str = "competencia",
    sem_classificacao: bool = False,
) -> Dict:
    """Retorna os lançamentos detalhados que compõem uma linha da DRE (drill-down)."""
    campo_data = (
        FinanceiroMovimentacao.data_competencia
        if regime == "competencia"
        else FinanceiroMovimentacao.data_caixa
    )
    q = (
        db.query(
            FinanceiroMovimentacao,
            FinanceiroContaBancaria.nome.label("conta_nome"),
            Cliente.cliente.label("cliente_nome"),
        )
        .join(FinanceiroContaBancaria, FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id)
        .outerjoin(Cliente, FinanceiroMovimentacao.cliente_id == Cliente.id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            campo_data >= data_inicio,
            campo_data <= data_fim,
        )
    )
    itens = []
    total = 0.0
    if sem_classificacao or plano_conta_id is None:
        sub_rat = (
            db.query(
                FinanceiroMovimentacaoClassificacao.movimentacao_id.label("mov_id"),
                func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0).label("soma_rat"),
            )
            .filter(FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id)
            .group_by(FinanceiroMovimentacaoClassificacao.movimentacao_id)
            .subquery()
        )
        rows = (
            q.add_columns(func.coalesce(sub_rat.c.soma_rat, 0).label("soma_rat"))
            .outerjoin(sub_rat, FinanceiroMovimentacao.id == sub_rat.c.mov_id)
            .filter(
                FinanceiroMovimentacao.plano_conta_id.is_(None),
                func.coalesce(sub_rat.c.soma_rat, 0) < (FinanceiroMovimentacao.valor - Decimal("0.01")),
            )
            .order_by(campo_data.desc())
            .limit(300)
            .all()
        )
        for mov, conta_nome, cli_nome, soma_rat in rows:
            val_total = float(mov.valor or 0)
            val_rat = float(soma_rat or 0)
            val_pend = max(0.0, round(val_total - val_rat, 2))
            total += val_pend
            d_ref = mov.data_competencia if regime == "competencia" else (mov.data_caixa or mov.data_competencia)
            itens.append(
                {
                    "id": str(mov.id),
                    "data": d_ref.isoformat() if d_ref else None,
                    "conta_nome": conta_nome,
                    "cliente_nome": cli_nome or "-",
                    "origem": mov.origem,
                    "tipo": mov.tipo,
                    "descricao": mov.descricao,
                    "valor": val_pend,
                    "valor_total": round(val_total, 2),
                    "is_rateio": val_rat > 0,
                    "parcial": val_rat > 0,
                    "conciliado": bool(mov.conciliado),
                }
            )
    else:
        rows_diretos = q.filter(FinanceiroMovimentacao.plano_conta_id == plano_conta_id).order_by(campo_data.desc()).limit(300).all()
        rows_rateio = (
            db.query(
                FinanceiroMovimentacao,
                FinanceiroContaBancaria.nome.label("conta_nome"),
                Cliente.cliente.label("cliente_nome"),
                FinanceiroMovimentacaoClassificacao.valor.label("val_rateio"),
                FinanceiroMovimentacaoClassificacao.descricao.label("desc_rateio"),
            )
            .join(
                FinanceiroMovimentacao,
                FinanceiroMovimentacaoClassificacao.movimentacao_id == FinanceiroMovimentacao.id,
            )
            .join(FinanceiroContaBancaria, FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id)
            .outerjoin(Cliente, FinanceiroMovimentacao.cliente_id == Cliente.id)
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.afeta_resultado.is_(True),
                FinanceiroMovimentacaoClassificacao.plano_conta_id == plano_conta_id,
                campo_data >= data_inicio,
                campo_data <= data_fim,
            )
            .order_by(campo_data.desc())
            .limit(300)
            .all()
        )
        for mov, conta_nome, cli_nome in rows_diretos:
            val = float(mov.valor or 0)
            total += val
            d_ref = mov.data_competencia if regime == "competencia" else (mov.data_caixa or mov.data_competencia)
            itens.append(
                {
                    "id": str(mov.id),
                    "data": d_ref.isoformat() if d_ref else None,
                    "conta_nome": conta_nome,
                    "cliente_nome": cli_nome or "-",
                    "origem": mov.origem,
                    "tipo": mov.tipo,
                    "descricao": mov.descricao,
                    "valor": round(val, 2),
                    "valor_total": round(val, 2),
                    "is_rateio": False,
                    "parcial": False,
                    "conciliado": bool(mov.conciliado),
                }
            )
        for mov, conta_nome, cli_nome, val_rat, desc_rat in rows_rateio:
            val = float(val_rat or 0)
            total += val
            d_ref = mov.data_competencia if regime == "competencia" else (mov.data_caixa or mov.data_competencia)
            desc_full = f"{mov.descricao} [Rateio: {desc_rat}]" if desc_rat else f"{mov.descricao} [Rateio]"
            itens.append(
                {
                    "id": str(mov.id),
                    "data": d_ref.isoformat() if d_ref else None,
                    "conta_nome": conta_nome,
                    "cliente_nome": cli_nome or "-",
                    "origem": mov.origem,
                    "tipo": mov.tipo,
                    "descricao": desc_full,
                    "valor": round(val, 2),
                    "valor_total": round(float(mov.valor or 0), 2),
                    "is_rateio": True,
                    "parcial": False,
                    "conciliado": bool(mov.conciliado),
                }
            )
        itens.sort(key=lambda x: x["data"] or "", reverse=True)

    return {
        "total": round(total, 2),
        "quantidade": len(itens),
        "itens": itens,
    }
