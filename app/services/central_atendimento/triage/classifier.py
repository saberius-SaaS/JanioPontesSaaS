"""
Classificador Semântico e Decodificador JSON da Triagem IA
Central de Atendimento - Janio Pontes Contabilidade
"""
import re
import json
import logging
from typing import Optional
from sqlalchemy.orm import Session

from .rules import MATRIZ_DEPARTAMENTOS

logger = logging.getLogger(__name__)


def parse_json_resposta(raw_text: str) -> dict:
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


def classificar_semantica_fallback(texto: str, db: Optional[Session] = None) -> Optional[str]:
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
            logger.debug(f"[AiTriageClassifier] Consulta ao dicionário dinâmico ignorada: {e_dict}")

    # Gatilhos Departamento Pessoal (inclui profissionais: Sílvia, Márcia)
    if any(k in t for k in [
        "silvia", "sílvia", "marcia", "márcia", "pessoal", "depto pessoal", "departamento pessoal",
        "folha", "salario", "salário", "ferias", "férias", "rescisao", "rescisão",
        "admissao", "admissão", "holerite", "contra cheque", "contracheque", "fgts",
        "esocial", "e-social", "ponto", "demissao", "demissão", "funcionario",
        "funcionário", "colaborador", "13º", "decimo terceiro", "décimo terceiro"
    ]):
        return "PESSOAL"

    # Gatilhos Departamento Fiscal (inclui profissionais: Jucélia, Fernanda Silva, Gabrielly)
    if any(k in t for k in [
        "jucelia", "jucélia", "fernanda", "fernanda silva", "gabrielly", "gabi", "fiscal", "depto fiscal", "departamento fiscal",
        "imposto", "impostos", "das", "simples nacional", "nota fiscal", "nf",
        "nfe", "nf-e", "icms", "iss", "livro fiscal", "sped fiscal", "retencao",
        "retenção", "tributo", "tributario", "tributário", "darf", "difal"
    ]):
        return "FISCAL"

    # Gatilhos Departamento Contábil (inclui profissionais: Cláudia, Vitória)
    if any(k in t for k in [
        "claudia", "cláudia", "vitoria", "vitória", "contabil", "contábil", "depto contabil", "departamento contabil",
        "balancete", "balanco", "balanço", "dre", "conciliacao", "conciliação",
        "fechamento contabil", "fechamento contábil", "irpj", "distribuicao de lucros",
        "distribuição de lucros", "contabilidade", "extrato bancario", "extrato bancário"
    ]):
        return "CONTABIL"

    # Gatilhos Departamento Societário (inclui profissionais: Alriane)
    if any(k in t for k in [
        "alriane", "cadastro", "societario", "societário", "depto societario", "departamento societario",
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
