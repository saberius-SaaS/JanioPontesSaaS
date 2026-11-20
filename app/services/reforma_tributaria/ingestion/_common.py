"""
Funções utilitárias comuns para ingestão de relatórios: conversão numérica,
extração de texto por extensão de arquivo, detecção de tipo de relatório e extração temporal.
"""
import io
import re
import csv
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


def parse_float_br(valor_str: Optional[str]) -> float:
    """Converte strings no padrão brasileiro (ex: 1.250.340,50 ou R$ 10.000,00) em float."""
    if not valor_str:
        return 0.0
    if isinstance(valor_str, (int, float)):
        return float(valor_str)

    # Remove R$, espaços, quebras de linha e caracteres invisíveis
    s = str(valor_str).replace("R$", "").replace("\xa0", "").strip()

    # Verifica padrão negativo (ex: (1.000,00) ou -1.000,00)
    is_negativo = False
    if s.startswith("(") and s.endswith(")"):
        is_negativo = True
        s = s[1:-1].strip()
    elif s.startswith("-"):
        is_negativo = True
        s = s[1:].strip()

    # Se contém vírgula como separador decimal (padrão BR: 1.234,56)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")

    # Remove qualquer caractere restante que não seja dígito ou ponto
    s = re.sub(r"[^\d.]", "", s)
    if not s:
        return 0.0
    try:
        val = float(s)
        return -val if is_negativo else val
    except ValueError:
        return 0.0


def extrair_texto_pdf(content: bytes) -> str:
    """Extrai texto de todas as páginas de um PDF usando pypdf."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        paginas_texto = []
        for page in reader.pages:
            txt = page.extract_text()
            if txt:
                paginas_texto.append(txt)
        return "\n".join(paginas_texto)
    except Exception as e:
        logger.error(f"[INGESTION] Falha ao extrair texto do PDF: {e}")
        return ""


def extrair_texto_xlsx(content: bytes) -> str:
    """Extrai conteúdo tabular de planilha XLSX usando openpyxl."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        linhas = []
        for sheetname in wb.sheetnames:
            ws = wb[sheetname]
            linhas.append(f"--- ABA: {sheetname} ---")
            for row in ws.iter_rows(values_only=True):
                cols = [str(c).strip() for c in row if c is not None and str(c).strip() != ""]
                if cols:
                    linhas.append(" | ".join(cols))
        return "\n".join(linhas)
    except Exception as e:
        logger.error(f"[INGESTION] Falha ao extrair texto do XLSX: {e}")
        return ""


def extrair_texto_csv(content: bytes) -> str:
    """Lê arquivo CSV/TXT detectando delimitador e codificação."""
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            decoded = content.decode(enc)
            return decoded
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="ignore")


def extrair_texto_arquivo(content: bytes, filename: str) -> str:
    """Extrai o texto bruto do arquivo de acordo com a extensão."""
    fn = filename.lower()
    if fn.endswith(".pdf"):
        if not content.startswith(b"%PDF"):
            return extrair_texto_csv(content)
        return extrair_texto_pdf(content)
    elif fn.endswith(".xlsx"):
        return extrair_texto_xlsx(content)
    elif fn.endswith(".csv") or fn.endswith(".txt"):
        return extrair_texto_csv(content)
    return ""


