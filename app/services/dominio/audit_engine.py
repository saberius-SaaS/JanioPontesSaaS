"""
Motor de Auditoria Preventiva, Auto-Resolução, Silenciamentos e Tarefas AUDITAR (Marco 3).
"""
from datetime import date
from decimal import Decimal
import hashlib
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import hoje_br
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAuditAchado,
    DominioAuditSilenciamento,
    DominioContabilSaldo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.obrigacao import Obrigacao
from app.models.tarefa import Tarefa
from app.services.dominio.audit_rules_cruzado import avaliar_regras_cruzadas
from app.services.dominio.audit_rules_lucro import avaliar_regras_lucro
from app.services.dominio.audit_rules_simples import avaliar_regras_simples


def _carregar_regras_silenciadas(db: Session, tenant_id: uuid.UUID, cliente_id: uuid.UUID) -> set[str]:
    hoje = hoje_br()
    sils = (
        db.execute(
            select(DominioAuditSilenciamento).where(
                DominioAuditSilenciamento.tenant_id == tenant_id,
                DominioAuditSilenciamento.cliente_id == cliente_id,
            )
        )
        .scalars()
        .all()
    )
    return {s.regra_codigo for s in sils if s.valido_ate is None or s.valido_ate >= hoje}


def _resolver_obrigacao_auditoria(db: Session, tenant_id: uuid.UUID) -> Obrigacao:
    ob = (
        db.execute(
            select(Obrigacao).where(
                Obrigacao.tenant_id == tenant_id,
                Obrigacao.nome == "Auditoria Preventiva Domínio",
            )
        )
        .scalars()
        .first()
    )
    if not ob:
        ob = Obrigacao(
            tenant_id=tenant_id,
            nome="Auditoria Preventiva Domínio",
            departamento="FISCAL",
            status="ATIVO",
        )
        db.add(ob)
        db.flush()
    return ob


