"""
Injeção de Webhooks Meta e Sincronização de Janela 24h no Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import time
import uuid
import logging

logger = logging.getLogger(__name__)


class ChatwootWebhooksMixin:
    """
    Mixin para injeção de mensagens nativas via Meta Webhook endpoint interno do Chatwoot.
    """

    async def inject_incoming_whatsapp_message(
        self,
        inbox_phone_number: str,
        customer_phone: str,
        customer_name: str,
        content: str
    ) -> bool:
        """
        Envia um payload no formato oficial do Meta Webhook para o endpoint interno do Chatwoot
        (/webhooks/whatsapp/{inbox_phone_number}).
        Isso registra a mensagem como 'incoming' nativa do WhatsApp na caixa do departamento,
        abrindo a janela de 24 horas (can_reply: True) e liberando o uso de texto livre e templates Meta.
        """
        clean_inbox_phone = inbox_phone_number.replace("+", "").strip()
        clean_customer_phone = customer_phone.replace("+", "").strip()
        timestamp_str = str(int(time.time()))
        unique_suffix = f"{time.time_ns() % 1000000:06d}_{uuid.uuid4().hex[:6]}"
        wamid = f"wamid.INJECT_{timestamp_str}_{clean_customer_phone[-4:] if len(clean_customer_phone) >= 4 else '0000'}_{unique_suffix}"

        meta_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "780714005032086",
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": clean_inbox_phone,
                                    "phone_number_id": "1129018876968179"
                                },
                                "contacts": [
                                    {
                                        "profile": {
                                            "name": customer_name or "Cliente WhatsApp"
                                        },
                                        "wa_id": clean_customer_phone
                                    }
                                ],
                                "messages": [
                                    {
                                        "from": clean_customer_phone,
                                        "id": wamid,
                                        "timestamp": timestamp_str,
                                        "text": {
                                            "body": content or "Atendimento iniciado / Mensagem do cliente"
                                        },
                                        "type": "text"
                                    }
                                ]
                            },
                            "field": "messages"
                        }
                    ]
                }
            ]
        }

        url = f"{self.base_url}/webhooks/whatsapp/+{clean_inbox_phone}"
        logger.info(f"[META INJECTION] Injetando webhook Meta na inbox {inbox_phone_number} para cliente {customer_phone} (wamid: {wamid})...")

        client = self._get_client()
        try:
            res = await client.post(url, json=meta_payload, timeout=8.0)
            if res.status_code == 200:
                logger.info(f"[META INJECTION SUCESSO] Mensagem registrada na inbox {inbox_phone_number} (Janela 24h ativada).")
                return True
            else:
                logger.error(f"[META INJECTION ERRO] Chatwoot retornou HTTP {res.status_code}: {res.text}")
                return False
        except Exception as e:
            logger.error(f"[META INJECTION EXCEÇÃO] Erro ao injetar webhook Meta: {e}")
            return False
