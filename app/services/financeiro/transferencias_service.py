"""Serviço de Pareamento de Transferências entre extratos bancários reais (ex.: Omie -> Itaú/CEF)."""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Dict, List
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.financeiro_gerencial import FinanceiroContaBancaria, FinanceiroMovimentacao


def parear_transferencia_movimentos(
    db: Session,
    tenant_id: UUID,
    mov_saida_id: UUID,
    mov_entrada_id: UUID,
) -> Dict:
    """Vincula uma saída e uma entrada reais de contas distintas como transferência neutra na DRE."""
    if mov_saida_id == mov_entrada_id:
        raise ValueError("Selecione duas movimentações distintas para parear.")

    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.id.in_([mov_saida_id, mov_entrada_id]),
        )
        .all()
    )
    mapa = {m.id: m for m in movs}
    mov_saida = mapa.get(mov_saida_id)
    mov_entrada = mapa.get(mov_entrada_id)
    if not mov_saida or not mov_entrada:
        raise ValueError("Uma ou ambas as movimentações não foram encontradas.")

    if mov_saida.tipo == mov_entrada.tipo:
        raise ValueError("O pareamento exige uma movimentação de saída e uma de entrada.")
    if mov_saida.tipo != "saida":
        mov_saida, mov_entrada = mov_entrada, mov_saida

    if mov_saida.conta_bancaria_id == mov_entrada.conta_bancaria_id:
        raise ValueError("A transferência deve ocorrer entre contas bancárias diferentes.")
    if mov_saida.titulo_id or mov_entrada.titulo_id:
        raise ValueError("Movimentações já conciliadas com títulos não podem ser pareadas como transferência.")
    if mov_saida.transferencia_grupo_id or mov_entrada.transferencia_grupo_id:
        raise ValueError("Uma das movimentações já faz parte de uma transferência pareada.")

    grupo_id = uuid.uuid4()
    for mov in (mov_saida, mov_entrada):
        mov.transferencia_grupo_id = grupo_id
        mov.afeta_resultado = False
        mov.plano_conta_id = None
        mov.conciliado = True

    db.commit()
    return {
        "transferencia_grupo_id": str(grupo_id),
        "mov_saida_id": str(mov_saida.id),
        "mov_entrada_id": str(mov_entrada.id),
        "valor": float(mov_saida.valor or 0),
    }


def sugerir_pares_transferencia(
    db: Session,
    tenant_id: UUID,
    tolerancia_dias: int = 2,
    limite: int = 30,
) -> List[Dict]:
    """Sugere pares candidatos de transferência (saída em uma conta e entrada equivalente em outra)."""
    movs = (
        db.query(FinanceiroMovimentacao, FinanceiroContaBancaria.nome.label("conta_nome"))
        .join(
            FinanceiroContaBancaria,
            FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id,
        )
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.titulo_id.is_(None),
            FinanceiroMovimentacao.transferencia_grupo_id.is_(None),
        )
        .order_by(FinanceiroMovimentacao.data_competencia.desc())
        .limit(400)
        .all()
    )

    saidas = [(m, cname) for m, cname in movs if m.tipo == "saida"]
    entradas = [(m, cname) for m, cname in movs if m.tipo == "entrada"]

    usadas_entrada: set[UUID] = set()
    sugestoes: List[Dict] = []

    for m_out, cname_out in saidas:
        val_out = Decimal(str(m_out.valor or 0)).quantize(Decimal("0.01"))
        for m_in, cname_in in entradas:
            if m_in.id in usadas_entrada:
                continue
            if m_in.conta_bancaria_id == m_out.conta_bancaria_id:
                continue
            val_in = Decimal(str(m_in.valor or 0)).quantize(Decimal("0.01"))
            if val_out != val_in:
                continue
            diff_dias = abs((m_in.data_competencia - m_out.data_competencia).days)
            if diff_dias > tolerancia_dias:
                continue

            usadas_entrada.add(m_in.id)
            sugestoes.append(
                {
                    "mov_saida_id": str(m_out.id),
                    "mov_entrada_id": str(m_in.id),
                    "valor": float(val_out),
                    "diferenca_dias": diff_dias,
                    "saida_conta": cname_out,
                    "saida_data": m_out.data_competencia.isoformat(),
                    "saida_descricao": m_out.descricao,
                    "entrada_conta": cname_in,
                    "entrada_data": m_in.data_competencia.isoformat(),
                    "entrada_descricao": m_in.descricao,
                }
            )
            break
        if len(sugestoes) >= limite:
            break

    return sugestoes