def executar_auditoria_preventiva(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    competencia: str,
    criar_tarefas_auditar: bool = False,
    folha_12m: Optional[Decimal] = None,
    rbt12: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """
    Executa regras declarativas para cliente+competência, grava em dominio_audit_achados
    e auto-resolve achados que desapareceram. Em Shadow Mode (criar_tarefas_auditar=False),
    não cria tarefas na fila ativa.
    """
    cliente = (
        db.execute(select(Cliente).where(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id))
        .scalars()
        .first()
    )
    if not cliente:
        raise ValueError("Cliente não encontrado.")

    resumos = (
        db.execute(
            select(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    saldos = (
        db.execute(
            select(DominioContabilSaldo).where(
                DominioContabilSaldo.tenant_id == tenant_id,
                DominioContabilSaldo.cliente_id == cliente_id,
                DominioContabilSaldo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    folhas = (
        db.execute(
            select(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.cliente_id == cliente_id,
                DominioFolhaResumo.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    tarefas = (
        db.execute(
            select(Tarefa).where(
                Tarefa.tenant_id == tenant_id,
                Tarefa.cliente_id == cliente_id,
                Tarefa.mes_ano == competencia,
            )
        )
        .scalars()
        .all()
    )

    candidatos: List[Dict[str, Any]] = []
    regime = (cliente.regime or "").upper()
    if "SIMPLES" in regime:
        candidatos.extend(avaliar_regras_simples(resumos, folha_12m=folha_12m, rbt12=rbt12))
    else:
        candidatos.extend(avaliar_regras_lucro(resumos))
    candidatos.extend(avaliar_regras_cruzadas(resumos, saldos, folhas, tarefas))

    silenciadas = _carregar_regras_silenciadas(db, tenant_id, cliente_id)
    ativos = [c for c in candidatos if c["regra_codigo"] not in silenciadas]
    codigos_ativos = {c["regra_codigo"] for c in ativos}

    existentes = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.cliente_id == cliente_id,
                DominioAuditAchado.competencia == competencia,
            )
        )
        .scalars()
        .all()
    )
    mapa_exist = {a.regra_codigo: a for a in existentes}

    abertos = 0
    resolvidos_auto = 0
    tarefas_criadas = 0

    for codigo, achado in mapa_exist.items():
        if codigo not in codigos_ativos and achado.status == "ABERTO":
            achado.status = "RESOLVIDO_AUTO"
            resolvidos_auto += 1

    for c in ativos:
        codigo = c["regra_codigo"]
        achado = mapa_exist.get(codigo)
        if achado:
            achado.severidade = c["severidade"]
            achado.impacto_financeiro_estimado = c["impacto_financeiro_estimado"]
            achado.explicacao_tecnica_json = c["explicacao"]
            achado.evidencia_docs_json = c["evidencias"]
            if achado.status == "RESOLVIDO_AUTO":
                achado.status = "ABERTO"
        else:
            achado = DominioAuditAchado(
                tenant_id=tenant_id,
                cliente_id=cliente_id,
                regra_codigo=codigo,
                severidade=c["severidade"],
                competencia=competencia,
                impacto_financeiro_estimado=c["impacto_financeiro_estimado"],
                explicacao_tecnica_json=c["explicacao"],
                evidencia_docs_json=c["evidencias"],
                status="ABERTO",
            )
            db.add(achado)
            db.flush()

        if criar_tarefas_auditar and c["severidade"] == "CRITICO" and not achado.tarefa_id:
            digest = hashlib.sha1(f"{cliente_id}:{codigo}:{competencia}".encode("utf-8")).hexdigest()[:16]
            id_ctrl = f"AUD-{digest}"
            t_exist = db.execute(select(Tarefa).where(Tarefa.id_controle == id_ctrl)).scalars().first()
            if not t_exist:
                ob = _resolver_obrigacao_auditoria(db, tenant_id)
                t_exist = Tarefa(
                    tenant_id=tenant_id,
                    mes_ano=competencia,
                    cliente_id=cliente_id,
                    obrigacao_id=ob.id,
                    vencimento=hoje_br(),
                    vencimento_legal=hoje_br(),
                    departamento="FISCAL",
                    status="PENDENTE",
                    acao="AUDITAR",
                    nivel=5,
                    id_controle=id_ctrl,
                    notas_validacao=(
                        f"[{codigo}] {c['explicacao']['titulo']} | "
                        f"Impacto estimado: R$ {c['impacto_financeiro_estimado']:.2f} | "
                        f"{c['explicacao']['acao_recomendada']}"
                    ),
                )
                db.add(t_exist)
                db.flush()
                tarefas_criadas += 1
            achado.tarefa_id = t_exist.id

        abertos += 1

    db.commit()
    return {
        "cliente_id": str(cliente_id),
        "competencia": competencia,
        "achados_abertos": abertos,
        "resolvidos_auto": resolvidos_auto,
        "tarefas_criadas": tarefas_criadas,
        "shadow_mode": not criar_tarefas_auditar,
    }


def silenciar_achado(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    regra_codigo: str,
    motivo: str,
    aprovado_por: str,
    valido_ate: Optional[date] = None,
) -> DominioAuditSilenciamento:
    """Homologa falso positivo e silencia achados abertos da regra para o cliente."""
    sil = DominioAuditSilenciamento(
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        regra_codigo=regra_codigo,
        motivo=motivo,
        valido_ate=valido_ate,
        aprovado_por=aprovado_por,
    )
    db.add(sil)

    abertos = (
        db.execute(
            select(DominioAuditAchado).where(
                DominioAuditAchado.tenant_id == tenant_id,
                DominioAuditAchado.cliente_id == cliente_id,
                DominioAuditAchado.regra_codigo == regra_codigo,
                DominioAuditAchado.status == "ABERTO",
            )
        )
        .scalars()
        .all()
    )
    for a in abertos:
        a.status = "SILENCIADO"

    db.commit()
    db.refresh(sil)
    return sil
