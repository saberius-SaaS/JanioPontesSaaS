"""
Serviço de Telemetria e Utilização de Recursos do Sistema
Painel de Gestão - Janio Pontes SaaS

Calcula indicadores estruturais de capacidade, limites e quotas reais:
1. Cota e consumo da Meta Cloud API (WhatsApp)
2. Atendimento Omnichannel e SLAs (Chatwoot / Central)
3. Inteligência Artificial (Google Gemini)
4. Capacidade do Banco de Dados e Certificados Digitais
"""
import asyncio
import logging
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app import models
from app.core.config import settings
from app.core.timezone import agora_br, hoje_br
from app.models.tarefa import Tarefa, Protocolo, HistoricoTarefa
from app.models.cliente import Cliente
from app.models.certificado import CertificadoDigital
from app.models.chat_cfo import MensagemChatCFO
from app.services.central_atendimento.helpers import _obter_contas_permitidas_usuario
from app.services.central_atendimento.metrics.resumo import calcular_resumo_operacional

logger = logging.getLogger(__name__)

# Limite oficial diário do Tier 1 da Meta Cloud API para conversas ativas
META_TIER_DIARIO_PADRAO = 1000


async def obter_telemetria_recursos(db: Session, current_user: models.Usuario) -> Dict[str, Any]:
    """
    Agrega as métricas de utilização de recursos e estrutura do SaaS
    garantindo isolamento por tenant e respeito às permissões do usuário.
    """
    tenant_id = current_user.tenant_id
    hoje = hoje_br()
    agora = agora_br()
    
    # Início do dia e início do mês em BRT
    inicio_dia = datetime.combine(hoje, datetime.min.time(), tzinfo=agora.tzinfo)
    inicio_mes = datetime(hoje.year, hoje.month, 1, 0, 0, 0, tzinfo=agora.tzinfo)
    em_30_dias = hoje + timedelta(days=30)
    
    # ---------------------------------------------------------
    # 1. WhatsApp Meta Cloud API (Cota e Disparos)
    # ---------------------------------------------------------
    # Disparos de obrigações/notificações com WhatsApp hoje
    disparos_wpp_hoje = db.query(func.count(Protocolo.id)).filter(
        Protocolo.tenant_id == tenant_id,
        Protocolo.wpp_notif >= inicio_dia
    ).scalar() or 0

    disparos_wpp_mes = db.query(func.count(Protocolo.id)).filter(
        Protocolo.tenant_id == tenant_id,
        Protocolo.wpp_notif >= inicio_mes
    ).scalar() or 0

    cota_meta = getattr(settings, "META_WPP_TIER_DIARIO", META_TIER_DIARIO_PADRAO)
    perc_wpp = round((disparos_wpp_hoje / cota_meta) * 100, 1) if cota_meta > 0 else 0.0

    if perc_wpp >= 90.0:
        status_wpp = "CRITICO"
        cor_wpp = "red"
    elif perc_wpp >= 70.0:
        status_wpp = "ATENCAO"
        cor_wpp = "amber"
    else:
        status_wpp = "ESTAVEL"
        cor_wpp = "emerald"

    # ---------------------------------------------------------
    # 2. Central de Atendimento & SLA (Resumo Operacional)
    # ---------------------------------------------------------
    central_metrics = {
        "abertas": 0,
        "resolvidas_hoje": 0,
        "sla_estourado_5min": 0,
        "sla_alerta_3min": 0,
        "taxa_cumprimento_sla": 100.0,
        "frt_medio": "0s",
        "status_conexao": "ONLINE"
    }

    try:
        contas_permitidas = _obter_contas_permitidas_usuario(current_user, db)
        # Timeout de 10s para acomodar chamadas paralelas às contas do Chatwoot
        resumo_chatwoot = await asyncio.wait_for(
            calcular_resumo_operacional(
                contas_permitidas=contas_permitidas,
                periodo="hoje",
                user_is_admin=True
            ),
            timeout=10.0
        )
        if resumo_chatwoot and "kpis" in resumo_chatwoot:
            k = resumo_chatwoot["kpis"]
            abertas = k.get("total_abertas", 0)
            resolvidas = k.get("total_resolvidas", 0)
            estouradas = k.get("sla_estourado_5min", 0)
            total_atendimentos = abertas + resolvidas
            
            taxa_sla = 100.0
            if total_atendimentos > 0:
                taxa_sla = max(0.0, round(100.0 - ((estouradas / total_atendimentos) * 100.0), 1))

            central_metrics = {
                "abertas": abertas,
                "resolvidas_hoje": resolvidas,
                "sla_estourado_5min": estouradas,
                "sla_alerta_3min": k.get("sla_em_alerta_3min", 0),
                "taxa_cumprimento_sla": taxa_sla,
                "frt_medio": k.get("tempo_medio_primeira_resposta", "0s"),
                "status_conexao": "ONLINE"
            }
    except Exception as e_chat:
        logger.warning(f"[Telemetria] Resumo Chatwoot temporariamente indisponível: {e_chat}")
        central_metrics["status_conexao"] = "STANDBY"

    # ---------------------------------------------------------
    # 3. Inteligência Artificial (Google Gemini)
    # ---------------------------------------------------------
    # Mensagens do Chat CFO no mês e hoje
    msgs_cfo_hoje = db.query(func.count(MensagemChatCFO.id)).filter(
        MensagemChatCFO.tenant_id == tenant_id,
        MensagemChatCFO.criado_em >= inicio_dia
    ).scalar() or 0

    msgs_cfo_mes = db.query(func.count(MensagemChatCFO.id)).filter(
        MensagemChatCFO.tenant_id == tenant_id,
        MensagemChatCFO.criado_em >= inicio_mes
    ).scalar() or 0

    ia_triage_ativa = getattr(settings, "AI_TRIAGE_ENABLED", True)
    modelo_triage = getattr(settings, "GEMINI_MODEL", "gemini-3.8-flash")

    # ---------------------------------------------------------
    # 4. Banco de Dados, Certificados & Armazenamento
    # ---------------------------------------------------------
    total_clientes_ativos = db.query(func.count(Cliente.id)).filter(
        Cliente.tenant_id == tenant_id,
        Cliente.status == "ATIVO"
    ).scalar() or 0

    total_protocolos = db.query(func.count(Protocolo.id)).filter(
        Protocolo.tenant_id == tenant_id
    ).scalar() or 0

    total_tarefas_ativas = db.query(func.count(Tarefa.id)).filter(
        Tarefa.tenant_id == tenant_id
    ).scalar() or 0

    total_certificados = db.query(func.count(CertificadoDigital.id)).filter(
        CertificadoDigital.tenant_id == tenant_id
    ).scalar() or 0

    cert_vencendo_30d = db.query(func.count(CertificadoDigital.id)).filter(
        CertificadoDigital.tenant_id == tenant_id,
        CertificadoDigital.vencimento >= hoje,
        CertificadoDigital.vencimento <= em_30_dias
    ).scalar() or 0

    cert_vencidos = db.query(func.count(CertificadoDigital.id)).filter(
        CertificadoDigital.tenant_id == tenant_id,
        CertificadoDigital.vencimento < hoje
    ).scalar() or 0

    # ---------------------------------------------------------
    # 5. Eficiência de Entregas do Mês Atual
    # ---------------------------------------------------------
    mes_ano_atual = hoje.strftime("%m/%Y")
    tarefas_mes_ativas = db.query(Tarefa).filter(
        Tarefa.tenant_id == tenant_id,
        Tarefa.mes_ano == mes_ano_atual
    ).all()

    tarefas_mes_hist = db.query(HistoricoTarefa).filter(
        HistoricoTarefa.tenant_id == tenant_id,
        HistoricoTarefa.mes_ano == mes_ano_atual
    ).all()

    total_tarefas_mes = len(tarefas_mes_ativas) + len(tarefas_mes_hist)
    entregues_mes = sum(1 for t in (tarefas_mes_ativas + tarefas_mes_hist) if t.status == "ENTREGUE")
    perc_entregas_mes = round((entregues_mes / total_tarefas_mes) * 100, 1) if total_tarefas_mes > 0 else 0.0

    return {
        "timestamp": agora.strftime("%d/%m/%Y %H:%M:%S"),
        "whatsapp": {
            "disparos_hoje": disparos_wpp_hoje,
            "disparos_mes": disparos_wpp_mes,
            "cota_diaria": cota_meta,
            "percentual_uso": perc_wpp,
            "status": status_wpp,
            "cor": cor_wpp,
            "linha_oficial": "+55 (34) 3318-6219"
        },
        "central": central_metrics,
        "ia": {
            "triage_ativa": ia_triage_ativa,
            "modelo_triage": modelo_triage,
            "modelo_cfo": "gemini-3.5-flash-lite",
            "msgs_cfo_hoje": msgs_cfo_hoje,
            "msgs_cfo_mes": msgs_cfo_mes,
            "status": "OPERANTE"
        },
        "banco_capacidade": {
            "clientes_ativos": total_clientes_ativos,
            "tarefas_ativas_esteira": total_tarefas_ativas,
            "protocolos_emitidos": total_protocolos,
            "certificados_total": total_certificados,
            "certificados_alerta_30d": cert_vencendo_30d,
            "certificados_vencidos": cert_vencidos
        },
        "eficiencia_mensal": {
            "mes_ano": mes_ano_atual,
            "total_obrigacoes": total_tarefas_mes,
            "entregues": entregues_mes,
            "percentual_concluido": perc_entregas_mes
        }
    }
