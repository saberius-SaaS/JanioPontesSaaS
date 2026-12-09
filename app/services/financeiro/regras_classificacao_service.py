"""Serviço de Regras de Classificação Automática para movimentações de extrato bancário."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.financeiro_gerencial import (
    FinanceiroMovimentacao,
    FinanceiroPlanoConta,
    FinanceiroRegraClassificacao,
)

_STOPWORDS_EXTRATO = {
    "pix", "ted", "doc", "pag", "pagamento", "pagto", "recebimento", "rec",
    "debito", "credito", "transf", "transferencia", "boleto", "fatura",
    "enviado", "recebido", "para", "de", "da", "do", "dos", "das", "em", "no", "na",
    "qrs", "qr", "code", "bco", "banco", "ag", "cc", "cpf", "cnpj", "ltda", "eireli", "me", "epp",
}


def normalizar_texto_regra(texto: str) -> str:
    """Remove acentos, converte para minúsculas e colapsa espaços múltiplos."""
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().strip().split())


def extrair_palavra_chave_regra(descricao: str) -> str:
    """Extrai um termo representativo (fornecedor/entidade) da descrição bancária para regra rápida."""
    norm = normalizar_texto_regra(descricao)
    tokens = [
        t for t in re.split(r"[^a-z0-9]+", norm)
        if len(t) >= 3 and not t.isdigit() and t not in _STOPWORDS_EXTRATO
    ]
    if tokens:
        return " ".join(tokens[:2]).upper()
    return (descricao or "").strip()[:40]


def carregar_regras_ativas(db: Session, tenant_id: UUID) -> List[FinanceiroRegraClassificacao]:
    """Carrega regras ativas ordenadas por prioridade (menor número = maior prioridade)."""
    regras = (
        db.query(FinanceiroRegraClassificacao)
        .filter(
            FinanceiroRegraClassificacao.tenant_id == tenant_id,
            FinanceiroRegraClassificacao.ativa.is_(True),
        )
        .order_by(
            FinanceiroRegraClassificacao.prioridade.asc(),
            FinanceiroRegraClassificacao.atualizado_em.desc(),
        )
        .all()
    )
    return [r for r in regras if hasattr(r, "texto_contem")]


def encontrar_plano_por_regra(
    regras: List[FinanceiroRegraClassificacao],
    descricao: str,
    tipo_mov: str,
) -> Optional[UUID]:
    """Retorna o plano_conta_id da primeira regra compatível (com normalização sem acentos)."""
    desc_norm = normalizar_texto_regra(descricao)
    if not desc_norm or not regras:
        return None
    for regra in regras:
        alvo = normalizar_texto_regra(regra.texto_contem or "")
        if not alvo:
            continue
        if regra.tipo_movimento and regra.tipo_movimento != tipo_mov:
            continue
        if alvo in desc_norm:
            return regra.plano_conta_id
    return None


def aplicar_regras_em_pendentes(db: Session, tenant_id: UUID) -> int:
    """Aplica regras ativas em todas as movimentações ainda sem classificação."""
    regras = carregar_regras_ativas(db=db, tenant_id=tenant_id)
    if not regras:
        return 0

    pendentes = (
        db.query(FinanceiroMovimentacao)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
        )
        .all()
    )
    atualizadas = 0
    for mov in pendentes:
        plano_id = encontrar_plano_por_regra(regras, mov.descricao, mov.tipo)
        if plano_id:
            mov.plano_conta_id = plano_id
            mov.conciliado = True
            atualizadas += 1

    if atualizadas > 0:
        db.commit()
    return atualizadas


def sugerir_classificacao_por_historico(
    db: Session,
    tenant_id: UUID,
    pendentes: Optional[List[FinanceiroMovimentacao]] = None,
    limite_historico: int = 500,
) -> Dict[UUID, Dict]:
    """Sugere plano_conta_id para movimentações sem classificação com base no histórico classificado."""
    if pendentes is None:
        pendentes = (
            db.query(FinanceiroMovimentacao)
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.afeta_resultado.is_(True),
                FinanceiroMovimentacao.plano_conta_id.is_(None),
            )
            .limit(100)
            .all()
        )
    if not pendentes:
        return {}

    historicos = (
        db.query(
            FinanceiroMovimentacao.descricao,
            FinanceiroMovimentacao.tipo,
            FinanceiroMovimentacao.plano_conta_id,
            FinanceiroPlanoConta.codigo,
            FinanceiroPlanoConta.nome,
        )
        .join(FinanceiroPlanoConta, FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id)
        .filter(
            FinanceiroMovimentacao.tenant_id == tenant_id,
            FinanceiroMovimentacao.plano_conta_id.isnot(None),
            FinanceiroPlanoConta.aceita_lancamento.is_(True),
        )
        .order_by(FinanceiroMovimentacao.criado_em.desc())
        .limit(limite_historico)
        .all()
    )
    if not historicos:
        return {}

    base_tokens = []
    for desc, tp, pid, cod, nome in historicos:
        toks = {
            t for t in re.split(r"[^a-z0-9]+", normalizar_texto_regra(desc))
            if len(t) >= 3 and not t.isdigit() and t not in _STOPWORDS_EXTRATO
        }
        if toks:
            base_tokens.append((toks, tp, pid, f"{cod} · {nome}"))

    sugestoes: Dict[UUID, Dict] = {}
    for mov in pendentes:
        toks_mov = {
            t for t in re.split(r"[^a-z0-9]+", normalizar_texto_regra(mov.descricao))
            if len(t) >= 3 and not t.isdigit() and t not in _STOPWORDS_EXTRATO
        }
        if not toks_mov:
            continue
        votos: Counter = Counter()
        labels: Dict[UUID, str] = {}
        for toks_h, tp_h, pid_h, lbl_h in base_tokens:
            if tp_h != mov.tipo:
                continue
            inter = len(toks_mov & toks_h)
            if inter > 0:
                votos[pid_h] += inter
                labels[pid_h] = lbl_h
        if votos:
            melhor_pid, score = votos.most_common(1)[0]
            sugestoes[mov.id] = {
                "plano_conta_id": str(melhor_pid),
                "plano_label": labels[melhor_pid],
                "score": score,
                "keyword_sugerida": extrair_palavra_chave_regra(mov.descricao),
            }
    return sugestoes
