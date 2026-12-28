"""
Serviço de Ingestão, Heartbeat e Command Polling do JP Domínio Sync Agent.
"""
import os
from typing import List, Optional, Tuple
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.dominio import DominioAgente, DominioComando, DominioSyncLote
from app.schemas.dominio import (
    ALLOWED_COMMANDS,
    ALLOWED_QUERY_IDS,
    ComandoOut,
    CommandAckRequest,
    HeartbeatRequest,
    IngestRequest,
)
from app.services.dominio.vinculo_service import auto_vincular_por_lote_cadastro
from app.services.dominio.cdc_service import (
    processar_cdc_deltas,
    processar_reconciliacao_hash,
)
from app.services.dominio.sync_cadastro_service import calibrar_sinais_competencia
from app.services.dominio.obrigacoes_dinamicas_service import registrar_apuracoes_fiscais
from app.services.dominio.simples.simples_ingestion_handler import (
    registrar_simples_apuracao_mensal,
    registrar_simples_folha_anterior,
    registrar_simples_rbt12_anterior,
)
from app.services.dominio.analytical_ingestion_service import (
    registrar_canceladas_denegadas,
    registrar_contabil_saldos,
    registrar_fiscal_documentos,
    registrar_fiscal_produtos_st,
    registrar_fiscal_resumo,
    registrar_folha_resumo,
    registrar_icms_saldo_credor_anterior,
    registrar_servicos_retencoes,
)


def registrar_heartbeat(
    db: Session,
    agente: DominioAgente,
    payload: HeartbeatRequest,
) -> Tuple[DominioAgente, List[ComandoOut]]:
    """Atualiza telemetria do agente e entrega comandos pendentes em fila."""
    agora = agora_br()
    if payload.hostname:
        agente.hostname = payload.hostname
    if payload.versao_agente:
        agente.versao_agente = payload.versao_agente
    if payload.versao_sybase:
        agente.versao_sybase = payload.versao_sybase

    agente.status_sybase = payload.status_sybase
    agente.status = "ONLINE" if payload.status_sybase == "OK" else "DEGRADADO"
    agente.latencia_ms = payload.latencia_ms
    agente.ultimo_seq_audados = payload.ultimo_seq_audados
    agente.fila_spooler = payload.fila_spooler
    agente.ultimo_heartbeat_em = agora
    if payload.metadados is not None:
        agente.metadados_json = payload.metadados

    comandos = (
        db.execute(
            select(DominioComando)
            .where(
                DominioComando.tenant_id == agente.tenant_id,
                DominioComando.agente_id == agente.id,
                DominioComando.status == "PENDENTE",
            )
            .order_by(DominioComando.criado_em.asc())
            .limit(10)
        )
        .scalars()
        .all()
    )

    pendentes: List[ComandoOut] = []
    for cmd in comandos:
        cmd.status = "ENTREGUE"
        cmd.entregue_em = agora
        pendentes.append(
            ComandoOut(
                id=cmd.id,
                comando=cmd.comando,
                parametros=cmd.parametros_json,
                criado_em=cmd.criado_em,
            )
        )

    db.commit()
    db.refresh(agente)
    return agente, pendentes


def is_autonomous_mode_enabled() -> bool:
    """Por padrão False (Shadow Mode): impede mutações automáticas em Cliente/Tarefa/Obrigacao."""
    return os.getenv("DOMINIO_AUTONOMOUS_MUTATIONS", "false").strip().lower() == "true"


