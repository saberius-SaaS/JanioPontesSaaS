"""Auditoria de contratos ativos não faturados nos períodos (NFS-e ou Títulos a Receber)."""
from __future__ import annotations

import calendar
from datetime import date
from typing import Any, Callable
from uuid import UUID

from app.models.financeiro import FinanceiroContrato, FinanceiroNFSe, FinanceiroTitulo


def _subtrair_meses(ano: int, mes: int, qtd: int) -> tuple[int, int]:
    total = (ano * 12 + (mes - 1)) - qtd
    return total // 12, (total % 12) + 1


def _ultimo_dia_mes(ano: int, mes: int) -> date:
    return date(ano, mes, calendar.monthrange(ano, mes)[1])


def auditar_contratos_nao_faturados(
    hoje: date,
    contratos: list[FinanceiroContrato],
    titulos: list[FinanceiroTitulo],
    nfses: list[FinanceiroNFSe],
    clientes_map: dict[UUID, str],
    contrato_ativo_fn: Callable[[FinanceiroContrato, date], bool],
    meses_auditoria: int = 6,
) -> dict[str, Any]:
    """Identifica contratos ativos sem NFS-e emitida nem título a receber no mês."""
    faturados_contrato: set[tuple[UUID, int, int]] = set()
    faturados_cliente: set[tuple[UUID, int, int]] = set()

    for t in titulos:
        st = (t.status or "").strip().lower()
        if st == "cancelado" or not t.data_vencimento:
            continue
        ano, mes = t.data_vencimento.year, t.data_vencimento.month
        if t.contrato_id:
            faturados_contrato.add((t.contrato_id, ano, mes))
        if t.cliente_id:
            faturados_cliente.add((t.cliente_id, ano, mes))

    for nf in nfses:
        st = (nf.status or "").strip().lower()
        if st in ("cancelada", "cancelado", "inutilizada") or not nf.data_emissao:
            continue
        if nf.cliente_id:
            faturados_cliente.add((nf.cliente_id, nf.data_emissao.year, nf.data_emissao.month))

    meses_auditados: list[str] = []
    itens: list[dict[str, Any]] = []
    valor_total = 0.0

    for i in range(0, max(1, meses_auditoria)):
        ano, mes = _subtrair_meses(hoje.year, hoje.month, i)
        fim = _ultimo_dia_mes(ano, mes)
        label = f"{mes:02d}/{ano}"
        meses_auditados.append(label)

        for c in contratos:
            valor = float(c.valor_mensal or 0)
            if valor <= 0 or not contrato_ativo_fn(c, fim):
                continue
            if (c.id, ano, mes) in faturados_contrato or (c.cliente_id, ano, mes) in faturados_cliente:
                continue
            valor_total += valor
            itens.append({
                "label": label,
                "contrato_id": str(c.id),
                "numero_contrato": getattr(c, "numero_contrato", None) or "-",
                "cliente_nome": clientes_map.get(c.cliente_id, "Cliente"),
                "valor_mensal": round(valor, 2),
                "dia_vencimento": getattr(c, "dia_vencimento", None) or "-",
            })

    itens.sort(key=lambda x: (-int(x["label"].split("/")[1]), -int(x["label"].split("/")[0]), -x["valor_mensal"]))

    return {
        "meses_auditados": meses_auditados,
        "total_ocorrencias": len(itens),
        "valor_total_nao_faturado": round(valor_total, 2),
        "itens": itens[:100],
    }
