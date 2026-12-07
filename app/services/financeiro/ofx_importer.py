"""Importador de extratos bancários OFX (Itaú, CEF e padrão bancário) para FinanceiroMovimentacao."""
from __future__ import annotations

import hashlib
import re
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroMovimentacao
from app.services.financeiro.regras_classificacao_service import (
    carregar_regras_ativas,
    encontrar_plano_por_regra,
)


def parse_transacoes_ofx(conteudo_bytes: bytes) -> List[Dict]:
    """Extrai transações de blocos <STMTTRN> de um arquivo OFX."""
    texto = conteudo_bytes.decode("latin-1", errors="ignore")
    blocos = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto, re.DOTALL | re.IGNORECASE)
    transacoes: List[Dict] = []

    for trn in blocos:
        dt_match = re.search(r"<DTPOSTED>(\d{8})", trn, re.IGNORECASE)
        val_match = re.search(r"<TRNAMT>([\-\d\.,]+)", trn, re.IGNORECASE)
        memo_match = re.search(r"<(?:MEMO|NAME)>([^<\r\n]+)", trn, re.IGNORECASE)
        fitid_match = re.search(r"<FITID>([^<\r\n]+)", trn, re.IGNORECASE)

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
        tipo_mov = "entrada" if valor_bruto > 0 else "saida"
        valor_abs = abs(valor_bruto)
        fitid = fitid_match.group(1).strip() if fitid_match else ""
        if fitid:
            identificador = f"ofx:{fitid[:100]}"
        else:
            raw_key = f"{data_mov.isoformat()}|{tipo_mov}|{valor_abs}|{descricao[:200]}"
            identificador = f"ofx:{hashlib.sha256(raw_key.encode('utf-8')).hexdigest()[:32]}"

        transacoes.append(
            {
                "data": data_mov,
                "tipo": tipo_mov,
                "valor": valor_abs,
                "descricao": descricao[:500],
                "identificador_externo": identificador,
            }
        )

    return transacoes


def importar_ofx_detalhado(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> Dict[str, int]:
    """Importa transações OFX com deduplicação por FITID/hash e retorna contagem."""
    transacoes = parse_transacoes_ofx(conteudo_bytes)
    ids_candidatos = [t["identificador_externo"] for t in transacoes if t.get("identificador_externo")]
    existentes: set[str] = set()
    if ids_candidatos:
        rows = (
            db.query(FinanceiroMovimentacao.identificador_externo)
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
                FinanceiroMovimentacao.identificador_externo.in_(ids_candidatos),
            )
            .all()
        )
        for row in rows:
            val = row[0] if isinstance(row, (tuple, list)) else getattr(row, "identificador_externo", None)
            if isinstance(val, str) and val:
                existentes.add(val)

    regras = [] if plano_conta_id else carregar_regras_ativas(db=db, tenant_id=tenant_id)
    datas = [t["data"] for t in transacoes]
    existentes_assinaturas: dict[tuple, int] = {}
    if datas:
        movs_periodo = (
            db.query(
                FinanceiroMovimentacao.data_competencia,
                FinanceiroMovimentacao.tipo,
                FinanceiroMovimentacao.valor,
                FinanceiroMovimentacao.descricao,
            )
            .filter(
                FinanceiroMovimentacao.tenant_id == tenant_id,
                FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id,
                FinanceiroMovimentacao.data_competencia >= min(datas),
                FinanceiroMovimentacao.data_competencia <= max(datas),
            )
            .all()
        )
        for m_row in movs_periodo:
            if hasattr(m_row, "data_competencia") or (isinstance(m_row, (tuple, list)) and len(m_row) >= 4):
                d_val = m_row[0] if isinstance(m_row, (tuple, list)) else m_row.data_competencia
                t_val = m_row[1] if isinstance(m_row, (tuple, list)) else m_row.tipo
                v_val = m_row[2] if isinstance(m_row, (tuple, list)) else m_row.valor
                desc_val = m_row[3] if isinstance(m_row, (tuple, list)) else m_row.descricao
                if d_val and t_val and v_val is not None:
                    sig = (d_val, str(t_val), Decimal(str(v_val)), str(desc_val or "").strip().lower())
                    existentes_assinaturas[sig] = existentes_assinaturas.get(sig, 0) + 1

    ocorrencias_arquivo: dict[tuple, int] = {}
    importadas = 0
    duplicadas = 0
    for item in transacoes:
        ext_id = item["identificador_externo"]
        sig = (item["data"], item["tipo"], item["valor"], item["descricao"].strip().lower())
        ocorrencias_arquivo[sig] = ocorrencias_arquivo.get(sig, 0) + 1
        if ext_id in existentes or ocorrencias_arquivo[sig] <= existentes_assinaturas.get(sig, 0):
            duplicadas += 1
            continue
        existentes.add(ext_id)
        plano_resolvido = plano_conta_id or encontrar_plano_por_regra(
            regras, item["descricao"], item["tipo"]
        )
        db.add(
            FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                plano_conta_id=plano_resolvido,
                origem="ofx",
                tipo=item["tipo"],
                valor=item["valor"],
                data_competencia=item["data"],
                data_caixa=item["data"],
                descricao=item["descricao"],
                identificador_externo=ext_id,
                afeta_resultado=True,
                conciliado=bool(plano_resolvido),
                criado_por=criado_por,
                criado_em=agora_br(),
            )
        )
        importadas += 1
    db.commit()
    return {"importadas": importadas, "duplicadas": duplicadas}


def importar_ofx_para_conta(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> int:
    """Importa transações OFX para `financeiro_movimentacoes` e retorna total importado."""
    res = importar_ofx_detalhado(
        db=db,
        tenant_id=tenant_id,
        conta_bancaria_id=conta_bancaria_id,
        conteudo_bytes=conteudo_bytes,
        criado_por=criado_por,
        plano_conta_id=plano_conta_id,
    )
    return res["importadas"]
