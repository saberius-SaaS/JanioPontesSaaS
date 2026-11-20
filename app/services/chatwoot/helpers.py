"""
Funções Utilitárias e Auxiliares para o Chatwoot
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
from typing import Optional, Any, List


def _normalize_phone(raw: str) -> Optional[str]:
    """Normaliza telefone para formato E.164 (+5534999999999)."""
    if not raw:
        return None
    digits = re.sub(r'[^0-9]', '', raw)
    if not digits:
        return None
    if digits.startswith('55') and len(digits) >= 12:
        return f'+{digits}'
    if len(digits) >= 10:
        return f'+55{digits}'
    return None


def _phones_match(a: Optional[str], b: Optional[str]) -> bool:
    """Compara dois telefones ignorando formatação e o 9º dígito móvel brasileiro."""
    if not a or not b:
        return False
    da = re.sub(r'[^0-9]', '', a)
    db = re.sub(r'[^0-9]', '', b)
    if not da or not db:
        return False
    if da == db:
        return True

    # Remover código do país 55 se ambos ou um possuir
    core_a = da[2:] if da.startswith('55') and len(da) in (12, 13) else da
    core_b = db[2:] if db.startswith('55') and len(db) in (12, 13) else db

    if core_a == core_b:
        return True

    # Se ambos têm DDD + número (10 ou 11 dígitos no core, ex: 34999721001 vs 3499721001)
    if len(core_a) in (10, 11) and len(core_b) in (10, 11):
        ddd_a = core_a[:2]
        ddd_b = core_b[:2]
        if ddd_a == ddd_b:
            num_a = core_a[2:]
            num_b = core_b[2:]
            if num_a == num_b:
                return True
            # Tratar 9º dígito no início do número móvel
            clean_num_a = num_a[1:] if len(num_a) == 9 and num_a.startswith('9') else num_a
            clean_num_b = num_b[1:] if len(num_b) == 9 and num_b.startswith('9') else num_b
            if clean_num_a == clean_num_b:
                return True

    # Comparação fallback nos últimos 8 dígitos + DDD
    if len(da) >= 10 and len(db) >= 10:
        if da[-8:] == db[-8:]:
            ddd1 = da[2:4] if da.startswith('55') and len(da) >= 12 else da[:2]
            ddd2 = db[2:4] if db.startswith('55') and len(db) >= 12 else db[:2]
            if ddd1 == ddd2:
                return True

    return False


def _get_phone_search_variants(phone_number: str) -> List[str]:
    """Retorna uma lista ordenada de variações de telefone para busca exaustiva no Chatwoot (apenas dígitos numéricos para evitar erro 500 no Chatwoot)."""
    if not phone_number:
        return []
    digits = re.sub(r'[^0-9]', '', str(phone_number))
    if not digits:
        return []
    variants = []

    # 1. Dígitos puros completos
    variants.append(digits)

    # 2. Formatações com/sem 55 e com/sem 9 (apenas numéricos)
    if digits.startswith("55") and len(digits) >= 12:
        without_55 = digits[2:]
        if without_55 not in variants:
            variants.append(without_55)
        if len(digits) == 13 and len(without_55) == 11 and without_55[2] == '9':
            without_9 = without_55[:2] + without_55[3:]
            if without_9 not in variants:
                variants.append(without_9)
            if f"55{without_9}" not in variants:
                variants.append(f"55{without_9}")
        elif len(digits) == 12 and len(without_55) == 10:
            with_9 = without_55[:2] + '9' + without_55[2:]
            if with_9 not in variants:
                variants.append(with_9)
            if f"55{with_9}" not in variants:
                variants.append(f"55{with_9}")
    elif len(digits) in (10, 11):
        if f"55{digits}" not in variants:
            variants.append(f"55{digits}")
        if len(digits) == 11 and digits[2] == '9':
            without_9 = digits[:2] + digits[3:]
            if without_9 not in variants:
                variants.append(without_9)
            if f"55{without_9}" not in variants:
                variants.append(f"55{without_9}")
        elif len(digits) == 10:
            with_9 = digits[:2] + '9' + digits[2:]
            if with_9 not in variants:
                variants.append(with_9)
            if f"55{with_9}" not in variants:
                variants.append(f"55{with_9}")

    # 3. Sufixos para busca em bancos legados
    if len(digits) >= 9 and digits[-9:] not in variants:
        variants.append(digits[-9:])
    if len(digits) >= 8 and digits[-8:] not in variants:
        variants.append(digits[-8:])

    # Deduplicar preservando a ordem de prioridade
    seen = set()
    dedup = []
    for v in variants:
        if v and v not in seen:
            seen.add(v)
            dedup.append(v)
    return dedup


def extract_conversations_payload(resp: Any) -> list:
    """Extrai lista de conversas independentemente do encapsulamento JSON retornado pelo Chatwoot (payload, data.payload, list)."""
    if not resp:
        return []
    if isinstance(resp, list):
        return resp
    if isinstance(resp, dict):
        if "data" in resp and isinstance(resp["data"], dict):
            if "payload" in resp["data"] and isinstance(resp["data"]["payload"], list):
                return resp["data"]["payload"]
            elif "data" in resp["data"] and isinstance(resp["data"]["data"], list):
                return resp["data"]["data"]
        if "payload" in resp and isinstance(resp["payload"], list):
            return resp["payload"]
        if "data" in resp and isinstance(resp["data"], list):
            return resp["data"]
    return []


def extract_phone_from_contact_info(c_info: Any) -> Optional[str]:
    """Extrai telefone de um objeto/resposta de contato do Chatwoot independentemente da estrutura JSON."""
    if not c_info or not isinstance(c_info, dict):
        return None
    if c_info.get("phone_number"):
        return c_info.get("phone_number")
    payload = c_info.get("payload")
    if isinstance(payload, dict):
        if payload.get("phone_number"):
            return payload.get("phone_number")
        contact = payload.get("contact")
        if isinstance(contact, dict) and contact.get("phone_number"):
            return contact.get("phone_number")
    elif isinstance(payload, list) and len(payload) > 0 and isinstance(payload[0], dict):
        if payload[0].get("phone_number"):
            return payload[0].get("phone_number")
    data = c_info.get("data")
    if isinstance(data, dict):
        if data.get("phone_number"):
            return data.get("phone_number")
        payload2 = data.get("payload")
        if isinstance(payload2, dict):
            if payload2.get("phone_number"):
                return payload2.get("phone_number")
            contact2 = payload2.get("contact")
            if isinstance(contact2, dict) and contact2.get("phone_number"):
                return contact2.get("phone_number")
    return None


def extract_phone_from_conversation(conv: Any) -> Optional[str]:
    """Extrai telefone de uma conversa do Chatwoot (via meta.sender, contact ou contact_inbox)."""
    if not conv or not isinstance(conv, dict):
        return None
    meta = conv.get("meta", {})
    if isinstance(meta, dict):
        sender = meta.get("sender", {})
        if isinstance(sender, dict) and sender.get("phone_number"):
            return sender.get("phone_number")
        phone_attr = meta.get("phone_number")
        if phone_attr:
            return phone_attr
    contact = conv.get("contact", {})
    if isinstance(contact, dict) and contact.get("phone_number"):
        return contact.get("phone_number")
    contact_inbox = conv.get("contact_inbox", {})
    if isinstance(contact_inbox, dict):
        c_sub = contact_inbox.get("contact", {})
        if isinstance(c_sub, dict) and c_sub.get("phone_number"):
            return c_sub.get("phone_number")
    return None
