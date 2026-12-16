"""
Serviço de processamento do Sensor Incremental CDC (Q01_CDC_AUDADOS_DELTAS)
e Reconciliação por Hash de Partição (Q08_CHECK_PARTICAO_HASH) — Marco 4.
"""
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Set
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br, hoje_br, para_brasilia
from app.models.dominio import (
    DominioComando,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
)

TABELAS_CADASTRO = {1000, 2175}
TABELAS_COMPETENCIA = {2047, 2049, 2056, 2058, 2070, 3021, 2010, 2003}


def _parse_data_hora(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return para_brasilia(raw)
    txt = str(raw).strip().replace("T", " ")[:19]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(txt, fmt)
            return para_brasilia(dt)
        except ValueError:
            continue
    return None


def _existe_comando_pendente(
    db: Session,
    *,
    agente_id: uuid.UUID,
    comando: str,
    competencia: Optional[str] = None,
) -> bool:
    pendentes = (
        db.execute(
            select(DominioComando).where(
                DominioComando.agente_id == agente_id,
                DominioComando.comando == comando,
                DominioComando.status == "PENDENTE",
            )
        )
        .scalars()
        .all()
    )
    if competencia is None:
        return len(pendentes) > 0
    return any((c.parametros_json or {}).get("competencia") == competencia for c in pendentes)


def processar_cdc_deltas(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agente_id: uuid.UUID,
    records: List[Dict[str, Any]],
    settle_minutes: int = 10,
    now_br: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Converte eventos de bethadba.audados já estabilizados (Settle Window)
    em comandos granulares e deduplicados de SYNC_CADASTRO / SYNC_COMPETENCIA.
    """
    agora = now_br or agora_br()
    precisa_cadastro = False
    competencias_afetadas: Dict[str, Set[int]] = {}
    ignorados_settle = 0

    for rec in records:
        table_id = rec.get("table_id")
        codi_emp = rec.get("codi_emp")
        if table_id is None:
            continue
        tid_int = int(table_id)
        dt_ev = _parse_data_hora(rec.get("data_hora"))
        if dt_ev is not None and (agora - dt_ev) < timedelta(minutes=settle_minutes):
            ignorados_settle += 1
            continue

        if tid_int in TABELAS_CADASTRO:
            precisa_cadastro = True
        elif tid_int in TABELAS_COMPETENCIA:
            comp = dt_ev.strftime("%m/%Y") if dt_ev else hoje_br().strftime("%m/%Y")
            bucket = competencias_afetadas.setdefault(comp, set())
            if codi_emp is not None:
                bucket.add(int(codi_emp))

    comandos_criados = 0
    if precisa_cadastro or competencias_afetadas:
        from app.services.dominio.ingestion_service import enfileirar_comando

    if precisa_cadastro and not _existe_comando_pendente(db, agente_id=agente_id, comando="SYNC_CADASTRO"):
        enfileirar_comando(
            db,
            tenant_id=tenant_id,
            agente_id=agente_id,
            comando="SYNC_CADASTRO",
            parametros={"origem": "CDC_AUDADOS"},
            solicitado_por="cdc-audados",
        )
        comandos_criados += 1

    for comp, codis in sorted(competencias_afetadas.items()):
        if not _existe_comando_pendente(
            db, agente_id=agente_id, comando="SYNC_COMPETENCIA", competencia=comp
        ):
            enfileirar_comando(
                db,
                tenant_id=tenant_id,
                agente_id=agente_id,
                comando="SYNC_COMPETENCIA",
                parametros={
                    "competencia": comp,
                    "codi_emps": sorted(codis),
                    "origem": "CDC_AUDADOS",
                },
                solicitado_por="cdc-audados",
            )
            comandos_criados += 1

    return {
        "comandos_criados": comandos_criados,
        "ignorados_settle": ignorados_settle,
        "competencias": sorted(competencias_afetadas.keys()),
    }


def processar_reconciliacao_hash(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agente_id: uuid.UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Compara Q08_CHECK_PARTICAO_HASH (saídas no Sybase) com staging no SaaS.
    Se detectar divergência de quantidade ou valor (> R$ 0,05), agenda SYNC_COMPETENCIA.
    """
    vinculos = (
        db.execute(select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    mapa_codi = {v.codi_emp: v.cliente_id for v in vinculos}

    divergentes: List[int] = []
    for rec in records:
        codi_raw = rec.get("codi_emp")
        if codi_raw is None:
            continue
        codi_emp = int(codi_raw)
        cliente_id = mapa_codi.get(codi_emp)
        if not cliente_id:
            continue

        soma_sybase = Decimal(str(rec.get("soma_saidas") or "0"))
        row_saas = db.execute(
            select(
                func.coalesce(func.sum(DominioFiscalResumoTributario.valor_contabil), 0)
            ).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia == competencia,
                DominioFiscalResumoTributario.tipo_op == "SAIDA",
            )
        ).scalar_one()
        soma_saas = Decimal(str(row_saas or "0"))
        if abs(soma_sybase - soma_saas) > Decimal("0.05"):
            divergentes.append(codi_emp)

    re_sync_agendado = False
    if divergentes and not _existe_comando_pendente(
        db, agente_id=agente_id, comando="SYNC_COMPETENCIA", competencia=competencia
    ):
        from app.services.dominio.ingestion_service import enfileirar_comando

        enfileirar_comando(
            db,
            tenant_id=tenant_id,
            agente_id=agente_id,
            comando="SYNC_COMPETENCIA",
            parametros={
                "competencia": competencia,
                "codi_emps": sorted(set(divergentes)),
                "origem": "RECONCILIACAO_HASH",
            },
            solicitado_por="reconciliacao-hash",
        )
        re_sync_agendado = True

    return {
        "competencia": competencia,
        "divergentes": sorted(set(divergentes)),
        "re_sync_agendado": re_sync_agendado,
    }
