import logging
import time
from typing import Optional, Dict, Any, List
from fastapi import HTTPException

from app.core.config import settings
from app.core.chatwoot_service import chatwoot_service
from app.models.usuario import Usuario
from app.services.central_atendimento.helpers import (
    _calcular_can_reply_conversa,
    _parse_timestamp,
    _is_opcao_triagem,
    _normalizar_texto_comparacao,
)
from ._common import (
    _format_msg,
    _format_timestamp_br,
    _obter_area_e_inbox_por_account,
    extrair_dados_cliente,
)

logger = logging.getLogger(__name__)

# Janela máxima (24h) para detectar mensagens pendentes da Conta 1, alinhada à janela Meta.
SYNC_LOOKBACK_SECONDS = 86400


class DiagnosticInspectorMixin:
    """
    Sub-módulo de auditoria, inspeção e avaliação diagnóstica em tempo real de conversas.
    """

    def _obter_area_e_inbox_por_account(self, account_id: int) -> tuple[str, str, str]:
        """Retorna (area_key, area_nome, dept_inbox_phone) a partir do account_id."""
        return _obter_area_e_inbox_por_account(account_id)

    async def diagnosticar_conversa(
        self,
        account_id: int,
        conversation_id: int,
        user: Optional[Usuario]
    ) -> Dict[str, Any]:
        """
        Audita em tempo real a conversa setorial e seu par correspondente na Conta 1 (Principal).
        """
        if not user or user.nivel not in ("ADMIN", "MASTER"):
            raise HTTPException(status_code=403, detail="Acesso restrito a administradores.")

        area_key, area_nome, dept_inbox_phone = self._obter_area_e_inbox_por_account(account_id)

        # 1. Obter dados da conversa no setor
        sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
        if not sector_conv_res:
            raise HTTPException(status_code=404, detail=f"Conversa #{conversation_id} não encontrada na Conta #{account_id}.")

        s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
        if not isinstance(s_dict, dict):
            s_dict = {}

        phone, client_name = await extrair_dados_cliente(s_dict, account_id)

        # 2. Obter mensagens da conversa do setor
        sector_msgs_res = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
        sector_msgs: List[dict] = sector_msgs_res if isinstance(sector_msgs_res, list) else (sector_msgs_res.get("payload", []) if isinstance(sector_msgs_res, dict) else [])
        sector_can_reply = _calcular_can_reply_conversa(s_dict, sector_msgs)

        sector_recent = [_format_msg(m) for m in sorted(sector_msgs, key=lambda x: x.get("id", 0), reverse=True)[:5]]

        # 3. Investigar conversa vinculada na Conta 1 (Principal)
        main_acc = settings.CHATWOOT_ACCOUNT_ID
        main_conv_id = None
        main_conv_dict = {}
        main_msgs: List[dict] = []

        if phone:
            main_conv_id = await chatwoot_service.find_conversation_by_phone(phone, main_acc, only_open=False)
            if main_conv_id:
                main_conv_res = await chatwoot_service._request("GET", f"conversations/{main_conv_id}", account_id=main_acc)
                if main_conv_res:
                    main_conv_dict = main_conv_res.get("payload") if isinstance(main_conv_res, dict) and "payload" in main_conv_res else main_conv_res
                    if not isinstance(main_conv_dict, dict):
                        main_conv_dict = {}

                main_msgs_res = await chatwoot_service.get_conversation_messages(main_conv_id, account_id=main_acc)
                main_msgs = main_msgs_res if isinstance(main_msgs_res, list) else (main_msgs_res.get("payload", []) if isinstance(main_msgs_res, dict) else [])

        main_can_reply = _calcular_can_reply_conversa(main_conv_dict, main_msgs) if main_conv_dict else False
        main_recent = [_format_msg(m) for m in sorted(main_msgs, key=lambda x: x.get("id", 0), reverse=True)[:5]]

        # 4. Detectar mensagens pendentes (recebidas na Conta 1 mas ausentes na conta setorial)
        sector_incoming_texts = {
            _normalizar_texto_comparacao(m.get("content"))
            for m in sector_msgs
            if m.get("message_type") in (0, "incoming") and not m.get("private")
        }

        sector_created_ts = _parse_timestamp(s_dict.get("created_at") or s_dict.get("timestamp"))
        if sector_created_ts == 0 and sector_msgs:
            valid_ts = [_parse_timestamp(m.get("created_at")) for m in sector_msgs if _parse_timestamp(m.get("created_at")) > 0]
            if valid_ts:
                sector_created_ts = min(valid_ts)

        cutoff_ts = int(time.time()) - SYNC_LOOKBACK_SECONDS
        if sector_created_ts > 0:
            cutoff_ts = max(cutoff_ts, sector_created_ts - 5)

        missing_messages = []
        if main_msgs:
            main_incoming = [
                m for m in main_msgs
                if m.get("message_type") in (0, "incoming") and not m.get("private")
            ]
            for m in main_incoming:
                raw_content = m.get("content") or ""
                # Ignorar escolhas de menu e botões de triagem
                if _is_opcao_triagem(raw_content):
                    continue

                # Corte temporal: ignora mensagens anteriores à conversa setorial ou fora da janela de 24h
                m_ts = _parse_timestamp(m.get("created_at"))
                if m_ts <= 0 or m_ts < cutoff_ts:
                    continue

                c_text = _normalizar_texto_comparacao(raw_content)
                if c_text and c_text not in sector_incoming_texts:
                    missing_messages.append(_format_msg(m))

        # 5. Consultar cache em memória
        cached_dept = chatwoot_service.obter_ativo_departamento(phone) if phone else None

        # 6. Avaliação diagnóstica consolidada
        if missing_messages:
            diag_state = "desincronizado"
            diag_badge = "rose"
            diag_title = "Mensagem do Cliente Retida na Conta 1"
            diag_summary = f"{len(missing_messages)} mensagem(ns) do cliente recebida(s) na Linha Oficial (Conta 1) que ainda não foram repassadas para este setor."
            can_recover = True
        elif not sector_can_reply:
            diag_state = "janela_fechada"
            diag_badge = "amber"
            diag_title = "Janela Meta de 24h Fechada"
            diag_summary = "A janela de 24 horas está fechada no Chatwoot. Dispare um Template Meta ou use a Ação Corretiva para forçar o re-engajamento."
            can_recover = True
        else:
            diag_state = "ok"
            diag_badge = "emerald"
            diag_title = "Atendimento 100% Sincronizado"
            diag_summary = "A janela de 24 horas está aberta e todas as mensagens do cliente estão sincronizadas no setor."
            can_recover = False

        return {
            "status": "success",
            "conversation_id": conversation_id,
            "account_id": account_id,
            "area_key": area_key,
            "area_nome": area_nome,
            "inbox_phone": dept_inbox_phone,
            "client_name": client_name,
            "client_phone": phone or "--",
            "sector_conversation": {
                "id": conversation_id,
                "account_id": account_id,
                "status": s_dict.get("status") or "open",
                "can_reply": sector_can_reply,
                "labels": s_dict.get("labels") or [],
                "assignee": s_dict.get("meta", {}).get("assignee", {}).get("name") if isinstance(s_dict.get("meta"), dict) else None,
                "last_activity_at": s_dict.get("last_activity_at") or s_dict.get("timestamp"),
                "messages_count": len(sector_msgs),
                "recent_messages": sector_recent
            },
            "main_conversation": {
                "id": main_conv_id,
                "account_id": main_acc,
                "status": main_conv_dict.get("status") if main_conv_dict else "inexistente",
                "can_reply": main_can_reply,
                "labels": main_conv_dict.get("labels") or [],
                "messages_count": len(main_msgs),
                "recent_messages": main_recent
            },
            "cache_active": cached_dept,
            "diagnostico": {
                "state": diag_state,
                "badge_color": diag_badge,
                "title": diag_title,
                "summary": diag_summary,
                "missing_messages_count": len(missing_messages),
                "missing_messages": missing_messages,
                "can_recover": can_recover
            }
        }

    async def verificar_status_sincronizacao(
        self,
        account_id: int,
        conversation_id: int
    ) -> Dict[str, Any]:
        """
        Verificação rápida de integridade: detecta se existem mensagens da linha principal (Conta 1)
        que ainda não foram entregues nesta conversa de departamento.
        Não exige privilégios de ADMIN para permitir aviso ao vivo ao atendente.
        """
        try:
            sector_conv_res = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
            if not sector_conv_res:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            s_dict = sector_conv_res.get("payload") if isinstance(sector_conv_res, dict) and "payload" in sector_conv_res else sector_conv_res
            if not isinstance(s_dict, dict):
                s_dict = {}

            phone, _ = await extrair_dados_cliente(s_dict, account_id)
            if not phone:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            # Mensagens do setor
            sector_msgs_res = await chatwoot_service.get_conversation_messages(conversation_id, account_id=account_id)
            sector_msgs: List[dict] = sector_msgs_res if isinstance(sector_msgs_res, list) else (sector_msgs_res.get("payload", []) if isinstance(sector_msgs_res, dict) else [])

            sector_incoming_texts = set()
            for m in sector_msgs:
                if m.get("message_type") in (0, "incoming") and not m.get("private"):
                    raw = (m.get("content") or "").strip().lower()
                    if raw:
                        sector_incoming_texts.add(raw)
                        clean = _normalizar_texto_comparacao(raw)
                        if clean:
                            sector_incoming_texts.add(clean)

            # Obter timestamp de criação da conversa setorial para corte temporal
            sector_created_ts = _parse_timestamp(s_dict.get("created_at") or s_dict.get("timestamp"))
            if sector_created_ts == 0 and sector_msgs:
                valid_ts = [_parse_timestamp(m.get("created_at")) for m in sector_msgs if _parse_timestamp(m.get("created_at")) > 0]
                if valid_ts:
                    sector_created_ts = min(valid_ts)

            # Mensagens da Conta 1
            main_acc = settings.CHATWOOT_ACCOUNT_ID
            main_conv_id = await chatwoot_service.find_conversation_by_phone(phone, main_acc, only_open=False)
            if not main_conv_id:
                return {"desincronizado": False, "missing_count": 0, "missing_messages": []}

            main_msgs_res = await chatwoot_service.get_conversation_messages(main_conv_id, account_id=main_acc)
            main_msgs = main_msgs_res if isinstance(main_msgs_res, list) else (main_msgs_res.get("payload", []) if isinstance(main_msgs_res, dict) else [])

            cutoff_ts = int(time.time()) - SYNC_LOOKBACK_SECONDS
            if sector_created_ts > 0:
                cutoff_ts = max(cutoff_ts, sector_created_ts - 5)

            missing_messages = []
            for m in main_msgs:
                if m.get("message_type") in (0, "incoming") and not m.get("private"):
                    raw_content = m.get("content") or ""
                    # 1. Ignorar escolhas de menu de triagem e botões
                    if _is_opcao_triagem(raw_content):
                        continue

                    # 2. Corte temporal: ignora mensagens anteriores à conversa setorial ou fora da janela de 24h
                    m_ts = _parse_timestamp(m.get("created_at"))
                    if m_ts <= 0 or m_ts < cutoff_ts:
                        continue

                    raw = raw_content.strip().lower()
                    clean = _normalizar_texto_comparacao(raw)
                    ja_existe = (
                        clean in sector_incoming_texts or
                        raw in sector_incoming_texts or
                        any(clean in s for s in sector_incoming_texts if clean and len(clean) >= 4)
                    )
                    if not ja_existe:
                        missing_messages.append({
                            "id": m.get("id"),
                            "content": m.get("content") or "",
                            "created_at": m.get("created_at"),
                            "created_at_fmt": _format_timestamp_br(m.get("created_at"))
                        })

            return {
                "desincronizado": len(missing_messages) > 0,
                "missing_count": len(missing_messages),
                "missing_messages": missing_messages,
                "conversation_id": conversation_id,
                "account_id": account_id
            }
        except Exception as e:
            logger.error(f"[SYNC STATUS ERRO] Falha ao verificar sincronização da conversa #{conversation_id} (Conta {account_id}): {e}")
            return {"desincronizado": False, "missing_count": 0, "missing_messages": []}
