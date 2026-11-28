import json
import uuid
import logging
from typing import List, Optional
from sqlalchemy.orm import Session
from app import models
from app.core.timezone import agora_br
from app.core.email_service import email_service

logger = logging.getLogger(__name__)


def gerar_protocolo() -> str:
    """Gera um código de protocolo único no formato PRT-YYYYMMDD-XXXX."""
    agora = agora_br()
    return f"PRT-{agora.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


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
        <div style="background: #0F172A; color: white; padding: 30px; border-radius: 16px 16px 0 0; text-align: center;">
            <h1 style="margin: 0; font-size: 18px; letter-spacing: 1px;">JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA</h1>
            <p style="margin: 8px 0 0; opacity: 0.8; font-size: 12px; font-weight: bold; text-transform: uppercase;">Notificação de Entrega</p>
        </div>
        <div style="background: white; padding: 30px; border-radius: 0 0 16px 16px; border: 1px solid #e2e8f0; border-top: none;">
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Prezado(a) {tarefa.cliente},</p>
            <p style="color: #334155; font-size: 14px; margin: 0 0 20px;">Informamos que a obrigação abaixo foi processada com sucesso:</p>
            <table style="width: 100%; border-collapse: collapse; margin: 0 0 20px;">
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 8px 0 0 0; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Cliente</td>
                    <td style="padding: 10px; background: #f1f5f9; border-radius: 0 8px 0 0; font-size: 14px; font-weight: bold; color: #0F172A;">{tarefa.cliente}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Obrigação</td>
                    <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #0F172A;">{tarefa.obrigacao}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Competência</td>
                    <td style="padding: 10px; background: #f1f5f9; font-size: 14px; color: #334155;">{tarefa.mes_ano}</td>
                </tr>
                <tr>
                    <td style="padding: 10px; font-size: 12px; font-weight: bold; color: #64748b; text-transform: uppercase;">Protocolo</td>
                    <td style="padding: 10px; font-size: 14px; font-weight: bold; color: #1D4ED8;">{protocolo}</td>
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
            <p style="margin: 8px 0;"><a href="{magic_link}" style="display: inline-block; background-color: #1D4ED8; color: white; padding: 14px 28px; text-decoration: none; font-weight: bold; border-radius: 8px; text-transform: uppercase; font-size: 13px; letter-spacing: 0.5px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">Acessar no Portal do Cliente</a></p>
            <p style="color: #64748b; font-size: 11px; margin-top: 12px;">O link acima concede acesso seguro aos arquivos desta entrega.</p>
        </div>
        """

    if cliente_tem_portal:
        corpo += f"""
        <div style="background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 20px; margin: 20px 0; text-align: center;">
            <p style="margin: 0 0 10px; font-size: 15px; font-weight: bold; color: #0F172A;">Seu Portal do Cliente está Ativo!</p>
            <p style="margin: 0 0 20px; font-size: 13px; color: #475569;">Acesse para ver todo o seu histórico de documentos, impostos e guias.</p>
            <a href="https://app.janiopontes.com.br/portal/login" style="display: inline-block; background-color: #1D4ED8; color: #ffffff; padding: 12px 24px; text-decoration: none; font-weight: bold; border-radius: 6px; font-size: 13px; letter-spacing: 0.5px;">Acessar Portal</a>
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


def simular_roteamento_destinatario(db: Session, tenant_id: str, cliente: str, departamento: str = "", obrigacao: str = "") -> dict:
    """Simula o roteamento de email sem enviar nada. Retorna o email que seria usado e a origem."""
    if not cliente:
        return {"erro": "Informe o nome do cliente."}
    
    obj = db.query(models.Cliente).filter(
        models.Cliente.tenant_id == tenant_id,
        models.Cliente.cliente == cliente
    ).first()
    if not obj:
        return {"erro": f"Cliente '{cliente}' não encontrado."}
    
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
    
    return {
        "cliente": cliente,
        "obrigacao": obrigacao or "(nenhuma)",
        "departamento": departamento or "(nenhum)",
        "email_destino": email_resolvido or "(vazio)",
        "origem": origem,
        "regras_cadastradas": obj.regras_roteamento or "{}"
    }
