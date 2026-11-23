"""
Processador Central da Lógica de Triagem e IA Concierge
Central de Atendimento - Janio Pontes Contabilidade
"""
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any, Callable
from sqlalchemy.orm import Session

from app.core.timezone import agora_br, para_brasilia
from app.services.central_atendimento.ai_triage_crm_service import (
    AiTriageResult,
    buscar_contexto_crm
)
from .rules import (
    MATRIZ_DEPARTAMENTOS,
    GATILHOS_MENU_FALLBACK,
    verificar_expediente,
    obter_saudacao_periodo,
    aplicar_diretriz_saudacao_turno,
    is_admin_phone,
    gerar_briefing_privado,
    gerar_texto_menu_fallback
)
from .prompts import construir_prompt_concierge
from .classifier import parse_json_resposta, classificar_semantica_fallback

logger = logging.getLogger(__name__)


def processar_triagem_core(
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
    gemini_model: Any = None,
    classificar_semantica_fn: Optional[Callable] = None,
    parse_json_fn: Optional[Callable] = None,
    depto_recente: Optional[str] = None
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
    fn_classificar = classificar_semantica_fn or classificar_semantica_fallback
    fn_parse_json = parse_json_fn or parse_json_resposta

    dt_ref = para_brasilia(dt_evento or agora_br())
    is_admin = is_admin_phone(telefone)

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

    # 3. Desambiguação de Múltiplas Empresas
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

    instrucoes_concierge = construir_prompt_concierge(
        primeiro_nome=primeiro_nome,
        empresa_nome=empresa_nome,
        analistas_crm_str=analistas_crm_str,
        termos_extras_str=termos_extras_str,
        fora_expediente=fora_expediente,
        motivo_expediente=motivo_expediente,
        ja_saudou=ja_saudou,
        saudacao_periodo=saudacao_periodo,
        depto_recente=depto_recente
    )

    # Detecção rápida de continuidade do atendimento anterior com o depto recente
    clean_lower = clean_msg.lower().strip()
    termos_continuidade = ["continuar", "prosseguir", "mesmo assunto", "mesmo setor", "o mesmo", "aquele mesmo"]
    eh_confirmacao_continuidade = (
        (
            any(termo in clean_lower for termo in termos_continuidade)
            or clean_lower in ("sim", "sim!", "sim por favor", "sim, por favor", "com certeza", "isso", "pode ser", "positivo")
            or clean_lower.startswith("sim,")
            or clean_lower.startswith("sim ")
        )
        and not any(neg in clean_lower for neg in ["não", "nao", "outro", "outra", "novo", "nova", "diferente"])
    )

    if eh_confirmacao_continuidade and depto_recente and depto_recente in MATRIZ_DEPARTAMENTOS:
        area_identificada = depto_recente
        nome_depto = MATRIZ_DEPARTAMENTOS[area_identificada]["nome"]
        resposta_ia = f"Perfeito! Já estou te reconectando com a equipe do **Departamento {nome_depto}** para dar sequência ao seu atendimento."
        resumo_demanda = f"Cliente optou por dar continuidade ao atendimento recente com o Departamento {nome_depto}."
    elif gemini_model and audio_bytes:
        try:
            part_audio = {"mime_type": "audio/ogg", "data": audio_bytes}
            resposta_gemini = gemini_model.generate_content([instrucoes_concierge, part_audio])
            data_json = fn_parse_json(resposta_gemini.text)
            c_area = data_json.get("area")
            if c_area in MATRIZ_DEPARTAMENTOS:
                area_identificada = c_area
            resposta_ia = data_json.get("resposta_cliente")
            resumo_demanda = data_json.get("resumo") or "Mensagem de áudio do cliente"
        except Exception as ex_audio:
            logger.warning(f"[AiTriageProcessor] Erro ao transcrever áudio com Gemini: {ex_audio}")
            area_identificada = fn_classificar(clean_msg, db=db)
    elif gemini_model and clean_msg:
        try:
            resposta_gemini = gemini_model.generate_content([instrucoes_concierge, clean_msg])
            data_json = fn_parse_json(resposta_gemini.text)
            c_area = data_json.get("area")
            if c_area in MATRIZ_DEPARTAMENTOS:
                area_identificada = c_area
            resposta_ia = data_json.get("resposta_cliente")
            resumo_demanda = data_json.get("resumo") or clean_msg
        except Exception as ex_gemini:
            logger.warning(f"[AiTriageProcessor] Erro ao consultar Gemini, usando classificador semântico: {ex_gemini}")
            area_identificada = fn_classificar(clean_msg, db=db)
    else:
        area_identificada = fn_classificar(clean_msg, db=db)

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
            resp_fallback = aplicar_diretriz_saudacao_turno(
                texto_resposta=resposta_ia,
                ja_saudou=ja_saudou,
                saudacao_periodo=saudacao_periodo,
                nome_contato=contexto.nome_contato
            )
            precisa_menu = False
        else:
            if depto_recente and depto_recente in MATRIZ_DEPARTAMENTOS:
                nome_depto_ant = MATRIZ_DEPARTAMENTOS[depto_recente]["nome"]
                nome_saudacao = f", {primeiro_nome}" if primeiro_nome != "Cliente" else ""
                if ja_saudou:
                    resp_fallback = (
                        f"Vi que concluímos seu atendimento recente com o **Departamento {nome_depto_ant}**. "
                        f"Você gostaria de continuar tratando daquele assunto ou precisa de apoio com uma nova demanda?"
                    )
                else:
                    resp_fallback = (
                        f"{saudacao_periodo}{nome_saudacao}! Que bom falar com você novamente.\n"
                        f"Vi que concluímos seu atendimento recente com o **Departamento {nome_depto_ant}**. "
                        f"Você gostaria de continuar tratando daquele assunto ou precisa de apoio com uma nova demanda?"
                    )
            elif not clean_msg and anexo_tipo in ("documento", "imagem"):
                if ja_saudou:
                    resp_fallback = "Recebi o seu documento! Para qual departamento você gostaria de encaminhá-lo ou do que você precisa a respeito dele?"
                else:
                    nome_saudacao = f", {primeiro_nome}" if primeiro_nome != "Cliente" else ""
                    resp_fallback = f"{saudacao_periodo}{nome_saudacao}! Seja muito bem-vindo.\nRecebi o seu documento! Para qual departamento você gostaria de encaminhá-lo ou do que você precisa a respeito dele?"
            elif ja_saudou:
                resp_fallback = "No que posso te ajudar agora? Conte-me em poucas palavras o que você precisa neste momento!"
            else:
                nome_saudacao = f", {primeiro_nome}" if primeiro_nome != "Cliente" else ""
                resp_fallback = f"{saudacao_periodo}{nome_saudacao}! Seja muito bem-vindo.\nNo que posso te ajudar agora? Conte-me em poucas palavras o que você precisa neste momento!"

            resp_fallback = aplicar_diretriz_saudacao_turno(
                texto_resposta=resp_fallback,
                ja_saudou=ja_saudou,
                saudacao_periodo=saudacao_periodo,
                nome_contato=contexto.nome_contato
            )
            precisa_menu = False

        demanda_desc = clean_msg or ("Documento anexado pelo cliente aguardando definição de setor" if anexo_tipo in ("documento", "imagem") else "")
        return AiTriageResult(
            resposta_cliente=resp_fallback,
            resumo_demanda=demanda_desc,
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
        anexo_tipo=anexo_tipo,
        anexos=anexos,
        depto_recente=depto_recente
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
