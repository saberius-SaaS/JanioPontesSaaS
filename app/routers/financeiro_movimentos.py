"""Router de Movimentos Bancários: Saldos por Conta, Extrato Filtrado, Transferências e Importação OFX/CSV."""
from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import SessionLocal, get_db
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroMovimentacao,
    FinanceiroMovimentacaoClassificacao,
    FinanceiroPlanoConta,
)
from app.routers.financeiro_depara import validar_conta_analitica
from app.services.financeiro.classificacao_rateio_service import (
    buscar_mapa_classificacoes_movs,
    calcular_status_classificacao,
)
from app.services.financeiro.csv_extrato_importer import importar_csv_extrato_para_conta
from app.services.financeiro.movimentacoes_service import (
    calcular_saldos_contas,
    classificar_movimentacoes_em_lote,
    criar_transferencia_entre_contas,
    excluir_movimentacoes_em_lote,
    excluir_movimentacoes_por_filtro,
    remover_duplicadas_movimentacoes,
)
from app.services.financeiro.movimentos_classifier_helper import (
    limpar_saldos_e_reclassificar_transferencias,
)
from app.services.financeiro.ofx_importer import (
    gerar_preview_ofx,
    importar_ofx_detalhado,
)
from app.services.financeiro.transferencias_service import (
    parear_transferencia_movimentos,
    sugerir_pares_transferencia,
)

router = APIRouter(prefix="/api/financeiro/gerencial", tags=["Financeiro Movimentos"])


class TransferenciaCreate(BaseModel):
    conta_origem_id: UUID
    conta_destino_id: UUID
    valor: Decimal
    data_movimentacao: date
    descricao: str = ""


class ClassificarLotePayload(BaseModel):
    movimentacao_ids: List[UUID]
    plano_conta_id: UUID


class ParearTransferenciaPayload(BaseModel):
    mov_saida_id: UUID
    mov_entrada_id: UUID


