"""
Handler de ingestão de Q14_SIMPLES_APURACAO_MENSAL.
Agrupa os registros do Domínio por empresa (codi_emp) e aciona
processar_calculo_simples() em modo DRY_RUN para popular a prévia
do PGDAS-D em apuracoes_simples_nacional.
"""
from decimal import Decimal
import re
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dominio import DominioEmpresaVinculo
from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesReceitaAnexoItem,
)
from app.services.dominio.simples.simples_orchestrator import (
    processar_calculo_simples,
)

_ANEXO_MAP = {
    1: "I",
    2: "II",
    3: "III",
    4: "IV",
    5: "V",
    "1": "I",
    "2": "II",
    "3": "III",
    "4": "IV",
    "5": "V",
    "I": "I",
    "II": "II",
    "III": "III",
    "IV": "IV",
    "V": "V",
}


def _normalizar_competencia_simples(comp: str) -> str:
    txt = (comp or "").strip()
    if re.match(r"^\d{2}/\d{4}$", txt):
        return f"{txt[3:7]}-{txt[0:2]}"
    return txt


def _normalizar_anexo(raw: Any) -> str:
    if raw is None:
        return "I"
    key = raw.strip().upper() if isinstance(raw, str) else raw
    return _ANEXO_MAP.get(key, "I")


def _to_decimal(val: Any) -> Decimal:
    try:
        return Decimal(str(val or 0))
    except Exception:
        return Decimal("0")


def registrar_simples_apuracao_mensal(
    db: Session,
    tenant_id: UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """
    Agrupa linhas de Q14_SIMPLES_APURACAO_MENSAL por codi_emp e persiste
    a prévia do PGDAS-D via processar_calculo_simples().
    Retorna o número de empresas processadas.
    """
    comp_norm = _normalizar_competencia_simples(competencia)
    if not re.match(r"^\d{4}-\d{2}$", comp_norm):
        return 0

    por_empresa: Dict[int, List[Dict[str, Any]]] = {}
    for rec in records:
        codi_raw = rec.get("codi_emp")
        if codi_raw is None:
            continue
        try:
            codi_emp = int(codi_raw)
        except (TypeError, ValueError):
            continue
        por_empresa.setdefault(codi_emp, []).append(rec)

    if not por_empresa:
        return 0

    vinculos = {
        v.codi_emp: v.cliente_id
        for v in db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.codi_emp.in_(list(por_empresa.keys())),
            )
        )
        .scalars()
        .all()
    }

    processadas = 0
    for codi_emp, rows in por_empresa.items():
        cliente_id = vinculos.get(codi_emp)
        if not cliente_id:
            continue

        receitas_por_anexo: Dict[str, Decimal] = {}
        das_dominio_total = Decimal("0")
        for row in rows:
            anexo = _normalizar_anexo(row.get("anexo"))
            base = _to_decimal(row.get("basen")) + _to_decimal(row.get("bases")) + _to_decimal(row.get("basee"))
            valor = _to_decimal(row.get("valorn")) + _to_decimal(row.get("valors")) + _to_decimal(row.get("valore"))
            receitas_por_anexo[anexo] = receitas_por_anexo.get(anexo, Decimal("0")) + base
            das_dominio_total += valor

        itens_receita = [
            SimplesReceitaAnexoItem(anexo=anexo, receita_mes=val)
            for anexo, val in receitas_por_anexo.items()
            if val > 0
        ]
        if not itens_receita:
            continue

        payload = SimplesCalculoInput(
            cliente_id=cliente_id,
            competencia=comp_norm,
            codi_emp=str(codi_emp),
            rbt12=Decimal("0"),
            folha_12m=Decimal("0"),
            das_dominio=das_dominio_total.quantize(Decimal("0.01")),
            itens_receita=itens_receita,
        )
        processar_calculo_simples(db=db, tenant_id=tenant_id, payload=payload)
        processadas += 1

    return processadas
