from app.core.timezone import agora_br
from fastapi import APIRouter, Depends, Request, Form, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import datetime
import uuid
import logging

from app import models
from app.database import get_db
from app.api.deps import require_login
from app.core.email_service import email_service
from app.core.storage_service import storage_service
from typing import List

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
logger = logging.getLogger(__name__)


def gerar_protocolo() -> str:
    """Gera um código de protocolo único no formato PRT-YYYYMMDD-XXXX."""
    agora = agora_br()
    return f"PRT-{agora.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


import json

def obter_email_cliente(db: Session, tenant_id: str, nome_cliente: str, departamento: str = None, obrigacao: str = None, cliente_id = None) -> str:
    """Busca o email do cliente com roteamento por departamento e regras de exceção."""
    cliente = None
    if cliente_id:
        cliente = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == tenant_id,
            models.Cliente.id == cliente_id
        ).first()
        
    if not cliente:
        cliente = db.query(models.Cliente).filter(
            models.Cliente.tenant_id == tenant_id,
            models.Cliente.cliente == nome_cliente
        ).first()
        
    if not cliente:
        return ""
    
    # Regra de Exceção por Tarefa (Roteamento Customizado)
    if obrigacao and getattr(cliente, "regras_roteamento", None):
        try:
            regras = json.loads(cliente.regras_roteamento)
            if obrigacao in regras and regras[obrigacao].strip():
                return regras[obrigacao].strip()
        except Exception as e:
            logger.error(f"Erro ao parsear regras de roteamento do cliente {nome_cliente}: {e}")
    
    # Roteamento por departamento (emails específicos por setor)
    if departamento:
        dep_upper = departamento.upper()
        if dep_upper == "FISCAL" and cliente.email_fiscal:
            return cliente.email_fiscal
        elif dep_upper == "CONTABIL" and cliente.email_contabil:
            return cliente.email_contabil
        elif dep_upper == "PESSOAL" and cliente.email_pessoal:
            return cliente.email_pessoal
        elif dep_upper == "SOCIETARIO" and cliente.email_societario:
            return cliente.email_societario
    
    # Fallback: email principal
    return cliente.email or ""


def registrar_protocolo(db: Session, tenant_id: str, tarefa, protocolo: str, 
                        email_destino: str, link_arquivo: str, responsavel: str,
                        status_envio: str = "ENVIADO", baixa_automatica: bool = False) -> models.Protocolo:
    """Registra o protocolo de entrega no banco."""
    prot = models.Protocolo(
        tenant_id=tenant_id,
        data=agora_br(),
        cliente=tarefa.cliente,
        cliente_id=tarefa.cliente_id,
        protocolo=protocolo,
        id_tarefa=tarefa.id_controle,
        obrigacao=tarefa.obrigacao,
        email=email_destino,
        responsavel=responsavel,
        link_arquivo=link_arquivo,
        status_envio=status_envio,
        vcto_legal=tarefa.vencimento_legal,
        acao=tarefa.acao,
        conf_recto=agora_br() if baixa_automatica else None
    )
    db.add(prot)
    return prot


async def enviar_notificacao_entrega(tarefa, protocolo: str, email_destino: str, 
                                      responsavel_nome: str, justificativa: str = None,
                                      links_documentos: list = None,
                                      cliente_tem_portal: bool = False,
                                      reply_to: str = None):
    """Envia email de notificação ao cliente sobre entrega concluída."""
    assunto = f"[Protocolo {protocolo}] {tarefa.obrigacao} - {tarefa.cliente}"
    
    corpo = f"""
    <div style="font-family: 'Inter', 'Roboto', Arial, sans-serif; max-width: 600px; margin: 0 auto; background: #f8fafc; padding: 20px;">
        <div style="background: #1C3051; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
            <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">Notificação de Entrega</p>
        </div>
        <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Prezado(a) {tarefa.cliente},</p>
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Informamos que a obrigação abaixo foi processada com sucesso:</p>
            <table style="width: 100%; border-collapse: collapse; margin: 0 0 20px;">
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 8px 0 0 0; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Cliente</td>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 0 8px 0 0; font-size: 14px; font-weight: bold; color: #1C3051;">{tarefa.cliente}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Obrigação</td>
                    <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #1C3051;">{tarefa.obrigacao}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Competência</td>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 14px; color: #334155;">{tarefa.mes_ano}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Protocolo</td>
                    <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #6366f1;">{protocolo}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Vencimento Legal</td>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 14px; color: #334155;">{tarefa.vencimento_legal.strftime('%d/%m/%Y') if tarefa.vencimento_legal else '—'}</td>
                </tr>
            </table>
    """
    
    # Botão de acesso único via Portal do Cliente (Link Mágico)
    if links_documentos:
        magic_link = f"https://app.janiopontes.com.br/acesso/{protocolo}"
        corpo += f"""
        <div style="text-align: center; margin: 25px 0;">
            <p style="margin: 8px 0;"><a href="{magic_link}" style="display: inline-block; background-color: #6366f1; color: white; padding: 14px 28px; text-decoration: none; font-weight: bold; border-radius: 8px; text-transform: uppercase; font-size: 13px; letter-spacing: 0.5px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">Acessar no Portal do Cliente</a></p>
            <p style="color: #64748b; font-size: 11px; margin-top: 12px;">O link acima concede acesso seguro aos arquivos desta entrega.</p>
        </div>
        """

    if cliente_tem_portal:
        corpo += f"""
        <div style="background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
            <p style="margin: 0 0 10px; font-size: 15px; font-weight: bold; color: #1C3051;">Seu Portal do Cliente está Ativo!</p>
            <p style="margin: 0 0 20px; font-size: 13px; color: #475569;">Acesse para ver todo o seu histórico de documentos, impostos e guias.</p>
            <a href="https://app.janiopontes.com.br/portal/login" style="display: inline-block; background-color: #1C3051; color: #ffffff; padding: 12px 24px; text-decoration: none; font-weight: bold; border-radius: 6px; font-size: 13px; letter-spacing: 0.5px;">Acessar Portal</a>
            <p style="margin: 20px 0 0; font-size: 12px; color: #64748b;"><strong>Usuário (E-mail):</strong> {email_destino} <br><strong>Chave:</strong> A mesma chave secreta já gerada e enviada anteriormente.</p>
        </div>
        """

    if justificativa:
        corpo += f"""
            <div style="background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 15px; margin: 0 0 20px;">
                <p style="margin: 0; font-size: 12px; font-weight: bold; color: #92400e; text-transform: uppercase;">Observação</p>
                <p style="margin: 8px 0 0; font-size: 13px; color: #78350f;">{justificativa}</p>
            </div>
        """
    
    corpo += f"""
            <div style="margin-top: 30px; text-align: center; border-top: 1px solid #e2e8f0; padding-top: 20px;">
                <p style="color: #64748b; font-size: 12px; margin: 0; font-weight: bold;">Sistema Gestor de Tarefas - NCE (Núcleo de Consultoria Estratégica)</p>
                <p style="color: #94a3b8; font-size: 10px; margin: 5px 0 0;">Monitoramento legal de abertura de mensagem.</p>
                <p style="color: #cbd5e1; font-size: 9px; margin: 15px 0 0;">Processado por {responsavel_nome} — {agora_br().strftime('%d/%m/%Y %H:%M')}</p>
            </div>
        </div>
    </div>
    """
    
    await email_service.enviar_email(email_destino, assunto, corpo, reply_to=reply_to)


