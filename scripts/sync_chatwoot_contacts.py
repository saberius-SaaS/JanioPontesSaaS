import asyncio
import sys
import os
import logging

# Adiciona o diretório raiz ao sys.path para import dos módulos do app
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("sync_chatwoot_contacts")


async def sync_all_contacts(source_account_id: int = None, target_account_ids: list[int] = None):
    """
    Lê a base completa de contatos da conta principal (source_account_id)
    e sincroniza com todas as contas de destino (target_account_ids).
    """
    main_account = source_account_id or settings.CHATWOOT_ACCOUNT_ID
    
    # Se não especificado, sincroniza com todas as contas configuradas em CHATWOOT_AREA_ACCOUNTS
    if not target_account_ids:
        all_accounts = list(set(settings.CHATWOOT_AREA_ACCOUNTS.values()))
        target_account_ids = [acc for acc in all_accounts if acc != main_account]

    logger.info(f"🔄 Iniciando carga inicial de contatos da Conta Principal #{main_account} -> Contas Destino: {target_account_ids}")

    page = 1
    total_contacts = 0
    total_replicated = 0

    while True:
        logger.info(f"📄 Buscando página {page} de contatos da conta #{main_account}...")
        res = await chatwoot_service._request("GET", f"contacts?page={page}", account_id=main_account)
        
        if not res or "payload" not in res or not res["payload"]:
            logger.info("Fim da lista de contatos.")
            break

        contacts = res["payload"]
        if not contacts:
            break

        for contact in contacts:
            total_contacts += 1
            name = contact.get("name")
            email = contact.get("email")
            phone = contact.get("phone_number")
            
            if not phone and not email:
                continue

            for target_acc in target_account_ids:
                try:
                    c_id = await chatwoot_service.get_or_create_contact(
                        name=name or f"Contato #{contact.get('id')}",
                        email=email or "",
                        phone_number=phone,
                        account_id=target_acc
                    )
                    if c_id:
                        total_replicated += 1
                except Exception as e:
                    logger.error(f"Erro ao replicar contato '{name}' para conta #{target_acc}: {e}")

        page += 1

    logger.info(f"✅ Sincronização concluída com sucesso!")
    logger.info(f"📊 Resumo: {total_contacts} contatos lidos na Conta #{main_account} | {total_replicated} réplicas criadas/atualizadas nas contas destino.")


if __name__ == "__main__":
    asyncio.run(sync_all_contacts())
