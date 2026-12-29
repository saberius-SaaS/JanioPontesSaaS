"""
Ingestão analítica de ajustes de apuração de ICMS (Q18 — regime especial,
outros créditos/débitos, estornos e deduções) em DominioApuracaoFiscal.
"""
from typing import Any, Dict, List
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.dominio import DominioApuracaoFiscal, DominioEmpresaVinculo

TRIBUTOS_AJUSTE_ICMS_PERMITIDOS = {
    "ICMS_OUTROS_DEBITOS",
    "ICMS_ESTORNO_CREDITO",
    "ICMS_OUTROS_CREDITOS",
    "ICMS_ESTORNO_DEBITO",
    "ICMS_DEDUCOES",
    "ICMS_CREDITO_PRESUMIDO",
    "ICMS_SUB_APURACAO_RET",
}


def _mapa_vinculos_icms(db: Session, tenant_id: uuid.UUID) -> Dict[int, DominioEmpresaVinculo]:
    vinculos = db.execute(
        select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
    ).scalars().all()
    return {int(v.codi_emp): v for v in vinculos}


def registrar_icms_ajustes_apuracao(
    db: Session,
    tenant_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Registra ajustes de apuração de ICMS (Q18) de forma idempotente."""
    mapa = _mapa_vinculos_icms(db, tenant_id)
    codis_lote = {int(r["codi_emp"]) for r in records if r.get("codi_emp") and int(r["codi_emp"]) in mapa}
    for codi in codis_lote:
        db.execute(
            delete(DominioApuracaoFiscal).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.codi_emp == codi,
                DominioApuracaoFiscal.competencia == competencia,
                DominioApuracaoFiscal.tributo.in_(TRIBUTOS_AJUSTE_ICMS_PERMITIDOS),
            )
        )

    gravados = 0
    for rec in records:
        codi = rec.get("codi_emp")
        if not codi or int(codi) not in mapa:
            continue
        tributo = str(rec.get("tributo") or rec.get("tipo_ajuste") or "").strip().upper()
        if tributo not in TRIBUTOS_AJUSTE_ICMS_PERMITIDOS:
            continue
        vinculo = mapa[int(codi)]
        db.add(
            DominioApuracaoFiscal(
                tenant_id=tenant_id,
                cliente_id=vinculo.cliente_id,
                codi_emp=int(codi),
                competencia=competencia,
                tributo=tributo,
                valor_apurado=rec.get("valor_apurado") or 0,
                status_fechamento=str(rec.get("descricao") or rec.get("origem") or "AJUSTE_APURACAO")[:30],
            )
        )
        gravados += 1
    db.flush()
    return gravados