async def notificar_cliente_canal(db: Session, tenant_id: str, tarefa, protocolo: str, email_destino: str,
                                 responsavel_nome: str, justificativa: str = None,
                                 links_documentos: list = None, agent_email: str = None):
    """Envia notificação ao cliente conforme o canal de entrega escolhido (EMAIL, WHATSAPP, AMBOS)."""
    cliente_obj = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == tenant_id,
        models.Cliente.id == tarefa.cliente_id
    ).first()
    
    canal = "EMAIL"
    telefone = None
    tem_portal = False
    cliente_nome = tarefa.cliente
    
    if cliente_obj:
        canal = (cliente_obj.canal_entrega or "EMAIL").upper().strip()
        telefone = cliente_obj.telefone
        cliente_nome = cliente_obj.cliente
        if getattr(cliente_obj, "chaves_acesso", None) and email_destino:
            try:
                chaves = json.loads(cliente_obj.chaves_acesso)
                if email_destino.lower() in chaves:
                    tem_portal = True
            except Exception:
                pass
    else:
        logger.warning(f"[NOTIFICACAO DEBUG] cliente_obj NÃO encontrado para cliente_id={tarefa.cliente_id}. Fallback para EMAIL.")

    logger.warning(f"[NOTIFICACAO DEBUG] canal={canal} | cliente_id={tarefa.cliente_id} | telefone={telefone} | cliente={cliente_nome}")

    # 1. Enviar por E-mail (se canal for EMAIL ou AMBOS)
    if canal in ["EMAIL", "AMBOS"]:
        try:
            if email_destino:
                await enviar_notificacao_entrega(
                    tarefa, protocolo, email_destino, 
                    responsavel_nome,
                    justificativa=justificativa,
                    links_documentos=links_documentos,
                    cliente_tem_portal=tem_portal,
                    reply_to=agent_email
                )
                logger.warning(f"[NOTIFICACAO] E-mail enviado com sucesso para {email_destino}")
        except Exception as e:
            logger.warning(f"[NOTIFICACAO ERRO] Falha ao enviar e-mail para {email_destino}: {e}")

    # 2. Enviar por WhatsApp (se canal for WHATSAPP ou AMBOS)
    if canal in ["WHATSAPP", "AMBOS"]:
        if telefone:
            try:
                from app.core.chatwoot_service import chatwoot_service
                from app.services.document_delivery_service import document_delivery_service
                
                body_params = [cliente_nome, tarefa.obrigacao]
                deliv = await document_delivery_service.prepare_whatsapp_delivery(
                    links_documentos=links_documentos, protocolo_codigo=protocolo, cliente_nome=cliente_nome
                )
                logger.warning(f"[NOTIFICACAO WPP] Enviando '{deliv['template_name']}' para {telefone} | anexo={deliv.get('document_url')}")
                
                sucesso = await chatwoot_service.send_template_notification(
                    name=cliente_nome,
                    email=email_destino or "wpp_contato@cliente.local",
                    template_name=deliv["template_name"],
                    phone_number=telefone,
                    template_params=body_params,
                    button_params=[protocolo],
                    document_url=deliv.get("document_url"),
                    document_filename=deliv.get("document_filename"),
                    agent_email=agent_email
                )
                if sucesso:
                    logger.warning(f"[NOTIFICACAO] WhatsApp enviado com sucesso para {telefone}")
                else:
                    logger.warning(f"[NOTIFICACAO ERRO] Falha ao enviar WhatsApp para {telefone} — retorno=False")
            except Exception as e:
                logger.warning(f"[NOTIFICACAO ERRO] Erro ao enviar notificação WhatsApp: {e}")
        else:
            logger.warning(f"[NOTIFICACAO AVISO] Canal configurado como WhatsApp/Ambos para '{cliente_nome}', mas telefone está ausente.")



