from app.core.timezone import agora_br
from fastapi import APIRouter, Depends, Request, Form, Query, UploadFile, File, BackgroundTasks
from sqlalchemy import not_, or_
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import uuid
import re
import logging

logger = logging.getLogger(__name__)

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.storage_service import storage_service
from app.core.email_service import email_service

from app.core.timezone import agora_br, formatar_brasilia

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.filters["brasilia"] = formatar_brasilia

PAGE_SIZE = 25


@router.get("/protocolos", response_class=HTMLResponse)
async def list_protocolos_page(
    request: Request,
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    offset = (page - 1) * PAGE_SIZE
    total = db.query(models.Protocolo).count()
    results_prot = db.query(models.Protocolo, models.HistoricoTarefa.mes_ano).outerjoin(
        models.HistoricoTarefa,
        (models.HistoricoTarefa.tenant_id == models.Protocolo.tenant_id) &
        (models.HistoricoTarefa.protocolo == models.Protocolo.protocolo)
    ).order_by(models.Protocolo.data.desc()).offset(offset).limit(PAGE_SIZE).all()
    
    protocolos = []
    for p, ma in results_prot:
        p.mes_ano = ma
        protocolos.append(p)

    clientes = db.query(models.Cliente).filter(models.Cliente.status == "ATIVO").order_by(models.Cliente.cliente).all()
    total_pages = (total + PAGE_SIZE - 1) // PAGE_SIZE

    results_nao_lidos = db.query(models.Protocolo, models.HistoricoTarefa.mes_ano).outerjoin(
        models.HistoricoTarefa,
        (models.HistoricoTarefa.tenant_id == models.Protocolo.tenant_id) &
        (models.HistoricoTarefa.protocolo == models.Protocolo.protocolo)
    ).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.conf_recto == None,
        models.Protocolo.status_envio == 'ENVIADO',
        models.Protocolo.acao.ilike('%ENVIAR%'),
        or_(
            models.Protocolo.link_arquivo == None,
            not_(models.Protocolo.link_arquivo.startswith('SEM_ENVIO:'))
        )
    ).order_by(models.Protocolo.data.desc()).all()

    protocolos_nao_lidos = []
    for p, ma in results_nao_lidos:
        p.mes_ano = ma
        protocolos_nao_lidos.append(p)

    return templates.TemplateResponse(request, "protocolos.html", {
        "protocolos": protocolos,
        "protocolos_nao_lidos": protocolos_nao_lidos,
        "clientes": clientes,
        "page": page,
        "total_pages": total_pages,
        "total": total,
        "user": current_user
    })


