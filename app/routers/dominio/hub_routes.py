"""
Rotas administrativas do Hub Domínio & Auditoria no SaaS.
"""
from datetime import time
import re
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_login
from app.core.timezone import agora_br, formatar_brasilia, hoje_br
from app.database import get_db
from app.models.cliente import Cliente
from app.models.dominio import (
    DominioAgente,
    DominioAuditAchado,
    DominioComando,
    DominioEmpresaVinculo,
    DominioFiscalProdutoST,
    DominioSyncLote,
)
from app.services.dominio.audit_rules_st import competencias_janela_retroativa
from app.models.usuario import Usuario
from app.schemas.dominio import (
    AgenteCreateRequest,
    AprovarLoteRequest,
    ComandoCreateRequest,
    VinculoCreateRequest,
)
from app.services.dominio import (
    aprovar_calibracao_cliente,
    aprovar_calibracao_em_lote,
    buscar_empresas_dominio_similares,
    enfileirar_comando,
    executar_piloto_fatos_geradores,
    listar_divergencias_cadastrais,
    verificar_evidencias_read_only,
    verificar_saude_dominio,
    vincular_empresa_manual,
)

templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

router = APIRouter(tags=["Dominio Hub"])


def _require_admin(user: Usuario) -> None:
    if (user.nivel or "").upper() != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso exclusivo de administradores (ADMIN).")


def _validar_janela_comando_dominio(
    comando: str,
    parametros: Optional[dict],
    agora=None,
) -> None:
    """Em horário comercial (07:30-18:30 Seg-Sex), SYNC_COMPETENCIA exige 1 único codi_emp."""
    if comando not in ("SYNC_COMPETENCIA", "PREVIA_SYNC_COMPETENCIA", "CARGA_ENTRADA_ST_6M"):
        return
    dt = agora or agora_br()
    if dt.weekday() >= 5 or not (time(7, 30) <= dt.time() < time(18, 30)):
        return
    params = parametros or {}
    if params.get("codi_emps"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Em horário comercial (07:30–18:30 Seg–Sex), não é permitido sincronizar múltiplas empresas em lote.",
        )
    raw = params.get("codi_emp")
    codi_val = None
    if raw is not None and not isinstance(raw, bool):
        try:
            codi_val = int(raw)
        except (TypeError, ValueError):
            codi_val = None
    if not codi_val or codi_val <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Em horário comercial (07:30–18:30 Seg–Sex), informe obrigatoriamente 1 código de empresa (codi_emp). "
                "Para todas as empresas, execute após 18:30 BRT ou no fim de semana."
            ),
        )


