"""Serviço de classificação e rateio (múltiplas contas contábeis) para movimentações financeiras."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)

TOLERANCIA_CENTAVOS = Decimal("0.01")


def _validar_conta_analitica_local(
    db: Session,
    tenant_id: UUID,
    plano_conta_id: UUID,
) -> FinanceiroPlanoConta:
    """Valida que a conta existe no tenant e aceita lançamentos diretos."""
    conta = (
        db.query(FinanceiroPlanoConta)
        .filter(
            FinanceiroPlanoConta.id == plano_conta_id,
            FinanceiroPlanoConta.tenant_id == tenant_id,
        )
        .first()
    )
    if not conta:
        raise ValueError("Conta do Plano de Contas não encontrada.")
    if not conta.aceita_lancamento:
        raise ValueError(
            f"A conta '{conta.codigo} - {conta.nome}' é sintética e não aceita lançamentos diretos."
        )
    return conta


def buscar_mapa_classificacoes_movs(
    db: Session,
    tenant_id: UUID,
    mov_ids: List[UUID],
) -> Dict[UUID, List[Dict]]:
    """Retorna mapa {mov_id: [itens_rateio]} em consulta única para evitar N+1."""
    if not mov_ids:
        return {}
    rows = (
        db.query(
            FinanceiroMovimentacaoClassificacao,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
        )
        .join(
            FinanceiroPlanoConta,
            FinanceiroMovimentacaoClassificacao.plano_conta_id == FinanceiroPlanoConta.id,
        )
        .filter(
            FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id,
            FinanceiroMovimentacaoClassificacao.movimentacao_id.in_(mov_ids),
        )
        .order_by(FinanceiroMovimentacaoClassificacao.criado_em.asc())
        .all()
    )
    mapa: Dict[UUID, List[Dict]] = defaultdict(list)
    for item, cod, nome in rows:
        mapa[item.movimentacao_id].append(
            {
                "id": str(item.id),
                "plano_conta_id": str(item.plano_conta_id),
                "plano_codigo": cod,
                "plano_nome": nome,
                "valor": round(float(item.valor or 0), 2),
                "descricao": item.descricao or "",
            }
        )
    return dict(mapa)


def calcular_status_classificacao(
    afeta_resultado: bool,
    valor_total: float,
    plano_conta_id: Optional[UUID],
    itens_rateio: List[Dict],
) -> Dict:
    """Calcula valor classificado, valor pendente e status consolidado da movimentação."""
    if not afeta_resultado:
        return {
            "valor_classificado": 0.0,
            "valor_pendente": 0.0,
            "classificacao_status": "neutra",
        }
    total = round(float(valor_total or 0), 2)
    if plano_conta_id:
        return {
            "valor_classificado": total,
            "valor_pendente": 0.0,
            "classificacao_status": "completa",
        }
    if itens_rateio:
        soma = round(sum(float(i.get("valor") or 0) for i in itens_rateio), 2)
        pendente = max(0.0, round(total - soma, 2))
        status = "completa" if pendente <= 0.01 else ("parcial" if soma > 0 else "pendente")
        return {
            "valor_classificado": soma,
            "valor_pendente": 0.0 if status == "completa" else pendente,
            "classificacao_status": status,
        }
    return {
        "valor_classificado": 0.0,
        "valor_pendente": total,
        "classificacao_status": "pendente",
    }


def obter_detalhe_classificacao(
    db: Session,
    tenant_id: UUID,
    mov_id: UUID,
) -> Dict:
    """Retorna os detalhes da movimentação e suas classificações atuais (única ou rateio)."""
    row = (
        db.query(
            FinanceiroMovimentacao,
            FinanceiroContaBancaria.nome.label("conta_nome"),
            FinanceiroPlanoConta.codigo.label("plano_codigo"),
            FinanceiroPlanoConta.nome.label("plano_nome"),
        )
        .join(
            FinanceiroContaBancaria,
            FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id,
        )
        .outerjoin(
            FinanceiroPlanoConta,
            FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id,
        )
        .filter(
            FinanceiroMovimentacao.id == mov_id,
            FinanceiroMovimentacao.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        raise LookupError("Movimentação não encontrada.")

    mov, conta_nome, plano_codigo, plano_nome = row
    itens_rateio = buscar_mapa_classificacoes_movs(db, tenant_id, [mov.id]).get(mov.id, [])

    if mov.plano_conta_id and not itens_rateio:
        itens = [
            {
                "id": None,
                "plano_conta_id": str(mov.plano_conta_id),
                "plano_codigo": plano_codigo or "",
                "plano_nome": plano_nome or "",
                "valor": round(float(mov.valor or 0), 2),
                "descricao": "",
            }
        ]
    else:
        itens = itens_rateio

    resumo = calcular_status_classificacao(
        afeta_resultado=bool(mov.afeta_resultado),
        valor_total=float(mov.valor or 0),
        plano_conta_id=mov.plano_conta_id,
        itens_rateio=itens_rateio,
    )

    return {
        "movimentacao_id": str(mov.id),
        "descricao": mov.descricao,
        "data_competencia": mov.data_competencia.isoformat() if mov.data_competencia else None,
        "conta_nome": conta_nome,
        "tipo": mov.tipo,
        "valor_total": round(float(mov.valor or 0), 2),
        "afeta_resultado": bool(mov.afeta_resultado),
        "itens": itens,
        **resumo,
    }


def salvar_classificacoes_movimentacao(
    db: Session,
    tenant_id: UUID,
    mov_id: UUID,
    itens: List[Dict],
) -> Dict:
    """Salva classificação única, rateio múltiplo ou classificação parcial na movimentação."""
    mov = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.id == mov_id,
            FinanceiroMovimentacao.tenant_id == tenant_id,
        )
        .first()
    )
    if not mov:
        raise LookupError("Movimentação não encontrada.")
    if not mov.afeta_resultado:
        raise ValueError("Movimentações de transferência neutra não recebem classificação contábil.")

    valor_mov = Decimal(str(mov.valor or 0))
    soma_itens = Decimal("0.00")
    itens_normalizados: List[Dict] = []

    for idx, item in enumerate(itens, start=1):
        val = Decimal(str(item.get("valor") or 0)).quantize(Decimal("0.01"))
        if val <= Decimal("0.00"):
            raise ValueError(f"Item {idx}: o valor da classificação deve ser maior que zero.")
        pid = item.get("plano_conta_id")
        if not pid:
            raise ValueError(f"Item {idx}: selecione uma conta analítica do Plano de Contas.")
        _validar_conta_analitica_local(db, tenant_id, pid)
        desc = (item.get("descricao") or "").strip()[:255] or None
        soma_itens += val
        itens_normalizados.append({"plano_conta_id": pid, "valor": val, "descricao": desc})

    if soma_itens > valor_mov + TOLERANCIA_CENTAVOS:
        raise ValueError(
            f"A soma das classificações (R$ {soma_itens:.2f}) ultrapassa o valor total do lançamento (R$ {valor_mov:.2f})."
        )

    db.query(FinanceiroMovimentacaoClassificacao).filter(
        FinanceiroMovimentacaoClassificacao.movimentacao_id == mov.id,
        FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id,
    ).delete(synchronize_session=False)

    if not itens_normalizados:
        mov.plano_conta_id = None
    elif (
        len(itens_normalizados) == 1
        and abs(itens_normalizados[0]["valor"] - valor_mov) <= TOLERANCIA_CENTAVOS
        and not itens_normalizados[0]["descricao"]
    ):
        mov.plano_conta_id = itens_normalizados[0]["plano_conta_id"]
    else:
        mov.plano_conta_id = None
        agora = agora_br()
        for item in itens_normalizados:
            db.add(
                FinanceiroMovimentacaoClassificacao(
                    tenant_id=tenant_id,
                    movimentacao_id=mov.id,
                    plano_conta_id=item["plano_conta_id"],
                    valor=item["valor"],
                    descricao=item["descricao"],
                    criado_em=agora,
                )
            )

    db.commit()
    return obter_detalhe_classificacao(db, tenant_id, mov.id)
