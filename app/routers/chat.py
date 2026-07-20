from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.api.deps import require_login
from app.models import Usuario, BalanceteAnalise, SessaoChatCFO, MensagemChatCFO, Cliente
from app.core import ia_service

router = APIRouter()

@router.post("/chat/cfo")
async def chat_cfo(
    request: Request,
    mensagem: str = "",
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_login)
):
    data = await request.json()
    mensagem = data.get("mensagem")
    if not mensagem:
        raise HTTPException(status_code=400, detail="Mensagem vazia")

    # Verifica se o usuario é cliente e qual cliente ele é (supondo que email do usuario == email do cliente ou o user.nivel == CLIENTE)
    # Por simplicidade da base, vamos buscar o cliente associado ao email
    cliente = db.query(Cliente).filter(
        Cliente.tenant_id == current_user.tenant_id,
        Cliente.email == current_user.email
    ).first()

    if not cliente:
        raise HTTPException(status_code=403, detail="Apenas clientes podem acessar o CFO Virtual.")
        
    # Verificar acesso societário (se aplicável ao chat)
    # Se magic_link estivesse no token seria ideal, mas para simplificar:
    acesso_negado = False
    if not cliente.email_societario or not current_user.email:
        acesso_negado = True
    else:
        emails_permitidos = [e.strip().lower() for e in cliente.email_societario.split(",")]
        if current_user.email.strip().lower() not in emails_permitidos:
            acesso_negado = True
            
    if acesso_negado:
        raise HTTPException(status_code=403, detail="Acesso restrito. Sem permissão de nível societário.")

    nome_cliente = cliente.cliente

    # Busca a sessão atual ou cria nova
    sessao = db.query(SessaoChatCFO).filter(
        SessaoChatCFO.tenant_id == current_user.tenant_id,
        SessaoChatCFO.cliente == nome_cliente,
        SessaoChatCFO.email_usuario == current_user.email
    ).first()

    if not sessao:
        sessao = SessaoChatCFO(
            tenant_id=current_user.tenant_id,
            cliente=nome_cliente,
            email_usuario=current_user.email
        )
        db.add(sessao)
        db.commit()

    # Busca os últimos dados do balancete para contexto
    ultimos_balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.tenant_id == current_user.tenant_id,
        BalanceteAnalise.cliente == nome_cliente,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.desc()).limit(3).all()

    contexto_dados = {}
    for b in ultimos_balancetes:
        contexto_dados[b.mes_ano] = {
            "Receita Bruta": float(b.receita_bruta),
            "EBITDA": float(b.ebitda) if b.ebitda else 0,
            "Lucro Liquido": float(b.lucro_liquido),
            "Ativo Total": float(b.ativo_circulante + b.ativo_nao_circulante),
            "Passivo Total": float(b.passivo_circulante + b.passivo_nao_circulante)
        }

    # Busca histórico do chat
    historico = db.query(MensagemChatCFO).filter(
        MensagemChatCFO.sessao_id == sessao.id
    ).order_by(MensagemChatCFO.criado_em.asc()).all()

    historico_dict = [{"role": h.role, "conteudo": h.conteudo} for h in historico]

    # Salva mensagem do user
    msg_user = MensagemChatCFO(
        tenant_id=current_user.tenant_id,
        sessao_id=sessao.id,
        role="user",
        conteudo=mensagem
    )
    db.add(msg_user)
    db.commit()

    # Chama IA
    resposta_ia = await ia_service.responder_cliente(mensagem, historico_dict, contexto_dados)

    # Salva resposta
    msg_model = MensagemChatCFO(
        tenant_id=current_user.tenant_id,
        sessao_id=sessao.id,
        role="model",
        conteudo=resposta_ia
    )
    db.add(msg_model)
    db.commit()

    return JSONResponse(content={"resposta": resposta_ia})
