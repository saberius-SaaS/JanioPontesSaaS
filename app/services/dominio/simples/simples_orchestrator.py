"""
Orquestrador do Simples Nacional (PGDAS-D) em modo DRY_RUN por padrão.
Responsável por persistir a prévia validada, processar fila com SKIP LOCKED
e liberar apurações PRONTAS em lote para transmissão no próprio Domínio.
"""
import os
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesCalculoOutput,
    SimplesLiberacaoLoteResponse,
)
from app.services.dominio.simples.simples_auditor import auditar_apuracao_simples

MODOS_VALIDOS = {"DRY_RUN", "SHADOW", "PRODUCAO"}


def obter_modo_simples() -> str:
    """Lê SIMPLES_AUTONOMO_MODO do ambiente, com DRY_RUN como padrão seguro."""
    modo = (os.getenv("SIMPLES_AUTONOMO_MODO") or "DRY_RUN").strip().upper()
    return modo if modo in MODOS_VALIDOS else "DRY_RUN"


def _serializar_memoria(resultado: SimplesCalculoOutput) -> List[Dict[str, Any]]:
    return [item.model_dump(mode="json") for item in resultado.itens_memoria]


def _serializar_travas(resultado: SimplesCalculoOutput) -> List[Dict[str, Any]]:
    return [trava.model_dump(mode="json") for trava in resultado.travas]


def processar_calculo_simples(
    db: Session,
    tenant_id: UUID,
    payload: SimplesCalculoInput,
    modo: Optional[str] = None,
) -> ApuracaoSimplesNacional:
    """
    Calcula e audita uma apuração do Simples Nacional e persiste a prévia
    de forma idempotente por (tenant_id, cliente_id, competencia).
    """
    modo_efetivo = (modo or obter_modo_simples()).strip().upper()
    if modo_efetivo not in MODOS_VALIDOS:
        modo_efetivo = "DRY_RUN"

    resultado = auditar_apuracao_simples(payload)
    diferenca = None
    if payload.das_dominio is not None:
        diferenca = (resultado.das_calculado - payload.das_dominio).quantize(Decimal("0.01"))

    stmt = select(ApuracaoSimplesNacional).where(
        ApuracaoSimplesNacional.tenant_id == tenant_id,
        ApuracaoSimplesNacional.cliente_id == payload.cliente_id,
        ApuracaoSimplesNacional.competencia == payload.competencia,
    )
    apuracao = db.execute(stmt).scalar_one_or_none()
    if apuracao is None:
        apuracao = ApuracaoSimplesNacional(
            tenant_id=tenant_id,
            cliente_id=payload.cliente_id,
            competencia=payload.competencia,
        )
        db.add(apuracao)

    item_principal = resultado.itens_memoria[0] if resultado.itens_memoria else None

    apuracao.codi_emp = payload.codi_emp or apuracao.codi_emp
    apuracao.modo_execucao = modo_efetivo
    apuracao.receita_bruta_mes = resultado.receita_bruta_mes
    apuracao.rbt12 = resultado.rbt12
    apuracao.folha_12m = resultado.folha_12m
    apuracao.fator_r = resultado.fator_r
    apuracao.anexo_principal = resultado.anexo_principal
    apuracao.aliquota_nominal = item_principal.aliquota_nominal if item_principal else None
    apuracao.parcela_deduzir = item_principal.parcela_deduzir if item_principal else None
    apuracao.aliquota_efetiva = resultado.aliquota_efetiva
    apuracao.das_calculado = resultado.das_calculado
    apuracao.das_dominio = payload.das_dominio
    apuracao.diferenca_valor = diferenca
    apuracao.memoria_calculo_json = _serializar_memoria(resultado)
    apuracao.travas_auditoria_json = _serializar_travas(resultado)
    apuracao.bloqueado_motivo = resultado.bloqueado_motivo

    # Não regride uma apuração já liberada ou transmitida
    if apuracao.status not in {"LIBERADO_DOMINIO", "TRANSMITIDA"}:
        apuracao.status = resultado.status_sugerido

    db.commit()
    db.refresh(apuracao)
    return apuracao


def buscar_fila_pendentes_skip_locked(
    db: Session,
    tenant_id: UUID,
    competencia: Optional[str] = None,
    limite: int = 50,
) -> List[ApuracaoSimplesNacional]:
    """
    Busca apurações em PENDENTE_CALCULO usando FOR UPDATE SKIP LOCKED
    para evitar colisão entre workers concorrentes.
    """
    stmt = (
        select(ApuracaoSimplesNacional)
        .where(
            ApuracaoSimplesNacional.tenant_id == tenant_id,
            ApuracaoSimplesNacional.status == "PENDENTE_CALCULO",
        )
        .order_by(ApuracaoSimplesNacional.created_at.asc())
        .limit(max(1, min(limite, 200)))
        .with_for_update(skip_locked=True)
    )
    if competencia:
        stmt = stmt.where(ApuracaoSimplesNacional.competencia == competencia)
    return list(db.execute(stmt).scalars().all())


def liberar_lote_para_dominio(
    db: Session,
    tenant_id: UUID,
    apuracao_ids: List[UUID],
    usuario_id: Optional[UUID] = None,
) -> SimplesLiberacaoLoteResponse:
    """
    Libera em lote apenas apurações com status == 'PRONTO' para que a equipe
    transmita no próprio Domínio. Qualquer outro status é ignorado com motivo.
    """
    stmt = select(ApuracaoSimplesNacional).where(
        ApuracaoSimplesNacional.tenant_id == tenant_id,
        ApuracaoSimplesNacional.id.in_(apuracao_ids),
    )
    encontradas = {row.id: row for row in db.execute(stmt).scalars().all()}

    liberados = 0
    ignorados = 0
    detalhes: List[Dict[str, Any]] = []
    agora = agora_br()

    for ap_id in apuracao_ids:
        ap = encontradas.get(ap_id)
        if ap is None:
            ignorados += 1
            detalhes.append({"apuracao_id": str(ap_id), "acao": "ignorado", "motivo": "Apuração não encontrada"})
            continue

        if ap.status != "PRONTO":
            ignorados += 1
            detalhes.append({
                "apuracao_id": str(ap_id),
                "acao": "ignorado",
                "motivo": f"Status atual '{ap.status}' não permite liberação (exige PRONTO)",
            })
            continue

        ap.status = "LIBERADO_DOMINIO"
        ap.liberado_para_dominio = True
        ap.aprovado_em = agora
        ap.aprovado_por_id = usuario_id
        liberados += 1
        detalhes.append({"apuracao_id": str(ap_id), "acao": "liberado", "status": ap.status})

    if liberados > 0:
        db.commit()

    return SimplesLiberacaoLoteResponse(
        liberados=liberados,
        ignorados=ignorados,
        detalhes=detalhes,
    )
