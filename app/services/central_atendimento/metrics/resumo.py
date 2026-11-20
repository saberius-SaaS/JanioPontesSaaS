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
    _calcular_frt_conversa,
    _analisar_sla_conversa
)

logger = logging.getLogger(__name__)


async def calcular_resumo_operacional(
    contas_permitidas: dict,
    periodo: Optional[str] = "hoje",
    user_is_admin: bool = False,
    chatwoot_svc: Any = None
) -> dict:
    """
    Calcula e agrega o resumo operacional das contas informadas, incluindo KPIs de volume,
    resoluções, tempo de primeira resposta (FRT), tempo de resolução (RT) e alertas de SLA.
    """
    if chatwoot_svc is None:
        chatwoot_svc = default_chatwoot_service

    if not contas_permitidas:
        return {
            "status": "success",
            "is_admin": user_is_admin,
            "periodo": periodo,
            "kpis": {
                "total_abertas": 0,
                "total_resolvidas": 0,
                "total_periodo": 0,
                "sla_estourado_5min": 0,
                "sla_em_alerta_3min": 0,
                "tempo_medio_primeira_resposta": "0s",
                "tempo_medio_resolucao": "0s"
            },
            "alertas_sla": [],
            "departamentos": []
        }

    since_ts, until_ts = _obter_timestamps_periodo(periodo)

    async def _fetch_account_data(area_key: str, acc_id: int):
        summary_task = chatwoot_svc.get_account_report_summary(acc_id, since_ts, until_ts)
        convs_open_task = chatwoot_svc._request("GET", "conversations?status=open", account_id=acc_id)
        convs_resolved_task = chatwoot_svc._request("GET", "conversations?status=resolved", account_id=acc_id)
        
        summary_resp, convs_open_resp, convs_res_resp = await asyncio.gather(
            summary_task, convs_open_task, convs_resolved_task, return_exceptions=True
        )
        
        summary_raw = summary_resp if not isinstance(summary_resp, Exception) and summary_resp else {}
        summary_data = _extrair_dados_summary(summary_raw)
        
        convs_open_list = extract_conversations_payload(convs_open_resp) if not isinstance(convs_open_resp, Exception) else []
        convs_res_list = extract_conversations_payload(convs_res_resp) if not isinstance(convs_res_resp, Exception) else []
        
        total_abertas_conta = len(convs_open_list)
        if isinstance(convs_open_resp, dict):
            meta = convs_open_resp.get("data", {}).get("meta") or convs_open_resp.get("meta") or {}
            if isinstance(meta, dict) and "count" in meta:
                try:
                    total_abertas_conta = int(meta["count"])
                except Exception:
                    total_abertas_conta = len(convs_open_list)

        real_resolvidas_conta = 0
        frt_amostras = []
        rt_amostras = []

        for conv in convs_open_list:
            frt = _calcular_frt_conversa(conv)
            if frt is not None and frt >= 0:
                frt_amostras.append(frt)

        for conv in convs_res_list:
            if not isinstance(conv, dict):
                continue
            c_time = _parse_timestamp(conv.get("last_activity_at")) or _parse_timestamp(conv.get("created_at"))
            if c_time and c_time >= since_ts:
                real_resolvidas_conta += 1
            
            frt = _calcular_frt_conversa(conv)
            if frt is not None and frt >= 0:
                frt_amostras.append(frt)

            c_created = _parse_timestamp(conv.get("created_at"))
            c_resolved = _parse_timestamp(conv.get("last_activity_at"))
            if c_created > 0 and c_resolved >= c_created:
                rt_amostras.append(float(c_resolved - c_created))

        summary_res_count = int(float(summary_data.get("resolutions_count") or 0))
        final_res_count = max(summary_res_count, real_resolvidas_conta)

        summary_frt = float(summary_data.get("avg_first_response_time") or 0)
        final_frt = summary_frt if summary_frt > 0 else (sum(frt_amostras) / len(frt_amostras) if frt_amostras else 0.0)

        summary_rt = float(summary_data.get("avg_resolution_time") or 0)
        final_rt = summary_rt if summary_rt > 0 else (sum(rt_amostras) / len(rt_amostras) if rt_amostras else 0.0)

        summary_conv_count = int(float(summary_data.get("conversations_count") or 0))
        final_conv_count = max(summary_conv_count, total_abertas_conta + final_res_count)
        
        return area_key, acc_id, summary_data, convs_open_list, total_abertas_conta, final_res_count, final_conv_count, final_frt, final_rt

    tasks = [_fetch_account_data(area_key, acc_id) for area_key, acc_id in contas_permitidas.items()]
    results = await asyncio.gather(*tasks)

    total_abertas = 0
    total_resolvidas = 0
    total_conversas_periodo = 0
    soma_frt_seg = 0
    count_frt = 0
    soma_rt_seg = 0
    count_rt = 0

    alertas_sla = []
    dept_metrics = []

    for area_key, acc_id, summary, open_convs, total_abertas_conta, res_count, conv_count, frt_val, rt_val in results:
        dept_nome = MAPA_NOMES_AREAS.get(area_key, area_key.capitalize())
        total_abertas += total_abertas_conta

        alertas_dept_criticos = 0
        alertas_dept_warning = 0
        for conv in open_convs:
            alerta = _analisar_sla_conversa(conv, area_key, acc_id)
            if alerta:
                alertas_sla.append(alerta)
                if alerta["gravidade"] == "critico":
                    alertas_dept_criticos += 1
                else:
                    alertas_dept_warning += 1

        total_resolvidas += res_count
        total_conversas_periodo += conv_count

        if frt_val > 0:
            soma_frt_seg += frt_val
            count_frt += 1
        if rt_val > 0:
            soma_rt_seg += rt_val
            count_rt += 1

        dept_metrics.append({
            "area_key": area_key,
            "departamento": dept_nome,
            "account_id": acc_id,
            "abertas": total_abertas_conta,
            "resolvidas": res_count,
            "total_periodo": conv_count,
            "sla_estourado": alertas_dept_criticos,
            "sla_alerta": alertas_dept_warning,
            "tempo_medio_resposta": _formatar_tempo_segundos(int(frt_val)),
            "tempo_medio_resolucao": _formatar_tempo_segundos(int(rt_val))
        })

    alertas_sla.sort(key=lambda x: x["tempo_espera_segundos"], reverse=True)

    avg_frt = int(soma_frt_seg / count_frt) if count_frt > 0 else 0
    avg_rt = int(soma_rt_seg / count_rt) if count_rt > 0 else 0

    criticos_count = sum(1 for a in alertas_sla if a["gravidade"] == "critico")
    alertas_count = sum(1 for a in alertas_sla if a["gravidade"] == "alerta")

    return {
        "status": "success",
        "is_admin": user_is_admin,
        "periodo": periodo,
        "kpis": {
            "total_abertas": total_abertas,
            "total_resolvidas": total_resolvidas,
            "total_periodo": total_conversas_periodo,
            "sla_estourado_5min": criticos_count,
            "sla_em_alerta_3min": alertas_count,
            "tempo_medio_primeira_resposta": _formatar_tempo_segundos(avg_frt),
            "tempo_medio_resolucao": _formatar_tempo_segundos(avg_rt)
        },
        "alertas_sla": alertas_sla,
        "departamentos": dept_metrics
    }