@router.get("/protocolos/search", response_class=HTMLResponse)
async def search_protocolos(
    request: Request,
    q: str = "",
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    query = db.query(models.Protocolo, models.HistoricoTarefa.mes_ano).outerjoin(
        models.HistoricoTarefa,
        (models.HistoricoTarefa.tenant_id == models.Protocolo.tenant_id) &
        (models.HistoricoTarefa.protocolo == models.Protocolo.protocolo)
    ).filter(models.Protocolo.tenant_id == current_user.tenant_id)
    
    if q:
        termos = [t.strip() for t in q.split() if t.strip()]
        for termo in termos:
            search_term = f"%{termo}%"
            query = query.filter(
                models.Protocolo.protocolo.ilike(search_term) |
                models.Protocolo.cliente.ilike(search_term) |
                models.Protocolo.obrigacao.ilike(search_term) |
                models.HistoricoTarefa.departamento.ilike(search_term)
            )
            
    results = query.order_by(models.Protocolo.data.desc()).limit(100).all()
    protocolos = []
    for p, ma in results:
        p.mes_ano = ma
        protocolos.append(p)
    return templates.TemplateResponse(request, "partials/protocolos_list.html", {"protocolos": protocolos})


@router.post("/protocolos", response_class=HTMLResponse)
async def create_protocolo(
    request: Request,
    background_tasks: BackgroundTasks,
    cliente: str = Form(...),
    obrigacao: str = Form(...),
    email: str = Form(None),
    arquivo: UploadFile = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    prt_code = f"PRT-{agora_br().strftime('%Y%m%d%H%M%S')}"

    link = "Não anexado"
    if arquivo and arquivo.filename:
        link = await storage_service.upload_file(arquivo)

    db_cliente = db.query(models.Cliente).filter(
        models.Cliente.cliente == cliente,
        models.Cliente.tenant_id == current_user.tenant_id
    ).first()
    cliente_id = db_cliente.id if db_cliente else None

    db_obrigacao = db.query(models.Obrigacao).filter(
        models.Obrigacao.nome == obrigacao,
        models.Obrigacao.tenant_id == current_user.tenant_id
    ).first()
    obrigacao_id = db_obrigacao.id if db_obrigacao else None

    novo_protocolo = models.Protocolo(
        tenant_id=current_user.tenant_id,
        data=agora_br(),
        protocolo=prt_code,
        cliente=cliente,
        cliente_id=cliente_id,
        obrigacao=obrigacao,
        obrigacao_id=obrigacao_id,
        email=email,
        link_arquivo=link,
        status_envio="ENVIADO",
        responsavel=current_user.nome
    )
    db.add(novo_protocolo)

    historico = models.HistoricoTarefa(
        tenant_id=current_user.tenant_id,
        mes_ano=agora_br().strftime("%m/%Y"),
        cliente=cliente,
        cliente_id=cliente_id,
        obrigacao=obrigacao,
        obrigacao_id=obrigacao_id,
        status="ENTREGUE",
        protocolo=prt_code,
        acao="ENVIAR",
        responsavel=current_user.nome,
        id_controle=str(uuid.uuid4())
    )
    db.add(historico)
    db.commit()

    if email:
        corpo_html = f"""
        <div style="font-family: 'Inter', 'Roboto', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #f8fafc; padding: 20px;">
            <div style="background: #1C3051; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
                <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
                <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">ENVIO DE DOCUMENTOS</p>
            </div>
            <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
                <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Prezado(a) {cliente},</p>
                <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Informamos que o documento abaixo foi gerado e está disponível:</p>
                <table style="width: 100%; border-collapse: collapse; margin: 0 0 20px;">
                    <tr>
                        <td style="padding: 10px; background: #f1f5f9; border-radius: 8px 0 0 0; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Obrigação / Referência</td>
                        <td style="padding: 10px; background: #f1f5f9; border-radius: 0 8px 0 0; font-size: 14px; font-weight: bold; color: #1C3051;">{obrigacao}</td>
                    </tr>
                    <tr>
                        <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Protocolo</td>
                        <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #6366f1;">{prt_code}</td>
                    </tr>
                </table>
                <p style="text-align: center; margin: 30px 0;"><a href='{request.base_url}acesso/{prt_code}' style="display: inline-block; background-color: #6366f1; color: white; padding: 14px 28px; text-decoration: none; font-weight: bold; border-radius: 8px; text-transform: uppercase; font-size: 13px; letter-spacing: 0.5px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">Acessar no Portal do Cliente</a></p>
                <div style="margin-top: 30px; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 20px;">
                    <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Sistema Gestor de Tarefas - NCE (Núcleo de Consultoria Estratégica)</p>
                    <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">O link acima concede acesso seguro aos arquivos desta entrega.</p>
                </div>
            </div>
        </div>
        """
        await email_service.enviar_email(email, f"Novo Documento: {obrigacao}", corpo_html)

    results_prot = db.query(models.Protocolo, models.HistoricoTarefa.mes_ano).outerjoin(
        models.HistoricoTarefa,
        (models.HistoricoTarefa.tenant_id == models.Protocolo.tenant_id) &
        (models.HistoricoTarefa.protocolo == models.Protocolo.protocolo)
    ).order_by(models.Protocolo.data.desc()).limit(PAGE_SIZE).all()
    
    protocolos = []
    for p, ma in results_prot:
        p.mes_ano = ma
        protocolos.append(p)
    return templates.TemplateResponse(request, "partials/protocolos_table.html", {"protocolos": protocolos})

@router.post("/protocolos/{protocolo_id}/reenviar")
async def reenviar_protocolo(
    protocolo_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    protocolo = db.query(models.Protocolo).filter(
        models.Protocolo.id == protocolo_id,
        models.Protocolo.tenant_id == current_user.tenant_id
    ).first()
    
    if not protocolo or not protocolo.email:
        return JSONResponse(status_code=400, content={"detail": "E-mail ou dados do protocolo não encontrados."})
    
    if protocolo.acao and "ENVIAR" in protocolo.acao.upper():
        links = _extrair_links(protocolo.link_arquivo)
        if not links:
            return HTMLResponse(content='<span class="text-[9px] font-black uppercase text-red-600 bg-red-50 px-2 py-0.5 rounded-md border border-red-200"><i class="fa-solid fa-triangle-exclamation mr-1"></i>Bloqueado: Sem Arquivo</span>')
    
    corpo_html = f"""
    <div style="font-family: 'Inter', 'Roboto', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #f8fafc; padding: 20px;">
        <div style="background: #1C3051; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
            <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">REENVIO DE DOCUMENTOS</p>
        </div>
        <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Prezado(a) {protocolo.cliente},</p>
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Estamos reenviando o documento abaixo, que já se encontra disponível:</p>
            <table style="width: 100%; border-collapse: collapse; margin: 0 0 20px;">
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 8px 0 0 0; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Obrigação / Referência</td>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 0 8px 0 0; font-size: 14px; font-weight: bold; color: #1C3051;">{protocolo.obrigacao}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Protocolo Original</td>
                    <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #6366f1;">{protocolo.protocolo}</td>
                </tr>
            </table>
            <p style="text-align: center; margin: 30px 0;"><a href='{request.base_url}acesso/{protocolo.protocolo}' style="display: inline-block; background-color: #6366f1; color: white; padding: 14px 28px; text-decoration: none; font-weight: bold; border-radius: 8px; text-transform: uppercase; font-size: 13px; letter-spacing: 0.5px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">Acessar no Portal do Cliente</a></p>
            <div style="margin-top: 30px; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 20px;">
                <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Sistema Gestor de Tarefas - NCE (Núcleo de Consultoria Estratégica)</p>
                <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">O link acima concede acesso seguro aos arquivos desta entrega.</p>
            </div>
        </div>
    </div>
    """
    
    cliente = None
    if protocolo.cliente_id:
        cliente = db.query(models.Cliente).filter(models.Cliente.id == protocolo.cliente_id).first()
        
    ok_email = False
    ok_wpp = False
    
    canal = "EMAIL"
    if cliente:
        canal = cliente.canal_entrega or "EMAIL"
        
    if canal in ["EMAIL", "AMBOS"]:
        ok_email = await email_service.enviar_email(protocolo.email, f"[REENVIO] Documento: {protocolo.obrigacao}", corpo_html)
        
    if canal in ["WHATSAPP", "AMBOS"]:
        if cliente and cliente.telefone:
            try:
                from app.core.chatwoot_service import chatwoot_service
                from app.services.document_delivery_service import document_delivery_service
                
                body_params = [
                    cliente.cliente,
                    protocolo.obrigacao
                ]
                links_documentos = _extrair_links(protocolo.link_arquivo)
                deliv = await document_delivery_service.prepare_whatsapp_delivery(
                    links_documentos=links_documentos,
                    protocolo_codigo=protocolo.protocolo,
                    cliente_nome=cliente.cliente
                )
                
                ok_wpp = await chatwoot_service.send_template_notification(
                    name=cliente.cliente,
                    email=protocolo.email or "wpp_contato@cliente.local",
                    template_name=deliv["template_name"],
                    phone_number=cliente.telefone,
                    template_params=body_params,
                    button_params=[protocolo.protocolo],
                    document_url=deliv.get("document_url"),
                    document_filename=deliv.get("document_filename"),
                    agent_email=current_user.email
                )
            except Exception as e:
                logger.error(f"[REENVIO WPP ERRO] {e}")
        else:
            logger.warning(f"[REENVIO WPP AVISO] WhatsApp indisponível para cliente {protocolo.cliente}")
            
    if (canal == "EMAIL" and ok_email) or (canal == "WHATSAPP" and ok_wpp) or (canal == "AMBOS" and (ok_email or ok_wpp)):
        return HTMLResponse(content='<span class="text-[9px] font-black uppercase text-indigo-600 bg-indigo-50 px-2 py-0.5 rounded-md border border-indigo-200"><i class="fa-solid fa-paper-plane mr-1"></i>Reenviado</span>')
    return HTMLResponse(content='<span class="text-[9px] font-black uppercase text-red-600 bg-red-50 px-2 py-0.5 rounded-md border border-red-200"><i class="fa-solid fa-triangle-exclamation mr-1"></i>Falha no envio</span>')

@router.post("/protocolos/{protocolo_id}/baixa")
async def baixa_manual_protocolo(
    protocolo_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    protocolo = db.query(models.Protocolo).filter(
        models.Protocolo.id == protocolo_id,
        models.Protocolo.tenant_id == current_user.tenant_id
    ).first()
    
    if protocolo:
        log_msg = f"[BAIXA] Protocolo {protocolo.protocolo} ({protocolo.cliente}) marcado como lido por {current_user.nome}"
        protocolo.conf_recto = agora_br()
        db.commit()
        logger.info(log_msg)
    
    # Atualiza contagem
    pendentes_count = db.query(models.Protocolo).filter(
        models.Protocolo.conf_recto == None,
        models.Protocolo.tenant_id == current_user.tenant_id
    ).count()

    html_resposta = f"""
    <span id="badge-pendentes-count" hx-swap-oob="true" class="bg-orange-600 text-white text-[9px] font-black px-2 py-0.5 rounded-full shadow-sm">{pendentes_count}</span>
    """
    
    return HTMLResponse(content=html_resposta)


def _extrair_links(link_arquivo: str) -> list:
    """Extrai URLs limpas do campo link_arquivo, removendo metadados entre colchetes."""
    if not link_arquivo:
        return []
    # Remove tags de metadados [COMUNICADO: ...], [ARQUIVADO], etc.
    base_link = re.sub(r'\[.*?\]', '', link_arquivo).strip()
    # Separa múltiplos links por ' | '
    links = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
    return links


@router.get("/protocolos/{protocolo_id}/arquivo")
async def abrir_arquivo_protocolo(
    protocolo_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Abre o(s) arquivo(s) anexo(s) do protocolo. Redireciona para o link ou retorna lista."""
    protocolo = db.query(models.Protocolo).filter(
        models.Protocolo.id == protocolo_id,
        models.Protocolo.tenant_id == current_user.tenant_id
    ).first()
    
    if not protocolo:
        return JSONResponse(status_code=404, content={"detail": "Protocolo não encontrado"})
    
    links = _extrair_links(protocolo.link_arquivo)
    
    if not links:
        # Se não há links HTTP, retorna o conteúdo bruto como informação
        info = protocolo.link_arquivo or "Nenhum arquivo anexado"
        return JSONResponse(content={"tipo": "info", "conteudo": info})
    
    from app.core.storage_service import storage_service
    refreshed_links = [storage_service.refresh_signed_url(l) for l in links]
    
    if len(refreshed_links) == 1:
        # Retorna o link para o front abrir, evitando erro de CORS no fetch se fosse RedirectResponse
        return JSONResponse(content={"tipo": "unico", "link": refreshed_links[0]})
    
    # Múltiplos arquivos - retorna JSON para o front tratar
    return JSONResponse(content={"tipo": "multiplos", "links": refreshed_links})
