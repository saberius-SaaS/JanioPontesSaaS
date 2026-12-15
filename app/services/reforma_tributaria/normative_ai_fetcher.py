"""
Consultor Legislativo via IA para Sincronização Normativa da Reforma Tributária.
Consulta Dados Abertos do Senado Federal e analisa com Gemini para propor alíquotas
vigentes de CBS e IBS para revisão e confirmação do contador.
"""
from typing import Dict, Any, List, Optional
import json
import logging

import httpx

from app.core.config import settings
from app.core.timezone import agora_br

logger = logging.getLogger(__name__)

try:
    import google.generativeai as genai
except ImportError:
    genai = None

SENADO_PESQUISA_URL = "https://legis.senado.leg.br/dadosabertos/materia/pesquisa/lista"


async def _buscar_materias_senado(ano: int) -> List[Dict[str, str]]:
    """Consulta matérias recentes (PRS) sobre Reforma Tributária/CBS/IBS no Senado Federal."""
    materias: List[Dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(
                SENADO_PESQUISA_URL,
                params={"sigla": "PRS", "ano": str(ano)},
                headers={"Accept": "application/json"},
            )
            if resp.status_code != 200:
                return materias
            payload = resp.json()
            lista = (
                payload.get("PesquisaBasicaMateria", {})
                .get("Materias", {})
                .get("Materia", [])
            )
            if isinstance(lista, dict):
                lista = [lista]
            termos = ("CBS", "IBS", "TRIBUT", "ALÍQUOTA", "ALIQUOTA", "REFORMA")
            for item in lista[:80]:
                ementa = str(item.get("EmentaMateria") or item.get("Ementa") or "")
                if any(t in ementa.upper() for t in termos):
                    materias.append({
                        "identificacao": str(item.get("DescricaoIdentificacaoMateria") or ""),
                        "ementa": ementa[:300],
                        "data": str(item.get("DataApresentacao") or ""),
                    })
                    if len(materias) >= 8:
                        break
    except Exception as exc:
        logger.warning(f"[NormativeAIFetcher] Falha ao consultar Dados Abertos do Senado: {exc}")
    return materias


def _sanitizar_proposta(dados: Dict[str, Any], pacote_base: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Valida limites numéricos e consistência da proposta retornada pela IA."""
    try:
        cbs = round(float(dados.get("aliquota_cbs", pacote_base["aliquota_cbs"])), 2)
        ibs = round(float(dados.get("aliquota_ibs", pacote_base["aliquota_ibs"])), 2)
        if not (0.0 < cbs <= 30.0 and 0.0 < ibs <= 35.0):
            return None
        total = round(cbs + ibs, 2)
        otimista = round(float(dados.get("aliquota_otimista", pacote_base["aliquota_otimista"])), 2)
        estressada = round(float(dados.get("aliquota_estressada", pacote_base["aliquota_estressada"])), 2)
        resumo = dados.get("resumo_alteracoes")
        if not isinstance(resumo, list) or not resumo:
            resumo = list(pacote_base["resumo_alteracoes"])

        return {
            "versao": str(dados.get("versao") or pacote_base["versao"])[:40],
            "titulo": str(dados.get("titulo") or pacote_base["titulo"])[:180],
            "fonte_normativa": str(dados.get("fonte_normativa") or "Resoluções SF / LC 214/2025")[:160],
            "aliquota_cbs": cbs,
            "aliquota_ibs": ibs,
            "aliquota_total_padrao": total,
            "aliquota_otimista": otimista,
            "aliquota_estressada": estressada,
            "resumo_alteracoes": [str(r)[:240] for r in resumo[:6]],
        }
    except (TypeError, ValueError):
        return None


async def consultar_normas_oficiais_ia(
    pacote_base: Dict[str, Any],
    parametros_atuais: Dict[str, float],
) -> Dict[str, Any]:
    """
    Consulta fontes legislativas públicas e IA Gemini para propor as alíquotas
    atualizadas de CBS e IBS. Nunca lança exceção; faz fallback seguro ao pacote local.
    """
    ano_atual = agora_br().year
    materias_senado = await _buscar_materias_senado(ano_atual)

    proposta_fallback = {
        "versao": pacote_base["versao"],
        "titulo": pacote_base["titulo"],
        "fonte_normativa": "Pacote Normativo Oficial Consolidado (Local)",
        "aliquota_cbs": float(pacote_base["aliquota_cbs"]),
        "aliquota_ibs": float(pacote_base["aliquota_ibs"]),
        "aliquota_total_padrao": float(pacote_base["aliquota_total_padrao"]),
        "aliquota_otimista": float(pacote_base["aliquota_otimista"]),
        "aliquota_estressada": float(pacote_base["aliquota_estressada"]),
        "resumo_alteracoes": list(pacote_base["resumo_alteracoes"]),
        "origem_busca": "PACOTE_LOCAL",
        "materias_senado_encontradas": len(materias_senado),
    }

    if not settings.GEMINI_API_KEY or genai is None:
        return proposta_fallback

    try:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel(
            model_name=settings.GEMINI_MODEL,
            generation_config={
                "temperature": 0.1,
                "max_output_tokens": 900,
                "response_mime_type": "application/json",
            },
        )
        prompt = (
            "Você é um especialista tributário brasileiro (EC 132/2023, LC 214/2025 e Resoluções do Senado Federal).\n"
            f"Data de referência atual: {agora_br().strftime('%Y-%m-%d')}.\n"
            f"Parâmetros atualmente gravados no sistema: {json.dumps(parametros_atuais, ensure_ascii=False)}.\n"
            f"Pacote base consolidado no sistema: {json.dumps(pacote_base, ensure_ascii=False)}.\n"
            f"Matérias recentes consultadas no Senado Federal (PRS {ano_atual}): {json.dumps(materias_senado, ensure_ascii=False)}.\n\n"
            "Com base nas normas oficiais vigentes da Reforma Tributária (incluindo a Resolução SF nº 61/2026 que fixou CBS em 10,50% e eventuais resoluções do Senado/Comitê Gestor do IBS), "
            "retorne exclusivamente um JSON válido com as chaves:\n"
            '{"versao": str, "titulo": str, "fonte_normativa": str, "aliquota_cbs": float, "aliquota_ibs": float, '
            '"aliquota_otimista": float, "aliquota_estressada": float, "resumo_alteracoes": [str, ...]}.\n'
            "Não invente alíquotas sem respaldo normativo; se não houver alteração mais recente que o pacote base, mantenha os valores do pacote base."
        )
        resp = model.generate_content(prompt)
        raw_text = (getattr(resp, "text", "") or "").strip()
        parsed = json.loads(raw_text)
        sanitizado = _sanitizar_proposta(parsed, pacote_base)
        if sanitizado:
            sanitizado["origem_busca"] = "IA_LEGISLATIVA"
            sanitizado["materias_senado_encontradas"] = len(materias_senado)
            return sanitizado
    except Exception as exc:
        logger.warning(f"[NormativeAIFetcher] Fallback para pacote local após erro na IA: {exc}")

    return proposta_fallback
