from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.api.deps import require_cliente_login
from app.models import BalanceteAnalise, SessaoChatCFO, MensagemChatCFO, Cliente
from app.core import ia_service

router = APIRouter()

@router.post("/chat/cfo")
async def chat_cfo(
    request: Request,
    db: Session = Depends(get_db),
    cliente_data: dict = Depends(require_cliente_login)
):
    data = await request.json()
    mensagem = data.get("mensagem")
    if not mensagem:
        raise HTTPException(status_code=400, detail="Mensagem vazia")

    tenant_id = cliente_data["tenant_id"]
    email_usuario = cliente_data.get("email_usuario", "")

    try:
        from sqlalchemy import text
        db.execute(text(f"SET LOCAL app.current_tenant = '{tenant_id}';"))
        db.execute(text("SET LOCAL app.bypass_rls = 'off';"))
    except Exception:
        pass

    cliente_id = cliente_data["cliente_id"]
    try:
        import uuid
        cliente_id_uuid = uuid.UUID(str(cliente_id))
    except Exception:
        cliente_id_uuid = cliente_id

    cliente = db.query(Cliente).filter(
        Cliente.id == cliente_id_uuid
    ).first()

    magic_link = cliente_data.get("magic_link", False)
    is_admin = cliente_data.get("is_admin", False)
    acesso_negado = False
    if not magic_link and not is_admin:
        if not cliente or not cliente.email_acesso_sensivel or not email_usuario:
            acesso_negado = True
        else:
            emails_permitidos = [e.strip().lower() for e in cliente.email_acesso_sensivel.split(",")]
            if email_usuario.strip().lower() not in emails_permitidos:
                acesso_negado = True

    if acesso_negado:
        raise HTTPException(status_code=403, detail="Acesso restrito. Sem permissão de acesso sensível.")

    # Busca a sessão atual ou cria nova
    sessao = db.query(SessaoChatCFO).filter(
        SessaoChatCFO.tenant_id == tenant_id,
        SessaoChatCFO.cliente_id == cliente_id_uuid,
        SessaoChatCFO.email_usuario == email_usuario
    ).first()

    if not sessao:
        sessao = SessaoChatCFO(
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            email_usuario=email_usuario
        )
        db.add(sessao)
        db.commit()

    # Busca os últimos dados do balancete para contexto
    ultimos_balancetes = db.query(BalanceteAnalise).filter(
        BalanceteAnalise.tenant_id == tenant_id,
        BalanceteAnalise.cliente_id == cliente_id,
        BalanceteAnalise.disponibilizado_cliente == True
    ).order_by(BalanceteAnalise.mes_ano.desc()).limit(12).all()

    contexto_dados = {}
    for b in ultimos_balancetes:
        contexto_dados[b.mes_ano] = {
            "Período": b.mes_ano,
            "Receita Bruta": float(b.receita_bruta),
            "Deduções e Impostos": float(b.deducoes_impostos),
            "Custos (CMV/CPV)": float(b.cmv),
            "Despesas Operacionais": float(b.despesas_operacionais),
            "Despesas de Pessoal": float(b.despesas_pessoal),
            "Depreciação e Amortização": float(b.depreciacao_amortizacao),
            "Resultado Financeiro": float(b.resultado_financeiro),
            "EBITDA": float(b.ebitda) if b.ebitda else 0,
            "Margem EBITDA": float(b.margem_ebitda) if b.margem_ebitda else 0,
            "Lucro Líquido": float(b.lucro_liquido),
            "Saldo em Caixa": float(b.saldo_caixa),
            "Ativo Circulante": float(b.ativo_circulante),
            "Ativo Não Circulante": float(b.ativo_nao_circulante),
            "Passivo Circulante": float(b.passivo_circulante),
            "Passivo Não Circulante": float(b.passivo_nao_circulante),
            "Patrimônio Líquido": float(b.patrimonio_liquido),
            "Liquidez Corrente": float(b.liquidez_corrente) if b.liquidez_corrente else 0,
        }

    # Busca histórico do chat
    historico = db.query(MensagemChatCFO).filter(
        MensagemChatCFO.sessao_id == sessao.id
    ).order_by(MensagemChatCFO.criado_em.asc()).all()

    historico_dict = [{"role": h.role, "conteudo": h.conteudo} for h in historico]

    # Salva mensagem do user
    msg_user = MensagemChatCFO(
        tenant_id=tenant_id,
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
        tenant_id=tenant_id,
        sessao_id=sessao.id,
        role="model",
        conteudo=resposta_ia
    )
    db.add(msg_model)
    db.commit()

    return JSONResponse(content={"resposta": resposta_ia})