@router.get("/dominio-hub", response_class=HTMLResponse)
async def pagina_dominio_hub(
    request: Request,
    competencia: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    if (current_user.nivel or "").upper() != "ADMIN":
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    tid = current_user.tenant_id
    saude_dominio = verificar_saude_dominio(db, tenant_id=tid)
    agentes = db.execute(
        select(DominioAgente).where(DominioAgente.tenant_id == tid).order_by(DominioAgente.criado_em.desc())
    ).scalars().all()
    lotes = db.execute(
        select(DominioSyncLote).where(DominioSyncLote.tenant_id == tid).order_by(desc(DominioSyncLote.criado_em)).limit(30)
    ).scalars().all()
    vinculos = db.execute(
        select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tid).order_by(DominioEmpresaVinculo.codi_emp.asc())
    ).scalars().all()
    clientes = db.execute(
        select(Cliente).where(Cliente.tenant_id == tid, Cliente.status == "ATIVO").order_by(Cliente.cliente.asc())
    ).scalars().all()
    comandos = db.execute(
        select(DominioComando).where(DominioComando.tenant_id == tid).order_by(desc(DominioComando.criado_em)).limit(20)
    ).scalars().all()
    divergencias = listar_divergencias_cadastrais(db, tid)
    mes_atual = hoje_br().strftime("%m/%Y")
    comp_ativa = competencia.strip() if competencia and re.fullmatch(r"\d{2}/\d{4}", competencia.strip()) else mes_atual
    evidencias = verificar_evidencias_read_only(db, tid, comp_ativa)
    achados = db.execute(
        select(DominioAuditAchado)
        .where(
            DominioAuditAchado.tenant_id == tid,
            DominioAuditAchado.competencia == comp_ativa,
            DominioAuditAchado.status == "ABERTO",
        )
        .order_by(desc(DominioAuditAchado.criado_em))
        .limit(200)
    ).scalars().all()

    clientes_map = {c.id: c.cliente for c in clientes}
    codi_emp_map = {v.cliente_id: v.codi_emp for v in vinculos}
    cliente_por_codi = {v.codi_emp: v.cliente_id for v in vinculos}

    regras_st = ("PROD_ICMS_ST_SEM_ENTRADA_ST", "PROD_ICMS_ST_BASE_SAIDA_AUSENTE")
    achados_st_rows = db.execute(
        select(DominioAuditAchado).where(
            DominioAuditAchado.tenant_id == tid,
            DominioAuditAchado.competencia == comp_ativa,
            DominioAuditAchado.regra_codigo.in_(regras_st),
        )
    ).scalars().all()
    achados_st_map = {}
    for ast in achados_st_rows:
        achados_st_map.setdefault(ast.cliente_id, []).append(ast)

    janela_6m = competencias_janela_retroativa(comp_ativa, meses=6)
    lotes_q13_pendentes = db.execute(
        select(func.count(DominioSyncLote.id)).where(
            DominioSyncLote.tenant_id == tid,
            DominioSyncLote.query_id == "Q13_FISCAL_PRODUTOS_ST",
            DominioSyncLote.status != "PROCESSADO",
        )
    ).scalar() or 0

    entradas_rows = db.execute(
        select(DominioFiscalProdutoST.codi_emp, func.count(DominioFiscalProdutoST.id))
        .where(
            DominioFiscalProdutoST.tenant_id == tid,
            DominioFiscalProdutoST.competencia.in_(janela_6m),
            DominioFiscalProdutoST.tipo_op == "ENTRADA",
        )
        .group_by(DominioFiscalProdutoST.codi_emp)
    ).all()
    saidas_rows = db.execute(
        select(DominioFiscalProdutoST.codi_emp, func.count(DominioFiscalProdutoST.id))
        .where(
            DominioFiscalProdutoST.tenant_id == tid,
            DominioFiscalProdutoST.competencia == comp_ativa,
            DominioFiscalProdutoST.tipo_op == "SAIDA",
        )
        .group_by(DominioFiscalProdutoST.codi_emp)
    ).all()
    entradas_map = {int(c): int(q) for c, q in entradas_rows}
    saidas_map = {int(c): int(q) for c, q in saidas_rows}

    prontidao_st = []
    for codi in sorted(set(entradas_map.keys()) | set(saidas_map.keys())):
        ent_q = entradas_map.get(codi, 0)
        sai_q = saidas_map.get(codi, 0)
        if lotes_q13_pendentes > 0:
            st_label, st_cls = "PROCESSANDO LOTES", "bg-amber-100 text-amber-800"
        elif ent_q > 0 and sai_q > 0:
            st_label, st_cls = "PRONTO PARA AUDITAR", "bg-emerald-100 text-emerald-700"
        elif ent_q > 0 and sai_q == 0:
            st_label, st_cls = "SEM SAÍDA DE PRODUTO", "bg-slate-100 text-slate-600"
        else:
            st_label, st_cls = "FALTA ENTRADA 6M (CARGA_ENTRADA_ST_6M)", "bg-amber-100 text-amber-800"
        cid_st = cliente_por_codi.get(codi)
        ast_list = achados_st_map.get(cid_st, []) if cid_st else []
        ast_abertos = [a for a in ast_list if a.status == "ABERTO"]
        if not cid_st:
            res_label, res_cls = "Empresa sem vínculo", "bg-slate-100 text-slate-600"
        elif any(a.regra_codigo == "PROD_ICMS_ST_SEM_ENTRADA_ST" for a in ast_abertos):
            impacto_st = sum(float(a.impacto_financeiro_estimado or 0) for a in ast_abertos)
            res_label = f"DIVERGÊNCIA ST (R$ {impacto_st:.2f})"
            res_cls = "bg-rose-100 text-rose-700"
        elif any(a.regra_codigo == "PROD_ICMS_ST_BASE_SAIDA_AUSENTE" for a in ast_abertos):
            res_label, res_cls = "BASE SAÍDA AUSENTE", "bg-amber-100 text-amber-800"
        elif ast_list:
            res_label, res_cls = "RESOLVIDO / SILENCIADO", "bg-emerald-100 text-emerald-700"
        elif ent_q > 0 and sai_q > 0:
            res_label, res_cls = "SEM DIVERGÊNCIA ST", "bg-slate-100 text-slate-700"
        else:
            res_label, res_cls = "AGUARDANDO BASE", "bg-slate-100 text-slate-500"
        prontidao_st.append({
            "codi_emp": codi,
            "empresa_nome": clientes_map.get(cid_st, "") if cid_st else "",
            "entradas_6m": ent_q,
            "saidas_mes": sai_q,
            "status_label": st_label,
            "status_cls": st_cls,
            "resultado_label": res_label,
            "resultado_cls": res_cls,
        })

    return templates.TemplateResponse(
        request,
        "dominio_hub.html",
        {
            "user": current_user,
            "agentes": agentes,
            "lotes": lotes,
            "vinculos": vinculos,
            "clientes": clientes,
            "clientes_map": clientes_map,
            "codi_emp_map": codi_emp_map,
            "comandos": comandos,
            "saude_dominio": saude_dominio,
            "divergencias": divergencias,
            "evidencias": evidencias,
            "achados": achados,
            "mes_atual": mes_atual,
            "competencia_ativa": comp_ativa,
            "lotes_q13_pendentes": lotes_q13_pendentes,
            "prontidao_st": prontidao_st,
        },
    )