def identificar_tipo_relatorio(texto: str, filename: str) -> Tuple[str, str]:
    """
    Analisa os cabeçalhos e termos-chave para classificar o relatório.
    Retorna (tipo_relatorio_id, sistema_origem).
    """
    t_up = texto.upper()
    fn_up = filename.upper()
    fn_clean = re.sub(r"[\s._\-]+", "", fn_up)

    # 1. Extrato PGDAS-D
    if "PGDAS-D" in t_up or "EXTRATO DO SIMPLES NACIONAL" in t_up or "PROGRAMA GERADOR DO DOCUMENTO DE ARRECADACAO" in t_up or "PGDAS" in fn_clean:
        return "PGDAS_EXTRATO", "DOMINIO"

    # 2. Domínio DRE Analítica
    if "DEMONSTRAÇÃO DO RESULTADO" in t_up or "DEMONSTRACAO DO RESULTADO" in t_up or "DRE" in fn_clean or (
        re.search(r"\bDRE\b", t_up) and ("RECEITA BRUTA" in t_up or "CUSTO" in t_up)
    ):
        return "DOMINIO_DRE", "DOMINIO"

    # 3. Domínio Balancete
    if "BALANCETE" in fn_clean or "BALANCETE DE VERIFICAÇÃO" in t_up or "BALANCETE DE VERIFICACAO" in t_up or "BALANCETE ANALITICO" in t_up or (
        re.search(r"\bBALANCETE\b", t_up) and ("ATIVO" in t_up or "SALDO ATUAL" in t_up or "DÉBITO" in t_up or "DEBITO" in t_up)
    ):
        return "DOMINIO_BALANCETE", "DOMINIO"

    # 4. Domínio Serviços Prestados / Acompanhamento de Serviços
    if ("ACOMPANHAMENTO DE SERVIÇOS" in t_up or "ACOMPANHAMENTO DE SERVICOS" in t_up or (
        ("SERVIÇOS PRESTADOS" in t_up or "SERVICOS PRESTADOS" in t_up or "SERVIC" in fn_clean) and (
            "TOTAL CLIENTE" in t_up or "VALOR CONTABIL" in t_up or "VALOR CONTÁBIL" in t_up or "ISS" in t_up
        )
    )) and "FOLHA" not in fn_clean and "RESUMO DA FOLHA" not in t_up and "SAIDA" not in fn_clean:
        return "DOMINIO_SERVICOS", "DOMINIO"

    # 5. Domínio Acompanhamento de Saídas (Mercadorias e Produtos Industriais / ICMS)
    if ("ACOMPANHAMENTO DE SAÍDAS" in t_up or "ACOMPANHAMENTO DE SAIDAS" in t_up or (
        ("SAÍDAS" in t_up or "SAIDAS" in t_up or "SAIDA" in fn_clean) and (
            "ICMS" in t_up or "TOTAL CLIENTE" in t_up or "TOTAL GERAL" in t_up or "CFOP" in t_up or "VALOR CONTABIL" in t_up
        )
    )) and "FOLHA" not in fn_clean and "ENTRADA" not in fn_clean:
        return "DOMINIO_SAIDAS", "DOMINIO"

    # 6. Domínio Acompanhamento de Entradas (Matérias-primas e Insumos / Compras)
    if ("ACOMPANHAMENTO DE ENTRADAS" in t_up or (
        ("ENTRADAS" in t_up or "ENTRADA" in fn_clean) and (
            "TOTAL FORNECEDOR" in t_up or "TOTAL GERAL" in t_up or "CFOP" in t_up or "FORNECEDOR" in t_up
        ) and "JETTAX" not in fn_clean and "JETTAX" not in t_up
    )) and "FOLHA" not in fn_clean and "SAIDA" not in fn_clean:
        return "DOMINIO_ENTRADAS", "DOMINIO"

    # 7. Domínio Folha de Pagamento
    if "RESUMO DA FOLHA" in t_up or "FOLHA DE PAGAMENTO" in t_up or "TOTAL GERAL DA FOLHA" in t_up or (
        ("DOMINIO" in t_up or "DOMÍNIO" in t_up or "FOLHA" in fn_clean) and (
            "BASE INSS" in t_up or "SALÁRIO BASE" in t_up or "PRO-LABORE" in t_up or "PROVENTOS" in t_up
        )
    ):
        return "DOMINIO_FOLHA", "DOMINIO"

    # 8. Jettax Entradas / Insumos
    if ("JETTAX" in t_up or "JETTAX" in fn_clean) and (
        "CFOP" in t_up or "ENTRADA" in t_up or "VALOR CONTABIL" in t_up or "COMPRA" in t_up
    ):
        return "JETTAX_ENTRADAS", "JETTAX"

    # 9. Jettax Apuração Fiscal
    if ("JETTAX" in t_up or "JETTAX" in fn_clean or "APURACAO" in fn_clean) and (
        "APURAÇÃO" in t_up or "APURACAO" in t_up or "ALIQUOTA" in t_up or "PIS" in t_up
    ):
        return "JETTAX_APURACAO", "JETTAX"

    # 10. A10 Faturamento / Vendas
    if (re.search(r"\bA10\b", t_up) or "A10" in fn_clean) and (
        "VENDAS" in t_up or "FATURAMENTO" in t_up or "DESTINATARIO" in t_up
    ) or ("VENDAS POR CLIENTE" in t_up or "RELATORIO DE FATURAMENTO" in t_up):
        return "A10_FATURAMENTO", "A10"

    # Fallbacks baseados no nome do arquivo se o conteúdo for puramente tabular
    if "SAIDA" in fn_clean and "ENTRADA" not in fn_clean and "FOLHA" not in fn_clean:
        return "DOMINIO_SAIDAS", "DOMINIO"
    if "ENTRADA" in fn_clean and "SAIDA" not in fn_clean and "FOLHA" not in fn_clean:
        return "DOMINIO_ENTRADAS", "DOMINIO"
    if "SERVIC" in fn_clean and "FOLHA" not in fn_clean:
        return "DOMINIO_SERVICOS", "DOMINIO"
    if "FOLHA" in fn_clean:
        return "DOMINIO_FOLHA", "DOMINIO"
    if "DRE" in fn_clean:
        return "DOMINIO_DRE", "DOMINIO"
    if "BALANCETE" in fn_clean or "BALANCO" in fn_clean:
        return "DOMINIO_BALANCETE", "DOMINIO"
    if "COMPRA" in fn_clean:
        return "DOMINIO_ENTRADAS", "DOMINIO"
    if "FATURAMENTO" in fn_clean or "VENDA" in fn_clean:
        return "A10_FATURAMENTO", "A10"
    if "PGDAS" in fn_clean or "SIMPLES" in fn_clean:
        return "PGDAS_EXTRATO", "DOMINIO"

    return "OUTROS_DOCUMENTOS", "INDEFINIDO"


