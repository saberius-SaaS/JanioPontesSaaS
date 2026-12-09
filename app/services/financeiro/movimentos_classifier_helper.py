"""Classificador de linhas informativas de saldo bancário e transferências entre contas."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.financeiro_gerencial import FinanceiroMovimentacao

_PADROES_SALDO_REGEX = (
    re.compile(r"^SALDO\s+TOTAL\s+DISPON\w*\s+DIA\b"),
    re.compile(r"^SALDO\s+TOTAL\s+DISPON\w*\b"),
    re.compile(r"^SALDO\s+(ANTERIOR|DO\s+DIA|FINAL|BLOQUEADO|PARCIAL|PROVISORIO|DISPONIVEL|A\s+LIBERAR|EM\s+CONTA)\b"),
    re.compile(r"^(SDO|SALDO)\s+CTA[\s/]+APL"),
    re.compile(r"^SALDO\s*$"),
)

_TERMOS_TRANSFERENCIA = (
    "TRANSFERENCIA ENTRE CONTAS",
    "TRANSF ENTRE CONTAS",
    "TRANSF. ENTRE CONTAS",
    "TRANSFERENCIA ENTRE BANCOS",
    "TRANSF ENTRE BANCOS",
    "MESMA TITULARIDADE",
    "REPASSE INTERNO",
    "[REPASSE ->",
    "[REPASSE <-",
)

_PREFIXOS_TRANSFERENCIA = (
    "TRANSFERENCIA PARA ",
    "TRANSFERENCIA RECEBIDA",
    "TRANSFERENCIA ENTRE ",
    "TRANSF. P/ CONTA",
    "TRANSF P/ CONTA",
    "TRANSF ENTRE ",
)


def normalizar_descricao_movimento(texto: str) -> str:
    """Normaliza descrição para ASCII maiúsculo, lidando com acentos e mojibake comum."""
    bruto = str(texto or "").strip()
    if not bruto:
        return ""
    # Corrige sequências comuns de UTF-8 interpretado como Latin-1 (ex.: DISPONÃVEL -> DISPONIVEL)
    try:
        corrigido = bruto.encode("latin-1").decode("utf-8")
        bruto = corrigido
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    ascii_txt = unicodedata.normalize("NFKD", bruto).encode("ascii", "ignore").decode("ascii")
    return " ".join(ascii_txt.upper().split())


def eh_linha_saldo_bancario(descricao: str) -> bool:
    """Retorna True se a descrição representa linha informativa de saldo (não é movimentação)."""
    norm = normalizar_descricao_movimento(descricao)
    if not norm:
        return False
    return any(rx.search(norm) for rx in _PADROES_SALDO_REGEX)


def eh_transferencia_automatica(
    descricao: str,
    c_grupo: str = "",
    c_tipo: str = "",
) -> bool:
    """Identifica transferências entre contas próprias para marcá-las como neutras na DRE."""
    grupo_norm = normalizar_descricao_movimento(c_grupo).replace("_", " ")
    tipo_norm = normalizar_descricao_movimento(c_tipo)
    if "TRANSF" in grupo_norm or tipo_norm in ("TR", "TRANSFERENCIA"):
        return True

    norm = normalizar_descricao_movimento(descricao)
    if not norm:
        return False
    if any(termo in norm for termo in _TERMOS_TRANSFERENCIA):
        return True
    return any(norm.startswith(pref) for pref in _PREFIXOS_TRANSFERENCIA)


def limpar_saldos_e_reclassificar_transferencias(db: Session, tenant_id: UUID) -> Dict[str, int]:
    """Remove linhas de saldo bancário já importadas e marca transferências como afeta_resultado=False."""
    movs = (
        db.query(FinanceiroMovimentacao)
        .filter(FinanceiroMovimentacao.tenant_id == tenant_id)
        .all()
    )
    saldos_removidos = 0
    transferencias_marcadas = 0

    for mov in movs:
        if eh_linha_saldo_bancario(mov.descricao or ""):
            db.delete(mov)
            saldos_removidos += 1
            continue

        if mov.afeta_resultado and not mov.titulo_id and eh_transferencia_automatica(mov.descricao or ""):
            mov.afeta_resultado = False
            mov.plano_conta_id = None
            mov.conciliado = True
            transferencias_marcadas += 1

    if saldos_removidos > 0 or transferencias_marcadas > 0:
        db.commit()

    return {
        "saldos_removidos": saldos_removidos,
        "transferencias_marcadas": transferencias_marcadas,
    }
