"""Serviço gerencial de movimentações bancárias: saldos por conta, transferências e classificação em lote."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
)


def calcular_saldos_contas(db: Session, tenant_id: UUID) -> List[Dict]:
    """Retorna contas bancárias com total de entradas, saídas, saldo atual e pendentes de classificação."""
    contas = (
        db.query(FinanceiroContaBancaria)
        .filter(FinanceiroContaBancaria.tenant_id == tenant_id)
        .order_by(FinanceiroContaBancaria.nome.asc())
        .all()
    )
    sub_rateio = (
        db.query(
            FinanceiroMovimentacaoClassificacao.movimentacao_id.label("mov_id"),
            func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0).label("soma_rateio"),
        )
        .filter(FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id)
        .group_by(FinanceiroMovimentacaoClassificacao.movimentacao_id)
        .subquery()
    )
    agregados = (
        db.query(
            FinanceiroMovimentacao.conta_bancaria_id,
            func.coalesce(
                func.sum(
                    case(
                        (FinanceiroMovimentacao.tipo == "entrada", FinanceiroMovimentacao.valor),
                        else_=0,
                    )
                ),
                0,
            ).label("entradas"),
            func.coalesce(
                func.sum(
                    case(
                        (FinanceiroMovimentacao.tipo == "saida", FinanceiroMovimentacao.valor),
                        else_=0,
                    )
                ),
                0,
            ).label("saidas"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinanceiroMovimentacao.afeta_resultado.is_(True))
                            & (FinanceiroMovimentacao.tipo == "entrada"),
                            FinanceiroMovimentacao.valor,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("entradas_efetivas"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinanceiroMovimentacao.afeta_resultado.is_(True))
                            & (FinanceiroMovimentacao.tipo == "saida"),
                            FinanceiroMovimentacao.valor,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("saidas_efetivas"),
            func.coalesce(
                func.sum(
                    case(
                        (FinanceiroMovimentacao.afeta_resultado.is_(False), FinanceiroMovimentacao.valor),
                        else_=0,
                    )
                ),
                0,
            ).label("transferencias_total"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinanceiroMovimentacao.afeta_resultado.is_(True))
                            & (FinanceiroMovimentacao.plano_conta_id.is_(None))
                            & (func.coalesce(sub_rateio.c.soma_rateio, 0) < (FinanceiroMovimentacao.valor - Decimal("0.01"))),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("pendentes"),
        )
        .outerjoin(sub_rateio, FinanceiroMovimentacao.id == sub_rateio.c.mov_id)
        .filter(FinanceiroMovimentacao.tenant_id == tenant_id)
        .group_by(FinanceiroMovimentacao.conta_bancaria_id)
        .all()
    )
    mapa = {
        row.conta_bancaria_id: {
            "entradas": float(row.entradas or 0),
            "saidas": float(row.saidas or 0),
            "entradas_efetivas": float(getattr(row, "entradas_efetivas", None) or 0),
            "saidas_efetivas": float(getattr(row, "saidas_efetivas", None) or 0),
            "transferencias_total": float(getattr(row, "transferencias_total", None) or 0),
            "pendentes": int(row.pendentes or 0),
        }
        for row in agregados
    }

    contas_com_data_inicial = [
        c for c in contas if isinstance(getattr(c, "saldo_inicial_data", None), date)
    ]
    mapa_pos_data: Dict[UUID, tuple[float, float]] = {}
    if contas_com_data_inicial:
        for c in contas_com_data_inicial:
            agg_pos = (
                db.query(
                    func.coalesce(
                        func.sum(case((FinanceiroMovimentacao.tipo == "entrada", FinanceiroMovimentacao.valor), else_=0)),
                        0,
                    ).label("entradas"),
                    func.coalesce(
                        func.sum(case((FinanceiroMovimentacao.tipo == "saida", FinanceiroMovimentacao.valor), else_=0)),
                        0,
                    ).label("saidas"),
                )
                .filter(
                    FinanceiroMovimentacao.tenant_id == tenant_id,
                    FinanceiroMovimentacao.conta_bancaria_id == c.id,
                    FinanceiroMovimentacao.data_competencia >= c.saldo_inicial_data,
                )
                .first()
            )
            if agg_pos is not None:
                mapa_pos_data[c.id] = (
                    float(getattr(agg_pos, "entradas", 0) or 0),
                    float(getattr(agg_pos, "saidas", 0) or 0),
                )

    resultado: List[Dict] = []
    for c in contas:
        agg = mapa.get(
            c.id,
            {
                "entradas": 0.0,
                "saidas": 0.0,
                "entradas_efetivas": 0.0,
                "saidas_efetivas": 0.0,
                "transferencias_total": 0.0,
                "pendentes": 0,
            },
        )
        saldo_inicial = float(c.saldo_inicial or 0)
        if c.id in mapa_pos_data:
            ent_calc, sai_calc = mapa_pos_data[c.id]
        else:
            ent_calc, sai_calc = agg["entradas"], agg["saidas"]
        saldo_atual = round(saldo_inicial + ent_calc - sai_calc, 2)
        resultado.append(
            {
                "id": str(c.id),
                "nome": c.nome,
                "banco_codigo": c.banco_codigo,
                "agencia": c.agencia,
                "conta": c.conta,
                "codigo_conta_omie": getattr(c, "codigo_conta_omie", None),
                "tipo": c.tipo,
                "saldo_inicial": saldo_inicial,
                "saldo_inicial_data": (
                    c.saldo_inicial_data.isoformat()
                    if getattr(c, "saldo_inicial_data", None)
                    else None
                ),
                "total_entradas": round(agg["entradas"], 2),
                "total_saidas": round(agg["saidas"], 2),
                "entradas_efetivas": round(agg["entradas_efetivas"], 2),
                "saidas_efetivas": round(agg["saidas_efetivas"], 2),
                "transferencias_total": round(agg["transferencias_total"], 2),
                "saldo_atual": saldo_atual,
                "pendentes_classificacao": agg["pendentes"],
                "ativa": c.ativa,
            }
        )
    return resultado


def criar_transferencia_entre_contas(
    db: Session,
    tenant_id: UUID,
    conta_origem_id: UUID,
    conta_destino_id: UUID,
    valor: Decimal,
    data_mov: date,
    descricao: str,
    criado_por: str,
) -> Dict:
    """Registra transferência pareada (saída na origem + entrada no destino) sem impactar a DRE."""
    if conta_origem_id == conta_destino_id:
        raise ValueError("Conta de origem e conta de destino devem ser diferentes.")
    valor_abs = abs(Decimal(valor))
    if valor_abs <= Decimal("0"):
        raise ValueError("Valor da transferência deve ser maior que zero.")

    contas = (
        db.query(FinanceiroContaBancaria)
        .filter(
            FinanceiroContaBancaria.tenant_id == tenant_id,
            FinanceiroContaBancaria.id.in_([conta_origem_id, conta_destino_id]),
        )
        .all()
    )
    if len(contas) < 2:
        raise ValueError("Conta bancária de origem ou destino não encontrada.")

    mapa_nomes = {c.id: c.nome for c in contas}
    grupo_id = uuid.uuid4()
    desc_limpa = (descricao or "").strip() or (
        f"Transferência {mapa_nomes.get(conta_origem_id)} -> {mapa_nomes.get(conta_destino_id)}"
    )
    agora = agora_br()

    mov_saida = FinanceiroMovimentacao(
        tenant_id=tenant_id,
        conta_bancaria_id=conta_origem_id,
        plano_conta_id=None,
        origem="transferencia",
        tipo="saida",
        valor=valor_abs,
        data_competencia=data_mov,
        data_caixa=data_mov,
        descricao=f"[Repasse -> {mapa_nomes.get(conta_destino_id)}] {desc_limpa}"[:500],
        transferencia_grupo_id=grupo_id,
        afeta_resultado=False,
        conciliado=True,
        criado_por=criado_por,
        criado_em=agora,
    )
    mov_entrada = FinanceiroMovimentacao(
        tenant_id=tenant_id,
        conta_bancaria_id=conta_destino_id,
        plano_conta_id=None,
        origem="transferencia",
        tipo="entrada",
        valor=valor_abs,
        data_competencia=data_mov,
        data_caixa=data_mov,
        descricao=f"[Repasse <- {mapa_nomes.get(conta_origem_id)}] {desc_limpa}"[:500],
        transferencia_grupo_id=grupo_id,
        afeta_resultado=False,
        conciliado=True,
        criado_por=criado_por,
        criado_em=agora,
    )
    db.add(mov_saida)
    db.add(mov_entrada)
    db.commit()
    return {
        "transferencia_grupo_id": str(grupo_id),
        "valor": float(valor_abs),
        "origem": mapa_nomes.get(conta_origem_id),
        "destino": mapa_nomes.get(conta_destino_id),
    }


def classificar_movimentacoes_em_lote(
    db: Session,
    tenant_id: UUID,
    movimentacao_ids: List[UUID],
    plano_conta_id: UUID,
) -> int:
    """Classifica múltiplas movimentações no Plano de Contas e marca como conciliadas."""
    if not movimentacao_ids:
        return 0
    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.id.in_(movimentacao_ids),
        )
        .all()
    )
    db.query(FinanceiroMovimentacaoClassificacao).filter(
        FinanceiroMovimentacaoClassificacao.tenant_id == tenant_id,
        FinanceiroMovimentacaoClassificacao.movimentacao_id.in_(movimentacao_ids),
    ).delete(synchronize_session=False)
    for m in movs:
        m.plano_conta_id = plano_conta_id
        m.conciliado = True
    db.commit()
    return len(movs)


def remover_duplicadas_movimentacoes(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: Optional[UUID] = None,
) -> int:
    """Remove movimentações duplicadas mantendo 1 registro (priorizando classificado/mais antigo)."""
    q = db.query(FinanceiroMovimentacao).filter(
        FinanceiroMovimentacao.tenant_id == tenant_id,
        FinanceiroMovimentacao.afeta_resultado.is_(True),
    )
    if conta_bancaria_id:
        q = q.filter(FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id)

    movs = q.order_by(FinanceiroMovimentacao.criado_em.asc()).all()
    grupos: Dict[tuple, List[FinanceiroMovimentacao]] = {}
    for m in movs:
        desc_norm = " ".join((m.descricao or "").split()).lower()
        chave = (
            m.conta_bancaria_id,
            m.data_competencia,
            m.tipo,
            Decimal(str(m.valor or 0)).quantize(Decimal("0.01")),
            desc_norm,
        )
        grupos.setdefault(chave, []).append(m)

    removidas = 0
    for lista in grupos.values():
        if len(lista) <= 1:
            continue
        # Mantém prioritariamente quem já está classificado/conciliado, senão o mais antigo
        lista_ordenada = sorted(
            lista,
            key=lambda x: (
                0 if (x.plano_conta_id or x.conciliado) else 1,
                x.criado_em,
            ),
        )
        for dup in lista_ordenada[1:]:
            db.delete(dup)
            removidas += 1

    if removidas > 0:
        db.commit()
    return removidas


def excluir_movimentacoes_em_lote(
    db: Session,
    tenant_id: UUID,
    movimentacao_ids: List[UUID],
) -> int:
    """Exclui movimentações selecionadas (útil para limpar importação na conta errada)."""
    if not movimentacao_ids:
        return 0
    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.id.in_(movimentacao_ids),
        )
        .all()
    )
    for m in movs:
        db.delete(m)
    if movs:
        db.commit()
    return len(movs)


def excluir_movimentacoes_por_filtro(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: Optional[UUID] = None,
    data_inicio: Optional[date] = None,
    data_fim: Optional[date] = None,
    tipo: Optional[str] = None,
    origem: Optional[str] = None,
    apenas_pendentes: bool = False,
    busca: Optional[str] = None,
) -> int:
    """Exclui em massa todas as movimentações que correspondam aos filtros informados."""
    if not any(
        [
            conta_bancaria_id,
            data_inicio,
            data_fim,
            tipo in ("entrada", "saida"),
            origem,
            apenas_pendentes,
            busca and busca.strip(),
        ]
    ):
        raise ValueError("Informe ao menos um filtro (ex.: Conta Bancária ou Data) para excluir em massa.")

    q = db.query(FinanceiroMovimentacao).filter(
        FinanceiroMovimentacao.tenant_id == tenant_id
    )
    if conta_bancaria_id:
        q = q.filter(FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id)
    if data_inicio:
        q = q.filter(FinanceiroMovimentacao.data_competencia >= data_inicio)
    if data_fim:
        q = q.filter(FinanceiroMovimentacao.data_competencia <= data_fim)
    if tipo in ("entrada", "saida"):
        q = q.filter(FinanceiroMovimentacao.tipo == tipo)
    if origem:
        q = q.filter(FinanceiroMovimentacao.origem == origem)
    if apenas_pendentes:
        q = q.filter(
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
        )
    if busca and busca.strip():
        q = q.filter(FinanceiroMovimentacao.descricao.ilike(f"%{busca.strip()}%"))

    excluidas = q.delete(synchronize_session=False)
    db.commit()
    return int(excluidas or 0)
