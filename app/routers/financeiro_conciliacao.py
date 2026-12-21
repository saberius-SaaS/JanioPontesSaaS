"""Router do Motor de Conciliação Automática (Movimentação <-> Título em aberto)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.auditoria_ofx_service import (
    aplicar_ajustes_auditoria_ofx,
    diagnosticar_extrato_ofx,
)
from app.services.financeiro.conciliacao_service import (
    executar_conciliacao_automatica,
    sugerir_conciliacoes_movimentos,
)

router = APIRouter(prefix="/api/financeiro/gerencial/conciliacao", tags=["Financeiro Conciliação"])


@router.get("/sugestoes")
def listar_sugestoes_conciliacao(
    tolerancia_dias: int = Query(default=15, ge=1, le=45),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Lista pares sugeridos entre movimentações bancárias e títulos em aberto."""
    return sugerir_conciliacoes_movimentos(
        db=db,
        tenant_id=current_user.tenant_id,
        tolerancia_dias=tolerancia_dias,
    )


@router.post("/auto")
def conciliar_automaticamente(
    score_minimo: int = Query(default=85, ge=70, le=100),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Efetua baixa e conciliação automática apenas de pares inequívocos (1-para-1)."""
    res = executar_conciliacao_automatica(
        db=db,
        tenant_id=current_user.tenant_id,
        score_minimo=score_minimo,
    )
    return {"status": "ok", **res}


class AuditoriaOfxAplicarPayload(BaseModel):
    conta_id: UUID
    importar_faltantes: List[Dict[str, Any]] = []
    excluir_ids: List[UUID] = []
    editar_itens: List[Dict[str, Any]] = []
    ajuste_saldo: Optional[Dict[str, Any]] = None


@router.post("/auditar-ofx")
async def auditar_extrato_ofx(
    conta_id: UUID = Form(...),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Analisa um arquivo OFX completo contra as movimentações do SaaS e aponta diferenças."""
    nome = (arquivo.filename or "").lower()
    if not nome.endswith(".ofx"):
        raise HTTPException(status_code=400, detail="Envie um arquivo .OFX válido.")
    conteudo = await arquivo.read()
    try:
        return diagnosticar_extrato_ofx(
            db=db,
            tenant_id=current_user.tenant_id,
            conta_id=conta_id,
            conteudo_bytes=conteudo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/auditar-ofx/aplicar")
def aplicar_auditoria_ofx(
    payload: AuditoriaOfxAplicarPayload,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Aplica em lote os ajustes selecionados na auditoria OFX (importar, excluir, editar, ajustar saldo)."""
    try:
        res = aplicar_ajustes_auditoria_ofx(
            db=db,
            tenant_id=current_user.tenant_id,
            conta_id=payload.conta_id,
            importar_faltantes=payload.importar_faltantes,
            excluir_ids=payload.excluir_ids,
            editar_itens=payload.editar_itens,
            ajuste_saldo=payload.ajuste_saldo,
        )
        return {"status": "ok", **res}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
