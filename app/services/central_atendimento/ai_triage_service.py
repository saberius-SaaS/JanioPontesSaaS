"""
Serviço de Triagem com Inteligência Artificial Nativa (AiTriageService)
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_
import httpx

from app.core.config import settings
from app.core.timezone import agora_br, para_brasilia, formatar_brasilia, BRT
from app.core.chatwoot_service import chatwoot_service, _phones_match, _normalize_phone
from app.models.contato import Contato
from app.models.cliente import Cliente
from .lifecycle import lifecycle_service

logger = logging.getLogger(__name__)

# Palavras-chave para gatilho imediato de fallback/menu
GATILHOS_MENU_FALLBACK = {
    "menu", "opcoes", "opções", "menu de opcoes", "menu de opções",
    "atendente", "falar com atendente", "humano", "atendimento humano",
    "voltar", "ajuda", "0", "#"
}

# Palavras-chave que caracterizam saudação pura e abertura explícita de atendimento
GATILHOS_ABERTURA = {
    "ola", "olá", "oi", "oie", "opa", "bom dia", "boa tarde", "boa noite",
    "ola!", "olá!", "oi!", "oie!", "opa!", "bom dia!", "boa tarde!", "boa noite!",
    "ola bom dia", "olá bom dia", "olá, bom dia", "ola, bom dia", "olá, bom dia!", "ola, bom dia!",
    "oi bom dia", "oi, bom dia", "oi, bom dia!", "opa bom dia", "opa, bom dia", "opa, bom dia!",
    "ola boa tarde", "olá boa tarde", "olá, boa tarde", "ola, boa tarde", "olá, boa tarde!", "ola, boa tarde!",
    "oi boa tarde", "oi, boa tarde", "oi, boa tarde!", "opa boa tarde", "opa, boa tarde", "opa, boa tarde!",
    "ola boa noite", "olá boa noite", "olá, boa noite", "ola, boa noite", "olá, boa noite!", "ola, boa noite!",
    "oi boa noite", "oi, boa noite", "oi, boa noite!", "opa boa noite", "opa, boa noite", "opa, boa noite!",
    "ola tudo bem", "olá tudo bem", "olá, tudo bem", "ola, tudo bem", "olá, tudo bem?", "ola, tudo bem?",
    "oi tudo bem", "oi, tudo bem", "oi, tudo bem?", "opa tudo bem", "opa, tudo bem", "opa, tudo bem?",
    "tudo bem", "tudo bem?", "tudo bom", "tudo bom?", "como vai", "como vai?",
    "iniciar", "inicio", "início", "comecar", "começar"
}


def eh_mensagem_abertura(texto: str) -> bool:
    """
    Identifica se a mensagem é uma saudação ou abertura de conversa,
    com tolerância a pontuações, saudações compostas ('Olá, bom dia!') e pequenas variações.
    """
    if not texto:
        return False
    t_clean = re.sub(r'[\r\n\t]+', ' ', str(texto).lower()).strip()
    t_sem_pont = re.sub(r'[^\w\s]', ' ', t_clean)
    t_norm = re.sub(r'\s+', ' ', t_sem_pont).strip()

    if not t_norm:
        return False

    if t_clean in GATILHOS_ABERTURA or t_norm in GATILHOS_ABERTURA:
        return True

    # Padrão flexível para saudações compostas comuns
    padrao = (
        r'^(?:ol[aá]|oi|oie|opa)?\s*'
        r'(?:bom dia|boa tarde|boa noite)?\s*'
        r'(?:tudo bem|tudo bom|como vai|como est[aá])?\s*$'
    )
    if re.match(padrao, t_norm):
        return True

    return False


def verificar_se_ja_saudou_pelo_historico(payload_msgs: list, agora_ts: float) -> bool:
    """
    Verifica se a IA já enviou uma saudação válida nesta interação ativa.
    Ignora mensagens de reset administrativo (#reset, 'Ambiente de Testes Resetado', etc.).
    Se houver um comando #reset no histórico, considera apenas mensagens POSTERIORES ao reset.
    """
    if not payload_msgs or not isinstance(payload_msgs, list):
        return False

    def get_msg_time(m: dict) -> float:
        if not isinstance(m, dict):
            return 0.0
        c_at = m.get("created_at")
        if isinstance(c_at, (int, float)):
            return float(c_at)
        return 0.0

    msgs_ordenadas = sorted(payload_msgs, key=get_msg_time)

    # Identifica o timestamp do último comando/mensagem de reset
    ultimo_reset_ts = 0.0
    for m in msgs_ordenadas:
        content_m = str(m.get("content") or "").strip().lower()
        if (
            content_m in ("#reset", "#reiniciar", "#limpar")
            or "resetado com sucesso" in content_m
            or "sessão de triagem reiniciada" in content_m
            or "ambiente de testes resetado" in content_m
        ):
            t = get_msg_time(m)
            if t > ultimo_reset_ts:
                ultimo_reset_ts = t

    # Verifica se existe mensagem de saída (outgoing) que NÃO seja reset e POSTERIOR ao último reset
    for m in msgs_ordenadas:
        if not isinstance(m, dict) or m.get("private"):
            continue
        if m.get("message_type") not in (1, "outgoing"):
            continue
        t = get_msg_time(m)
        if ultimo_reset_ts > 0 and t <= ultimo_reset_ts:
            continue
        if (agora_ts - t) > 1200:
            continue
        content_m = str(m.get("content") or "").strip().lower()
        if (
            "resetado com sucesso" in content_m
            or "sessão de triagem reiniciada" in content_m
            or "ambiente de testes resetado" in content_m
        ):
            continue
        # Encontrou resposta real da IA enviada ao cliente após o reset e dentro da janela de 20min
        return True

    return False

# Matriz Oficial de Mapeamento Departamental
MATRIZ_DEPARTAMENTOS = {
    "PESSOAL": {
        "nome": "Pessoal",
        "conta_id": settings.CHATWOOT_ACCOUNT_PESSOAL,
        "inbox_id": settings.CHATWOOT_INBOX_PESSOAL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("PESSOAL", "+5534331862194"),
        "escopo": "Folha de pagamento, férias, rescisão, admissão, holerite, informe de rendimentos, FGTS, eSocial, ponto, colaboradores."
    },
    "FISCAL": {
        "nome": "Fiscal",
        "conta_id": settings.CHATWOOT_ACCOUNT_FISCAL,
        "inbox_id": settings.CHATWOOT_INBOX_FISCAL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("FISCAL", "+5534331862195"),
        "escopo": "Apuração de impostos, DAS, emissão de NF, livros fiscais, ICMS, ISS, Simples Nacional, SPED Fiscal, retenções, guias tributárias."
    },
    "CONTABIL": {
        "nome": "Contábil",
        "conta_id": settings.CHATWOOT_ACCOUNT_CONTABIL,
        "inbox_id": settings.CHATWOOT_INBOX_CONTABIL,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("CONTABIL", "+5534331862196"),
        "escopo": "Balancete, DRE, conciliação bancária, fechamento de balanço, IRPJ, distribuição de lucros, contabilidade geral, extratos para contabilidade."
    },
    "SOCIETARIO": {
        "nome": "Societário",
        "conta_id": settings.CHATWOOT_ACCOUNT_SOCIETARIO,
        "inbox_id": settings.CHATWOOT_INBOX_SOCIETARIO,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("SOCIETARIO", "+5534331862193"),
        "escopo": "Abertura de empresa, alteração contratual, encerramento/baixa, alvarás, certidões negativas (CND), Junta Comercial, CNPJ, DBE."
    },
    "DIRETORIA": {
        "nome": "Diretoria",
        "conta_id": settings.CHATWOOT_ACCOUNT_DIRETORIA,
        "inbox_id": settings.CHATWOOT_INBOX_DIRETORIA,
        "telefone_meta": settings.CHATWOOT_AREA_INBOX_PHONES.get("DIRETORIA", "+5534331862192"),
        "escopo": "Parcerias, contratos de honorários, gerência geral, assuntos confidenciais, reclamações/elogios diretos, temas institucionais."
    }
}


@dataclass
class EmpresaContext:
    id: str
    razao_social: str
    nome_fantasia: Optional[str] = None
    cnpj: Optional[str] = None
    status: Optional[str] = "ATIVO"
    analista_fiscal: Optional[str] = None
    analista_pessoal: Optional[str] = None
    analista_contabil: Optional[str] = None
    analista_societario: Optional[str] = None

    @property
    def nome_exibicao(self) -> str:
        return self.nome_fantasia or self.razao_social


@dataclass
class CRMContext:
    identificado: bool = False
    nome_contato: Optional[str] = None
    cargo_funcao: Optional[str] = None
    telefone: Optional[str] = None
    empresas: List[EmpresaContext] = field(default_factory=list)
    empresa_selecionada: Optional[EmpresaContext] = None

    @property
    def multiplas_empresas(self) -> bool:
        return len(self.empresas) > 1

    @property
    def empresa_principal(self) -> Optional[EmpresaContext]:
        if self.empresa_selecionada:
            return self.empresa_selecionada
        if len(self.empresas) == 1:
            return self.empresas[0]
        return None


@dataclass
class AiTriageResult:
    area_destino: Optional[str] = None
    resposta_cliente: str = ""
    resumo_demanda: str = ""
    precisa_fallback_menu: bool = False
    fora_expediente: bool = False
    desambiguar_empresas: bool = False
    briefing_nota_privada: Optional[str] = None
    is_admin: bool = False
    is_reset: bool = False


def buscar_contexto_crm(db: Session, telefone: str) -> CRMContext:
    """
    Passo 1: Busca e Enriquecimento Cadastral (CRM Nativo).
    Consulta contatos e clientes pelo telefone com tolerância a formatações e 9º dígito.
    Aplica bypass_rls para leitura segura em contexto de webhooks assíncronos.
    """
    if not telefone:
        return CRMContext()

    digits_input = re.sub(r'[^0-9]', '', str(telefone))
    if not digits_input:
        return CRMContext()

    try:
        from sqlalchemy import text
        db.execute(text("SET LOCAL app.bypass_rls = 'on';"))
    except Exception as e_rls:
        logger.debug(f"[AiTriageService] Bypass RLS ignorado ou não suportado no dialeto: {e_rls}")

    # 1. Busca na tabela contatos
    contatos_cand = db.query(Contato).all()
    contatos_encontrados = []
    for c in contatos_cand:
        if c.telefone and _phones_match(c.telefone, telefone):
            contatos_encontrados.append(c)

    empresas_dict: Dict[str, EmpresaContext] = {}
    nome_contato = None
    cargo_funcao = None

    for c in contatos_encontrados:
        if not nome_contato and c.nome:
            nome_contato = c.nome
        if not cargo_funcao and c.cargo_funcao:
            cargo_funcao = c.cargo_funcao

        if c.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == c.cliente_id).first()
            if cliente and str(cliente.id) not in empresas_dict:
                empresas_dict[str(cliente.id)] = EmpresaContext(
                    id=str(cliente.id),
                    razao_social=cliente.cliente,
                    nome_fantasia=cliente.nome_fantasia,
                    cnpj=cliente.cnpj,
                    status=cliente.status or "ATIVO",
                    analista_fiscal=cliente.fiscal,
                    analista_pessoal=cliente.pessoal,
                    analista_contabil=cliente.contabil,
                    analista_societario=cliente.societario
                )

    # 2. Se não achou em contatos ou quer verificar telefones vinculados diretamente ao Cliente
    clientes_cand = db.query(Cliente).all()
    for cl in clientes_cand:
        if cl.telefone:
            tels = re.split(r'[,;/]', str(cl.telefone))
            for t in tels:
                if t.strip() and _phones_match(t.strip(), telefone):
                    if str(cl.id) not in empresas_dict:
                        empresas_dict[str(cl.id)] = EmpresaContext(
                            id=str(cl.id),
                            razao_social=cl.cliente,
                            nome_fantasia=cl.nome_fantasia,
                            cnpj=cl.cnpj,
                            status=cl.status or "ATIVO",
                            analista_fiscal=cl.fiscal,
                            analista_pessoal=cl.pessoal,
                            analista_contabil=cl.contabil,
                            analista_societario=cl.societario
                        )
                    if not nome_contato and cl.responsavel:
                        nome_contato = cl.responsavel

    lista_empresas = list(empresas_dict.values())
    identificado = bool(nome_contato or lista_empresas)

    # Para Administrador com múltiplas empresas, prioriza por padrão a Jânio Pontes Contabilidade
    empresa_selecionada = None
    if len(lista_empresas) == 1:
        empresa_selecionada = lista_empresas[0]
    elif len(lista_empresas) > 1 and is_admin_phone(telefone):
        for emp in lista_empresas:
            if "JANIO PONTES" in emp.razao_social.upper():
                empresa_selecionada = emp
                break
        if not empresa_selecionada:
            empresa_selecionada = lista_empresas[0]

    context = CRMContext(
        identificado=identificado,
        nome_contato=nome_contato,
        cargo_funcao=cargo_funcao,
        telefone=telefone,
        empresas=lista_empresas,
        empresa_selecionada=empresa_selecionada
    )
    return context


def verificar_expediente(dt: Optional[datetime] = None) -> Tuple[bool, str]:
    """
    Verifica se o momento da mensagem está no horário comercial.
    OBRIGATÓRIO: Calculado estritamente no fuso horário de Brasília (UTC-3).
    Expediente padrão: Segunda a Sexta, das 08:00 às 12:00 e das 13:00 às 17:00.
    Intervalo de almoço: 12:00 às 13:00.
    """
    agora = para_brasilia(dt) if dt else agora_br()
    if agora is None:
        agora = agora_br()

    # Dia da semana: 0 = Segunda, ..., 4 = Sexta, 5 = Sábado, 6 = Domingo
    weekday = agora.weekday()
    if weekday >= 5:
        dia_nome = "Sábado" if weekday == 5 else "Domingo"
        return False, f"Fim de semana ({dia_nome})"

    hora_atual = agora.time()
    try:
        h_m_ini, m_m_ini = [int(x) for x in settings.EXPEDIENTE_MANHA_INICIO.split(":")]
        hora_manha_ini = time(h_m_ini, m_m_ini)
    except Exception:
        hora_manha_ini = time(8, 0)

    try:
        h_m_fim, m_m_fim = [int(x) for x in settings.EXPEDIENTE_MANHA_FIM.split(":")]
        hora_manha_fim = time(h_m_fim, m_m_fim)
    except Exception:
        hora_manha_fim = time(12, 0)

    try:
        h_t_ini, m_t_ini = [int(x) for x in settings.EXPEDIENTE_TARDE_INICIO.split(":")]
        hora_tarde_ini = time(h_t_ini, m_t_ini)
    except Exception:
        hora_tarde_ini = time(13, 0)

    try:
        h_t_fim, m_t_fim = [int(x) for x in settings.EXPEDIENTE_TARDE_FIM.split(":")]
        hora_tarde_fim = time(h_t_fim, m_t_fim)
    except Exception:
        hora_tarde_fim = time(17, 0)

    # 1. Antes das 08:00
    if hora_atual < hora_manha_ini:
        return False, f"Antes do expediente (início às {hora_manha_ini.strftime('%H:%M')})"

    # 2. Intervalo de almoço: 12:00 às 13:00
    if hora_manha_fim <= hora_atual < hora_tarde_ini:
        return False, f"Intervalo de almoço ({hora_manha_fim.strftime('%H:%M')} às {hora_tarde_ini.strftime('%H:%M')})"

    # 3. Após o expediente da tarde: a partir das 17:00
    if hora_atual >= hora_tarde_fim:
        return False, f"Após o expediente (encerramento às {hora_tarde_fim.strftime('%H:%M')})"

    return True, "Expediente normal"


def obter_saudacao_periodo(dt: Optional[datetime] = None) -> str:
    """
    Retorna o cumprimento contextual de período no fuso horário de Brasília (BRT):
    - 05:00 às 11:59: 'Bom dia'
    - 12:00 às 17:59: 'Boa tarde'
    - 18:00 às 04:59: 'Boa noite'
    """
    agora = para_brasilia(dt) if dt else agora_br()
    if agora is None:
        agora = agora_br()
    h = agora.hour
    if 5 <= h < 12:
        return "Bom dia"
    elif 12 <= h < 18:
        return "Boa tarde"
    else:
        return "Boa noite"


def aplicar_diretriz_saudacao_turno(
    texto_resposta: str,
    ja_saudou: bool,
    saudacao_periodo: str,
    nome_contato: Optional[str] = None
) -> str:
    """
    Garante deterministicamente a regra de ouro conversacional do atendimento:
    - Turno 1 (ja_saudou == False):
      OBRIGATORIAMENTE contém a saudação de período ('Bom dia', 'Boa tarde', 'Boa noite')
      e o primeiro nome do cliente (se cadastrado no CRM).
      Ex: 'Bom dia, Jânio! No que posso te ajudar hoje?'
    - Turnos Subsequentes (ja_saudou == True):
      TERMINANTEMENTE PROIBIDO conter saudação de período ('Bom dia', 'Boa tarde', 'Boa noite', 'Olá')
      ou vocativo do cliente no início. Vai direto ao ponto com fluidez e dinamismo humano.
    """
    t = (texto_resposta or "").strip()
    if not t:
        return t

    primeiro_nome = ""
    if nome_contato:
        cand_nome = nome_contato.strip().split()[0].capitalize()
        if cand_nome.lower() not in ("cliente", "whatsapp", "não", "nao", "desconhecido", "contato"):
            primeiro_nome = cand_nome

    if not ja_saudou:
        # Turno 1: Garante saudação de período e nome do cliente
        tem_saudacao = any(
            re.search(rf'^{re.escape(saud)}[\s,!.-]', t, re.IGNORECASE) or t.lower().startswith(saud.lower())
            for saud in ("bom dia", "boa tarde", "boa noite", "olá", "ola")
        )

        saudacao_completa = f"{saudacao_periodo}, {primeiro_nome}!" if primeiro_nome else f"{saudacao_periodo}!"

        if not tem_saudacao:
            # Não tem saudação: prefixa a saudação contextual obrigatória
            t = f"{saudacao_completa} {t}"
        else:
            # Já tem saudação, mas e o nome do cliente?
            if primeiro_nome and primeiro_nome.lower() not in t[:45].lower():
                # Substitui a saudação inicial para incluir o nome
                t = re.sub(
                    r'^(?:bom dia|boa tarde|boa noite|olá|ola)[\s,!.-]*',
                    f"{saudacao_completa} ",
                    t,
                    count=1,
                    flags=re.IGNORECASE
                ).strip()
    else:
        # Turnos Seguintes: PROIBIDO saudações repetidas e vocativos no início
        # 1. Remove qualquer saudação de período/cumprimento no início da resposta
        t = re.sub(r'^(?:bom dia|boa tarde|boa noite|olá|ola|oi|oie)[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        # 2. Remove vocativo de nome no início se presente (ex: "Jânio! " ou "Jânio, ")
        if primeiro_nome:
            t = re.sub(rf'^{re.escape(primeiro_nome)}[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        t = re.sub(r'^cliente[\s,!.-]*', '', t, flags=re.IGNORECASE).strip()
        # 3. Garante primeira letra maiúscula para elegância visual
        if t:
            t = t[0].upper() + t[1:]

    return t


def is_admin_phone(telefone: str) -> bool:
    """Verifica se o número pertence à lista de Administradores."""
    if not telefone:
        return False
    for admin_p in settings.ADMIN_PHONES_LIST:
        if _phones_match(admin_p, telefone):
            return True
    return False


def gerar_briefing_privado(
    contexto: CRMContext,
    area_destino: str,
    resumo_demanda: str,
    dt_triagem: Optional[datetime] = None,
    anexo_tipo: Optional[str] = None
) -> str:
    """
    Passo 4: Gera a Nota Privada executiva (Briefing VIP) para a equipe do departamento.
    Garante carimbo de data/hora no padrão oficial de Brasília.
    """
    agora_formatado = formatar_brasilia(dt_triagem or agora_br(), "%d/%m/%Y às %H:%M")

    nome = contexto.nome_contato or "Não identificado"
    cargo = f" ({contexto.cargo_funcao})" if contexto.cargo_funcao else ""
    contato_str = f"{nome}{cargo}"

    empresa = contexto.empresa_principal
    analista_resp = None
    if empresa:
        empresa_nome = empresa.nome_exibicao
        cnpj_str = f" (CNPJ: {empresa.cnpj})" if empresa.cnpj else ""
        empresa_str = f"{empresa_nome}{cnpj_str}"

        if area_destino == "PESSOAL":
            analista_resp = empresa.analista_pessoal
        elif area_destino == "FISCAL":
            analista_resp = empresa.analista_fiscal
        elif area_destino == "CONTABIL":
            analista_resp = empresa.analista_contabil
        elif area_destino == "SOCIETARIO":
            analista_resp = empresa.analista_societario
    else:
        empresa_str = "Não identificada no CRM"

    area_info = MATRIZ_DEPARTAMENTOS.get(area_destino, {})
    area_nome = area_info.get("nome", area_destino.capitalize())

    linha_analista = f"\n• Responsável da Conta: {analista_resp}" if analista_resp else ""
    linha_anexo = f"\n• Anexo Recebido: {anexo_tipo.capitalize()}" if anexo_tipo else ""

    briefing = (
        f"📌 RESUMO DA TRIAGEM (IA):\n"
        f"• Contato: {contato_str}\n"
        f"• Empresa: {empresa_str}{linha_analista}\n"
        f"• Setor Solicitado: Departamento {area_nome}\n"
        f"• Demanda: {resumo_demanda or 'Não detalhada'}\n"
        f"• Horário da Triagem: {agora_formatado}{linha_anexo}"
    )
    return briefing


def gerar_texto_menu_fallback() -> str:
    """Gera o menu numerado padrão de contingência."""
    return (
        "Para direcionarmos seu atendimento com precisão, por favor escolha uma das opções abaixo digitando o número correspondente:\n\n"
        "1️⃣ Depto Pessoal (Folha, férias, admissão, rescisão, eSocial)\n"
        "2️⃣ Depto Fiscal (Notas fiscais, impostos, DAS, livros fiscais)\n"
        "3️⃣ Depto Contábil (Balancetes, conciliação, DRE, IRPJ)\n"
        "4️⃣ Depto Societário (Abertura, alteração de contrato, CND, alvarás)\n"
        "5️⃣ Diretoria / Outros Assuntos"
    )


class AiTriageService:
    """
    Serviço Central de Triagem Inteligente e Roteamento Multimodal.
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
        """Decodifica resposta do Gemini com fallback resiliente para regex se houver JSONDecodeError."""
        t = (raw_text or "").strip()
        t = re.sub(r'^```(?:json)?\s*', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\s*```$', '', t).strip()
        try:
            return json.loads(t)
        except Exception:
            area_m = re.search(r'"area"\s*:\s*"([A-Za-z]+)"', t)
            resumo_m = re.search(r'"resumo"\s*:\s*"([^"\n\r]+)', t)
            resp_m = re.search(r'"resposta_cliente"\s*:\s*"([^"\n\r]+)', t)
            area_val = area_m.group(1).upper() if area_m else "INDEFINIDO"
            resp_str = resp_m.group(1).strip() if resp_m else ""
            if len(resp_str) < 15:
                resp_str = ""
            return {
                "area": area_val if area_val in MATRIZ_DEPARTAMENTOS else "INDEFINIDO",
                "resposta_cliente": resp_str,
                "resumo": resumo_m.group(1).strip() if resumo_m else ""
            }

    def _classificar_semantica_fallback(self, texto: str, db: Optional[Session] = None) -> Optional[str]:
        """
        Análise semântica determinística baseada na Matriz Oficial de Mapeamento,
        combinando vocabulário fixo com os termos dinâmicos cadastrados pelas equipes.
        """
        t = (texto or "").lower()

        # 1. Consulta palavras-chave dinâmicas cadastradas pelas equipes no Dicionário
        if db:
            try:
                from app.services.central_atendimento.ai_triage_dictionary_service import ai_triage_dictionary_service
                dicionario_dinamico = ai_triage_dictionary_service.obter_dicionario_departamentos(db)
                for dep, termos in dicionario_dinamico.items():
                    if any(termo in t for termo in termos if len(termo) >= 2):
                        return dep
            except Exception as e_dict:
                logger.debug(f"[AiTriageService] Consulta ao dicionário dinâmico ignorada: {e_dict}")

        # Gatilhos Departamento Pessoal (inclui profissionais: Sílvia, Márcia)
        if any(k in t for k in [
            "silvia", "sílvia", "marcia", "márcia",
            "folha", "salario", "salário", "ferias", "férias", "rescisao", "rescisão",
            "admissao", "admissão", "holerite", "contra cheque", "contracheque", "fgts",
            "esocial", "e-social", "ponto", "demissao", "demissão", "funcionario",
            "funcionário", "colaborador", "13º", "decimo terceiro", "décimo terceiro"
        ]):
            return "PESSOAL"

        # Gatilhos Departamento Fiscal (inclui profissionais: Jucélia, Fernanda Silva, Gabrielly)
        if any(k in t for k in [
            "jucelia", "jucélia", "fernanda", "fernanda silva", "gabrielly", "gabi",
            "imposto", "impostos", "das", "simples nacional", "nota fiscal", "nf",
            "nfe", "nf-e", "icms", "iss", "livro fiscal", "sped fiscal", "retencao",
            "retenção", "tributo", "tributario", "tributário", "darf", "difal"
        ]):
            return "FISCAL"

        # Gatilhos Departamento Contábil (inclui profissionais: Cláudia, Vitória)
        if any(k in t for k in [
            "claudia", "cláudia", "vitoria", "vitória",
            "balancete", "balanco", "balanço", "dre", "conciliacao", "conciliação",
            "fechamento contabil", "fechamento contábil", "irpj", "distribuicao de lucros",
            "distribuição de lucros", "contabilidade", "extrato bancario", "extrato bancário"
        ]):
            return "CONTABIL"

        # Gatilhos Departamento Societário (inclui profissionais: Alriane)
        if any(k in t for k in [
            "alriane", "cadastro",
            "abertura", "abrir empresa", "alteracao contratual", "alteração contratual",
            "encerramento", "baixa de empresa", "alvara", "alvará", "cnd",
            "certidao negativa", "certidão negativa", "junta comercial", "dbe", "contrato social"
        ]):
            return "SOCIETARIO"

        # Gatilhos Diretoria (inclui profissionais: Pedro Lucas, Jânio Pontes, Jadir Dutra)
        if any(k in t for k in [
            "pedro", "pedro lucas", "jadir", "jadir dutra", "janio pontes", "jânio pontes",
            "diretoria", "janio", "jânio", "honorarios", "honorários", "reclamacao",
            "reclamação", "elogio", "parceria", "proposta comercial", "sigiloso"
        ]):
            return "DIRETORIA"

        # Opções numéricas diretas
        if t in ("1", "1."):
            return "PESSOAL"
        if t in ("2", "2."):
            return "FISCAL"
        if t in ("3", "3."):
            return "CONTABIL"
        if t in ("4", "4."):
            return "SOCIETARIO"
        if t in ("5", "5."):
            return "DIRETORIA"

        return None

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
        nome_remetente: Optional[str] = None
    ) -> AiTriageResult:
        """
        Executa a triagem completa:
        1. Identificação CRM
        2. Checagem de Admin e Reset
        3. Checagem de Fallback / Menu
        4. Desambiguação de Múltiplas Empresas
        5. Verificação de Horário Comercial (BRT)
        6. Classificação Semântica / IA Multimodal (com controle de turno ja_saudou)
        7. Geração de Resposta e Briefing
        """
        dt_ref = para_brasilia(dt_evento or agora_br())
        is_admin = is_admin_phone(telefone)

        # Checagem de comando especial #reset para administradores
        clean_msg = (mensagem or "").strip()
        if is_admin and clean_msg.lower() == "#reset":
            return AiTriageResult(
                resposta_cliente="🔄 *Sessão de triagem reiniciada com sucesso!*\nVocê já pode enviar uma nova mensagem para iniciar um novo fluxo de atendimento.",
                resumo_demanda="Comando #reset executado pelo Administrador.",
                is_admin=True,
                is_reset=True
            )

        # 1. Busca e Enriquecimento CRM
        contexto = buscar_contexto_crm(db, telefone)
        if not contexto.nome_contato and nome_remetente:
            cand_rem = str(nome_remetente).strip()
            if cand_rem.lower() not in ("cliente whatsapp", "cliente", "desconhecido", "não identificado"):
                contexto.nome_contato = cand_rem
        if is_admin and not contexto.nome_contato:
            contexto.nome_contato = "Jânio Pontes"

        # Se o cliente já escolheu explicitamente uma empresa na etapa anterior
        if empresa_id_escolhida and contexto.multiplas_empresas:
            for emp in contexto.empresas:
                if emp.id == str(empresa_id_escolhida):
                    contexto.empresa_selecionada = emp
                    break

        # 2. Checagem de Fallback Imediato (solicitação de menu / atendente)
        msg_norm = clean_msg.lower()
        if (
            msg_norm in GATILHOS_MENU_FALLBACK
            or msg_norm.startswith("menu")
            or any(g in msg_norm for g in ["atendente humano", "falar com atendente", "humano", "atendente"])
        ):
            return AiTriageResult(
                resposta_cliente=gerar_texto_menu_fallback(),
                resumo_demanda="Cliente solicitou menu de opções ou atendente humano.",
                precisa_fallback_menu=True,
                is_admin=is_admin
            )

        saudacao_periodo = obter_saudacao_periodo(dt_ref)

        # 3. Desambiguação de Múltiplas Empresas (se houver mais de uma e nenhuma selecionada)
        if contexto.multiplas_empresas and not contexto.empresa_selecionada:
            opcoes_empresas = "\n".join([f"• *{i+1}.* {e.nome_exibicao}" for i, e in enumerate(contexto.empresas)])
            if ja_saudou:
                resp_desambiguar = (
                    "Identifiquei que você responde por mais de uma empresa em nossa base:\n\n"
                    f"{opcoes_empresas}\n\n"
                    "Sobre qual dessas empresas gostaria de falar hoje?"
                )
            else:
                nome_cli = f", {contexto.nome_contato}" if contexto.nome_contato else ""
                resp_desambiguar = (
                    f"{saudacao_periodo}{nome_cli}! Que bom falar com você.\n"
                    f"Identifiquei que você responde por mais de uma empresa em nossa base:\n\n"
                    f"{opcoes_empresas}\n\n"
                    f"Sobre qual dessas empresas gostaria de falar hoje?"
                )
            return AiTriageResult(
                resposta_cliente=resp_desambiguar,
                resumo_demanda="Aguardando desambiguação de empresa pelo contato.",
                desambiguar_empresas=True,
                is_admin=is_admin
            )

        # 4. Verificação de Expediente (BRT - Horário Local)
        esta_aberto, motivo_expediente = verificar_expediente(dt_ref)
        fora_expediente = not esta_aberto

        # 5. Tentativa de classificação e concierge via IA Gemini ou Fallback Semântico
        area_identificada = None
        resposta_ia = None
        resumo_demanda = clean_msg or ("Mensagem de áudio" if anexo_tipo == "audio" else "Documento anexado")
        gemini = self._get_gemini_model()

        nome_cli = contexto.nome_contato or ""
        primeiro_nome = nome_cli.split()[0] if nome_cli else "Cliente"
        empresa_obj = contexto.empresa_principal
        empresa_nome = empresa_obj.nome_exibicao if empresa_obj else ""

        analistas_info = []
        if empresa_obj:
            if empresa_obj.analista_fiscal:
                analistas_info.append(f"Fiscal: {empresa_obj.analista_fiscal}")
            if empresa_obj.analista_pessoal:
                analistas_info.append(f"Pessoal: {empresa_obj.analista_pessoal}")
            if empresa_obj.analista_contabil:
                analistas_info.append(f"Contábil: {empresa_obj.analista_contabil}")
            if empresa_obj.analista_societario:
                analistas_info.append(f"Societário: {empresa_obj.analista_societario}")
        analistas_crm_str = f"- Analistas da conta no CRM: {', '.join(analistas_info)}\n" if analistas_info else ""

        termos_extras_info = []
        try:
            from app.services.central_atendimento.ai_triage_dictionary_service import ai_triage_dictionary_service
            dicionario_dinamico = ai_triage_dictionary_service.obter_dicionario_departamentos(db)
            for dep, termos in dicionario_dinamico.items():
                if termos:
                    termos_extras_info.append(f"- Vocabulário extra {dep}: {', '.join(termos[:15])}")
        except Exception:
            pass
        termos_extras_str = ("\nVocabulário Dinâmico dos Departamentos:\n" + "\n".join(termos_extras_info) + "\n") if termos_extras_info else ""

        if ja_saudou:
            instrucoes_saudacao = (
                "- Estado da Conversa: DIÁLOGO EM ANDAMENTO (O cliente JÁ FOI SAUDADO anteriormente nesta conversa).\n"
                "- REGRA MANDATÓRIA ABSOLUTA: PROIBIDO saudar novamente com 'Bom dia', 'Boa tarde', 'Olá' ou saudações de horário. "
                "PROIBIDO repetir o nome do cliente no início da frase. Responda DIRETO ao ponto com naturalidade, agilidade e fluidez humana.\n"
            )
            regra_cumprimento = (
                "2. PROIBIDO repetir saudações de período ('Boa tarde', 'Bom dia') ou repetir o nome do cliente. "
                "Não seja prolixo nem repetitivo. Responda diretamente ao que o cliente falou/perguntou.\n"
            )
            exemplos_tom = (
                "4. Exemplos exatos do tom em diálogo em andamento (SEM saudações repetidas nem nomes):\n"
                "   - Pergunta sobre atendimento ('Consigo falar com alguém do escritório por aqui?') -> 'Sim, com certeza! Do que você precisa neste momento para eu te direcionar?'\n"
                "   - Cancelamento ('Não. Obrigado. Vou cancelar o chamado.') -> 'Sem problemas, chamado cancelado. Qualquer coisa, estamos à disposição!'\n"
                "   - Demanda específica ('Preciso da guia do DAS') -> 'Combinado! Já estou encaminhando seu pedido para a equipe do Fiscal.'\n"
                "   - Demanda de pessoal ('Como admitir funcionário') -> 'Entendido! Já estou transferindo sua mensagem para o Departamento Pessoal para te orientarem.'\n"
                "   - Pedido de profissional ('Quero falar com o Pedro') -> 'Perfeito, já estou transferindo seu contato para a Diretoria para o Pedro te atender.'\n"
            )
        else:
            instrucoes_saudacao = (
                f"- Estado da Conversa: PRIMEIRA MENSAGEM (Início do atendimento).\n"
                f"- Saudação OBRIGATÓRIA de período para abertura: '{saudacao_periodo}'\n"
            )
            regra_cumprimento = (
                f"2. Cumprimento contextual OBRIGATÓRIO de abertura: inicie impreterivelmente com '{saudacao_periodo}, {primeiro_nome}!' "
                f"ao saudar o cliente na primeira mensagem da conversa de forma acolhedora e natural (NUNCA use 'Sr.', 'absoluto prazer').\n"
            )
            exemplos_tom = (
                "4. Exemplos exatos do tom na abertura:\n"
                f"   - Saudação inicial ('Olá', 'Tudo bem') -> '{saudacao_periodo}, {primeiro_nome}! Seja muito bem-vindo. No que posso te ajudar hoje?'\n"
                f"   - Demanda direta ('Preciso da guia do DAS') -> '{saudacao_periodo}, {primeiro_nome}! Combinado, já estou encaminhando seu pedido para a equipe do Fiscal.'\n"
                f"   - Demanda de pessoal ('Como admitir funcionário') -> '{saudacao_periodo}, {primeiro_nome}! Já estou transferindo sua mensagem para o Departamento Pessoal para te orientarem.'\n"
                f"   - Pedido nominal ('Quero falar com o Pedro') -> '{saudacao_periodo}, {primeiro_nome}! Perfeito, já estou transferindo seu contato para a Diretoria para o Pedro te atender.'\n"
            )

        instrucoes_concierge = (
            "Você é o assistente virtual da Jânio Pontes Contabilidade no WhatsApp.\n"
            "Seu tom de voz é acolhedor, ágil, educado e elegante, mas EXTREMAMENTE OBJETIVO E DIRETO (padrão WhatsApp moderno).\n\n"
            f"Contexto do Cliente no CRM:\n"
            f"- Nome: {primeiro_nome}\n"
            f"{instrucoes_saudacao}"
            f"- Empresa vinculada: {empresa_nome or 'Não informada'}\n"
            f"{analistas_crm_str}"
            f"- Expediente presencial: {'Expediente normal' if not fora_expediente else f'Fora do expediente ({motivo_expediente})'}\n\n"
            "Diretório Oficial de Profissionais e Departamentos:\n"
            "- DIRETORIA: Pedro Lucas, Jânio Pontes, Jadir Dutra (Honorários, parcerias, assuntos estratégicos, reclamações ou elogios)\n"
            "- PESSOAL: Sílvia, Márcia (Folha, férias, rescisão, admissão, holerite, eSocial, ponto, colaboradores)\n"
            "- FISCAL: Jucélia, Fernanda Silva, Gabrielly (Impostos, DAS, notas fiscais, ICMS, ISS, Simples Nacional, guias fiscais)\n"
            "- CONTABIL: Cláudia, Vitória (Balancete, balanço, conciliação bancária, DRE, IRPJ, distribuição de lucros)\n"
            "- SOCIETARIO: Alriane (Abertura, alteração contratual, certidões negativas CND, encerramento, alvarás, DBE, cadastro)\n\n"
            f"{termos_extras_str}"
            "Regras Mandatórias de Redação (WhatsApp Conciso):\n"
            "1. NO MÁXIMO 1 A 2 FRASES CURTAS (máximo 25 palavras no total). Seja enxuto, ágil e direto.\n"
            f"{regra_cumprimento}"
            "3. Não repita saudações longas. Vá direto ao ponto com gentileza e praticidade.\n"
            f"{exemplos_tom}"
            "5. Se fora do expediente e com área identificada, responda curto informando o retorno (ex: 'Já registrei seu pedido para o setor Fiscal com prioridade. Nossa equipe dará sequência às 08h!').\n\n"
            "Responda EXCLUSIVAMENTE em formato JSON:\n"
            "{\n"
            "  \"area\": \"PESSOAL|FISCAL|CONTABIL|SOCIETARIO|DIRETORIA|INDEFINIDO\",\n"
            "  \"resposta_cliente\": \"1 a 2 frases curtas, naturais e acolhedoras\",\n"
            "  \"resumo\": \"resumo em 1 frase\"\n"
            "}"
        )

        if gemini and audio_bytes:
            try:
                part_audio = {"mime_type": "audio/ogg", "data": audio_bytes}
                resposta_gemini = gemini.generate_content([instrucoes_concierge, part_audio])
                data_json = self._parse_json_resposta(resposta_gemini.text)
                c_area = data_json.get("area")
                if c_area in MATRIZ_DEPARTAMENTOS:
                    area_identificada = c_area
                resposta_ia = data_json.get("resposta_cliente")
                resumo_demanda = data_json.get("resumo") or "Mensagem de áudio do cliente"
            except Exception as ex_audio:
                logger.warning(f"[AiTriageService] Erro ao transcrever áudio com Gemini: {ex_audio}")
                area_identificada = self._classificar_semantica_fallback(clean_msg, db=db)
        elif gemini and clean_msg:
            try:
                resposta_gemini = gemini.generate_content([instrucoes_concierge, clean_msg])
                data_json = self._parse_json_resposta(resposta_gemini.text)
                c_area = data_json.get("area")
                if c_area in MATRIZ_DEPARTAMENTOS:
                    area_identificada = c_area
                resposta_ia = data_json.get("resposta_cliente")
                resumo_demanda = data_json.get("resumo") or clean_msg
            except Exception as ex_gemini:
                logger.warning(f"[AiTriageService] Erro ao consultar Gemini, usando classificador semântico: {ex_gemini}")
                area_identificada = self._classificar_semantica_fallback(clean_msg, db=db)
        else:
            area_identificada = self._classificar_semantica_fallback(clean_msg, db=db)

        # Se não identificou área (saudação inicial, mensagem vaga ou solicitação de menu)
        if not area_identificada:
            if clean_msg.lower() in ("menu", "opcoes", "opções"):
                prefixo = "" if ja_saudou else f"{saudacao_periodo}! "
                resp_fallback = (
                    f"{prefixo}Para garantir que sua mensagem chegue diretamente aos especialistas responsáveis, "
                    f"por favor escolha uma das opções abaixo:\n\n"
                    f"{gerar_texto_menu_fallback()}"
                )
                precisa_menu = True
            elif resposta_ia:
                # Resposta interativa e personalizada gerada pelo Gemini Concierge
                resp_fallback = aplicar_diretriz_saudacao_turno(
                    texto_resposta=resposta_ia,
                    ja_saudou=ja_saudou,
                    saudacao_periodo=saudacao_periodo,
                    nome_contato=contexto.nome_contato
                )
                precisa_menu = False
            else:
                if ja_saudou:
                    resp_fallback = (
                        "No que posso te ajudar agora? Conte-me em poucas palavras o que você precisa neste momento!"
                    )
                else:
                    nome_saudacao = f", {primeiro_nome}" if primeiro_nome != "Cliente" else ""
                    resp_fallback = (
                        f"{saudacao_periodo}{nome_saudacao}! Seja muito bem-vindo.\n"
                        f"No que posso te ajudar agora? Conte-me em poucas palavras o que você precisa neste momento!"
                    )
                resp_fallback = aplicar_diretriz_saudacao_turno(
                    texto_resposta=resp_fallback,
                    ja_saudou=ja_saudou,
                    saudacao_periodo=saudacao_periodo,
                    nome_contato=contexto.nome_contato
                )
                precisa_menu = False
            return AiTriageResult(
                resposta_cliente=resp_fallback,
                resumo_demanda=clean_msg,
                precisa_fallback_menu=precisa_menu,
                fora_expediente=fora_expediente,
                is_admin=is_admin
            )

        # 6. Construção da resposta ao cliente
        nome_depto = MATRIZ_DEPARTAMENTOS[area_identificada]["nome"]

        if resposta_ia:
            corpo_resposta = resposta_ia
            termos_depto = [f"departamento {nome_depto.lower()}", f"depto {nome_depto.lower()}", nome_depto.lower()]
            if not any(termo in corpo_resposta.lower() for termo in termos_depto):
                corpo_resposta = f"{corpo_resposta.rstrip()}\n\nJá transferi seu atendimento para a equipe do **Departamento {nome_depto}**!"
            corpo_resposta = aplicar_diretriz_saudacao_turno(
                texto_resposta=corpo_resposta,
                ja_saudou=ja_saudou,
                saudacao_periodo=saudacao_periodo,
                nome_contato=contexto.nome_contato
            )
        else:
            # Fallback semântico determinístico
            if ja_saudou:
                saudacao_str = ""
            else:
                saudacao_parts = []
                if nome_cli:
                    saudacao_parts.append(f"{saudacao_periodo}, {nome_cli}!")
                    if empresa_nome:
                        saudacao_parts.append(f"Tudo bem por aí na {empresa_nome}?")
                else:
                    saudacao_parts.append(f"{saudacao_periodo}! Que bom falar com você.")
                saudacao_str = " ".join(saudacao_parts) + "\n\n"

            if anexo_tipo == "audio":
                frase_acolhimento = "Entendi perfeitamente sua mensagem de áudio!"
            elif anexo_tipo in ("documento", "imagem"):
                frase_acolhimento = "Recebi o anexo que você nos enviou!"
            else:
                frase_acolhimento = "Compreendi perfeitamente sua solicitação."

            if fora_expediente:
                motivo_lower = (motivo_expediente or "").lower()
                if "almoço" in motivo_lower:
                    msg_horario = "Nossa equipe está em intervalo de almoço (12h às 13h) e retornará às 13h."
                    msg_retorno = "Assim que retornarmos do almoço, nossa equipe dará sequência ao seu atendimento!"
                elif "fim de semana" in motivo_lower:
                    msg_horario = "Nosso expediente presencial é de segunda a sexta, das 08h às 12h e das 13h às 17h."
                    msg_retorno = "Na segunda-feira, a partir das 08h, nossa equipe dará sequência ao seu atendimento!"
                elif "antes" in motivo_lower:
                    msg_horario = "Nosso expediente presencial inicia às 08h."
                    msg_retorno = "Logo no início da manhã nossa equipe dará sequência ao seu atendimento!"
                else:
                    msg_horario = "Nosso expediente presencial encerrou às 17h e retornará no próximo dia útil às 08h."
                    msg_retorno = "Logo no início da manhã nossa equipe dará sequência ao seu atendimento!"

                corpo_resposta = (
                    f"{saudacao_str}"
                    f"{frase_acolhimento}\n"
                    f"{msg_horario}\n"
                    f"Já registrei sua demanda para a equipe do **Departamento {nome_depto}** com prioridade. "
                    f"{msg_retorno}"
                ).strip()
            else:
                corpo_resposta = (
                    f"{saudacao_str}"
                    f"{frase_acolhimento} Já estou transferindo seu atendimento para a equipe do "
                    f"**Departamento {nome_depto}**. Em instantes um de nossos especialistas dará sequência à sua solicitação!"
                ).strip()

            corpo_resposta = aplicar_diretriz_saudacao_turno(
                texto_resposta=corpo_resposta,
                ja_saudou=ja_saudou,
                saudacao_periodo=saudacao_periodo,
                nome_contato=contexto.nome_contato
            )

        # 7. Geração do Briefing Privado para a Equipe
        briefing = gerar_briefing_privado(
            contexto=contexto,
            area_destino=area_identificada,
            resumo_demanda=resumo_demanda,
            dt_triagem=dt_ref,
            anexo_tipo=anexo_tipo
        )

        return AiTriageResult(
            area_destino=area_identificada,
            resposta_cliente=corpo_resposta,
            resumo_demanda=resumo_demanda,
            precisa_fallback_menu=False,
            fora_expediente=fora_expediente,
            desambiguar_empresas=False,
            briefing_nota_privada=briefing,
            is_admin=is_admin
        )

    async def rotear_departamento(
        self,
        area_destino: str,
        phone_number: str,
        contact_name: str,
        contact_email: Optional[str],
        briefing_nota_privada: str,
        resumo_demanda: str,
        conversation_id_origem: int
    ) -> bool:
        """
        Passo 4: Executa o roteamento interno VIP:
        1. Sincroniza/cria o contato na conta de destino.
        2. Cria/obtém a conversa na conta de destino.
        3. Anexa o Briefing VIP como Nota Privada (private=True).
        4. Garante que a nova conversa está ABERTA.
        5. Injeta no Meta Webhook (janela 24h aberta para a equipe responder).
        6. Registra no cache de departamento ativo.
        7. Encerra a conversa de triagem na Conta 1 (status resolved).
        """
        if area_destino not in MATRIZ_DEPARTAMENTOS:
            logger.error(f"[AiTriageService] Área de destino inválida: {area_destino}")
            return False

        dept_info = MATRIZ_DEPARTAMENTOS[area_destino]
        meta_account_id = dept_info["conta_id"]
        meta_inbox_id = dept_info["inbox_id"]
        target_inbox_phone = dept_info["telefone_meta"]

        logger.info(f"[AiTriageService] Roteando {phone_number} para Área {area_destino} (Conta #{meta_account_id})...")

        # 1. Contato na conta de destino
        new_contact_id = await chatwoot_service.get_or_create_contact(
            name=contact_name or "Cliente WhatsApp",
            email=contact_email or "",
            phone_number=phone_number,
            account_id=meta_account_id,
            inbox_id=meta_inbox_id
        )
        if not new_contact_id:
            logger.error(f"[AiTriageService] Falha ao obter/criar contato na Conta #{meta_account_id}")
            return False

        # 2. Conversa na conta de destino
        new_conv_id = await chatwoot_service.get_or_create_conversation(
            contact_id=new_contact_id,
            account_id=meta_account_id,
            inbox_id=meta_inbox_id
        )
        if not new_conv_id:
            logger.error(f"[AiTriageService] Falha ao obter/criar conversa na Conta #{meta_account_id}")
            return False

        # 3. Anexar Briefing VIP como Nota Privada visível à equipe
        if briefing_nota_privada:
            try:
                await chatwoot_service._request(
                    method="POST",
                    endpoint=f"conversations/{new_conv_id}/messages",
                    data={
                        "content": briefing_nota_privada,
                        "message_type": "outgoing",
                        "private": True
                    },
                    account_id=meta_account_id
                )
            except Exception as e:
                logger.error(f"[AiTriageService] Erro ao injetar nota privada no depto #{meta_account_id}: {e}")

        # 4. Garantir status open
        await lifecycle_service.garantir_conversa_aberta(
            conversation_id=new_conv_id,
            account_id=meta_account_id,
            phone_number=phone_number
        )

        # 5. Injetar no Meta Webhook (Janela 24h aberta)
        msg_demanda = f"Atendimento triado via IA: {resumo_demanda}"
        await chatwoot_service.inject_incoming_whatsapp_message(
            inbox_phone_number=target_inbox_phone,
            customer_phone=phone_number,
            customer_name=contact_name or "Cliente WhatsApp",
            content=msg_demanda
        )

        # 6. Registrar cache de departamento ativo
        chatwoot_service.registrar_ativo_departamento(phone_number, meta_account_id, new_conv_id)

        # 7. Tratamento da conversa de triagem na Conta 1
        if conversation_id_origem:
            try:
                if is_admin_phone(phone_number):
                    # Para administrador em testes: mantém aberta com trava anti-Typebot na Conta 1
                    await lifecycle_service.travar_bot_conta_principal(phone_number)
                else:
                    await chatwoot_service.toggle_conversation_status(
                        conversation_id_origem,
                        status="resolved",
                        account_id=settings.CHATWOOT_ACCOUNT_ID
                    )
                await chatwoot_service.add_conversation_labels(
                    conversation_id_origem,
                    [f"triado_{area_destino.lower()}"],
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
            except Exception as e:
                logger.warning(f"[AiTriageService] Erro ao tratar conversa #{conversation_id_origem} na Conta 1: {e}")

        logger.info(f"[AiTriageService] Roteamento para {area_destino} (Conta #{meta_account_id}, Conv #{new_conv_id}) concluído com sucesso!")
        return True

    async def interceptar_e_processar(self, payload: dict, db: Session) -> bool:
        """
        Passo 3: Intercepta mensagens recebidas na Conta 1 (WhatsApp Oficial) para atendimento com IA Nativa.
        Retorna True se a mensagem foi tratada pela IA (impedindo fallback para o Typebot).
        """
        if not settings.AI_TRIAGE_ENABLED:
            return False

        event = payload.get("event")
        message_type = payload.get("message_type")
        if event != "message_created" or message_type != "incoming":
            return False

        conversation = payload.get("conversation") or {}
        conversation_id = conversation.get("id") or payload.get("conversation_id")
        account_id = payload.get("account", {}).get("id") or conversation.get("account_id")

        if int(account_id or 0) != settings.CHATWOOT_ACCOUNT_ID:
            return False

        sender = payload.get("sender") or conversation.get("meta", {}).get("sender", {})
        phone_number = sender.get("phone_number") or conversation.get("meta", {}).get("sender", {}).get("phone_number")
        if not phone_number and conversation_id:
            try:
                conv_info = await chatwoot_service._request("GET", f"conversations/{conversation_id}", account_id=account_id)
                if conv_info:
                    c_meta = (conv_info.get("payload") or conv_info).get("meta", {})
                    phone_number = c_meta.get("sender", {}).get("phone_number")
            except Exception as e:
                logger.error(f"[AiTriageService] Erro ao buscar telefone da conversa #{conversation_id}: {e}")

        if not phone_number:
            return False

        # Checagem de Whitelist (Piloto Canary P0)
        is_admin = is_admin_phone(phone_number)
        if settings.AI_TRIAGE_WHITELIST_ONLY and not is_admin:
            logger.info(f"[AiTriageService] Telefone {phone_number} não está na whitelist de administradores. Ignorando interceptação (Typebot ativo).")
            return False

        content = (payload.get("content") or "").strip()
        contact_name = sender.get("name") or "Cliente WhatsApp"
        contact_email = sender.get("email")

        # Detecção de Anexos e Mensagens de Áudio
        attachments = payload.get("attachments") or conversation.get("attachments") or []
        anexo_tipo = None
        audio_bytes = None

        if isinstance(attachments, list):
            for att in attachments:
                if not isinstance(att, dict):
                    continue
                ft = (att.get("file_type") or "").lower()
                data_url = att.get("data_url") or att.get("file_url") or ""
                if ft in ("audio", "voice") or data_url.endswith((".oga", ".ogg", ".mp3", ".wav", ".m4a")):
                    anexo_tipo = "audio"
                    if data_url:
                        try:
                            if data_url.startswith("/"):
                                data_url = f"{settings.CHATWOOT_BASE_URL.rstrip('/')}{data_url}"
                            async with httpx.AsyncClient(timeout=4.0) as client:
                                resp_audio = await client.get(data_url)
                                if resp_audio.status_code == 200:
                                    audio_bytes = resp_audio.content
                        except Exception as e_dl:
                            logger.warning(f"[AiTriageService] Não foi possível baixar áudio para transcrição: {e_dl}")
                    break
                elif ft in ("file", "image") or data_url.endswith((".pdf", ".png", ".jpg", ".jpeg", ".docx")):
                    if not anexo_tipo:
                        anexo_tipo = "documento" if ft == "file" or data_url.endswith(".pdf") else "imagem"

        # Recuperar estado de sessão em memória se houver (para desambiguação multi-empresa e turnos de diálogo)
        import time
        agora_ts = time.time()
        digits = re.sub(r'[^0-9]', '', str(phone_number))
        sessao = self._session_states.get(digits) or {}

        # 1. Expiração por inatividade (20 minutos)
        if sessao and (agora_ts - sessao.get("updated_at", 0) > 1200):
            sessao = {}
            self._session_states.pop(digits, None)

        # 2. Se a mensagem for uma saudação pura de abertura ("Olá", "Oi", "Bom dia", etc.), força Turno 1
        eh_gatilho_abertura = eh_mensagem_abertura(content)

        # Determina se a IA já enviou saudação nesta conversa (controle de turno)
        ja_saudou = False
        if eh_gatilho_abertura:
            ja_saudou = False
            if sessao:
                sessao["ja_saudou"] = False
        elif conversation_id and sessao.get("conversation_id") == conversation_id and "ja_saudou" in sessao:
            ja_saudou = bool(sessao.get("ja_saudou", False))
        elif conversation_id:
            # Fallback de persistência caso o worker tenha reiniciado durante a conversa
            try:
                from app.core.chatwoot_service import extract_conversations_payload
                msgs_resp = await chatwoot_service._request("GET", f"conversations/{conversation_id}/messages", account_id=settings.CHATWOOT_ACCOUNT_ID)
                payload_msgs = extract_conversations_payload(msgs_resp) if msgs_resp else []
                ja_saudou = verificar_se_ja_saudou_pelo_historico(payload_msgs, agora_ts)
            except Exception as e_hist:
                logger.debug(f"[AiTriageService] Verificação de histórico de mensagens ignorada: {e_hist}")

        empresa_escolhida_id = None
        if sessao and sessao.get("stage") == "awaiting_company":
            # Verificar se o cliente respondeu o número ou nome da empresa
            empresas = sessao.get("empresas", [])
            for idx, emp in enumerate(empresas):
                num_opcao = str(idx + 1)
                if content.strip() == num_opcao or emp.nome_exibicao.lower() in content.lower():
                    empresa_escolhida_id = emp.id
                    sessao.pop("stage", None)
                    sessao.pop("empresas", None)
                    break

        logger.info(f"[AiTriageService] Interceptando mensagem de {phone_number} (Admin={is_admin}, JaSaudou={ja_saudou}, Anexo={anexo_tipo}): '{content}'")

        # Executar triagem com controle de turno
        result = self.processar_triagem(
            db=db,
            telefone=phone_number,
            mensagem=content,
            audio_bytes=audio_bytes,
            anexo_tipo=anexo_tipo,
            empresa_id_escolhida=empresa_escolhida_id,
            ja_saudou=ja_saudou,
            nome_remetente=contact_name
        )

        if result.is_reset:
            self._session_states[digits] = {
                "conversation_id": conversation_id,
                "ja_saudou": False,
                "reset_at": agora_ts,
                "updated_at": agora_ts
            }
            if conversation_id:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=result.resposta_cliente,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
            return True

        if result.desambiguar_empresas:
            # Armazenar estado de sessão
            ctx = buscar_contexto_crm(db, phone_number)
            self._session_states[digits] = {
                "conversation_id": conversation_id,
                "ja_saudou": True,
                "stage": "awaiting_company",
                "empresas": ctx.empresas,
                "updated_at": agora_ts
            }
            if conversation_id:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=result.resposta_cliente,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
                from .lifecycle import lifecycle_service
                await lifecycle_service.travar_bot_conta_principal(phone_number)
            return True

        if result.precisa_fallback_menu:
            self._session_states[digits] = {
                "conversation_id": conversation_id,
                "ja_saudou": True,
                "updated_at": agora_ts
            }
            if conversation_id:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=result.resposta_cliente,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )
                from .lifecycle import lifecycle_service
                await lifecycle_service.travar_bot_conta_principal(phone_number)
            return True

        if result.area_destino:
            # 1. Enviar mensagem cordial ao cliente na Conta 1
            if conversation_id and result.resposta_cliente:
                await chatwoot_service.send_message_with_attachments(
                    conversation_id=conversation_id,
                    content=result.resposta_cliente,
                    is_private=False,
                    account_id=settings.CHATWOOT_ACCOUNT_ID
                )

            # 2. Roteamento interno VIP
            await self.rotear_departamento(
                area_destino=result.area_destino,
                phone_number=phone_number,
                contact_name=contact_name,
                contact_email=contact_email,
                briefing_nota_privada=result.briefing_nota_privada or "",
                resumo_demanda=result.resumo_demanda,
                conversation_id_origem=conversation_id
            )
            self._session_states.pop(digits, None)
            return True

        # 5. Diálogo Concierge Interativo (saudação / conversa inicial sem departamento definido, ex: "Olá", "Bom dia", "Quero falar no escritório")
        if conversation_id and result.resposta_cliente:
            logger.info(f"[AiTriageService] Enviando resposta cordial Concierge para {phone_number} na Conta 1: '{result.resposta_cliente[:80]}...'")
            self._session_states[digits] = {
                "conversation_id": conversation_id,
                "ja_saudou": True,
                "updated_at": agora_ts
            }
            await chatwoot_service.send_message_with_attachments(
                conversation_id=conversation_id,
                content=result.resposta_cliente,
                is_private=False,
                account_id=settings.CHATWOOT_ACCOUNT_ID
            )
            from .lifecycle import lifecycle_service
            await lifecycle_service.travar_bot_conta_principal(phone_number)
            return True

        return False


ai_triage_service = AiTriageService()