@router.get("/contas-bancarias/resumo")
def resumo_contas_bancarias(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Retorna contas bancárias com saldo atual calculado e pendências de classificação."""
    return calcular_saldos_contas(db=db, tenant_id=current_user.tenant_id)


@router.get("/movimentacoes/extrato")
def listar_extrato_movimentacoes(
    conta_bancaria_id: Optional[UUID] = Query(default=None),
    data_inicio: Optional[date] = Query(default=None),
    data_fim: Optional[date] = Query(default=None),
    tipo: Optional[str] = Query(default=None),
    origem: Optional[str] = Query(default=None),
    escopo: Optional[str] = Query(default=None),
    apenas_pendentes: bool = Query(default=False),
    busca: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Retorna extrato bancário filtrado com nome da conta e classificação no Plano de Contas."""
    q = (
        db.query(
            FinanceiroMovimentacao,
            FinanceiroContaBancaria.nome.label("conta_nome"),
            FinanceiroPlanoConta.codigo.label("plano_codigo"),
            FinanceiroPlanoConta.nome.label("plano_nome"),
        )
        .join(
            FinanceiroContaBancaria,
            FinanceiroMovimentacao.conta_bancaria_id == FinanceiroContaBancaria.id,
        )
        .outerjoin(
            FinanceiroPlanoConta,
            FinanceiroMovimentacao.plano_conta_id == FinanceiroPlanoConta.id,
        )
        .filter(FinanceiroMovimentacao.tenant_id == current_user.tenant_id)
    )
    if conta_bancaria_id:
        q = q.filter(FinanceiroMovimentacao.conta_bancaria_id == conta_bancaria_id)
    if data_inicio:
        q = q.filter(FinanceiroMovimentacao.data_competencia >= data_inicio)
    if data_fim:
        q = q.filter(FinanceiroMovimentacao.data_competencia <= data_fim)
    if tipo in ("entrada", "saida"):
        q = q.filter(FinanceiroMovimentacao.tipo == tipo)
    if origem:
        q = q.filter(FinanceiroMovimentacao.origem == origem)
    if escopo == "efetivas":
        q = q.filter(FinanceiroMovimentacao.afeta_resultado.is_(True))
    elif escopo == "transferencias":
        q = q.filter(FinanceiroMovimentacao.afeta_resultado.is_(False))
    if apenas_pendentes:
        sub_rat = (
            db.query(
                FinanceiroMovimentacaoClassificacao.movimentacao_id.label("mov_id"),
                func.coalesce(func.sum(FinanceiroMovimentacaoClassificacao.valor), 0).label("soma_rat"),
            )
            .filter(FinanceiroMovimentacaoClassificacao.tenant_id == current_user.tenant_id)
            .group_by(FinanceiroMovimentacaoClassificacao.movimentacao_id)
            .subquery()
        )
        q = q.outerjoin(sub_rat, FinanceiroMovimentacao.id == sub_rat.c.mov_id).filter(
            FinanceiroMovimentacao.afeta_resultado.is_(True),
            FinanceiroMovimentacao.plano_conta_id.is_(None),
            func.coalesce(sub_rat.c.soma_rat, 0) < (FinanceiroMovimentacao.valor - Decimal("0.01")),
        )
    if busca and busca.strip():
        q = q.filter(FinanceiroMovimentacao.descricao.ilike(f"%{busca.strip()}%"))

    rows = (
        q.order_by(
            FinanceiroMovimentacao.data_competencia.desc(),
            FinanceiroMovimentacao.criado_em.desc(),
        )
        .limit(limit)
        .all()
    )
    mapa_rateio = buscar_mapa_classificacoes_movs(db, current_user.tenant_id, [m.id for m, *_ in rows])
    resultado = []
    for m, conta_nome, plano_codigo, plano_nome in rows:
        itens_rat = mapa_rateio.get(m.id, [])
        st_cls = calcular_status_classificacao(bool(m.afeta_resultado), float(m.valor or 0), m.plano_conta_id, itens_rat)
        resultado.append(
            {
                "id": str(m.id),
                "conta_bancaria_id": str(m.conta_bancaria_id),
                "conta_nome": conta_nome,
                "plano_conta_id": str(m.plano_conta_id) if m.plano_conta_id else None,
                "plano_codigo": plano_codigo,
                "plano_nome": plano_nome,
                "classificacoes": itens_rat,
                **st_cls,
                "origem": m.origem,
                "tipo": m.tipo,
                "valor": float(m.valor or 0),
                "data_competencia": m.data_competencia.isoformat(),
                "descricao": m.descricao,
                "afeta_resultado": bool(m.afeta_resultado),
                "transferencia_grupo_id": str(m.transferencia_grupo_id) if m.transferencia_grupo_id else None,
                "conciliado": bool(m.conciliado),
            }
        )
    return resultado


@router.post("/transferencias")
def registrar_transferencia(
    payload: TransferenciaCreate,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Registra transferência entre contas bancárias (ex.: Repasse PIX Omie -> Itaú)."""
    try:
        res = criar_transferencia_entre_contas(
            db=db,
            tenant_id=current_user.tenant_id,
            conta_origem_id=payload.conta_origem_id,
            conta_destino_id=payload.conta_destino_id,
            valor=payload.valor,
            data_mov=payload.data_movimentacao,
            descricao=payload.descricao,
            criado_por=current_user.email,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/transferencias/sugestoes")
def listar_sugestoes_pareamento(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista pares de saída/entrada entre contas distintas candidatos a transferência neutra na DRE."""
    return sugerir_pares_transferencia(db=db, tenant_id=current_user.tenant_id)


@router.post("/transferencias/parear")
def parear_transferencia(
    payload: ParearTransferenciaPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Pareia uma saída e uma entrada reais do extrato como transferência entre contas."""
    try:
        res = parear_transferencia_movimentos(
            db=db,
            tenant_id=current_user.tenant_id,
            mov_saida_id=payload.mov_saida_id,
            mov_entrada_id=payload.mov_entrada_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


_SYNC_MOVIMENTOS_ATIVOS: set[str] = set()


async def _executar_sync_movimentos_bg(
    tenant_id, executado_por: str, data_inicio: str = "01/12/2026"
) -> None:
    from app.services.omie.sync_movimentos import OmieMovimentosSync

    tenant_key = str(tenant_id)
    if tenant_key in _SYNC_MOVIMENTOS_ATIVOS:
        return
    _SYNC_MOVIMENTOS_ATIVOS.add(tenant_key)
    db_bg = SessionLocal()
    db_bg.info["bypass_rls"] = True
    try:
        service = OmieMovimentosSync()
        await service.sincronizar_movimentos(
            db=db_bg,
            tenant_id=tenant_id,
            executado_por=executado_por,
            data_inicio=data_inicio,
        )
    except Exception as exc:
        logging.getLogger(__name__).error(f"[OMIE] Falha na sincronização de movimentos em background: {exc}")
    finally:
        _SYNC_MOVIMENTOS_ATIVOS.discard(tenant_key)
        db_bg.close()


@router.post("/omie/sincronizar-movimentos")
async def sincronizar_movimentos_omie(
    background_tasks: BackgroundTasks,
    data_inicio: str = Query(default="01/12/2026"),
    current_user: models.Usuario = Depends(require_admin),
):
    """Dispara importação de movimentações da conta Omie em segundo plano a partir de data_inicio."""
    if str(current_user.tenant_id) in _SYNC_MOVIMENTOS_ATIVOS:
        return {
            "status": "em_andamento",
            "mensagem": "Já existe uma sincronização de movimentos Omie em andamento. Acompanhe na Auditoria.",
        }
    background_tasks.add_task(
        _executar_sync_movimentos_bg,
        current_user.tenant_id,
        current_user.email,
        data_inicio,
    )
    return {
        "status": "em_andamento",
        "mensagem": f"Sincronização de movimentos Omie (>= {data_inicio}) iniciada em segundo plano. Acompanhe na Auditoria.",
    }


@router.post("/movimentacoes/limpar-duplicadas")
def limpar_duplicadas(
    conta_bancaria_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Remove movimentações duplicadas mantendo 1 registro por assinatura."""
    removidas = remover_duplicadas_movimentacoes(
        db=db,
        tenant_id=current_user.tenant_id,
        conta_bancaria_id=conta_bancaria_id,
    )
    return {"status": "ok", "removidas": removidas}


class ExcluirLotePayload(BaseModel):
    movimentacao_ids: List[UUID]


@router.post("/movimentacoes/excluir-lote")
def excluir_em_lote(
    payload: ExcluirLotePayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Exclui movimentações selecionadas em lote."""
    excluidas = excluir_movimentacoes_em_lote(
        db=db,
        tenant_id=current_user.tenant_id,
        movimentacao_ids=payload.movimentacao_ids,
    )
    return {"status": "ok", "excluidas": excluidas}


class ExcluirFiltradasPayload(BaseModel):
    conta_bancaria_id: Optional[UUID] = None
    data_inicio: Optional[date] = None
    data_fim: Optional[date] = None
    tipo: Optional[str] = None
    origem: Optional[str] = None
    apenas_pendentes: bool = False
    busca: Optional[str] = None


@router.post("/movimentacoes/excluir-filtradas")
def excluir_por_filtro(
    payload: ExcluirFiltradasPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Exclui em massa todas as movimentações que correspondem aos filtros (sem limite de 100)."""
    try:
        excluidas = excluir_movimentacoes_por_filtro(
            db=db,
            tenant_id=current_user.tenant_id,
            conta_bancaria_id=payload.conta_bancaria_id,
            data_inicio=payload.data_inicio,
            data_fim=payload.data_fim,
            tipo=payload.tipo,
            origem=payload.origem,
            apenas_pendentes=payload.apenas_pendentes,
            busca=payload.busca,
        )
        return {"status": "ok", "excluidas": excluidas}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/transferencias/sugestoes")
def listar_sugestoes_pareamento(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista pares de saída/entrada entre contas distintas candidatos a transferência neutra na DRE."""
    return sugerir_pares_transferencia(db=db, tenant_id=current_user.tenant_id)


@router.post("/transferencias/parear")
def parear_transferencia(
    payload: ParearTransferenciaPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Pareia uma saída e uma entrada reais do extrato como transferência entre contas."""
    try:
        res = parear_transferencia_movimentos(
            db=db,
            tenant_id=current_user.tenant_id,
            mov_saida_id=payload.mov_saida_id,
            mov_entrada_id=payload.mov_entrada_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/movimentacoes/classificar-lote")
def classificar_em_lote(
    payload: ClassificarLotePayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Classifica múltiplas movimentações no Plano de Contas (apenas contas analíticas)."""
    validar_conta_analitica(db, current_user.tenant_id, payload.plano_conta_id)
    atualizadas = classificar_movimentacoes_em_lote(
        db=db,
        tenant_id=current_user.tenant_id,
        movimentacao_ids=payload.movimentacao_ids,
        plano_conta_id=payload.plano_conta_id,
    )
    return {"status": "ok", "atualizadas": atualizadas}


@router.post("/importar-extrato/preview")
async def preview_extrato_bancario(
    conta_bancaria_id: Optional[UUID] = Form(default=None),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Analisa um arquivo OFX antes da importação: auto-detecta conta, duplicadas e saldo final."""
    conteudo = await arquivo.read()
    nome = (arquivo.filename or "").lower()
    if not nome.endswith(".ofx"):
        raise HTTPException(status_code=400, detail="Pré-análise automática disponível para arquivos .OFX.")
    return gerar_preview_ofx(
        db=db,
        tenant_id=current_user.tenant_id,
        conteudo_bytes=conteudo,
        conta_bancaria_id=conta_bancaria_id,
    )


@router.post("/importar-extrato")
async def importar_extrato_bancario(
    conta_bancaria_id: UUID = Form(...),
    plano_conta_id: Optional[UUID] = Form(default=None),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Importa extrato bancário OFX, CSV ou XLSX (Itaú / CEF) com deduplicação."""
    conteudo = await arquivo.read()
    nome = (arquivo.filename or "").lower()
    try:
        if nome.endswith(".ofx"):
            res = importar_ofx_detalhado(
                db=db,
                tenant_id=current_user.tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                conteudo_bytes=conteudo,
                criado_por=current_user.email,
                plano_conta_id=plano_conta_id,
            )
        elif nome.endswith((".csv", ".txt", ".xlsx")):
            res = importar_csv_extrato_para_conta(
                db=db,
                tenant_id=current_user.tenant_id,
                conta_bancaria_id=conta_bancaria_id,
                conteudo_bytes=conteudo,
                filename=arquivo.filename or "extrato.csv",
                criado_por=current_user.email,
                plano_conta_id=plano_conta_id,
            )
        else:
            raise HTTPException(status_code=400, detail="Formato não suportado. Envie .ofx, .csv, .txt ou .xlsx.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok", **res}


@router.get("/transferencias/sugestoes")
def listar_sugestoes_pareamento(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista pares de saída/entrada entre contas distintas candidatos a transferência neutra na DRE."""
    return sugerir_pares_transferencia(db=db, tenant_id=current_user.tenant_id)


@router.post("/transferencias/parear")
def parear_transferencia(
    payload: ParearTransferenciaPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Pareia uma saída e uma entrada reais do extrato como transferência entre contas."""
    try:
        res = parear_transferencia_movimentos(
            db=db,
            tenant_id=current_user.tenant_id,
            mov_saida_id=payload.mov_saida_id,
            mov_entrada_id=payload.mov_entrada_id,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/movimentacoes/higienizar")
def higienizar_movimentacoes(
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Remove linhas informativas de saldo bancário já importadas e marca transferências como neutras."""
    res = limpar_saldos_e_reclassificar_transferencias(
        db=db,
        tenant_id=current_user.tenant_id,
    )
    return {"status": "ok", **res}
