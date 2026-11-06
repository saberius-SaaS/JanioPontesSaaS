"""
Router: Dicionário da Triagem (IA)
Endpoints REST para listagem, inclusão e exclusão de palavras-chave por departamento,
com governança estrita de permissões por equipe.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import Dict, List, Optional
import uuid
import logging

from app.database import get_db
from app.services.central_atendimento.ai_triage_dictionary_service import (
    ai_triage_dictionary_service,
    DEPARTAMENTOS_VALIDOS
)
from .helpers import _obter_usuario_atual

logger = logging.getLogger(__name__)

router = APIRouter()


class TermoIn(BaseModel):
    departamento: str = Field(..., min_length=2, max_length=50)
    termo: str = Field(..., min_length=2, max_length=150)
    tipo: Optional[str] = "PALAVRA_CHAVE"


class TermoOut(BaseModel):
    id: str
    departamento: str
    termo: str
    tipo: str
    ativo: bool
    criado_por_nome: Optional[str] = None
    criado_em: Optional[str] = None


@router.get("/dicionario")
def listar_termos_dicionario(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Retorna os termos do dicionário categorizados por departamento,
    junto com a matriz de permissões de escrita do usuário autenticado.
    """
    user = _obter_usuario_atual(request, db)
    tenant_id = getattr(user, "tenant_id", None)
    termos_db = ai_triage_dictionary_service.listar_termos(db, tenant_id=tenant_id)

    # Agrupa por departamento
    por_departamento: Dict[str, List[dict]] = {dep: [] for dep in DEPARTAMENTOS_VALIDOS}
    for t in termos_db:
        dep_key = t.departamento.upper()
        if dep_key in por_departamento:
            por_departamento[dep_key].append({
                "id": str(t.id),
                "departamento": t.departamento,
                "termo": t.termo,
                "tipo": t.tipo,
                "ativo": t.ativo,
                "criado_por_nome": t.criado_por_nome or "Sistema",
                "criado_em": t.criado_em.strftime("%d/%m/%Y às %H:%M") if t.criado_em else ""
            })

    # Permissões do usuário logado
    permissoes_escrita = {}
    for dep in DEPARTAMENTOS_VALIDOS:
        permissoes_escrita[dep] = ai_triage_dictionary_service.validar_permissao_usuario(user, dep)

    return {
        "departamentos": por_departamento,
        "permissoes_escrita": permissoes_escrita,
        "usuario": {
            "nome": getattr(user, "nome", "Usuário"),
            "nivel": getattr(user, "nivel", "PADRAO"),
            "is_admin": getattr(user, "nivel", "") in ("ADMIN", "MASTER")
        }
    }


@router.post("/dicionario", status_code=201)
def adicionar_termo_dicionario(
    dados: TermoIn,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Adiciona um novo termo no vocabulário de um departamento.
    Garante bloqueio HTTP 403 se o usuário não pertencer à equipe respectiva.
    """
    user = _obter_usuario_atual(request, db)
    dep_norm = dados.departamento.strip().upper()

    if dep_norm not in DEPARTAMENTOS_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=f"Departamento inválido. As opções são: {', '.join(DEPARTAMENTOS_VALIDOS)}"
        )

    try:
        novo_termo = ai_triage_dictionary_service.adicionar_termo(
            db=db,
            departamento=dep_norm,
            termo=dados.termo,
            user=user,
            tipo=dados.tipo or "PALAVRA_CHAVE"
        )
        return {
            "sucesso": True,
            "termo": {
                "id": str(novo_termo.id),
                "departamento": novo_termo.departamento,
                "termo": novo_termo.termo,
                "tipo": novo_termo.tipo,
                "criado_por_nome": novo_termo.criado_por_nome or "Sistema",
                "criado_em": novo_termo.criado_em.strftime("%d/%m/%Y às %H:%M") if novo_termo.criado_em else ""
            }
        }
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"[AiTriageDictionary] Erro ao cadastrar termo: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao salvar termo no dicionário.")


@router.delete("/dicionario/{keyword_id}")
def remover_termo_dicionario(
    keyword_id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exclui um termo do dicionário após validar a permissão da equipe do usuário.
    """
    user = _obter_usuario_atual(request, db)
    try:
        kw_uuid = uuid.UUID(keyword_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de termo inválido.")

    try:
        removido = ai_triage_dictionary_service.remover_termo(
            db=db,
            keyword_id=kw_uuid,
            user=user
        )
        if not removido:
            raise HTTPException(status_code=404, detail="Termo não encontrado no dicionário.")
        return {"sucesso": True, "mensagem": "Termo removido com sucesso."}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[AiTriageDictionary] Erro ao remover termo: {e}")
        raise HTTPException(status_code=500, detail="Erro interno ao remover termo.")
