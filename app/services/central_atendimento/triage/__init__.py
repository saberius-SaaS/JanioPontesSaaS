"""
Pacote Modular de Triagem Inteligente e Concierge Multimodal (AiTriageService)
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.central_atendimento.ai_triage_crm_service import (
    EmpresaContext,
    CRMContext,
    AiTriageResult,
    buscar_contexto_crm
)

from .rules import (
    GATILHOS_MENU_FALLBACK,
    GATILHOS_ABERTURA,
    MATRIZ_DEPARTAMENTOS,
    eh_mensagem_abertura,
    verificar_se_ja_saudou_pelo_historico,
    verificar_expediente,
    obter_saudacao_periodo,
    aplicar_diretriz_saudacao_turno,
    is_admin_phone,
    gerar_briefing_privado,
    gerar_texto_menu_fallback,
    GATILHOS_AGRADECIMENTO_DESPEDIDA,
    eh_mensagem_agradecimento_ou_despedida,
    obter_resposta_despedida_cordial
)
from .prompts import construir_prompt_concierge
from .classifier import parse_json_resposta, classificar_semantica_fallback
from .router import rotear_departamento
from .processor import processar_triagem_core
from .interceptor import interceptar_e_processar_core

logger = logging.getLogger(__name__)


class AiTriageService:
    """
    Serviço Central de Triagem Inteligente e Roteamento Multimodal.
    Fachada unificada e retrocompatível montada sobre o pacote modular triage.
    """

    def __init__(self):
        self._gemini_model = None
        self._session_states: Dict[str, dict] = {}

    def _get_gemini_model(self):
        """Inicializa preguiçosamente o modelo Gemini da biblioteca google-generativeai."""
        if self._gemini_model is not None:
            return self._gemini_model

        api_key = settings.GEMINI_API_KEY
        if not api_key:
            logger.warning("[AiTriageService] GEMINI_API_KEY não configurada. Fallback semântico será utilizado.")
            return None

        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            self._gemini_model = genai.GenerativeModel(
                model_name=settings.GEMINI_MODEL,
                generation_config={
                    "temperature": 0.2,
                    "top_p": 0.8,
                    "max_output_tokens": 1024,
                    "response_mime_type": "application/json",
                }
            )
            return self._gemini_model
        except Exception as e:
            logger.error(f"[AiTriageService] Erro ao instanciar Gemini: {e}")
            return None

    def _parse_json_resposta(self, raw_text: str) -> dict:
        """Decodifica resposta do Gemini com fallback resiliente para regex."""
        return parse_json_resposta(raw_text)

    def _classificar_semantica_fallback(self, texto: str, db: Optional[Session] = None) -> Optional[str]:
        """Análise semântica determinística baseada na Matriz Oficial e no Dicionário Dinâmico."""
        return classificar_semantica_fallback(texto, db=db)

    def processar_triagem(
        self,
        db: Session,
        telefone: str,
        mensagem: str,
        audio_bytes: Optional[bytes] = None,
        anexo_tipo: Optional[str] = None,
        empresa_id_escolhida: Optional[str] = None,
        dt_evento: Optional[datetime] = None,
        ja_saudou: bool = False,
        nome_remetente: Optional[str] = None,
        anexos: Optional[List[dict]] = None,
        depto_recente: Optional[str] = None
    ) -> AiTriageResult:
        """Executa a triagem completa do contato e demanda."""
        return processar_triagem_core(
            db=db,
            telefone=telefone,
            mensagem=mensagem,
            audio_bytes=audio_bytes,
            anexo_tipo=anexo_tipo,
            empresa_id_escolhida=empresa_id_escolhida,
            dt_evento=dt_evento,
            ja_saudou=ja_saudou,
            nome_remetente=nome_remetente,
            anexos=anexos,
            gemini_model=self._get_gemini_model(),
            classificar_semantica_fn=self._classificar_semantica_fallback,
            parse_json_fn=self._parse_json_resposta,
            depto_recente=depto_recente
        )

    async def rotear_departamento(
        self,
        area_destino: str,
        phone_number: str,
        contact_name: str,
        contact_email: Optional[str],
        briefing_nota_privada: str,
        resumo_demanda: str,
        conversation_id_origem: int,
        anexos: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """Executa o roteamento interno VIP para o departamento de destino."""
        return await rotear_departamento(
            area_destino=area_destino,
            phone_number=phone_number,
            contact_name=contact_name,
            contact_email=contact_email,
            briefing_nota_privada=briefing_nota_privada,
            resumo_demanda=resumo_demanda,
            conversation_id_origem=conversation_id_origem,
            anexos=anexos
        )

    async def interceptar_e_processar(
        self,
        payload: dict,
        db: Session,
        depto_recente: Optional[str] = None
    ) -> bool:
        """Intercepta mensagens recebidas na Conta 1 para atendimento com IA Nativa."""
        return await interceptar_e_processar_core(
            payload=payload,
            db=db,
            triage_service=self,
            depto_recente=depto_recente
        )


ai_triage_service = AiTriageService()

__all__ = [
    "AiTriageService",
    "ai_triage_service",
    "GATILHOS_MENU_FALLBACK",
    "GATILHOS_ABERTURA",
    "MATRIZ_DEPARTAMENTOS",
    "eh_mensagem_abertura",
    "verificar_se_ja_saudou_pelo_historico",
    "verificar_expediente",
    "obter_saudacao_periodo",
    "aplicar_diretriz_saudacao_turno",
    "is_admin_phone",
    "gerar_briefing_privado",
    "gerar_texto_menu_fallback",
    "construir_prompt_concierge",
    "parse_json_resposta",
    "classificar_semantica_fallback",
    "rotear_departamento",
    "processar_triagem_core",
    "interceptar_e_processar_core",
    "EmpresaContext",
    "CRMContext",
    "AiTriageResult",
    "buscar_contexto_crm"
]
