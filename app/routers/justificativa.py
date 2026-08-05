from fastapi import APIRouter, Depends, HTTPException, Form, UploadFile, File, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from typing import Optional, List
import logging

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.timezone import agora_br
from app.core.email_service import email_service
from app.core.storage_service import storage_service

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/justificativas", response_class=JSONResponse)
async def criar_justificativa(
    request: Request,
    id_controle_tarefa: str = Form(...),
    justificativa_texto: str = Form(...),
    arquivos: Optional[List[UploadFile]] = File(default=None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """
    Cria um novo ticket de justificativa para uma tarefa (atrasada), fazendo upload das evidências no GCS.
    """
    # Verifica se já existe um ticket pendente para este id_controle
    ticket_existente = db.query(models.TicketJustificativa).filter(
        models.TicketJustificativa.tenant_id == current_user.tenant_id,
        models.TicketJustificativa.id_controle_tarefa == id_controle_tarefa
    ).first()
    
    if ticket_existente:
        if ticket_existente.status == "PENDENTE":
            return JSONResponse(status_code=400, content={"success": False, "message": "Já existe uma justificativa pendente de avaliação para esta tarefa."})
        elif ticket_existente.status == "APROVADO":
            return JSONResponse(status_code=400, content={"success": False, "message": "A justificativa desta tarefa já foi aprovada anteriormente."})
        elif ticket_existente.status == "REJEITADO":
            # Permite reenvio: atualiza o ticket existente com nova justificativa
            ticket_existente.justificativa_texto = justificativa_texto
            ticket_existente.status = "PENDENTE"
            ticket_existente.motivo_decisao = None
            ticket_existente.avaliador_id = None
            ticket_existente.data_avaliacao = None
            
    # Tenta obter a tarefa ativa para associar o tarefa_id (chave estrangeira de tarefas.id)
    tarefa_ativa = db.query(models.Tarefa).filter(
        models.Tarefa.id_controle == id_controle_tarefa,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()
    
    tarefa = tarefa_ativa
    if not tarefa:
        # Se não estiver nas ativas, busca no histórico para fins de obter metadados (como cliente)
        tarefa = db.query(models.HistoricoTarefa).filter(
            models.HistoricoTarefa.id_controle == id_controle_tarefa,
            models.HistoricoTarefa.tenant_id == current_user.tenant_id
        ).first()
        
    cliente_nome = tarefa.cliente if tarefa else "Geral"
    tarefa_id = tarefa_ativa.id if tarefa_ativa else None
    
    # Processar uploads de arquivos se fornecidos
    form = await request.form()
    lista_arquivos = form.getlist("arquivos") if "arquivos" in form else (arquivos or [])
    
    links_gerados = []
    for arq in lista_arquivos:
        if hasattr(arq, "filename") and arq.filename:
            try:
                url = await storage_service.upload_file(arq, cliente_nome=cliente_nome)
                if url and not url.startswith("ERRO:"):
                    links_gerados.append(url)
                else:
                    logger.error(f"[GCS TICKET] Falha de upload: {url}")
            except Exception as e:
                logger.error(f"[GCS TICKET] Erro no upload: {str(e)}")
                    
    arquivos_evidencia = " | ".join(links_gerados) if links_gerados else None
    
    # Reenvio após rejeição: atualiza o ticket existente
    if ticket_existente and ticket_existente.status == "PENDENTE" and ticket_existente.motivo_decisao is None:
        ticket_existente.arquivos_evidencia = arquivos_evidencia
        ticket_existente.tarefa_id = tarefa_id
        db.commit()
        return {"success": True, "message": "Justificativa reenviada com sucesso e aguarda nova avaliação.", "ticket_id": str(ticket_existente.id)}
            
    novo_ticket = models.TicketJustificativa(
        tenant_id=current_user.tenant_id,
        id_controle_tarefa=id_controle_tarefa,
        tarefa_id=tarefa_id,
        solicitante_id=current_user.id,
        justificativa_texto=justificativa_texto,
        arquivos_evidencia=arquivos_evidencia
    )
    
    db.add(novo_ticket)
    db.commit()
    
    return {"success": True, "message": "Justificativa enviada com sucesso e aguarda avaliação.", "ticket_id": str(novo_ticket.id)}

@router.get("/justificativas/mensal")
async def listar_mensal_admin(
    mes_ano: str,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """
    Lista tarefas que tiveram entrega em atraso no período informado (mes_ano)
    e traz o status do ticket associado, se houver. (Apenas ADMIN)
    """
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
        
    query = db.query(models.TicketJustificativa).filter(
        models.TicketJustificativa.tenant_id == current_user.tenant_id
    )
    if status:
        query = query.filter(models.TicketJustificativa.status == status)
        
    tickets = query.all()
    
    data = []
    for t in tickets:
        # Localiza a tarefa ativa ou no histórico
        tarefa = db.query(models.HistoricoTarefa).filter(
            models.HistoricoTarefa.id_controle == t.id_controle_tarefa,
            models.HistoricoTarefa.tenant_id == current_user.tenant_id
        ).first()
        if not tarefa:
            tarefa = db.query(models.Tarefa).filter(
                models.Tarefa.id_controle == t.id_controle_tarefa,
                models.Tarefa.tenant_id == current_user.tenant_id
            ).first()
            
        # Filtro de competência opcional (mes_ano)
        if tarefa and mes_ano != "todos" and tarefa.mes_ano != mes_ano:
            continue
            
        solicitante = db.query(models.Usuario).filter(models.Usuario.id == t.solicitante_id).first()
        
        data.append({
            "id": str(t.id),
            "id_controle_tarefa": t.id_controle_tarefa,
            "status": t.status,
            "justificativa_texto": t.justificativa_texto,
            "arquivos_evidencia": t.arquivos_evidencia,
            "criado_em": t.criado_em.strftime('%d/%m/%Y %H:%M') if t.criado_em else '—',
            "solicitante_nome": solicitante.nome if solicitante else 'Desconhecido',
            "cliente": tarefa.cliente if tarefa else '—',
            "obrigacao": tarefa.obrigacao if tarefa else '—',
            "vencimento": tarefa.vencimento.strftime('%d/%m/%Y') if (tarefa and tarefa.vencimento) else '—'
        })
        
    return {"success": True, "data": data}

@router.post("/justificativas/{ticket_id}/avaliar", response_class=JSONResponse)
async def avaliar_justificativa(
    ticket_id: str,
    status: str = Form(...),
    motivo_decisao: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """
    Aprova ou rejeita uma justificativa.
    Se aprovada, isenta a tarefa de penalidade.
    """
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Acesso negado")
        
    ticket = db.query(models.TicketJustificativa).filter(
        models.TicketJustificativa.id == ticket_id,
        models.TicketJustificativa.tenant_id == current_user.tenant_id
    ).first()
    
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket não encontrado")
        
    status = status.upper()
    if status not in ["APROVADO", "REJEITADO"]:
        raise HTTPException(status_code=400, detail="Status inválido")
        
    ticket.status = status
    ticket.avaliador_id = current_user.id
    ticket.data_avaliacao = agora_br()
    ticket.motivo_decisao = motivo_decisao
    
    # Atualiza a tarefa correspondente
    if status == "APROVADO":
        tarefa_ativa = db.query(models.Tarefa).filter(
            models.Tarefa.id_controle == ticket.id_controle_tarefa,
            models.Tarefa.tenant_id == current_user.tenant_id
        ).first()
        if tarefa_ativa:
            tarefa_ativa.isento_penalidade = True
            
        tarefa_hist = db.query(models.HistoricoTarefa).filter(
            models.HistoricoTarefa.id_controle == ticket.id_controle_tarefa,
            models.HistoricoTarefa.tenant_id == current_user.tenant_id
        ).first()
        if tarefa_hist:
            tarefa_hist.isento_penalidade = True

    db.commit()
    
    # Enviar e-mail notificando o usuário
    try:
        solicitante = db.query(models.Usuario).filter(models.Usuario.id == ticket.solicitante_id).first()
        if solicitante and solicitante.email:
            assunto = f"[Justificativa {status}] Avaliação da Tarefa {ticket.id_controle_tarefa}"
            status_decorado = "APROVADA (Isenta de Penalidade)" if status == "APROVADO" else "REJEITADA"
            corpo_html = f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
                <h2 style="color: #1c3051;">Resultado da Avaliação de Justificativa</h2>
                <p>Olá, <strong>{solicitante.nome}</strong>,</p>
                <p>A sua justificativa para a entrega em atraso da tarefa <strong>{ticket.id_controle_tarefa}</strong> foi analisada.</p>
                <table style="width: 100%; border-collapse: collapse; margin: 20px 0;">
                    <tr style="background-color: #f8fafc;">
                        <td style="padding: 10px; font-weight: bold;">Status da Avaliação:</td>
                        <td style="padding: 10px; font-weight: bold; color: {'#10b981' if status == 'APROVADO' else '#ef4444'};">{status_decorado}</td>
                    </tr>
                    <tr>
                        <td style="padding: 10px; font-weight: bold;">Avaliado por:</td>
                        <td style="padding: 10px;">{current_user.nome}</td>
                    </tr>
                    <tr style="background-color: #f8fafc;">
                        <td style="padding: 10px; font-weight: bold;">Motivo da Decisão:</td>
                        <td style="padding: 10px;">{motivo_decisao or 'Sem observações adicionais.'}</td>
                    </tr>
                </table>
                <p style="font-size: 12px; color: #64748b; margin-top: 30px; border-top: 1px solid #e2e8f0; padding-top: 15px;">
                    Este é um e-mail automático enviado pelo Sistema Gestor de Tarefas.
                </p>
            </div>
            """
            await email_service.enviar_email(solicitante.email, assunto, corpo_html)
            logger.info(f"[NOTIFICACAO TICKET] E-mail de avaliação enviado para {solicitante.email}")
    except Exception as e:
        logger.error(f"[NOTIFICACAO TICKET ERRO] Falha ao enviar e-mail: {str(e)}")
    
    return {"success": True, "message": f"Justificativa {status.lower()} com sucesso."}
