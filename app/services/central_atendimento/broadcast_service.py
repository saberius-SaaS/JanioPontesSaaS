import asyncio
import logging
from typing import Optional, Dict, Any, List
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.usuario import Usuario
from app.schemas.central_atendimento import DisparoMultiploRequest, IniciarConversaSchema
from .helpers import _obter_contas_permitidas_usuario
from .outbound_service import outbound_service

logger = logging.getLogger(__name__)


class BroadcastService:
    """
    Serviço responsável pelo Disparo Múltiplo de mensagens ativas (Outbound)
    via Templates Oficiais Aprovados da Meta para WhatsApp.
    """

    async def executar_disparo_multiplo(
        self,
        data: DisparoMultiploRequest,
        user: Optional[Usuario],
        db: Session
    ) -> Dict[str, Any]:
        """
        Executa o disparo sequencial de templates Meta para a lista de destinatários selecionados,
        aplicando throttling seguro para conformidade com os limites da Meta e Chatwoot.
        """
        if not data.destinatarios:
            raise HTTPException(status_code=400, detail="Nenhum destinatário informado para o disparo.")

        if not data.template_name:
            raise HTTPException(status_code=400, detail="É obrigatório selecionar um Template Meta aprovado.")

        contas = _obter_contas_permitidas_usuario(user, db)
        area_key = (data.area or "DIRETORIA").upper().strip()
        if area_key not in contas and user and user.nivel not in ("ADMIN", "MASTER"):
            raise HTTPException(status_code=403, detail=f"Você não tem permissão para disparar pelo departamento {area_key}.")

        total = len(data.destinatarios)
        sucesso_count = 0
        falha_count = 0
        detalhes: List[Dict[str, Any]] = []

        logger.info(f"[DISPARO MULTIPLO] Iniciando disparo de template '{data.template_name}' para {total} contatos na área {area_key}...")

        for idx, dest in enumerate(data.destinatarios, 1):
            nome_dest = (dest.nome or "").strip() or "Cliente"
            telefone_dest = (dest.telefone or "").strip()

            if not telefone_dest:
                falha_count += 1
                detalhes.append({
                    "contato_id": dest.contato_id,
                    "nome": nome_dest,
                    "telefone": telefone_dest,
                    "status": "erro",
                    "motivo": "Telefone não informado ou inválido."
                })
                continue

            params_personalizados = []
            for p in (data.template_params or []):
                p_str = str(p)
                if "{nome}" in p_str:
                    p_str = p_str.replace("{nome}", nome_dest)
                params_personalizados.append(p_str)

            if not params_personalizados:
                params_personalizados = [nome_dest]

            item_outbound = IniciarConversaSchema(
                area=area_key,
                contato_id=dest.contato_id,
                telefone=telefone_dest,
                nome=nome_dest,
                template_name=data.template_name,
                template_params=params_personalizados
            )

            try:
                # Intervalo de segurança anti-rajada entre mensagens (0.4s)
                if idx > 1:
                    await asyncio.sleep(0.4)

                res = await outbound_service.iniciar_conversa_outbound(
                    data=item_outbound,
                    user=user,
                    db=db
                )

                if res.get("status") == "success":
                    sucesso_count += 1
                    detalhes.append({
                        "contato_id": dest.contato_id,
                        "nome": nome_dest,
                        "telefone": telefone_dest,
                        "status": "enviado",
                        "conversation_id": res.get("conversation_id")
                    })
                else:
                    falha_count += 1
                    detalhes.append({
                        "contato_id": dest.contato_id,
                        "nome": nome_dest,
                        "telefone": telefone_dest,
                        "status": "erro",
                        "motivo": res.get("message", "Falha no disparo do template.")
                    })

            except Exception as e:
                logger.error(f"[DISPARO MULTIPLO ERRO] Falha ao disparar para {nome_dest} ({telefone_dest}): {e}")
                falha_count += 1
                detalhes.append({
                    "contato_id": dest.contato_id,
                    "nome": nome_dest,
                    "telefone": telefone_dest,
                    "status": "erro",
                    "motivo": str(getattr(e, "detail", e))
                })

        logger.info(f"[DISPARO MULTIPLO CONCLUIDO] Total: {total} | Sucesso: {sucesso_count} | Falhas: {falha_count}")

        return {
            "status": "success",
            "total": total,
            "sucesso": sucesso_count,
            "falha": falha_count,
            "detalhes": detalhes
        }


broadcast_service = BroadcastService()
