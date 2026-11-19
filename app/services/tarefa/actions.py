import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app import models
from app.core.storage_service import storage_service
from app.services.tarefa_notificacao_service import (
    gerar_protocolo,
    obter_email_cliente,
    registrar_protocolo,
    notificar_cliente_canal
)
from app.services.tarefa.queries import (
    processar_workflow,
    verificar_entrega_atrasada
)

logger = logging.getLogger(__name__)


def executar_baixa_admin(db: Session, current_user: models.Usuario, tarefa_id: str) -> Dict[str, Any]:
    """Baixa administrativa direta de uma tarefa sem envio ao cliente."""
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

    return {
        "success": True,
        "message": "Baixa administrativa registrada.",
        "protocolo": protocolo
    }


async def executar_finalizacao_tarefa(
    db: Session,
    current_user: models.Usuario,
    tarefa_id: str,
    form_data: dict,
    lista_arquivos: list
) -> Dict[str, Any]:
    """Motor de Ação principal — processa a finalização da tarefa conforme tipo de ação."""
    justificativa = form_data.get("justificativa", "")
    mensagem_comunicar = form_data.get("mensagem_comunicar", "")
    
    tarefa = db.query(models.Tarefa).filter(
        models.Tarefa.id == tarefa_id,
        models.Tarefa.tenant_id == current_user.tenant_id
    ).first()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    
    acao = (tarefa.acao or "ENVIAR").upper().strip()
    protocolo = gerar_protocolo()
    email_destino = obter_email_cliente(
        db, current_user.tenant_id, tarefa.cliente, tarefa.departamento, tarefa.obrigacao, cliente_id=tarefa.cliente_id
    )
    
    regra = db.query(models.RegraObrigacao).filter(
        models.RegraObrigacao.tenant_id == current_user.tenant_id,
        models.RegraObrigacao.obrigacao == tarefa.obrigacao
    ).first()
    
    precisa_revisao = False
    if regra and regra.revisao and str(regra.revisao).strip().upper() == 'S':
        if current_user.nivel not in ['ADMIN', 'MASTER']:
            precisa_revisao = True
    
    status_final = 'REVISAO' if precisa_revisao else 'ENTREGUE'
    
    links_gerados = []
    arquivos_tentados = 0
    erros_upload = []
    
    if lista_arquivos:
        for arq in lista_arquivos:
            fname = getattr(arq, 'filename', None)
            has_read = hasattr(arq, 'read')
            if has_read and fname:
                arquivos_tentados += 1
                try:
                    url = await storage_service.upload_file(arq, cliente_nome=tarefa.cliente)
                    if url and not url.startswith("ERRO:"):
                        links_gerados.append(url)
                    else:
                        erros_upload.append(url)
                        logger.error(f"[GCS FALHA] Upload retornou erro: {url}")
                except Exception as e:
                    erros_upload.append(str(e))
                    logger.error(f"Falha ao subir arquivo {fname}: {str(e)}")
                    
    if arquivos_tentados > 0 and len(links_gerados) == 0:
        detalhe_erro = erros_upload[0] if erros_upload else "Erro desconhecido."
        return {
            "success": False, 
            "message": f"Falha de conexão com a nuvem. Detalhe: {detalhe_erro}"
        }
    
    if precisa_revisao and not links_gerados:
        return {
            "success": False, 
            "message": "Esta tarefa exige revisão. É obrigatório anexar o arquivo/documento para o revisor."
        }

    if "ARQUIVAR" in acao and regra and getattr(regra, "exige_comprovante", False) and not links_gerados:
        return {
            "success": False, 
            "message": "Esta obrigação exige o anexo do comprovante/recibo interno para ser concluída."
        }
        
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
    
    tarefa.status = status_final
    tarefa.protocolo = protocolo
    
    deve_baixar = False
    if "COMUNICAR" in acao or "ARQUIVAR" in acao:
        deve_baixar = True
    elif "ENVIAR" in acao and not links_gerados:
        deve_baixar = True

    status_proto = "REVISAO" if precisa_revisao else ("INTERNO" if "ARQUIVAR" in acao else "ENVIADO")

    registrar_protocolo(
        db, current_user.tenant_id, tarefa, protocolo,
        email_destino if "ARQUIVAR" not in acao else "", link_arquivo, current_user.nome,
        status_envio=status_proto,
        baixa_automatica=deve_baixar
    )
    
    entrega_atrasada = verificar_entrega_atrasada(tarefa)
    id_controle_tarefa = tarefa.id_controle
    
    if not precisa_revisao:
        try:
            deve_enviar = True
            if "ENVIAR" in acao and not links_gerados:
                deve_enviar = False
            if "COMUNICAR" in acao and not mensagem_comunicar:
                deve_enviar = False
            if "ARQUIVAR" in acao:
                deve_enviar = False
            
            if deve_enviar:
                msg_texto = mensagem_comunicar if "COMUNICAR" in acao else None
                await notificar_cliente_canal(
                    db, current_user.tenant_id, tarefa, protocolo, email_destino,
                    current_user.nome,
                    justificativa=msg_texto if msg_texto else None,
                    links_documentos=links_gerados if links_gerados else None,
                    agent_email=current_user.email
                )
        except Exception as e:
            logger.error(f"[EMAIL ERRO] Tarefa finalizada mas email falhou: {str(e)}")
        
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
        processar_workflow(db, tarefa)
    
    db.commit()
    
    return {
        "success": True,
        "protocolo": protocolo,
        "status": status_final,
        "acao": acao,
        "email_destino": email_destino or "N/A",
        "atraso": entrega_atrasada,
        "id_controle": id_controle_tarefa,
        "message": "Tarefa movida para REVISÃO (aguardando aprovação)." if precisa_revisao 
                   else f"Tarefa concluída com protocolo {protocolo}."
    }
