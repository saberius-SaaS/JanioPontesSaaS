"""Importador de extratos bancários OFX (Itaú, CEF e padrão bancário) para FinanceiroMovimentacao."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroMovimentacao


def parse_transacoes_ofx(conteudo_bytes: bytes) -> List[Dict]:
    """Extrai transações de blocos <STMTTRN> de um arquivo OFX."""
    texto = conteudo_bytes.decode("latin-1", errors="ignore")
    blocos = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto, re.DOTALL | re.IGNORECASE)
    transacoes: List[Dict] = []

    for trn in blocos:
        dt_match = re.search(r"<DTPOSTED>(\d{8})", trn, re.IGNORECASE)
        val_match = re.search(r"<TRNAMT>([\-\d\.,]+)", trn, re.IGNORECASE)
        memo_match = re.search(r"<(?:MEMO|NAME)>([^<\r\n]+)", trn, re.IGNORECASE)

        if not (dt_match and val_match):
            continue

        raw_dt = dt_match.group(1).strip()
        try:
            data_mov = date(int(raw_dt[0:4]), int(raw_dt[4:6]), int(raw_dt[6:8]))
        except ValueError:
            continue

        val_str = val_match.group(1).strip().replace(",", ".")
        try:
            valor_bruto = Decimal(val_str)
        except Exception:
            continue

        if valor_bruto == Decimal("0"):
            continue

        descricao = (
            memo_match.group(1).strip() if memo_match else "Movimentação bancária (OFX)"
        )
        transacoes.append(
            {
                "data": data_mov,
                "tipo": "entrada" if valor_bruto > 0 else "saida",
                "valor": abs(valor_bruto),
                "descricao": descricao[:500],
            }
        )

    return transacoes


def importar_ofx_para_conta(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> int:
    """Importa transações OFX para `financeiro_movimentacoes` e retorna total importado."""
    transacoes = parse_transacoes_ofx(conteudo_bytes)
    for item in transacoes:
        db.add(
            FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                plano_conta_id=plano_conta_id,
                origem="ofx",
                tipo=item["tipo"],
                valor=item["valor"],
                data_competencia=item["data"],
                data_caixa=item["data"],
                descricao=item["descricao"],
                conciliado=True,
                criado_por=criado_por,
                criado_em=agora_br(),
            )
        )
    db.commit()
    return len(transacoes)
