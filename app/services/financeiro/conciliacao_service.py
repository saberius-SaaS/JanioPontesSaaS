"""Motor de Conciliação Automática entre movimentações de extrato e títulos em aberto."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Dict, List, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.financeiro import FinanceiroTitulo
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
)
from app.services.financeiro.regras_classificacao_service import normalizar_texto_regra
from app.services.financeiro.titulos_contratos_service import conciliar_movimento_com_titulo


def _tokens_entidade(texto: str) -> set[str]:
    norm = normalizar_texto_regra(texto)
    return {
        t for t in re.split(r"[^a-z0-9]+", norm)
        if len(t) >= 4 and not t.isdigit()
        and t not in {"ltda", "eireli", "servicos", "comercio", "brasil", "banco"}
    }


def sugerir_conciliacoes_movimentos(
    db: Session,
    tenant_id: UUID,
    tolerancia_dias: int = 15,
    limit: int = 50,
) -> List[Dict]:
    """Cruza movimentações não conciliadas com títulos em aberto e ranqueia por confiança (0-100)."""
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
        .limit(300)
        .all()
    )
    if not movs:
        return []

    titulos = (
        db.query(FinanceiroTitulo, Cliente.cliente, FinanceiroPlanoConta.codigo, FinanceiroPlanoConta.nome)
        .outerjoin(Cliente, FinanceiroTitulo.cliente_id == Cliente.id)
        .outerjoin(FinanceiroPlanoConta, FinanceiroTitulo.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(
            FinanceiroTitulo.tenant_id == tenant_id,
            FinanceiroTitulo.status.in_(["aberto", "vencido"]),
        )
        .all()
    )
    if not titulos:
        return []

    # Pré-indexa títulos por (natureza, faixa de 10 centavos) e pré-calcula tokens uma única vez
    indice_titulos: Dict[Tuple[str, int], List[Dict]] = defaultdict(list)
    for tit, cli_nome, plano_cod, plano_nome in titulos:
        nat = getattr(tit, "natureza", "receber") or "receber"
        val_tit = Decimal(str(tit.valor or 0))
        val_cents = int((val_tit * 100).to_integral_value())
        parte_nome = cli_nome or getattr(tit, "fornecedor_nome", None) or ""
        num_doc = str(getattr(tit, "numero_documento", "") or "").strip().lower()
        toks_tit = _tokens_entidade(parte_nome) | _tokens_entidade(getattr(tit, "descricao", "") or "")
        indice_titulos[(nat, val_cents // 10)].append({
            "tit": tit,
            "val_tit": val_tit,
            "parte_nome": parte_nome,
            "num_doc": num_doc,
            "toks_tit": toks_tit,
            "plano_label": f"{plano_cod} · {plano_nome}" if plano_cod else None,
        })

    sugestoes: List[Dict] = []
    tol_val = Decimal("0.05")
    for mov, conta_nome in movs:
        nat_esperada = "receber" if mov.tipo == "entrada" else "pagar"
        val_mov = Decimal(str(mov.valor or 0))
        bucket = int((val_mov * 100).to_integral_value()) // 10
        candidatos = (
            indice_titulos.get((nat_esperada, bucket - 1), [])
            + indice_titulos.get((nat_esperada, bucket), [])
            + indice_titulos.get((nat_esperada, bucket + 1), [])
        )
        if not candidatos:
            continue

        data_mov = mov.data_caixa or mov.data_competencia
        desc_norm = None
        toks_mov = None

        melhor = None
        for item in candidatos:
            val_tit = item["val_tit"]
            if abs(val_mov - val_tit) > tol_val:
                continue

            tit = item["tit"]
            diff_dias = abs((data_mov - tit.data_vencimento).days) if tit.data_vencimento else 999
            if diff_dias > tolerancia_dias:
                continue

            if desc_norm is None:
                desc_norm = normalizar_texto_regra(mov.descricao)
                toks_mov = _tokens_entidade(mov.descricao)

            score = 50  # Match exato de valor e natureza
            if diff_dias <= 2:
                score += 25
            elif diff_dias <= 5:
                score += 15
            else:
                score += 8

            num_doc = item["num_doc"]
            toks_tit = item["toks_tit"]

            if num_doc and len(num_doc) >= 3 and num_doc in desc_norm:
                score += 25
            elif toks_mov and toks_tit and (toks_mov & toks_tit):
                score += 25

            if not melhor or score > melhor["score"]:
                melhor = {
                    "score": min(100, score),
                    "mov_id": str(mov.id),
                    "mov_conta": conta_nome,
                    "mov_data": data_mov.isoformat(),
                    "mov_tipo": mov.tipo,
                    "mov_descricao": mov.descricao,
                    "mov_valor": float(val_mov),
                    "titulo_id": str(tit.id),
                    "titulo_natureza": nat_esperada,
                    "titulo_parte": item["parte_nome"] or "-",
                    "titulo_vencimento": tit.data_vencimento.isoformat() if tit.data_vencimento else None,
                    "titulo_valor": float(val_tit),
                    "titulo_documento": tit.numero_documento or "-",
                    "plano_label": item["plano_label"],
                }

        if melhor and melhor["score"] >= 58:
            sugestoes.append(melhor)

    sugestoes.sort(key=lambda x: (-x["score"], x["mov_data"]))
    return sugestoes[:limit]


def executar_conciliacao_automatica(
    db: Session,
    tenant_id: UUID,
    score_minimo: int = 85,
) -> Dict:
    """Concilia automaticamente pares inequívocos (1-para-1) com confiança >= score_minimo."""
    candidatas = [
        s for s in sugerir_conciliacoes_movimentos(db=db, tenant_id=tenant_id, limit=200)
        if s["score"] >= score_minimo
    ]
    cont_mov = Counter(s["mov_id"] for s in candidatas)
    cont_tit = Counter(s["titulo_id"] for s in candidatas)

    conciliadas = 0
    for s in candidatas:
        if cont_mov[s["mov_id"]] != 1 or cont_tit[s["titulo_id"]] != 1:
            continue
        conciliar_movimento_com_titulo(
            db=db,
            tenant_id=tenant_id,
            mov_id=UUID(s["mov_id"]),
            titulo_id=UUID(s["titulo_id"]),
        )
        conciliadas += 1

    return {"conciliadas": conciliadas}
