"""Router para importação segura (Dry-Run + Execução) de dados financeiros de 2026 do legado."""
from __future__ import annotations

from datetime import date
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import models
from app.api.deps import require_admin
from app.database import get_db
from app.services.financeiro.legado_importer import (
    importar_movimentacoes_legado,
    importar_titulos_legado,
)

router = APIRouter(prefix="/api/financeiro/gerencial/legado", tags=["Financeiro Legado"])


@router.post("/importar-titulos")
async def importar_titulos_sistema_legado(
    dry_run: bool = Form(default=True),
    data_corte: date = Form(default=date(2026, 1, 1)),
    empresa_filtro: Optional[str] = Form(default=None),
    arquivo: UploadFile = File(...),
    arquivo_fornecedores: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Pré-visualiza (dry_run=True) ou importa títulos 2026 (Pagar/Receber) do sistema legado."""
    conteudo = await arquivo.read()
    forn_bytes = await arquivo_fornecedores.read() if arquivo_fornecedores else None
    forn_name = arquivo_fornecedores.filename if arquivo_fornecedores else None
    try:
        res = importar_titulos_legado(
            db=db,
            tenant_id=current_user.tenant_id,
            conteudo_bytes=conteudo,
            filename=arquivo.filename or "titulos.csv",
            dry_run=dry_run,
            data_corte=data_corte,
            empresa_filtro=empresa_filtro,
            fornecedores_bytes=forn_bytes,
            fornecedores_filename=forn_name,
        )
        return {"status": "ok", **res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Falha ao processar arquivo legado: {exc}")


@router.post("/importar-movimentacoes")
async def importar_movimentacoes_sistema_legado(
    conta_bancaria_id: UUID = Form(...),
    dry_run: bool = Form(default=True),
    data_corte: date = Form(default=date(2026, 1, 1)),
    empresa_filtro: Optional[str] = Form(default=None),
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_admin),
):
    """Pré-visualiza (dry_run=True) ou importa movimentações 2026 do sistema legado."""
    conteudo = await arquivo.read()
    try:
        res = importar_movimentacoes_legado(
            db=db,
            tenant_id=current_user.tenant_id,
            conta_bancaria_id=conta_bancaria_id,
            conteudo_bytes=conteudo,
            filename=arquivo.filename or "movimentos.csv",
            criado_por=current_user.email,
            dry_run=dry_run,
            data_corte=data_corte,
            empresa_filtro=empresa_filtro,
        )
        return {"status": "ok", **res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Falha ao processar arquivo legado: {exc}")
