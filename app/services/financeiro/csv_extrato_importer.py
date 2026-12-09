"""Importador de extratos bancários CSV/XLSX (Itaú, CEF e padrão bancário) com deduplicação."""
from __future__ import annotations

import csv
import hashlib
import io
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroMovimentacao
from app.services.financeiro.movimentos_classifier_helper import (
    eh_linha_saldo_bancario,
    eh_transferencia_automatica,
)
from app.services.financeiro.regras_classificacao_service import (
    carregar_regras_ativas,
    encontrar_plano_por_regra,
)

try:
    import openpyxl
except ImportError:
    openpyxl = None


def _norm(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().strip().replace("_", " ").split())


def _parse_data(valor: str) -> Optional[date]:
    txt = str(valor or "").strip().split(" ")[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(valor: str) -> Optional[Decimal]:
    txt = str(valor or "").strip().replace("R$", "").replace(" ", "")
    if not txt:
        return None
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        return Decimal(txt)
    except InvalidOperation:
        return None


def _ler_linhas(conteudo_bytes: bytes, filename: str) -> List[List[str]]:
    nome = (filename or "").lower()
    if nome.endswith(".xlsx"):
        if openpyxl is None:
            raise ValueError("Suporte a XLSX indisponível neste ambiente; envie em CSV ou OFX.")
        wb = openpyxl.load_workbook(io.BytesIO(conteudo_bytes), read_only=True, data_only=True)
        ws = wb.active
        return [[str(c or "").strip() for c in row] for row in ws.iter_rows(values_only=True)]

    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            texto = conteudo_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = conteudo_bytes.decode("latin-1", errors="ignore")

    linhas_raw = [ln for ln in texto.splitlines() if ln.strip()]
    if not linhas_raw:
        return []
    amostra = linhas_raw[0]
    delim = ";" if amostra.count(";") >= amostra.count(",") else ","
    if "\t" in amostra and amostra.count("\t") > amostra.count(delim):
        delim = "\t"
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO("\n".join(linhas_raw)), delimiter=delim)]


def _mapear_colunas(headers: List[str]) -> Dict[str, int]:
    mapa: Dict[str, int] = {}
    aliases = {
        "data": ("data", "data mov", "data lancamento", "dt", "data operacao"),
        "descricao": ("historico", "descricao", "lancamento", "memo", "detalhe"),
        "valor": ("valor", "valor r$", "quantia"),
        "credito": ("credito", "entrada", "valor credito"),
        "debito": ("debito", "saida", "valor debito"),
        "tipo": ("tipo", "d/c", "natureza", "operacao"),
    }
    for idx, h in enumerate(headers):
        hn = _norm(h)
        for campo, lista in aliases.items():
            if campo not in mapa and (hn in lista or any(hn.startswith(a) for a in lista)):
                mapa[campo] = idx
                break
    return mapa


def parse_transacoes_csv(conteudo_bytes: bytes, filename: str = "extrato.csv") -> List[Dict]:
    """Extrai transações de extrato CSV/XLSX (Itaú, CEF e genérico)."""
    linhas = _ler_linhas(conteudo_bytes, filename)
    if len(linhas) < 2:
        return []

    idx_header = 0
    cols: Dict[str, int] = {}
    for i, row in enumerate(linhas[:10]):
        m = _mapear_colunas(row)
        if "data" in m and ("valor" in m or "credito" in m or "debito" in m):
            idx_header = i
            cols = m
            break
    if not cols:
        raise ValueError("Cabeçalho não reconhecido. Esperado colunas: Data, Histórico/Descrição e Valor.")

    transacoes: List[Dict] = []
    ocorrencias: Dict[str, int] = {}
    for row in linhas[idx_header + 1 :]:
        if len(row) <= cols["data"]:
            continue
        data_mov = _parse_data(row[cols["data"]])
        if not data_mov:
            continue

        descricao = row[cols["descricao"]].strip() if "descricao" in cols and len(row) > cols["descricao"] else ""
        descricao = descricao or "Movimentação bancária (CSV)"
        if eh_linha_saldo_bancario(descricao):
            continue

        valor_bruto: Optional[Decimal] = None
        if "valor" in cols and len(row) > cols["valor"]:
            valor_bruto = _parse_decimal(row[cols["valor"]])
            if valor_bruto is not None and "tipo" in cols and len(row) > cols["tipo"]:
                tp = _norm(row[cols["tipo"]])
                if tp.startswith(("d", "s")) and valor_bruto > 0:
                    valor_bruto = -valor_bruto
        else:
            cred = _parse_decimal(row[cols["credito"]]) if "credito" in cols and len(row) > cols["credito"] else None
            deb = _parse_decimal(row[cols["debito"]]) if "debito" in cols and len(row) > cols["debito"] else None
            if cred and cred != 0:
                valor_bruto = abs(cred)
            elif deb and deb != 0:
                valor_bruto = -abs(deb)

        if valor_bruto is None or valor_bruto == Decimal("0"):
            continue

        tipo_mov = "entrada" if valor_bruto > 0 else "saida"
        valor_abs = abs(valor_bruto)
        base_key = f"{data_mov.isoformat()}|{tipo_mov}|{valor_abs}|{descricao[:200]}"
        seq = ocorrencias.get(base_key, 0) + 1
        ocorrencias[base_key] = seq
        identificador = f"csv:{hashlib.sha256(f'{base_key}|{seq}'.encode('utf-8')).hexdigest()[:32]}"

        transacoes.append(
            {
                "data": data_mov,
                "tipo": tipo_mov,
                "valor": valor_abs,
                "descricao": descricao[:500],
                "identificador_externo": identificador,
                "afeta_resultado": not eh_transferencia_automatica(descricao),
            }
        )
    return transacoes


def importar_csv_extrato_para_conta(
    db: Session,
    tenant_id: UUID,
    conta_bancaria_id: UUID,
    conteudo_bytes: bytes,
    filename: str,
    criado_por: str,
    plano_conta_id: Optional[UUID] = None,
) -> Dict[str, int]:
    """Importa transações CSV/XLSX para `financeiro_movimentacoes` com deduplicação."""
    transacoes = parse_transacoes_csv(conteudo_bytes, filename)
    ids_candidatos = [t["identificador_externo"] for t in transacoes]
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
        afeta_res = bool(item.get("afeta_resultado", True))
        plano_resolvido = (
            None
            if not afeta_res
            else (
                plano_conta_id
                or encontrar_plano_por_regra(regras, item["descricao"], item["tipo"])
            )
        )
        db.add(
            FinanceiroMovimentacao(
                tenant_id=tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                plano_conta_id=plano_resolvido,
                origem="csv",
                tipo=item["tipo"],
                valor=item["valor"],
                data_competencia=item["data"],
                data_caixa=item["data"],
                descricao=item["descricao"],
                identificador_externo=ext_id,
                afeta_resultado=afeta_res,
                conciliado=bool(plano_resolvido) or (not afeta_res),
                criado_por=criado_por,
                criado_em=agora_br(),
            )
        )
        importadas += 1
    db.commit()
    return {"importadas": importadas, "duplicadas": duplicadas}