def processar_workflow(db: Session, tarefa: models.Tarefa):
    """Verifica se a tarefa concluída é gatilho de um workflow e cria a próxima fase."""
    regras_wf = db.query(models.Workflow).filter(
        models.Workflow.tenant_id == tarefa.tenant_id,
        models.Workflow.fase_atual_id == tarefa.obrigacao_id
    ).all()
    
    for wf in regras_wf:
        novo_vcto = datetime.date.today() + datetime.timedelta(days=wf.dias or 0)
        
        obrigacao_id = wf.proxima_fase_id
        if not obrigacao_id:
            ob_db = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == tarefa.tenant_id,
                models.Obrigacao.nome == wf.proxima_fase
            ).first()
            if ob_db:
                obrigacao_id = ob_db.id
            else:
                ob_db = models.Obrigacao(
                    tenant_id=tarefa.tenant_id,
                    nome=wf.proxima_fase,
                    departamento=wf.departamento or tarefa.departamento,
                    status="ATIVO"
                )
                db.add(ob_db)
                db.flush()
                obrigacao_id = ob_db.id

        nova_tarefa = models.Tarefa(
            tenant_id=tarefa.tenant_id,
            mes_ano=tarefa.mes_ano,
            cliente_id=tarefa.cliente_id,
            obrigacao_id=obrigacao_id,
            vencimento=novo_vcto,
            departamento=wf.departamento or tarefa.departamento,
            status="PENDENTE",
            acao=wf.acao or "ENVIAR",
            responsavel=wf.responsavel_padrao or tarefa.responsavel,
            id_controle=f"WF-{uuid.uuid4().hex[:8]}",
            nivel=tarefa.nivel
        )
        db.add(nova_tarefa)
        logger.info(f"[WORKFLOW] Nova tarefa gerada automaticamente: {nova_tarefa.obrigacao} ({nova_tarefa.cliente})")


# ==================== ENDPOINTS ====================

