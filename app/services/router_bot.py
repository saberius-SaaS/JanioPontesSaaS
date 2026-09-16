import logging
import re
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# Mapeamento de Palavras-Chave por Setor
KEYWORDS_MAP = {
    "fiscal": [
        "imposto", "nota fiscal", "nf", "danfe", "icms", "iss", "simples nacional",
        "guia", "das", "aliquota", "faturamento", "retencao", "tributo", "fiscal", "darf"
    ],
    "pessoal": [
        "folha", "holerite", "admissao", "demissao", "ferias", "fgts", "inss",
        "contra-cheque", "rescisao", "beneficio", "vt", "vr", "salario", "e-social",
        "esocial", "atestado", "pessoal", "dp", "rh"
    ],
    "societario": [
        "alteracao contratual", "cnpj", "abertura", "abrir empresa", "contrato social",
        "distrato", "fechamento", "inscricao estadual", "alvará", "alvara", "jucemg",
        "junta comercial", "societario", "socio"
    ],
    "contabil": [
        "balanço", "balanco", "dre", "extrato", "informe de rendimentos", "irpf",
        "irpj", "sped", "demostrativo", "contabilidade", "lucro", "contabil", "balancete"
    ],
    "diretoria": [
        "diretor", "diretoria", "janio", "reuniao", "urgente", "financeiro escritorio",
        "honorarios", "fatura escritorio"
    ]
}

MENU_TEXT = """Olá! Seja bem-vindo(a) ao nosso atendimento. 🤖

Para direcionarmos você para a equipe responsável, por favor digite o número da opção desejada:

1️⃣ - Setor Fiscal (Impostos, Notas Fiscais, Guias)
2️⃣ - Setor Pessoal / RH (Folha, Holerite, Férias, Rescisão)
3️⃣ - Setor Societário (Abertura, Alteração e CNPJ)
4️⃣ - Setor Contábil (Balanço, DRE, IRPF/IRPJ)
5️⃣ - Diretoria / Outros assuntos"""

MENU_OPTIONS_MAP = {
    "1": ("transferir_fiscal", "Fiscal"),
    "2": ("transferir_pessoal", "Pessoal"),
    "3": ("transferir_societario", "Societário"),
    "4": ("transferir_contabil", "Contábil"),
    "5": ("transferir_diretoria", "Diretoria"),
}

def classificar_mensagem_cliente(texto: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Analisa o texto do cliente.
    Retorna uma tupla: (tag_transferencia, nome_area) se identificou intenção ou número do menu,
    ou (None, None) se precisa enviar o menu.
    """
    if not texto:
        return None, None

    texto_lower = texto.strip().lower()

    # 1. Verificar se é uma resposta numérica ao menu (1 a 5)
    if texto_lower in MENU_OPTIONS_MAP:
        tag, area = MENU_OPTIONS_MAP[texto_lower]
        logger.info(f"[ROUTER BOT] Opção numérica '{texto_lower}' selecionada -> Area: {area}")
        return tag, area

    # 2. Análise de palavras-chave por relevância
    pontuacao = {area: 0 for area in KEYWORDS_MAP}

    for area, palavras in KEYWORDS_MAP.items():
        for kw in palavras:
            # Usa regex para buscar a palavra completa
            if re.search(r'\b' + re.escape(kw) + r'\b', texto_lower):
                pontuacao[area] += 1

    # Encontrar a área com maior número de correspondências
    melhor_area = max(pontuacao, key=pontuacao.get)
    maior_score = pontuacao[melhor_area]

    NOMES_AMIGAVEIS = {
        "fiscal": "Fiscal",
        "pessoal": "Pessoal",
        "societario": "Societário",
        "contabil": "Contábil",
        "diretoria": "Diretoria"
    }

    if maior_score > 0:
        tag = f"transferir_{melhor_area}"
        nome_area = NOMES_AMIGAVEIS.get(melhor_area, melhor_area.capitalize())
        logger.info(f"[ROUTER BOT] Intenção detectada para área '{nome_area}' (score: {maior_score}) pelo texto: '{texto}'")
        return tag, nome_area

    # Nenhuma intenção clara detectada -> Requer apresentação de menu
    return None, None