def extrair_periodo(texto: str) -> Optional[str]:
    """Extrai a competência ou período declarado no relatório."""
    if not texto:
        return None

    # 1. Se detectou múltiplas competências explícitas no documento:
    comps = re.findall(r"(?:Compet[êe]ncia|M[êe]s/Ano)\s*[:|;,\t=]?\s*(\d{2}/\d{4})", texto, re.IGNORECASE)
    comps_unicas = list(dict.fromkeys(comps))
    if len(comps_unicas) > 1:
        return f"{comps_unicas[0]} a {comps_unicas[-1]} ({len(comps_unicas)} meses)"

    # 2. Padrões de intervalo temporal e competências
    padroes = [
        r"Per[ií]odo\s*[:|;,\t=]?\s*(\d{2}/\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{2}/\d{4})",
        r"Per[ií]odo\s*[:|;,\t=]?\s*(\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{4})",
        r"Compet[êe]ncia\s*[:|;,\t=]?\s*(\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{4})",
        r"Exerc[ií]cio\s+em\s+(\d{2}/\d{2}/\d{4})",
        r"Compet[êe]ncia\s*[:|;,\t=]?\s*([A-Za-zç]+/\d{4}|\d{2}/\d{4})",
        r"Per[ií]odo\s*de\s*Apura[çc][aã]o\s*[:|;,\t=]?\s*(\d{2}/\d{4}|\d{2}/\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{2}/\d{4})",
        r"(\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{4})",
        r"(\d{2}/\d{2}/\d{4}\s*(?:a|-|at[eé])\s*\d{2}/\d{2}/\d{4})",
        r"Exerc[ií]cio\s*[:|;,\t=]?\s*(\d{4})",
        r"Ano[-\s]*Calend[aá]rio\s*[:|;,\t=]?\s*(\d{4})",
        r"\b(\d{2}/\d{4})\b"
    ]
    for padrao in padroes:
        match = re.search(padrao, texto, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None
