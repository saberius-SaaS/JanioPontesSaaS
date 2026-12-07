"""Importador de Plano de Contas (CSV/TXT/XLSX) com suporte a código, tradutor, descrição, tipo, natureza e acumulador."""
from __future__ import annotations

import csv
import io
import unicodedata
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro_gerencial import FinanceiroPlanoConta

try:
    import openpyxl
except ImportError:
    openpyxl = None


def _norm_header(texto: str) -> str:
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(s.lower().strip().replace("_", " ").split())


def _mapear_colunas(headers: List[str]) -> Dict[str, int]:
    mapa: Dict[str, int] = {}
    aliases = {
        "codigo": ("codigo", "codigo da conta", "conta", "classificacao", "cod conta"),
        "tradutor": ("tradutor", "reduzido", "codigo reduzido", "cod reduzido"),
        "descricao": ("descricao", "nome", "titulo", "nome da conta"),
        "tipo": ("tipo", "tipo conta", "grau", "sintetica/analitica"),
        "natureza": ("natureza", "d/c", "dc", "nat"),
        "acumulador": ("acumulador", "conta pai", "pai", "codigo pai"),
        "grupo_dre": ("grupo dre", "grupo", "categoria dre"),
    }
    for idx, h in enumerate(headers):
        hn = _norm_header(h)
        for campo, lista in aliases.items():
            if campo not in mapa and (hn in lista or any(hn.startswith(a) for a in lista)):
                mapa[campo] = idx
                break
    return mapa


def _parse_natureza(valor: str) -> str:
    v = _norm_header(valor)
    if v.startswith("c"):
        return "credora"
    return "devedora"


def _parse_aceita_lancamento(valor: str) -> bool:
    v = _norm_header(valor)
    if v.startswith("s"):
        return False
    return True


def _inferir_grupo_dre(natureza: str, descricao: str, grupo_explicito: str = "") -> str:
    g = _norm_header(grupo_explicito)
    if g in ("receita", "deducao", "custo", "despesa", "imposto", "resultado", "ativo", "passivo", "patrimonio", "transferencia"):
        return g
    desc = _norm_header(descricao)
    if any(k in desc for k in ("imposto", "tributo", "iss", "pis", "cofins", "irpj", "csll", "simples nacional")):
        return "imposto"
    if any(k in desc for k in ("deduc", "devoluc", "abatimento", "cancelamento")):
        return "deducao"
    if any(k in desc for k in ("custo", "cpv", "cmv", "csp")):
        return "custo"
    if "resultado" in desc:
        return "resultado"
    return "receita" if natureza == "credora" else "despesa"


def _ler_linhas_arquivo(conteudo: bytes, filename: str) -> List[List[str]]:
    nome = (filename or "").lower()
    if nome.endswith(".xlsx"):
        if openpyxl is None:
            raise ValueError("Suporte a XLSX indisponível neste ambiente; envie em CSV.")
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
        ws = wb.active
        return [[str(c or "").strip() for c in row] for row in ws.iter_rows(values_only=True)]

    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            texto = conteudo.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        texto = conteudo.decode("latin-1", errors="ignore")

    primeira = texto.splitlines()[0] if texto.splitlines() else ""
    delim = ";" if primeira.count(";") >= primeira.count(",") else ","
    if "\t" in primeira and primeira.count("\t") > primeira.count(delim):
        delim = "\t"
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(texto), delimiter=delim)]


def importar_plano_contas(
    db: Session,
    tenant_id: UUID,
    conteudo: bytes,
    filename: str,
) -> Dict[str, int]:
    """Importa/atualiza Plano de Contas e vincula hierarquia pelo acumulador."""
    linhas = _ler_linhas_arquivo(conteudo, filename)
    if len(linhas) < 2:
        raise ValueError("Arquivo vazio ou sem cabeçalho.")

    cols = _mapear_colunas(linhas[0])
    if "codigo" not in cols or "descricao" not in cols:
        raise ValueError("Cabeçalho deve conter ao menos 'codigo' e 'descricao'.")

    existentes = {
        c.codigo: c
        for c in db.query(FinanceiroPlanoConta)
        .filter(FinanceiroPlanoConta.tenant_id == tenant_id)
        .all()
        if getattr(c, "codigo", None)
    }

    criadas = 0
    atualizadas = 0
    pendentes_pai: List[tuple[FinanceiroPlanoConta, str]] = []

    def _cell(row: List[str], campo: str) -> str:
        idx = cols.get(campo)
        return row[idx].strip() if idx is not None and idx < len(row) else ""

    for row in linhas[1:]:
        codigo = _cell(row, "codigo")
        descricao = _cell(row, "descricao")
        if not codigo or not descricao:
            continue

        tradutor = _cell(row, "tradutor") or None
        acumulador = _cell(row, "acumulador") or None
        natureza = _parse_natureza(_cell(row, "natureza"))
        aceita_lancamento = _parse_aceita_lancamento(_cell(row, "tipo"))
        grupo_dre = _inferir_grupo_dre(natureza, descricao, _cell(row, "grupo_dre"))

        obj = existentes.get(codigo)
        if obj:
            obj.tradutor = tradutor
            obj.nome = descricao[:150]
            obj.tipo = grupo_dre
            obj.natureza = natureza
            obj.acumulador = acumulador
            obj.aceita_lancamento = aceita_lancamento
            obj.atualizado_em = agora_br()
            atualizadas += 1
        else:
            obj = FinanceiroPlanoConta(
                tenant_id=tenant_id,
                codigo=codigo[:32],
                tradutor=tradutor[:32] if tradutor else None,
                nome=descricao[:150],
                tipo=grupo_dre,
                natureza=natureza,
                acumulador=acumulador[:32] if acumulador else None,
                aceita_lancamento=aceita_lancamento,
                ativa=True,
                atualizado_em=agora_br(),
            )
            db.add(obj)
            existentes[codigo] = obj
            criadas += 1

        if acumulador:
            pendentes_pai.append((obj, acumulador))

    db.flush()

    mapa_tradutor = {c.tradutor: c for c in existentes.values() if getattr(c, "tradutor", None)}
    for obj, acum in pendentes_pai:
        pai = existentes.get(acum) or mapa_tradutor.get(acum)
        if pai and pai.id != obj.id:
            obj.conta_pai_id = pai.id

    db.commit()
    return {"criadas": criadas, "atualizadas": atualizadas}