@router.get("/tarefas/simular-roteamento", response_class=JSONResponse)
async def simular_roteamento(
    request: Request,
    cliente: str = "",
    departamento: str = "",
    obrigacao: str = "",
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Simula o roteamento de email sem enviar nada. Retorna o email que seria usado."""
    if not cliente:
        return JSONResponse(content={"erro": "Informe o nome do cliente."})
    
    obj = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.cliente == cliente
    ).first()
    if not obj:
        return JSONResponse(content={"erro": f"Cliente '{cliente}' não encontrado."})
    
    origem = "geral"
    email_resolvido = obj.email or ""
    
    # 1. Regra customizada
    if obrigacao and getattr(obj, "regras_roteamento", None):
        try:
            regras = json.loads(obj.regras_roteamento)
            if obrigacao in regras and regras[obrigacao].strip():
                email_resolvido = regras[obrigacao].strip()
                origem = "regra_customizada"
        except Exception:
            pass
    
    # 2. Departamental (só se não achou customizada)
    if origem == "geral" and departamento:
        dep_upper = departamento.upper()
        mapa = {
            "FISCAL": obj.email_fiscal,
            "CONTABIL": obj.email_contabil,
            "PESSOAL": obj.email_pessoal,
            "SOCIETARIO": obj.email_societario,
        }
        if dep_upper in mapa and mapa[dep_upper]:
            email_resolvido = mapa[dep_upper]
            origem = "departamental"
    
    return JSONResponse(content={
        "cliente": cliente,
        "obrigacao": obrigacao or "(nenhuma)",
        "departamento": departamento or "(nenhum)",
        "email_destino": email_resolvido or "(vazio)",
        "origem": origem,
        "regras_cadastradas": obj.regras_roteamento or "{}"
    })

@router.get("/revisoes", response_class=HTMLResponse)
async def list_revisoes(request: Request, db: Session = Depends(get_db), current_user: models.Usuario = Depends(require_login)):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        return RedirectResponse(url="/", status_code=303)
        
    import re
    revisoes_query = db.query(models.Tarefa, models.Protocolo.link_arquivo).outerjoin(
        models.Protocolo,
        (models.Protocolo.tenant_id == models.Tarefa.tenant_id) &
        (models.Protocolo.protocolo == models.Tarefa.protocolo)
    ).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).order_by(models.Tarefa.vencimento.asc()).all()
    
    revisoes = []
    for t, link in revisoes_query:
        link = link or ""
        # Extrair observações/justificativas entre colchetes
        obs_match = re.search(r'\[(.*?)\]', link)
        t.justificativa = obs_match.group(1) if obs_match else ""
        
        # Extrair URLs
        base_link = re.sub(r'\[.*?\]', '', link).strip()
        import urllib.parse
        t.arquivos_anexos = [f"/solicitacoes/download?url={urllib.parse.quote(l.strip())}" for l in base_link.split(' | ') if l.strip().startswith('http')]
        
        revisoes.append(t)
        
    # Buscar as últimas 30 tarefas validadas (Aprovadas ou Rejeitadas)
    validadas_raw = db.query(
        models.Protocolo,
        models.RegraObrigacao.revisao,
        models.Tarefa.mes_ano.label('t_mes_ano'),
        models.HistoricoTarefa.mes_ano.label('h_mes_ano'),
        models.Tarefa.notas_validacao.label('t_notas'),
        models.HistoricoTarefa.notas_validacao.label('h_notas')
    ).outerjoin(
        models.RegraObrigacao,
        (models.RegraObrigacao.tenant_id == models.Protocolo.tenant_id) &
        (models.RegraObrigacao.obrigacao == models.Protocolo.obrigacao)
    ).outerjoin(
        models.Tarefa,
        models.Tarefa.id_controle == models.Protocolo.id_tarefa
    ).outerjoin(
        models.HistoricoTarefa,
        models.HistoricoTarefa.id_controle == models.Protocolo.id_tarefa
    ).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.revisao == 'S',
        models.Protocolo.status_envio.in_(['ENVIADO', 'REJEITADO'])
    ).order_by(models.Protocolo.data.desc()).limit(30).all()

    validadas = []
    for p, rev, t_mes, h_mes, t_notas, h_notas in validadas_raw:
        link = p.link_arquivo or ""
        obs_match = re.search(r'\[(.*?)\]', link)
        p.justificativa = obs_match.group(1) if obs_match else ""
        base_link = re.sub(r'\[.*?\]', '', link).strip()
        import urllib.parse
        p.arquivos_anexos = [f"/solicitacoes/download?url={urllib.parse.quote(l.strip())}" for l in base_link.split(' | ') if l.strip().startswith('http')]
        p.mes_ano_ref = t_mes or h_mes or "N/A"
        p.notas_html = h_notas or t_notas or ""
        
        if p.status_envio == 'ENVIADO':
            p.resultado_validacao = 'APROVADA'
        elif p.status_envio == 'REJEITADO':
            p.resultado_validacao = 'REJEITADA'
        else:
            p.resultado_validacao = p.status_envio
            
        validadas.append(p)

    
    return templates.TemplateResponse(request=request, name="revisoes.html", context={
        "request": request,
        "user": current_user,
        "revisoes": revisoes,
        "validadas": validadas,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", "")
    })

@router.get("/tarefas", response_class=HTMLResponse)
async def list_tarefas(request: Request, db: Session = Depends(get_db), current_user: models.Usuario = Depends(require_login)):
    from sqlalchemy import or_

    query = db.query(models.Tarefa).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.in_(['PENDENTE', 'ATRASADO'])
    )

    # Filtrar por equipe/usuário se não for ADMIN/MASTER
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        from sqlalchemy import or_
        nomes_equipes = [eq.equipe.nome for eq in current_user.equipes]
        deptos_equipes = [eq.equipe.departamento for eq in current_user.equipes if eq.equipe.departamento]
        
        filtros_resp = [current_user.nome, current_user.email] + nomes_equipes
        filtros_resp = [f for f in filtros_resp if f]
        
        condicoes = []
        if filtros_resp:
            condicoes.append(or_(*[models.Tarefa.responsavel.ilike(f"%{f}%") for f in filtros_resp]))
        
        # Também permite ver se a tarefa está no mesmo departamento das equipes do usuário
        if deptos_equipes:
            condicoes.append(models.Tarefa.departamento.in_(deptos_equipes))
            
        if condicoes:
            query = query.filter(or_(*condicoes))
        else:
            query = query.filter(models.Tarefa.responsavel == None)  # sem filtro = sem resultado

    tarefas_raw = query.order_by(models.Tarefa.vencimento.asc()).limit(400).all()
    
    # Mapear obrigações que exigem revisão e comprovante para evitar duplicação por JOIN 1:N
    regras_db = db.query(
        models.RegraObrigacao.obrigacao_id, 
        models.RegraObrigacao.revisao, 
        models.RegraObrigacao.exige_comprovante
    ).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).all()
    revisao_map = {r[0]: str(r[1]).strip().upper() for r in regras_db if r[0] and r[1]}
    comprovante_map = {r[0]: bool(r[2]) for r in regras_db if r[0]}
    
    tarefas = []
    for t in tarefas_raw:
        rev = revisao_map.get(t.obrigacao_id)
        t.precisa_revisao_flag = 'S' if rev == 'S' else 'N'
        t.exige_comprovante_flag = 'S' if comprovante_map.get(t.obrigacao_id) else 'N'
        tarefas.append(t)
    
    clientes = db.query(models.Cliente).filter(models.Cliente.tenant_id == current_user.tenant_id, models.Cliente.status == 'ATIVO').order_by(models.Cliente.cliente).all()
    usuarios = db.query(models.Usuario).filter(models.Usuario.tenant_id == current_user.tenant_id, models.Usuario.ativo == True).all()
    equipes = db.query(models.Equipe).filter(models.Equipe.tenant_id == current_user.tenant_id).order_by(models.Equipe.nome).all()
    
    # Tipos de tarefas avulsas (tabela dedicada)
    tipos_raw = db.query(models.TipoTarefaAvulsa).filter(
        models.TipoTarefaAvulsa.tenant_id == current_user.tenant_id,
        models.TipoTarefaAvulsa.status == 'ATIVO'
    ).order_by(models.TipoTarefaAvulsa.nome).all()
    tipos_avulsa = [t.nome for t in tipos_raw]
    
    # Departamentos disponíveis
    deptos_raw = db.query(models.RegraObrigacao.departamento).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.departamento != None
    ).distinct().all()
    departamentos = sorted(set(d[0] for d in deptos_raw if d[0]))
    
    return templates.TemplateResponse(request=request, name="tarefas.html", context={
        "request": request,
        "user": current_user,
        "tarefas": tarefas,
        "clientes": clientes,
        "usuarios": usuarios,
        "equipes": equipes,
        "tipos_avulsa": tipos_avulsa,
        "departamentos": departamentos,
        "chatwoot_token": getattr(request.state, "chatwoot_token", ""),
        "chatwoot_base_url": getattr(request.state, "chatwoot_base_url", "")
    })


@router.get("/tarefas/pesquisa", response_class=HTMLResponse)
async def pesquisa_tarefas(request: Request, q: str = "", db: Session = Depends(get_db), current_user: models.Usuario = Depends(require_login)):
    from sqlalchemy import or_
    
    query = db.query(models.Tarefa).outerjoin(
        models.Cliente,
        (models.Cliente.tenant_id == models.Tarefa.tenant_id) &
        (models.Cliente.id == models.Tarefa.cliente_id)
    ).outerjoin(
        models.Obrigacao,
        (models.Obrigacao.tenant_id == models.Tarefa.tenant_id) &
        (models.Obrigacao.id == models.Tarefa.obrigacao_id)
    ).filter(
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status.in_(['PENDENTE', 'ATRASADO'])
    )
    
    if q:
        termos = [t.strip() for t in q.split() if t.strip()]
        for termo in termos:
            search_term = f"%{termo}%"
            query = query.filter(or_(
                models.Cliente.cliente.ilike(search_term),
                models.Obrigacao.nome.ilike(search_term),
                models.Tarefa.responsavel.ilike(search_term),
                models.Tarefa.departamento.ilike(search_term),
                models.Tarefa.mes_ano.ilike(search_term)
            ))
        
    # Filtrar por equipe/usuário se não for ADMIN/MASTER
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        from sqlalchemy import or_
        nomes_equipes = [eq.equipe.nome for eq in current_user.equipes]
        filtros_resp = [current_user.nome, current_user.email] + nomes_equipes
        filtros_resp = [f for f in filtros_resp if f]
        if filtros_resp:
            query = query.filter(or_(*[models.Tarefa.responsavel.ilike(f"%{f}%") for f in filtros_resp]))
        else:
            query = query.filter(models.Tarefa.responsavel == None)  # sem filtro = sem resultado

    tarefas_raw = query.order_by(models.Tarefa.vencimento.asc()).limit(100).all()
    
    regras_db = db.query(
        models.RegraObrigacao.obrigacao_id, 
        models.RegraObrigacao.revisao,
        models.RegraObrigacao.exige_comprovante
    ).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.status == 'ATIVO'
    ).all()
    revisao_map = {r[0]: str(r[1]).strip().upper() for r in regras_db if r[0] and r[1]}
    comprovante_map = {r[0]: bool(r[2]) for r in regras_db if r[0]}

    tarefas = []
    for t in tarefas_raw:
        rev = revisao_map.get(t.obrigacao_id)
        t.precisa_revisao_flag = 'S' if rev == 'S' else 'N'
        t.exige_comprovante_flag = 'S' if comprovante_map.get(t.obrigacao_id) else 'N'
        tarefas.append(t)
        
    return templates.TemplateResponse(request=request, name="partials/tarefas_list.html", context={
        "request": request,
        "tarefas": tarefas,
        "user": current_user
    })


@router.post("/tarefas", response_class=HTMLResponse)
async def create_tarefa_avulsa(
    request: Request,
    cliente: str = Form(...),
    obrigacao: str = Form(...),
    vencimento: str = Form(...),
    departamento: str = Form("AVULSA"),
    responsavel: str = Form(...),
    complemento: str = Form(""),
    acao: str = Form("ENVIAR"),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if complemento:
        obrigacao_final = f"{obrigacao} - {complemento}"
    else:
        obrigacao_final = obrigacao

    cliente_db = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == current_user.tenant_id,
        models.Cliente.cliente == cliente
    ).first()
    if not cliente_db:
        raise HTTPException(status_code=400, detail="Cliente não encontrado")
    cliente_id = cliente_db.id

    obrigacao_db = db.query(models.Obrigacao).filter(
        models.Obrigacao.tenant_id == current_user.tenant_id,
        models.Obrigacao.nome == obrigacao_final
    ).first()
    if not obrigacao_db:
        obrigacao_db = db.query(models.Obrigacao).filter(
            models.Obrigacao.tenant_id == current_user.tenant_id,
            models.Obrigacao.nome.like(f"{obrigacao_final}%")
        ).first()
    if not obrigacao_db:
        obrigacao_db = models.Obrigacao(
            tenant_id=current_user.tenant_id,
            nome=obrigacao_final,
            departamento=departamento,
            status="ATIVO"
        )
        db.add(obrigacao_db)
        db.flush()

    obrigacao_id = obrigacao_db.id

    nova_tarefa = models.Tarefa(
        tenant_id=current_user.tenant_id,
        mes_ano=datetime.datetime.strptime(vencimento, '%Y-%m-%d').strftime('%m/%Y'),
        cliente_id=cliente_id,
        obrigacao_id=obrigacao_id,
        vencimento=datetime.datetime.strptime(vencimento, '%Y-%m-%d').date(),
        departamento=departamento,
        status="PENDENTE",
        acao=acao,
        responsavel=responsavel,
        id_controle=f"AVULSA-{uuid.uuid4().hex[:8]}",
        nivel=1
    )
    db.add(nova_tarefa)
    try:
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"[TAREFA_AVULSA] Erro ao gravar tarefa avulsa no banco: {e}")
        return RedirectResponse(url="/tarefas?erro=1", status_code=303)
    return RedirectResponse(url="/tarefas?sucesso=1", status_code=303)


@router.post("/tarefas/{tarefa_id}/baixa-admin", response_class=JSONResponse)
async def baixa_admin(
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Baixa administrativa — ADMIN/MASTER finaliza tarefa sem qualquer ação adicional."""
    if current_user.nivel not in ('ADMIN', 'MASTER'):
        raise HTTPException(status_code=403, detail="Ação restrita a administradores.")

    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()

    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    protocolo = gerar_protocolo()
    tarefa.status = 'ENTREGUE'
    tarefa.protocolo = protocolo

    registrar_protocolo(
        db, current_user.tenant_id, tarefa, protocolo,
        email_destino="",
        link_arquivo="[BAIXA_ADMIN]",
        responsavel=current_user.nome,
        status_envio="ENVIADO",
        baixa_automatica=True
    )

    historico = models.HistoricoTarefa(
        tenant_id=current_user.tenant_id,
        mes_ano=tarefa.mes_ano,
        cliente=tarefa.cliente,
        cliente_id=tarefa.cliente_id,
        obrigacao=tarefa.obrigacao,
        obrigacao_id=tarefa.obrigacao_id,
        vencimento=tarefa.vencimento,
        departamento=tarefa.departamento,
        status="ENTREGUE",
        protocolo=protocolo,
        acao="BAIXA_ADMIN",
        responsavel=current_user.nome,
        id_controle=tarefa.id_controle,
        vencimento_legal=tarefa.vencimento_legal
    )
    db.add(historico)

    processar_workflow(db, tarefa)
    db.commit()

    logger.warning(f"[BAIXA_ADMIN] {tarefa.obrigacao} ({tarefa.cliente}) por {current_user.nome} | Proto: {protocolo}")

    return JSONResponse(content={
        "success": True,
        "message": "Baixa administrativa registrada.",
        "protocolo": protocolo
    })

@router.post("/tarefas/{tarefa_id}/finalizar", response_class=JSONResponse)
async def finalizar_tarefa(
    request: Request,
    tarefa_id: str,
    arquivos: List[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    """Motor de Ação principal — processa a finalização da tarefa conforme tipo de ação."""
    form = await request.form()
    justificativa = form.get("justificativa", "")
    mensagem_comunicar = form.get("mensagem_comunicar", "")
    
    # Tratamento para arquivos caso venham pelo form
    # O FastAPI costuma popular `arquivos` direto pelo parâmetro, mas às vezes o formulário é lido por request.form()
    # Vamos garantir a extração dos arquivos:
    lista_arquivos = form.getlist("arquivos") if "arquivos" in form else (arquivos or [])
    
    # === DEBUG: Diagnóstico de upload ===
    logger.warning(f"[DEBUG UPLOAD] tarefa_id={tarefa_id}")
    logger.warning(f"[DEBUG UPLOAD] form keys: {list(form.keys())}")
    logger.warning(f"[DEBUG UPLOAD] 'arquivos' in form: {'arquivos' in form}")
    logger.warning(f"[DEBUG UPLOAD] lista_arquivos count: {len(lista_arquivos)}")
    for i, arq in enumerate(lista_arquivos):
        is_upload = isinstance(arq, UploadFile)
        fname = getattr(arq, 'filename', 'N/A')
        fsize = getattr(arq, 'size', 'N/A')
        logger.warning(f"[DEBUG UPLOAD] arquivo[{i}]: is_UploadFile={is_upload}, filename='{fname}', size={fsize}, type={type(arq).__name__}")
    
    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    
    acao = (tarefa.acao or "ENVIAR").upper().strip()
    protocolo = gerar_protocolo()
    email_destino = obter_email_cliente(db, current_user.tenant_id, tarefa.cliente, tarefa.departamento, tarefa.obrigacao, cliente_id=tarefa.cliente_id)
    
    # Verificar se a regra de obrigação exige revisão (Coluna M = 'S')
    regra = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.obrigacao == tarefa.obrigacao
    ).first()
    
    precisa_revisao = False
    if regra and regra.revisao and str(regra.revisao).strip().upper() == 'S':
        # Apenas USER precisa de revisão; ADMIN/MASTER já aprovam direto
        if current_user.nivel not in ['ADMIN', 'MASTER']:
            precisa_revisao = True
    
    # Determinar status final
    status_final = 'REVISAO' if precisa_revisao else 'ENTREGUE'
    
    # Upload dos arquivos no Google Cloud Storage (GCS)
    links_gerados = []
    arquivos_tentados = 0
    
    erros_upload = []
    
    if lista_arquivos:
        for arq in lista_arquivos:
            fname = getattr(arq, 'filename', None)
            has_read = hasattr(arq, 'read')
            logger.warning(f"[DEBUG GCS] Processando: has_read={has_read}, filename='{fname}', type={type(arq).__name__}")
            if has_read and fname:
                arquivos_tentados += 1
                try:
                    url = await storage_service.upload_file(arq, cliente_nome=tarefa.cliente)
                    logger.warning(f"[DEBUG GCS] Resultado upload: url='{url[:80] if url else 'None'}...'")
                    if url and not url.startswith("ERRO:"):
                        links_gerados.append(url)
                    else:
                        erros_upload.append(url)
                        logger.error(f"[GCS FALHA] Upload retornou erro: {url}")
                except Exception as e:
                    erros_upload.append(str(e))
                    logger.error(f"Falha ao subir arquivo {fname}: {str(e)}")
            else:
                logger.warning(f"[DEBUG GCS] Arquivo ignorado: has_read={has_read}, fname='{fname}'")
    else:
        logger.warning("[DEBUG GCS] lista_arquivos está vazia, nenhum upload tentado")
                    
    logger.warning(f"[DEBUG RESULTADO] links_gerados: {len(links_gerados)}")
    
    if arquivos_tentados > 0 and len(links_gerados) == 0:
        detalhe_erro = erros_upload[0] if erros_upload else "Erro desconhecido."
        return JSONResponse(content={
            "success": False, 
            "message": f"Falha de conexão com a nuvem. Detalhe: {detalhe_erro}"
        })
    
    if precisa_revisao and not links_gerados:
        return JSONResponse(content={
            "success": False, 
            "message": "Esta tarefa exige revisão. É obrigatório anexar o arquivo/documento para o revisor."
        })

    if "ARQUIVAR" in acao and regra and getattr(regra, "exige_comprovante", False) and not links_gerados:
        return JSONResponse(content={
            "success": False,
            "message": "Esta obrigação exige o anexo do comprovante/recibo interno para ser concluída."
        })
        
    # Descrição do protocolo para registro
    link_arquivo = " | ".join(links_gerados) if links_gerados else ""
    
    if "COMUNICAR" in acao:
        if mensagem_comunicar:
            link_arquivo += f" [COMUNICADO: {mensagem_comunicar}]"
        elif justificativa:
            link_arquivo += f" [SEM_COMUNICADO: {justificativa}]"
    elif "ARQUIVAR" in acao:
        link_arquivo += f" [ARQUIVADO: {justificativa}]" if justificativa else " [ARQUIVADO]"
    elif "ENVIAR" in acao:
        if not links_gerados and justificativa:
            link_arquivo = f"[SEM_ENVIO: {justificativa}]"
        elif links_gerados and justificativa:
            link_arquivo += f" [NOTA: {justificativa}]"
    else:
        if not link_arquivo:
            link_arquivo = justificativa or "PROCESSADO"
            
    link_arquivo = link_arquivo.strip()
    
    # Atualiza a tarefa
    tarefa.status = status_final
    tarefa.protocolo = protocolo
    
    # Define se o protocolo já nasce "baixado" (ex: Comunicados, Arquivamentos ou Envios sem anexo onde cliente não clica em link)
    deve_baixar = False
    if "COMUNICAR" in acao or "ARQUIVAR" in acao:
        deve_baixar = True
    elif "ENVIAR" in acao and not links_gerados:
        deve_baixar = True

    status_proto = "REVISAO" if precisa_revisao else ("INTERNO" if "ARQUIVAR" in acao else "ENVIADO")

    # Registra protocolo
    registrar_protocolo(
        db, current_user.tenant_id, tarefa, protocolo,
        email_destino if "ARQUIVAR" not in acao else "", link_arquivo, current_user.nome,
        status_envio=status_proto,
        baixa_automatica=deve_baixar
    )
    
    # Detecta se a entrega foi realizada com atraso (para exibir modal de justificativa no frontend)
    from datetime import date
    hoje = date.today()
    entrega_atrasada = bool(tarefa.vencimento and hoje > tarefa.vencimento)
    
    # Isenção temporária do departamento CONTABIL até 31/08/2026
    _depto = (tarefa.departamento or "").upper().replace("Á", "A").replace("É", "E").replace("Ó", "O").replace("Ú", "U")
    if _depto == "CONTABIL" and hoje <= date(2026, 8, 31):
        entrega_atrasada = False
        
    id_controle_tarefa = tarefa.id_controle
    
    # Só envia email e arquiva se NÃO for revisão
    if not precisa_revisao:
        # Envia notificação conforme o canal escolhido
        logger.warning(f"[DEBUG NOTIFICACAO] acao={acao}, email_destino='{email_destino}', links_gerados={len(links_gerados)}")
        try:
            # Para ação ENVIAR: só envia se houver documentos anexados
            # Para ação COMUNICAR: só envia se houver mensagem (justificativa apenas = sem envio)
            deve_enviar = True
            if "ENVIAR" in acao and not links_gerados:
                deve_enviar = False  # Sem arquivo = sem envio ao cliente
            if "COMUNICAR" in acao and not mensagem_comunicar:
                deve_enviar = False  # Só justificativa = finaliza sem envio
            if "ARQUIVAR" in acao:
                deve_enviar = False
            
            logger.warning(f"[DEBUG NOTIFICACAO] deve_enviar={deve_enviar}")
            
            if deve_enviar:
                msg_texto = mensagem_comunicar if "COMUNICAR" in acao else None
                await notificar_cliente_canal(
                    db, current_user.tenant_id, tarefa, protocolo, email_destino,
                    current_user.nome,
                    justificativa=msg_texto if msg_texto else None,
                    links_documentos=links_gerados if links_gerados else None,
                    agent_email=current_user.email
                )
                logger.warning(f"[ENTREGA] {tarefa.obrigacao} ({tarefa.cliente}) processado envio | Proto: {protocolo}")
            else:
                logger.warning(f"[SEM ENVIO] {tarefa.obrigacao} ({tarefa.cliente}) — acao={acao} mas sem arquivos ou com ação ARQUIVAR. Envio bloqueado.")
        except Exception as e:
            logger.error(f"[EMAIL ERRO] Tarefa finalizada mas email falhou: {str(e)}")
        
        # Arquiva no histórico
        historico = models.HistoricoTarefa(
            tenant_id=current_user.tenant_id,
            mes_ano=tarefa.mes_ano,
            cliente=tarefa.cliente,
            cliente_id=tarefa.cliente_id,
            obrigacao=tarefa.obrigacao,
            obrigacao_id=tarefa.obrigacao_id,
            vencimento=tarefa.vencimento,
            departamento=tarefa.departamento,
            status="ENTREGUE",
            protocolo=protocolo,
            acao=tarefa.acao,
            responsavel=current_user.nome,
            id_controle=tarefa.id_controle,
            vencimento_legal=tarefa.vencimento_legal
        )
        db.add(historico)
        
        # Dispara workflow, se aplicável
        processar_workflow(db, tarefa)
    
    db.commit()
    
    return JSONResponse(content={
        "success": True,
        "protocolo": protocolo,
        "status": status_final,
        "acao": acao,
        "email_destino": email_destino or "N/A",
        "atraso": entrega_atrasada,
        "id_controle": id_controle_tarefa,
        "message": "Tarefa movida para REVISÃO (aguardando aprovação)." if precisa_revisao 
                   else f"Tarefa concluída com protocolo {protocolo}."
    })


@router.post("/tarefas/{tarefa_id}/aprovar", response_class=HTMLResponse)
async def aprovar_revisao(
    request: Request,
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem aprovar tarefas.")

    form = await request.form()
    notas_validacao = form.get("notas_validacao", "").strip() or None

    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa em revisão não encontrada")
    
    # Salvar notas de validação na tarefa
    if notas_validacao:
        tarefa.notas_validacao = notas_validacao

    # Ao aprovar, dispara o e-mail que ficou pendente
    email_destino = obter_email_cliente(db, current_user.tenant_id, tarefa.cliente, tarefa.departamento, tarefa.obrigacao, cliente_id=tarefa.cliente_id)
    acao = (tarefa.acao or "").upper()
    
    # Busca o protocolo associado
    protocolo_obj = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.protocolo == tarefa.protocolo
    ).first()
    
    try:
        deve_enviar = True
        links_documentos = None
        
        if protocolo_obj and protocolo_obj.link_arquivo:
            import re
            base_link = re.sub(r'\[.*?\]', '', protocolo_obj.link_arquivo).strip()
            links_extraidos = [l.strip() for l in base_link.split(' | ') if l.strip().startswith('http')]
            if links_extraidos:
                links_documentos = links_extraidos

        if "ENVIAR" in acao and not links_documentos:
            deve_enviar = False
            logger.warning(f"[SEM ENVIO] {tarefa.obrigacao} ({tarefa.cliente}) aprovada mas sem links de arquivo. Envio bloqueado.")
        if "ARQUIVAR" in acao:
            deve_enviar = False

        if deve_enviar:
            await notificar_cliente_canal(
                db, current_user.tenant_id, tarefa, tarefa.protocolo or "N/A", email_destino,
                current_user.nome,
                links_documentos=links_documentos,
                agent_email=current_user.email
            )
    except Exception as e:
        logger.error(f"[NOTIFICACAO ERRO APROVACAO] {str(e)}")
        
    tarefa.status = 'ENTREGUE'
    
    historico = models.HistoricoTarefa(
        tenant_id=current_user.tenant_id,
        mes_ano=tarefa.mes_ano,
        cliente=tarefa.cliente,
        cliente_id=tarefa.cliente_id,
        obrigacao=tarefa.obrigacao,
        obrigacao_id=tarefa.obrigacao_id,
        vencimento=tarefa.vencimento,
        departamento=tarefa.departamento,
        status="ENTREGUE",
        protocolo=tarefa.protocolo,
        acao=tarefa.acao,
        responsavel=tarefa.responsavel,
        id_controle=tarefa.id_controle,
        vencimento_legal=tarefa.vencimento_legal,
        notas_validacao=tarefa.notas_validacao
    )
    db.add(historico)
    
    # Atualizar o status do Protocolo associado
    if protocolo_obj:
        protocolo_obj.status_envio = "ENVIADO"
    
    # Dispara workflow, se aplicável
    processar_workflow(db, tarefa)
    
    db.commit()
    
    return RedirectResponse(url="/revisoes", status_code=303)

@router.post("/tarefas/{tarefa_id}/rejeitar", response_class=HTMLResponse)
async def rejeitar_revisao(
    request: Request,
    tarefa_id: str,
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem rejeitar tarefas.")

    form = await request.form()
    notas_validacao = form.get("notas_validacao", "").strip() or None

    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa em revisão não encontrada")

    # Salvar notas de validação na tarefa
    if notas_validacao:
        tarefa.notas_validacao = notas_validacao

    # Atualizar o status do Protocolo associado para REJEITADO
    protocolo = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.protocolo == tarefa.protocolo
    ).first()
    if protocolo:
        protocolo.status_envio = "REJEITADO"
        
    # Devolve a tarefa para o funcionário refazer
    if tarefa.vencimento and tarefa.vencimento < datetime.date.today():
        tarefa.status = 'ATRASADO'
    else:
        tarefa.status = 'PENDENTE'
        
    tarefa.protocolo = None # Limpa o protocolo para gerar um novo na próxima entrega
        
    db.commit()
    return RedirectResponse(url="/revisoes", status_code=303)


@router.post("/tarefas/{tarefa_id}/editar-avulsa", response_class=JSONResponse)
async def editar_tarefa_avulsa(
    request: Request,
    tarefa_id: str,
    cliente: str = Form(...),
    obrigacao: str = Form(...),
    mes_ano: str = Form(...),
    vencimento: str = Form(""),
    vencimento_legal: str = Form(""),
    departamento: str = Form(...),
    db: Session = Depends(get_db),
    current_user: models.Usuario = Depends(require_login)
):
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem editar tarefas.")
        
    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()
    
    if not tarefa:
        tarefa = db.query(models.HistoricoTarefa).filter(
            models.HistoricoTarefa.id == tarefa_id,
            models.HistoricoTarefa.tenant_id == current_user.tenant_id
        ).first()
        
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
        
    if not tarefa.id_controle or not tarefa.id_controle.startswith('AVULSA-'):
        return JSONResponse(content={"success": False, "message": "Apenas tarefas avulsas podem ser editadas por esta ferramenta."}, status_code=400)
        
    import datetime
    try:
        if isinstance(tarefa, models.Tarefa):
            cliente_db = db.query(models.Cliente).filter(
                models.Cliente.tenant_id == current_user.tenant_id,
                models.Cliente.cliente == cliente
            ).first()
            if not cliente_db:
                return JSONResponse(content={"success": False, "message": "Cliente não encontrado."}, status_code=400)
            tarefa.cliente_id = cliente_db.id

            obrigacao_db = db.query(models.Obrigacao).filter(
                models.Obrigacao.tenant_id == current_user.tenant_id,
                models.Obrigacao.nome == obrigacao
            ).first()
            if not obrigacao_db:
                obrigacao_db = db.query(models.Obrigacao).filter(
                    models.Obrigacao.tenant_id == current_user.tenant_id,
                    models.Obrigacao.nome.like(f"{obrigacao}%")
                ).first()
            if not obrigacao_db:
                obrigacao_db = models.Obrigacao(
                    tenant_id=current_user.tenant_id,
                    nome=obrigacao,
                    departamento=departamento,
                    status="ATIVO"
                )
                db.add(obrigacao_db)
                db.flush()
            tarefa.obrigacao_id = obrigacao_db.id
        else:
            tarefa.cliente = cliente
            tarefa.obrigacao = obrigacao
            
        tarefa.mes_ano = mes_ano
        tarefa.departamento = departamento
        if vencimento:
            tarefa.vencimento = datetime.datetime.strptime(vencimento, '%Y-%m-%d').date()
        if vencimento_legal:
            tarefa.vencimento_legal = datetime.datetime.strptime(vencimento_legal, '%Y-%m-%d').date()
        
        db.commit()
        return JSONResponse(content={"success": True, "message": "Tarefa avulsa editada com sucesso."})
    except Exception as e:
        db.rollback()
        return JSONResponse(content={"success": False, "message": f"Erro ao editar: {str(e)}"}, status_code=500)
