"""
Auditoria e Injeção de Notas Privadas para Sanitização de Conversas
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from typing import Dict, Any, Optional
from app.core.timezone import agora_br, formatar_brasilia
from app.core.chatwoot_service import chatwoot_service

logger = logging.getLogger(__name__)


def formatar_relatorio_sanitizacao(admin_nome: str, detalhes: Dict[str, Any]) -> str:
    """
    Formata o texto markdown da Nota Privada interna relatando a sanitização concluída.
    """
    data_hora_br = formatar_brasilia(agora_br())
    atendente = detalhes.get("atendente") or "Fila Geral / Não atribuído"
    trava_status = "Ativa na Conta Principal (Typebot bloqueado)" if detalhes.get("bot_travado") else "Sem alteração"
    ia_status = "Resetada (sessão liberada)" if detalhes.get("ia_resetada") else "Sem sessão ativa"
    phone = detalhes.get("phone") or "Não identificado"
    msgs_sinc = detalhes.get("sincronizadas", 0)
    janela_reativada = detalhes.get("janela_reativada", False)
    sinc_status = f"{msgs_sinc} mensagem(ns) repassada(s) da Linha Oficial" if msgs_sinc > 0 else "Totalmente sincronizado"
    janela_status = "🟢 Reativada via Meta Webhook" if janela_reativada else "🟢 Confirmada Ativa"

    return (
        f"🤖 **Sanitização Concluída pelo Administrador {admin_nome}**\n\n"
        f"• **Status:** Normalizado para Aberto (`open`)\n"
        f"• **Janela 24h Meta:** {janela_status}\n"
        f"• **Sincronização:** {sinc_status}\n"
        f"• **Trava Anti-Bot:** {trava_status}\n"
        f"• **Estado da IA:** {ia_status}\n"
        f"• **Cache Departamental:** Vinculado ao setor e atualizado\n"
        f"• **Telefone:** `{phone}`\n"
        f"• **Atendente:** {atendente}\n"
        f"• **Data/Hora:** {data_hora_br}\n\n"
        f"_A conversa foi higienizada, a janela Meta foi curada e o canal está liberado para o atendimento humano._"
    )


async def injetar_nota_auditoria(
    account_id: int,
    conversation_id: int,
    admin_nome: str,
    detalhes: Dict[str, Any]
) -> bool:
    """
    Injeta uma mensagem privada (nota interna) na conversa do Chatwoot registrando a sanitização.
    """
    conteudo = formatar_relatorio_sanitizacao(admin_nome, detalhes)
    try:
        res = await chatwoot_service._request(
            method="POST",
            endpoint=f"conversations/{conversation_id}/messages",
            data={
                "content": conteudo,
                "message_type": "outgoing",
                "private": True
            },
            account_id=account_id
        )
        if res:
            logger.info(f"[SANITIZER AUDIT] Nota interna de sanitização injetada na conversa #{conversation_id} (Conta {account_id}) por {admin_nome}.")
            return True
        logger.warning(f"[SANITIZER AUDIT] Resposta vazia ao injetar nota na conversa #{conversation_id} (Conta {account_id}).")
        return False
    except Exception as exc:
        logger.error(f"[SANITIZER AUDIT ERRO] Falha ao injetar nota interna na conversa #{conversation_id}: {exc}")
        return False
