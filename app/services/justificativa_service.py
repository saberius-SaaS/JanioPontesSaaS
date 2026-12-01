import re
import urllib.parse
import datetime
import logging
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app import models
from app.services.tarefa_notificacao_service import (
    obter_email_cliente,
    notificar_cliente_canal
)

logger = logging.getLogger(__name__)


def processar_workflow_fallback(db: Session, tarefa: models.Tarefa):
    """Import tardio de workflow para evitar dependência circular."""
    from app.services.tarefa_service import processar_workflow
    processar_workflow(db, tarefa)


def obter_dados_revisoes(db: Session, current_user: models.Usuario, q: str = "") -> Dict[str, Any]:
    """Recupera a lista de revisões pendentes e as últimas 30 tarefas validadas para o painel de auditoria."""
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
        obs_match = re.search(r'\[(.*?)\]', link)
        t.justificativa = obs_match.group(1) if obs_match else ""
        
        base_link = re.sub(r'\[.*?\]', '', link).strip()
        t.arquivos_anexos = [
            f"/solicitacoes/download?url={urllib.parse.quote(l.strip())}" 
            for l in base_link.split(' | ') if l.strip().startswith('http')
        ]
        revisoes.append(t)
        
    # Buscar as últimas 30 tarefas validadas (Aprovadas ou Rejeitadas)
    validadas_query = db.query(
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
    )

    if q and q.strip():
        termo = f"%{q.strip()}%"
        validadas_query = validadas_query.filter(models.Protocolo.cliente.ilike(termo))

    validadas_raw = validadas_query.order_by(models.Protocolo.data.desc()).limit(30).all()

    validadas = []
    for p, rev, t_mes, h_mes, t_notas, h_notas in validadas_raw:
        link = p.link_arquivo or ""
        obs_match = re.search(r'\[(.*?)\]', link)
        p.justificativa = obs_match.group(1) if obs_match else ""
        base_link = re.sub(r'\[.*?\]', '', link).strip()
        p.arquivos_anexos = [
            f"/solicitacoes/download?url={urllib.parse.quote(l.strip())}" 
            for l in base_link.split(' | ') if l.strip().startswith('http')
        ]
        p.mes_ano_ref = t_mes or h_mes or "N/A"
        p.notas_html = h_notas or t_notas or ""
        
        if p.status_envio == 'ENVIADO':
            p.resultado_validacao = 'APROVADA'
        elif p.status_envio == 'REJEITADO':
            p.resultado_validacao = 'REJEITADA'
        else:
            p.resultado_validacao = p.status_envio
            
        validadas.append(p)

    return {
        "revisoes": revisoes,
        "validadas": validadas
    }


async def executar_aprovacao_revisao(
    db: Session,
    current_user: models.Usuario,
    tarefa_id: str,
    notas_validacao: Optional[str] = None
) -> models.Tarefa:
    """Executa a aprovação de uma tarefa em revisão e envia as notificações pendentes."""
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem aprovar tarefas.")

    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa em revisão não encontrada")
    
    if notas_validacao:
        tarefa.notas_validacao = notas_validacao

    # Dispara e-mail/notificação pendente
    email_destino = obter_email_cliente(
        db, current_user.tenant_id, tarefa.cliente, tarefa.departamento, tarefa.obrigacao, cliente_id=tarefa.cliente_id
    )
    acao = (tarefa.acao or "").upper()
    
    protocolo_obj = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.protocolo == tarefa.protocolo
    ).first()
    
    try:
        deve_enviar = True
        links_documentos = None
        
        if protocolo_obj and protocolo_obj.link_arquivo:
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
    
    if protocolo_obj:
        protocolo_obj.status_envio = "ENVIADO"
    
    processar_workflow_fallback(db, tarefa)
    db.commit()
    return tarefa


def executar_rejeicao_revisao(
    db: Session,
    current_user: models.Usuario,
    tarefa_id: str,
    notas_validacao: Optional[str] = None
) -> models.Tarefa:
    """Executa a rejeição de uma tarefa em revisão e devolve ao responsável."""
    if current_user.nivel not in ['ADMIN', 'MASTER']:
        raise HTTPException(status_code=403, detail="Apenas administradores podem rejeitar tarefas.")

    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id,
        models.Tarefa.status == 'REVISAO'
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa em revisão não encontrada")

    if notas_validacao:
        tarefa.notas_validacao = notas_validacao

    protocolo = db.query(models.Protocolo).filter(
        models.Protocolo.tenant_id == current_user.tenant_id,
        models.Protocolo.protocolo == tarefa.protocolo
    ).first()
    if protocolo:
        protocolo.status_envio = "REJEITADO"
        
    if tarefa.vencimento and tarefa.vencimento < datetime.date.today():
        tarefa.status = 'ATRASADO'
    else:
        tarefa.status = 'PENDENTE'
        
    tarefa.protocolo = None
    db.commit()
    return tarefa
