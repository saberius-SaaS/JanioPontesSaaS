from typing import Optional, Any
import asyncio
import logging

from app.core.chatwoot_service import (
    chatwoot_service as default_chatwoot_service,
    extract_conversations_payload
)
from app.services.central_atendimento.helpers import (
    MAPA_NOMES_AREAS,
    _parse_timestamp
)
from ._common import (
    _obter_timestamps_periodo,
    _formatar_tempo_segundos,
    _extrair_dados_summary,
    _calcular_frt_conversa
)

logger = logging.getLogger(__name__)


async def calcular_metricas_atendentes(
    contas_permitidas: dict,
    periodo: Optional[str] = "hoje",
    user_is_admin: bool = False,
    chatwoot_svc: Any = None
) -> dict:
    """
    Calcula e agrega as métricas individuais e coletivas de atendentes para as contas permitidas.
    """
    if chatwoot_svc is None:
        chatwoot_svc = default_chatwoot_service

    if not contas_permitidas:
        return {"status": "success", "atendentes": []}

    since_ts, until_ts = _obter_timestamps_periodo(periodo)
    agents_map = {}

    async def _fetch_agents_and_convs(area_key: str, acc_id: int):
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        agents_task = chatwoot_svc.get_account_agents(acc_id)
        convs_task = chatwoot_svc._request("GET", "conversations?status=all", account_id=acc_id)

        agents_list, convs_raw = await asyncio.gather(agents_task, convs_task, return_exceptions=True)

        agent_reports = []
        if not isinstance(agents_list, Exception) and isinstance(agents_list, list):
            for ag in agents_list:
                if not isinstance(ag, dict):
                    continue
                ag_id = ag.get("id")
                ag_email = (ag.get("email") or "").lower().strip()
                if not ag_email or any(s in ag_email for s in ("tecnologia@", "bot@", "sistema@", "noreply@", "webhook@")):
                    continue
                ag_name = ag.get("name") or ag.get("available_name") or ag_email.split("@")[0].title()
                ag_avatar = ag.get("avatar_url") or ""

                if ag_email not in agents_map:
                    agents_map[ag_email] = {
                        "id": ag_id,
                        "email": ag_email,
                        "nome": ag_name,
                        "avatar": ag_avatar,
                        "departamentos": [dept_nome],
                        "conversas_atendidas": 0,
                        "conversas_resolvidas": 0,
                        "soma_frt": 0.0,
                        "count_frt": 0
                    }
                elif dept_nome not in agents_map[ag_email]["departamentos"]:
                    agents_map[ag_email]["departamentos"].append(dept_nome)

                if ag_id:
                    agent_reports.append((ag_email, chatwoot_svc.get_agent_report_summary(acc_id, ag_id, since_ts, until_ts)))

        for ag_email, rep_future in agent_reports:
            try:
                rep_raw = await rep_future
                rep_data = _extrair_dados_summary(rep_raw)
                if rep_data and ag_email in agents_map:
                    conv_count = int(float(rep_data.get("conversations_count") or 0))
                    res_count = int(float(rep_data.get("resolutions_count") or 0))
                    frt_val = float(rep_data.get("avg_first_response_time") or 0)
                    if conv_count > 0:
                        agents_map[ag_email]["conversas_atendidas"] += conv_count
                    if res_count > 0:
                        agents_map[ag_email]["conversas_resolvidas"] += res_count
                    if frt_val > 0:
                        agents_map[ag_email]["soma_frt"] += frt_val
                        agents_map[ag_email]["count_frt"] += 1
            except Exception as e:
                logger.debug(f"[METRICS AGENTS] Relatório summary indisponível para {ag_email}: {e}")

        convs_list = extract_conversations_payload(convs_raw) if not isinstance(convs_raw, Exception) else []
        if convs_list and isinstance(convs_list, list):
            for conv in convs_list:
                if not isinstance(conv, dict):
                    continue
                
                c_time = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
                if c_time and c_time < since_ts:
                    continue

                assignee = conv.get("meta", {}).get("assignee") or {}
                ag_email = (assignee.get("email") or "").lower().strip()
                ag_name = assignee.get("name") or assignee.get("available_name") or (ag_email.split("@")[0].title() if ag_email else "")
                ag_avatar = assignee.get("avatar_url") or ""

                if not ag_email and ag_name:
                    for k_email, k_info in agents_map.items():
                        if k_info["nome"].lower() == ag_name.lower():
                            ag_email = k_email
                            break

                if not ag_email or any(s in ag_email for s in ("tecnologia@", "bot@", "sistema@", "noreply@", "webhook@")):
                    continue

                if ag_email not in agents_map:
                    agents_map[ag_email] = {
                        "email": ag_email,
                        "nome": ag_name or ag_email.split("@")[0].title(),
                        "avatar": ag_avatar,
                        "departamentos": [dept_nome],
                        "conversas_atendidas": 0,
                        "conversas_resolvidas": 0,
                        "soma_frt": 0.0,
                        "count_frt": 0
                    }
                elif dept_nome not in agents_map[ag_email]["departamentos"]:
                    agents_map[ag_email]["departamentos"].append(dept_nome)

                if agents_map[ag_email]["conversas_atendidas"] == 0:
                    agents_map[ag_email]["conversas_atendidas"] += 1
                    if conv.get("status") == "resolved":
                        agents_map[ag_email]["conversas_resolvidas"] += 1

                    frt = _calcular_frt_conversa(conv)
                    if frt is not None and frt >= 0:
                        agents_map[ag_email]["soma_frt"] += frt
                        agents_map[ag_email]["count_frt"] += 1
                else:
                    agents_map[ag_email]["conversas_atendidas"] += 1
                    if conv.get("status") == "resolved":
                        agents_map[ag_email]["conversas_resolvidas"] += 1

                    frt = _calcular_frt_conversa(conv)
                    if frt is not None and frt >= 0:
                        agents_map[ag_email]["soma_frt"] += frt
                        agents_map[ag_email]["count_frt"] += 1

    tasks = [_fetch_agents_and_convs(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    await asyncio.gather(*tasks)

    lista_atendentes = []
    for ag in agents_map.values():
        avg_frt = int(ag["soma_frt"] / ag["count_frt"]) if ag["count_frt"] > 0 else 0
        lista_atendentes.append({
            "nome": ag["nome"],
            "email": ag["email"],
            "avatar": ag["avatar"],
            "departamentos": ", ".join(ag["departamentos"]),
            "conversas_atendidas": ag["conversas_atendidas"],
            "conversas_resolvidas": ag["conversas_resolvidas"],
            "tempo_medio_resposta": _formatar_tempo_segundos(avg_frt)
        })

    lista_atendentes.sort(key=lambda x: x["conversas_atendidas"], reverse=True)

    return {
        "status": "success",
        "is_admin": user_is_admin,
        "periodo": periodo,
        "atendentes": lista_atendentes
    }