@router.post("/api/v1/dominio/hub/agentes")
async def criar_agente(
    payload: AgenteCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    agente = DominioAgente(
        tenant_id=current_user.tenant_id,
        nome=payload.nome,
        hostname=payload.hostname,
        secret_id=payload.secret_id or "DOMINIO_AGENT_HMAC_SECRET",
        status="OFFLINE",
    )
    db.add(agente)
    db.commit()
    db.refresh(agente)
    return {"id": str(agente.id), "nome": agente.nome, "status": agente.status}


@router.delete("/api/v1/dominio/hub/agentes/{agente_id}")
async def excluir_agente(
    agente_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    agente = db.execute(
        select(DominioAgente).where(
            DominioAgente.id == agente_id,
            DominioAgente.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not agente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agente não encontrado.")
    if (agente.status or "").upper() == "ONLINE":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível excluir um agente ONLINE. Pare o serviço local antes de remover.",
        )
    db.delete(agente)
    db.commit()
    return {"deleted": True}


@router.post("/api/v1/dominio/hub/comandos")
async def criar_comando_agente(
    payload: ComandoCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    agente = db.execute(
        select(DominioAgente).where(
            DominioAgente.id == payload.agente_id,
            DominioAgente.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not agente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agente não encontrado.")

    agendado_apos_expediente = False
    if payload.comando == "SYNC_COMPETENCIA":
        dt = agora_br()
        params = payload.parametros or {}
        sem_empresa_unica = not params.get("codi_emp") or bool(params.get("codi_emps"))
        em_horario_comercial = dt.weekday() < 5 and (time(7, 30) <= dt.time() < time(18, 30))
        if em_horario_comercial and sem_empresa_unica:
            agendado_apos_expediente = True
    else:
        _validar_janela_comando_dominio(payload.comando, payload.parametros)

    try:
        cmd = enfileirar_comando(
            db,
            tenant_id=current_user.tenant_id,
            agente_id=agente.id,
            comando=payload.comando,
            parametros=payload.parametros,
            solicitado_por=current_user.email,
            evitar_duplicado=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

    resp = {"id": str(cmd.id), "comando": cmd.comando, "status": cmd.status}
    if agendado_apos_expediente:
        resp["mensagem"] = (
            "Sync programado na fila e será executado automaticamente após o horário comercial (18:30 BRT)."
        )
    return resp


@router.get("/api/v1/dominio/hub/empresas-dominio")
async def buscar_empresas_dominio(
    q: str = "",
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    itens = buscar_empresas_dominio_similares(db, tenant_id=current_user.tenant_id, termo=q, limite=12)
    return {"items": itens}


@router.post("/api/v1/dominio/hub/vinculos")
async def salvar_vinculo_empresa(
    payload: VinculoCreateRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    try:
        v = vincular_empresa_manual(
            db,
            tenant_id=current_user.tenant_id,
            cliente_id=payload.cliente_id,
            codi_emp=payload.codi_emp,
            cnpj_dominio=payload.cnpj,
            razao_social_dominio=payload.razao_social_dominio,
            situacao_dominio=payload.situacao_dominio,
            regime_dominio=payload.regime_dominio,
            bloquear_sobrescrita_manual=payload.bloquear_sobrescrita_manual,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"id": str(v.id), "codi_emp": v.codi_emp, "cnpj": v.cnpj}


@router.delete("/api/v1/dominio/hub/vinculos/{vinculo_id}")
async def remover_vinculo_empresa(
    vinculo_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    v = db.execute(
        select(DominioEmpresaVinculo).where(
            DominioEmpresaVinculo.id == vinculo_id,
            DominioEmpresaVinculo.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not v:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vínculo não encontrado.")
    db.delete(v)
    db.commit()
    return {"deleted": True}


@router.post("/api/v1/dominio/hub/divergencias/{vinculo_id}/aprovar")
async def aprovar_divergencia_cadastral(
    vinculo_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    try:
        cliente = aprovar_calibracao_cliente(db, tenant_id=current_user.tenant_id, vinculo_id=vinculo_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"cliente_id": str(cliente.id), "status": cliente.status, "regime": cliente.regime}


@router.post("/api/v1/dominio/hub/divergencias/aprovar-lote")
async def aprovar_divergencias_lote(
    payload: AprovarLoteRequest,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    return aprovar_calibracao_em_lote(
        db,
        tenant_id=current_user.tenant_id,
        vinculo_ids=payload.vinculo_ids,
        aplicar_status=payload.aplicar_status,
        aplicar_regime=payload.aplicar_regime,
    )


@router.post("/api/v1/dominio/hub/vinculos/{vinculo_id}/piloto")
async def alternar_piloto_vinculo(
    vinculo_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    v = db.execute(
        select(DominioEmpresaVinculo).where(
            DominioEmpresaVinculo.id == vinculo_id,
            DominioEmpresaVinculo.tenant_id == current_user.tenant_id,
        )
    ).scalars().first()
    if not v:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vínculo não encontrado.")
    v.piloto_obrigacoes_ativo = not bool(v.piloto_obrigacoes_ativo)
    db.commit()
    return {"id": str(v.id), "piloto_obrigacoes_ativo": v.piloto_obrigacoes_ativo}


@router.post("/api/v1/dominio/hub/piloto/executar")
async def executar_piloto_competencia(
    mes_ano: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    comp = mes_ano.strip() if mes_ano and re.fullmatch(r"\d{2}/\d{4}", mes_ano.strip()) else hoje_br().strftime("%m/%Y")
    return executar_piloto_fatos_geradores(db, tenant_id=current_user.tenant_id, mes_ano=comp)


@router.get("/api/v1/dominio/hub/evidencias")
async def listar_evidencias_competencia(
    mes_ano: str,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login),
):
    _require_admin(current_user)
    return {"mes_ano": mes_ano, "evidencias": verificar_evidencias_read_only(db, current_user.tenant_id, mes_ano)}