def ingerir_lote(
    db: Session,
    agente: DominioAgente,
    payload: IngestRequest,
) -> Tuple[DominioSyncLote, bool]:
    """Persiste lote em staging de forma estritamente idempotente por (tenant_id, batch_uuid)."""
    if payload.query_id not in ALLOWED_QUERY_IDS:
        raise ValueError(f"query_id não permitido na allowlist: {payload.query_id}")

    existente = (
        db.execute(
            select(DominioSyncLote).where(
                DominioSyncLote.tenant_id == agente.tenant_id,
                DominioSyncLote.batch_uuid == payload.batch_uuid,
            )
        )
        .scalars()
        .first()
    )
    if existente:
        return existente, True

    lote = DominioSyncLote(
        tenant_id=agente.tenant_id,
        agente_id=agente.id,
        batch_uuid=payload.batch_uuid,
        query_id=payload.query_id,
        competencia=payload.competencia,
        particao_hash=payload.particao_hash,
        qtd_registros=len(payload.records),
        payload_json=payload.records,
        status="PENDENTE",
        tempo_ms=payload.tempo_ms,
    )
    db.add(lote)
    db.flush()

    if not payload.records:
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
        db.commit()
        db.refresh(lote)
        return lote, False

    if payload.query_id == "Q02_EMPRESAS_CADASTRO_REGIME" and payload.records:
        auto_vincular_por_lote_cadastro(db, agente.tenant_id, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q03_SINAIS_COMPETENCIA" and payload.records:
        if is_autonomous_mode_enabled():
            calibrar_sinais_competencia(db, agente.tenant_id, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q05_APURACOES_GUIAS" and payload.records and payload.competencia:
        registrar_apuracoes_fiscais(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q04_FISCAL_RESUMO_TRIBUTARIO" and payload.records and payload.competencia:
        registrar_fiscal_resumo(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q06_CONTABIL_SALDOS_MES" and payload.records and payload.competencia:
        registrar_contabil_saldos(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q07_FOLHA_AGREGADA_MES" and payload.records and payload.competencia:
        registrar_folha_resumo(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q09_FISCAL_DOCS_AUDITORIA" and payload.records and payload.competencia:
        registrar_fiscal_documentos(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q10_FISCAL_CANCELADAS_DENEGADAS" and payload.records and payload.competencia:
        registrar_canceladas_denegadas(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q11_FISCAL_SERVICOS_RETENCOES" and payload.records and payload.competencia:
        registrar_servicos_retencoes(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q12_ICMS_SALDO_CREDOR_ANTERIOR" and payload.records and payload.competencia:
        registrar_icms_saldo_credor_anterior(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q13_FISCAL_PRODUTOS_ST" and payload.records and payload.competencia:
        registrar_fiscal_produtos_st(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q14_SIMPLES_APURACAO_MENSAL" and payload.records and payload.competencia:
        registrar_simples_apuracao_mensal(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q15_SIMPLES_RBT12_ANTERIOR" and payload.records:
        if payload.competencia:
            registrar_simples_rbt12_anterior(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q16_SIMPLES_FOLHA_ANTERIOR" and payload.records:
        if payload.competencia:
            registrar_simples_folha_anterior(db, agente.tenant_id, payload.competencia, payload.records)
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q17_SIMPLES_MONOFASICO" and payload.records:
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q01_CDC_AUDADOS_DELTAS" and payload.records:
        processar_cdc_deltas(
            db,
            tenant_id=agente.tenant_id,
            agente_id=agente.id,
            records=payload.records,
        )
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()
    elif payload.query_id == "Q08_CHECK_PARTICAO_HASH" and payload.records and payload.competencia:
        processar_reconciliacao_hash(
            db,
            tenant_id=agente.tenant_id,
            agente_id=agente.id,
            competencia=payload.competencia,
            records=payload.records,
        )
        lote.status = "PROCESSADO"
        lote.processado_em = agora_br()

    db.commit()
    db.refresh(lote)
    return lote, False


def confirmar_comando(
    db: Session,
    agente: DominioAgente,
    comando_id: uuid.UUID,
    ack: CommandAckRequest,
) -> Optional[DominioComando]:
    """Registra conclusão ou erro de um comando entregue ao agente."""
    cmd = (
        db.execute(
            select(DominioComando).where(
                DominioComando.id == comando_id,
                DominioComando.tenant_id == agente.tenant_id,
                DominioComando.agente_id == agente.id,
            )
        )
        .scalars()
        .first()
    )
    if not cmd:
        return None

    cmd.status = ack.status
    cmd.concluido_em = agora_br()
    cmd.resultado_json = ack.resultado
    cmd.erro_mensagem = ack.erro_mensagem
    db.commit()
    db.refresh(cmd)
    return cmd


def enfileirar_comando(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agente_id: uuid.UUID,
    comando: str,
    parametros: Optional[dict] = None,
    solicitado_por: Optional[str] = None,
) -> DominioComando:
    """Enfileira comando tipado da allowlist para entrega no próximo heartbeat."""
    if comando not in ALLOWED_COMMANDS:
        raise ValueError(f"Comando não permitido: {comando}")

    cmd = DominioComando(
        tenant_id=tenant_id,
        agente_id=agente_id,
        comando=comando,
        parametros_json=parametros,
        status="PENDENTE",
        solicitado_por=solicitado_por,
    )
    db.add(cmd)
    db.commit()
    db.refresh(cmd)
    return cmd
