from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.resposta_rapida import RespostaRapida
from .schemas import RespostaRapidaSchema
from .helpers import _obter_usuario_atual

router = APIRouter()


@router.get("/respostas-rapidas")
def listar_respostas_rapidas(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Lista todas as respostas rápidas registradas pelo usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        return {"status": "success", "respostas": []}

    respostas = db.query(RespostaRapida).filter(RespostaRapida.usuario_id == user.id).all()
    return {
        "status": "success",
        "respostas": [
            {
                "id": str(r.id),
                "atalho": r.atalho,
                "titulo": r.titulo,
                "conteudo": r.conteudo
            }
            for r in respostas
        ]
    }


@router.post("/respostas-rapidas")
def criar_resposta_rapida(
    payload: RespostaRapidaSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Cria uma nova resposta rápida para o usuário logado.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    atalho = payload.atalho.strip()
    if not atalho.startswith("/"):
        atalho = f"/{atalho}"

    nova_resposta = RespostaRapida(
        tenant_id=user.tenant_id,
        usuario_id=user.id,
        atalho=atalho,
        titulo=payload.titulo.strip(),
        conteudo=payload.conteudo.strip()
    )
    db.add(nova_resposta)
    db.commit()
    db.refresh(nova_resposta)

    return {
        "status": "success",
        "resposta": {
            "id": str(nova_resposta.id),
            "atalho": nova_resposta.atalho,
            "titulo": nova_resposta.titulo,
            "conteudo": nova_resposta.conteudo
        }
    }


@router.put("/respostas-rapidas/{id}")
def atualizar_resposta_rapida(
    id: str,
    payload: RespostaRapidaSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Atualiza uma resposta rápida existente do usuário.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    import uuid
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    resp_obj = db.query(RespostaRapida).filter(
        RespostaRapida.id == target_id,
        RespostaRapida.usuario_id == user.id
    ).first()

    if not resp_obj:
        raise HTTPException(status_code=404, detail="Resposta rápida não encontrada")

    atalho = payload.atalho.strip()
    if not atalho.startswith("/"):
        atalho = f"/{atalho}"

    resp_obj.atalho = atalho
    resp_obj.titulo = payload.titulo.strip()
    resp_obj.conteudo = payload.conteudo.strip()
    db.commit()

    return {"status": "success", "message": "Resposta rápida atualizada com sucesso"}


@router.delete("/respostas-rapidas/{id}")
def deletar_resposta_rapida(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exclui uma resposta rápida do usuário.
    """
    user = _obter_usuario_atual(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não autenticado")

    import uuid
    try:
        target_id = uuid.UUID(str(id))
    except Exception:
        target_id = id

    resp_obj = db.query(RespostaRapida).filter(
        RespostaRapida.id == target_id,
        RespostaRapida.usuario_id == user.id
    ).first()

    if not resp_obj:
        raise HTTPException(status_code=404, detail="Resposta rápida não encontrada")

    db.delete(resp_obj)
    db.commit()

    return {"status": "success", "message": "Resposta rápida excluída"}
