"""
Serviço de Ingestão e Extração Inteligente de Relatórios Fiscais e Contábeis.
Suporta relatórios em PDF, Excel (.xlsx) e CSV dos sistemas Domínio, Jettax e A10.
Executa identificação heurística de cabeçalhos, extração de valores e validação temporal.
"""
import io
import re
import csv
import logging
from typing import Dict, Any, List, Optional, Tuple

from .balancete_tax_extractor import BalanceteTaxExtractor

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
    else:
        # Se não tem vírgula, pode ser decimal americano (1234.56) ou inteiro
        pass
    
    # Remove qualquer caractere restante que não seja dígito ou ponto
    s = re.sub(r"[^\d.]", "", s)
    if not s:
        return 0.0
    try:
        val = float(s)
        return -val if is_negativo else val
    except ValueError:
        return 0.0


class ReportIngestionService:
    """Motor de extração multi-formato para Domínio, Jettax e A10."""

    @classmethod
    def extrair_texto_arquivo(cls, content: bytes, filename: str) -> str:
        """Extrai o texto bruto do arquivo de acordo com a extensão."""
        fn = filename.lower()
        if fn.endswith(".pdf"):
            if not content.startswith(b"%PDF"):
                return cls._extrair_texto_csv(content)
            return cls._extrair_texto_pdf(content)
        elif fn.endswith(".xlsx"):
            return cls._extrair_texto_xlsx(content)
        elif fn.endswith(".csv") or fn.endswith(".txt"):
            return cls._extrair_texto_csv(content)
        return ""

    @classmethod
    def _extrair_texto_pdf(cls, content: bytes) -> str:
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

    @classmethod
    def _extrair_texto_xlsx(cls, content: bytes) -> str:
        """Extrai conteúdo tabular de planilha XLSX usando openpyxl."""
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            linhas = []
            for sheetname in wb.sheetnames:
                ws = wb[sheetname]
                linhas.append(f"--- ABA: {sheetname} ---")
                for row in ws.iter_rows(values_only=True):
                    # Filtra células não vazias
                    cols = [str(c).strip() for c in row if c is not None and str(c).strip() != ""]
                    if cols:
                        linhas.append(" | ".join(cols))
            return "\n".join(linhas)
        except Exception as e:
            logger.error(f"[INGESTION] Falha ao extrair texto do XLSX: {e}")
            return ""

    @classmethod
    def _extrair_texto_csv(cls, content: bytes) -> str:
        """Lê arquivo CSV/TXT detectando delimitador e codificação."""
        for enc in ["utf-8", "latin-1", "cp1252"]:
            try:
                decoded = content.decode(enc)
                return decoded
            except UnicodeDecodeError:
                continue
        return content.decode("utf-8", errors="ignore")

    @classmethod
    def identificar_tipo_relatorio(cls, texto: str, filename: str) -> Tuple[str, str]:
        """
        Analisa os cabeçalhos e termos-chave para classificar o relatório.
        Retorna (tipo_relatorio_id, sistema_origem).
        """
        t_up = texto.upper()
        fn_up = filename.upper()
        # Normaliza o nome do arquivo removendo pontuações e espaços para checagem de siglas (ex: "D. R. E..PDF" -> "DREPDF")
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
        # Usa \bA10\b para evitar falsos positivos com códigos contábeis internos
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

    @classmethod
    def extrair_periodo(cls, texto: str) -> Optional[str]:
        """Extrai a competência ou período declarado no relatório."""
        if not texto:
            return None

        # 1. Se detectou múltiplas competências explícitas no documento (ex: 10/2025 até 09/2026):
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

    @classmethod
    def processar_relatorio(
        cls,
        content: bytes,
        filename: str,
        tipo_forcado: Optional[str] = None,
        sistema_sugerido: Optional[str] = None,
        regime: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Processa um único relatório: extrai texto, identifica tipo, competência
        e os valores tributários/financeiros específicos.
        """
        texto = cls.extrair_texto_arquivo(content, filename)
        if not texto:
            return {
                "sucesso": False,
                "erro": "Não foi possível extrair texto do documento ou arquivo está vazio.",
                "filename": filename
            }

        tipo_rel, sistema = cls.identificar_tipo_relatorio(texto, filename)

        if tipo_forcado:
            tipo_rel = tipo_forcado
            if sistema == "INDEFINIDO":
                if tipo_rel.startswith("DOMINIO") or tipo_rel in ("PGDAS_EXTRATO", "FATURAMENTO_DESTINATARIOS"):
                    sistema = "DOMINIO"
                elif tipo_rel.startswith("JETTAX"):
                    sistema = "JETTAX"
                elif tipo_rel.startswith("A10"):
                    sistema = "A10"
        elif sistema_sugerido:
            if sistema == "INDEFINIDO":
                sistema = sistema_sugerido
            # Se não conseguiu identificar tipo específico, mas sabe o sistema de origem, refina pelo nome
            if tipo_rel == "OUTROS_DOCUMENTOS":
                fn_up = filename.upper()
                fn_clean = re.sub(r"[\s._\-]+", "", fn_up)
                if sistema_sugerido == "DOMINIO":
                    if "SAIDA" in fn_clean:
                        tipo_rel = "DOMINIO_SAIDAS"
                    elif "ENTRADA" in fn_clean or "COMPRA" in fn_clean:
                        tipo_rel = "DOMINIO_ENTRADAS"
                    elif "SERVIC" in fn_clean and "FOLHA" not in fn_clean:
                        tipo_rel = "DOMINIO_SERVICOS"
                    elif "FOLHA" in fn_clean:
                        tipo_rel = "DOMINIO_FOLHA"
                    elif "DRE" in fn_clean:
                        tipo_rel = "DOMINIO_DRE"
                    elif "BALANCETE" in fn_clean or "BALANCO" in fn_clean:
                        tipo_rel = "DOMINIO_BALANCETE"
                    elif "PGDAS" in fn_clean or "SIMPLES" in fn_clean:
                        tipo_rel = "PGDAS_EXTRATO"
                elif sistema_sugerido == "JETTAX":
                    if "ENTRADA" in fn_clean or "COMPRA" in fn_clean or "CFOP" in fn_clean:
                        tipo_rel = "JETTAX_ENTRADAS"
                    elif "APURA" in fn_clean or "TRIBUTO" in fn_clean:
                        tipo_rel = "JETTAX_APURACAO"
                elif sistema_sugerido == "A10":
                    tipo_rel = "A10_FATURAMENTO"

        periodo = cls.extrair_periodo(texto)
        valores_extraidos: Dict[str, float] = {}

        if tipo_rel == "DOMINIO_SAIDAS":
            valores_extraidos = cls._extrair_dados_dominio_saidas(texto)
        elif tipo_rel == "DOMINIO_ENTRADAS":
            valores_extraidos = cls._extrair_dados_dominio_entradas(texto)
        elif tipo_rel == "DOMINIO_FOLHA":
            valores_extraidos = cls._extrair_dados_folha(texto)
        elif tipo_rel in ("DOMINIO_SERVICOS", "FATURAMENTO_DESTINATARIOS"):
            valores_extraidos = cls._extrair_dados_dominio_servicos(texto)
            if not valores_extraidos or (valores_extraidos.get("percentual_b2b", 0) == 0 and valores_extraidos.get("faturamento_anual_total", 0) == 0):
                alt = cls._extrair_dados_faturamento_a10(texto)
                if alt:
                    valores_extraidos.update(alt)
        elif tipo_rel == "DOMINIO_DRE":
            valores_extraidos = cls._extrair_dados_dre(texto)
        elif tipo_rel == "DOMINIO_BALANCETE":
            valores_extraidos = cls._extrair_dados_balancete(texto, regime=regime)
        elif tipo_rel == "A10_FATURAMENTO":
            valores_extraidos = cls._extrair_dados_faturamento_a10(texto)
        elif tipo_rel == "JETTAX_ENTRADAS":
            valores_extraidos = cls._extrair_dados_jettax_entradas(texto)
            if not valores_extraidos or not valores_extraidos.get("compras_insumos_com_credito"):
                alt_ent = cls._extrair_dados_dominio_entradas(texto)
                if alt_ent:
                    valores_extraidos.update(alt_ent)
        elif tipo_rel == "JETTAX_APURACAO":
            valores_extraidos = cls._extrair_dados_jettax_apuracao(texto)
        elif tipo_rel == "PGDAS_EXTRATO":
            valores_extraidos = cls._extrair_dados_pgdas(texto)

        return {
            "sucesso": True,
            "tipo_relatorio": tipo_rel,
            "sistema_origem": sistema,
            "nome_arquivo": filename,
            "periodo_detectado": periodo,
            "dados_extraidos": valores_extraidos,
            "tamanho_bytes": len(content)
        }

    @classmethod
    def _extrair_total_bloco_folha(cls, bloco: str) -> float:
        """
        Extrai o total de proventos + encargos de um bloco mensal de folha.
        Prioridades:
        1. Custo Total da Empresa (já inclui salários e encargos patronais).
        2. Proventos + Encargos da Empresa (INSS patronal + FGTS + Terceiros/RAT).
        3. Total Geral da Folha / Total de Proventos.
        4. Base de Cálculo INSS / FGTS / Salários.
        5. Total Líquido.
        """
        # 1. Custo Total da Empresa
        m_custo = re.search(r"(?:Custo\s+Total(?:\s+da\s+Empresa)?|Total\s+Custo\s+Empresa)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
        if m_custo:
            val = parse_float_br(m_custo.group(1))
            if val > 0:
                return val

        # 2. Total de Proventos / Total da Folha
        proventos = 0.0
        padroes_proventos = [
            r"Total\s+(?:Geral\s+)?(?:da\s+Folha|de\s+Proventos|Proventos|de\s+Vencimentos|Vencimentos)\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
            r"Total\s+de\s+Sal[aá]rios\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
            r"Sal[aá]rio\s+Base\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
        ]
        for p in padroes_proventos:
            m = re.search(p, bloco, re.IGNORECASE)
            if m:
                val = parse_float_br(m.group(1))
                if val > proventos:
                    proventos = val

        # 3. Encargos da Empresa (INSS Empresa, FGTS, RAT, Outras Entidades)
        encargos = 0.0
        padroes_encargos = [
            r"(?:Total\s+(?:Geral\s+)?(?:de\s+)?Encargos(?:\s+da\s+Empresa)?|Encargos\s+da\s+Empresa|Total\s+da\s+Guia\s+INSS)\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
            r"Total\s+Empresa\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
        ]
        for p in padroes_encargos:
            m = re.search(p, bloco, re.IGNORECASE)
            if m:
                val = parse_float_br(m.group(1))
                if val > encargos:
                    encargos = val

        # Se encontrou encargos explícitos, soma com os proventos
        if proventos > 0 and encargos > 0:
            return proventos + encargos
        elif proventos > 0:
            return proventos

        # 4. Fallback: Base de Cálculo INSS ou FGTS
        m_base_inss = re.search(r"Base\s+(?:de\s+C[aá]lculo\s+)?INSS\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
        if m_base_inss:
            val = parse_float_br(m_base_inss.group(1))
            if val > 0:
                return val

        m_base_fgts = re.search(r"Base\s+FGTS\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
        if m_base_fgts:
            val = parse_float_br(m_base_fgts.group(1))
            if val > 0:
                return val

        # 5. Fallback: Total Líquido
        m_liq = re.search(r"Total\s+L[ií]quido\s*[:|;,\t=]?\s*([R$\s\d.,]+)", bloco, re.IGNORECASE)
        if m_liq:
            val = parse_float_br(m_liq.group(1))
            if val > 0:
                return val

        # 6. Fallback: Padrão com valor no início da linha (ex: "4.988,54Total:")
        m_antes = re.search(r"(?m)^\s*([\d.,]+)\s*Total\s*:", bloco, re.IGNORECASE)
        if m_antes:
            return parse_float_br(m_antes.group(1))

        return 0.0

    @classmethod
    def _extrair_dados_folha(cls, texto: str) -> Dict[str, float]:
        """
        Extrai despesas anuais com folha de pagamento, encargos e pró-labore.
        Suporta:
        1. Resumo consolidado do período no final do documento.
        2. Relatórios multi-competência / multi-mês (iteração e soma de todos os meses).
        3. Folha de mês avulso (anualização por 13.33).
        """
        valores: Dict[str, float] = {}
        if not texto:
            return valores

        # 1. Procura por resumo consolidado anual explícito no final do relatório
        padroes_consolidado_anual = [
            r"(?:Total\s+Geral\s+do\s+Per[ií]odo|Total\s+Consolidado|Acumulado\s+(?:do\s+Ano|do\s+Exerc[ií]cio|do\s+Per[ií]odo))\s*[:|;,\t=]?\s*([R$\s\d.,]+)",
            r"(?:Custo\s+Total\s+do\s+Per[ií]odo|Total\s+Anual\s+da\s+Folha)\s*[:|;,\t=]?\s*([R$\s\d.,]+)"
        ]
        for p in padroes_consolidado_anual:
            m = re.search(p, texto, re.IGNORECASE)
            if m:
                val = parse_float_br(m.group(1))
                if val > 0:
                    valores["despesas_folha_salarios"] = round(val, 2)
                    return valores

        # 2. Identificação de múltiplas competências (ex: 10/2025, 11/2025, ..., 09/2026)
        comps_encontradas = re.findall(
            r"(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*(\d{2}/\d{4})",
            texto,
            re.IGNORECASE
        )
        comps_unicas = list(dict.fromkeys(comps_encontradas))

        if len(comps_unicas) > 1:
            padrao_divisao = r"(?=(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*\d{2}/\d{4})"
            blocos = re.split(padrao_divisao, texto, flags=re.IGNORECASE)

            soma_competencias = 0.0
            meses_computados = 0

            for bloco in blocos:
                if not bloco.strip():
                    continue
                m_comp = re.search(r"(?:Compet[êe]ncia|M[êe]s/Ano|Folha\s+Mensal)\s*[:|;,\t=]?\s*(\d{2}/\d{4})", bloco, re.IGNORECASE)
                if not m_comp:
                    continue

                val_bloco = cls._extrair_total_bloco_folha(bloco)
                if val_bloco > 0:
                    soma_competencias += val_bloco
                    meses_computados += 1

            if soma_competencias > 0:
                valores["despesas_folha_salarios"] = round(soma_competencias, 2)
                return valores

        # 3. Caso não tenha conseguido dividir por competências ou seja relatório de bloco único:
        total_folha = cls._extrair_total_bloco_folha(texto)

        # 4. Anualização para folha declaradamente mensal de competência única
        is_mensal = bool(re.search(r"Folha\s+Mensal|Compet[êe]ncia\s*:\s*\d{2}/\d{4}", texto, re.IGNORECASE))
        is_periodo_longo = bool(re.search(r"(?:a|-|at[eé])\s*\d{2}/\d{4}|Anual|12\s*Meses|Exerc[ií]cio", texto, re.IGNORECASE))

        if total_folha > 0:
            if is_mensal and not is_periodo_longo:
                valores["despesas_folha_salarios"] = round(total_folha * 13.33, 2)
            else:
                valores["despesas_folha_salarios"] = round(total_folha, 2)
        return valores

    @classmethod
    def _extrair_dados_dre(cls, texto: str) -> Dict[str, float]:
        """Extrai Receita Bruta, Serviços, Produtos, Custos/Insumos e Folha da DRE Analítica."""
        valores: Dict[str, float] = {}

        # 1. Receita Bruta: prioriza padrão direto "Receita Bruta: R$ 3.200.000,00"
        m_rec_depois = re.search(r"RECEITA\s+(?:OPERACIONAL\s+)?BRUTA\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        fat_total = parse_float_br(m_rec_depois.group(1)) if m_rec_depois else 0.0

        # Se não encontrou, busca valor no início da mesma linha (ex: "1.972.536,65TOTAL RECEITA BRUTA")
        if fat_total == 0.0:
            m_rec_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:TOTAL\s+)?RECEITA\s+(?:OPERACIONAL\s+)?BRUTA", texto, re.IGNORECASE)
            if m_rec_antes:
                fat_total = parse_float_br(m_rec_antes.group(1))

        if fat_total > 0:
            valores["faturamento_anual_total"] = fat_total

        # 2. Serviços Prestados
        m_serv_depois = re.search(r"(?:Receita\s+de\s+|Prestação\s+de\s+)?Servi[çc]os\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        serv_total = parse_float_br(m_serv_depois.group(1)) if m_serv_depois else 0.0
        if serv_total == 0.0:
            m_serv_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:SERVICOS\s+PRESTADOS|PRESTACAO\s+DE\s+SERVICOS)", texto, re.IGNORECASE)
            if m_serv_antes:
                serv_total = parse_float_br(m_serv_antes.group(1))
        if serv_total > 0:
            valores["faturamento_servicos"] = serv_total
        elif fat_total > 0 and ("SERVICOS" in texto.upper() or "SERVIÇOS" in texto.upper()):
            valores["faturamento_servicos"] = fat_total

        # 3. Comércio / Produtos
        m_prod_depois = re.search(r"(?:Venda\s+de\s+|Com[eé]rcio\s+de\s+)?(?:Mercadorias|Produtos)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        prod_total = parse_float_br(m_prod_depois.group(1)) if m_prod_depois else 0.0
        if prod_total == 0.0:
            m_prod_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:VENDA\s+DE\s+MERCADORIAS|COMERCIO|PRODUTOS)", texto, re.IGNORECASE)
            if m_prod_antes:
                prod_total = parse_float_br(m_prod_antes.group(1))
        if prod_total > 0:
            valores["faturamento_produtos"] = prod_total

        # 4. Custos e Insumos
        m_custo_depois = re.search(r"(?:Custo\s+das\s+Mercadorias|Custo\s+dos\s+Servi[çc]os|Insumos\s+e\s+Mat[eé]rias\s+Primas)\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
        custo_total = parse_float_br(m_custo_depois.group(1)) if m_custo_depois else 0.0
        if custo_total == 0.0:
            m_custo_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:TOTAL\s+)?(?:CUSTO(?:S)?\s+DOS\s+SERVI[ÇC]OS|CUSTO(?:S)?\s+DAS\s+MERCADORIAS|CUSTO\b)", texto, re.IGNORECASE)
            if m_custo_antes:
                custo_total = parse_float_br(m_custo_antes.group(1))
        if custo_total > 0:
            valores["compras_insumos_com_credito"] = custo_total

        # 5. Despesas com Pessoal / Folha
        m_pes_depois = re.search(r"DESPESAS\s+COM\s+PESSOAL\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
        pes_total = parse_float_br(m_pes_depois.group(1)) if m_pes_depois else 0.0
        if pes_total == 0.0:
            m_pes_antes = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*DESPESAS\s+COM\s+PESSOAL", texto, re.IGNORECASE)
            if m_pes_antes:
                pes_total = parse_float_br(m_pes_antes.group(1))
        if pes_total > 0:
            valores["despesas_folha_salarios"] = pes_total
        else:
            m_prev = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:\([0-9.,]+\))?\s*PREVIDENCIA\s+E\s+SEGUROS", texto, re.IGNORECASE)
            m_sal = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*SAL[AÁ]RIOS\s+E\s+ORDENADOS", texto, re.IGNORECASE)
            if m_prev:
                valores["despesas_folha_salarios"] = parse_float_br(m_prev.group(1))
            elif m_sal:
                valores["despesas_folha_salarios"] = parse_float_br(m_sal.group(1))

        # 6. Alíquota Efetiva do Simples Nacional a partir das deduções declaradas na DRE
        m_sn = re.search(r"(?m)^\s*\(?([\d.,]+)\)?\s*(?:\([0-9.,]+\))?\s*\(-?\)?\s*SIMPLES\s+NACIONAL", texto, re.IGNORECASE)
        if not m_sn:
            m_sn = re.search(r"SIMPLES\s+NACIONAL\s*[:|;,\t=]?\s*\(?([\d.,]+)\)?", texto, re.IGNORECASE)
        if m_sn and fat_total > 0:
            val_sn = parse_float_br(m_sn.group(1))
            aliq = round((val_sn / fat_total) * 100, 2)
            if 0 < aliq < 40:
                valores["aliquota_iss_atual"] = aliq

        return valores

    @classmethod
    def _extrair_dados_balancete(cls, texto: str, regime: Optional[str] = None) -> Dict[str, float]:
        """Extrai contas de receitas, custos e despesas operacionais do Balancete Analítico."""
        valores: Dict[str, float] = {}

        # 1. Receita Bruta / Serviços (Saldo credor C - ignora deduções/abatimentos/devoluções)
        candidatos_c: List[float] = []
        candidatos_gerais: List[float] = []
        palavras_exclusao = ["DEDUC", "DEDUÇ", "ABATIMENT", "DEVOLUC", "DEVOLUÇ", "IMPOSTOS INCIDENTES", "(-)"]
        palavras_receita = [
            "RECEITA BRUTA", "RECEITAS BRUTAS", "RECEITAS OPERACIONAIS BRUTAS",
            "RECEITA OPERACIONAL BRUTA", "RECEITA DE SERVICOS", "RECEITA DE SERVIÇOS",
            "PRESTACAO DE SERVICOS", "PRESTAÇÃO DE SERVIÇOS", "SERVICOS PRESTADOS",
            "SERVIÇOS PRESTADOS", "RECEITA OPERACIONAL", "RECEITAS OPERACIONAIS", "VENDA DE PRODUTOS"
        ]

        for linha in texto.split("\n"):
            linha_up = linha.upper()
            if any(exc in linha_up for exc in palavras_exclusao):
                continue
            if any(rec in linha_up for rec in palavras_receita):
                m_c = re.findall(r"([\d.,]+)\s*C", linha_up)
                for v_str in m_c:
                    v = parse_float_br(v_str)
                    if v > 0:
                        candidatos_c.append(v)
                if not m_c and not re.search(r"[\d.,]+\s*D", linha_up):
                    for v_str in re.findall(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})", linha_up):
                        v = parse_float_br(v_str)
                        if v > 0:
                            candidatos_gerais.append(v)

        fat = max(candidatos_c) if candidatos_c else (max(candidatos_gerais) if candidatos_gerais else 0.0)
        if fat == 0.0:
            m_rec = re.search(r"(?<!DEDUÇÕES DA )(?<!DEDUCOES DA )RECEITA\s+BRUTA\s*\d*\s*[\d.]*\s*([\d.,]+)C", texto, re.IGNORECASE)
            if m_rec:
                fat = parse_float_br(m_rec.group(1))

        if fat > 0:
            valores["faturamento_anual_total"] = fat
            if re.search(r"VENDA\s+DE\s+PRODUTOS|MERCADORIA|FABRICAC|FABRICAÇ", texto, re.IGNORECASE):
                valores["faturamento_produtos"] = fat
                valores["faturamento_servicos"] = 0.0
            else:
                valores["faturamento_servicos"] = fat

        # 2. Custos dos Serviços Prestados
        m_custo = re.search(r"CUSTOS\s+DOS\s+SERVI[ÇC]OS\s+PRESTADOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]", texto, re.IGNORECASE)
        if not m_custo:
            m_custo = re.search(r"(?:Total\s+de\s+Custos\s+e\s+Despesas|Despesas\s+Operacionais)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_custo:
            valores["compras_insumos_com_credito"] = parse_float_br(m_custo.group(1))

        # 3. Despesas com Pessoal
        for p in [
            r"DESPESAS\s+(?:COM|DE)\s+PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
            r"PESSOAL\s+E\s+ENCARGOS\s+SOCIAIS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
            r"ORDENADOS\s+E\s+SAL[AÁ]RIOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
            r"REMUNERA[ÇC][AÃ]O\s+A\s+EMPREGADOS\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
            r"CUSTOS?\s+COM\s+PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]",
            r"PESSOAL\s*\d*\s*[\d.]*\s*([\d.,]+)[CD]"
        ]:
            m_pes = re.search(p, texto, re.IGNORECASE)
            if m_pes:
                valores["despesas_folha_salarios"] = parse_float_br(m_pes.group(1))
                break

        # 4. Apuração de Tributos de Consumo Segregada por Regime (DAS / ICMS / ISS / Alíquota Efetiva)
        dados_tributos = BalanceteTaxExtractor.extrair_tributos_consumo(texto, fat, regime=regime)
        valores.update(dados_tributos)

        return valores

    @classmethod
    def _extrair_dados_faturamento_a10(cls, texto: str) -> Dict[str, float]:
        """Extrai faturamento e calcula estimativa de mix B2B vs B2C."""
        valores: Dict[str, float] = {}
        
        m_total = re.search(r"(?:Total\s+Geral\s+Vendas|Total\s+Faturado|Total\s+Geral)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_total:
            total_fat = parse_float_br(m_total.group(1))
            valores["faturamento_anual_total"] = total_fat

        m_pj = re.search(r"(?:Pessoas?\s+Jur[ií]dicas?|Vendas\s+PJ|B2B)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        m_pf = re.search(r"(?:Pessoas?\s+F[ií]sicas?|Vendas\s+PF|B2C)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)

        if m_pj and m_pf:
            v_pj = parse_float_br(m_pj.group(1))
            v_pf = parse_float_br(m_pf.group(1))
            soma = v_pj + v_pf
            if soma > 0:
                p_b2b = round((v_pj / soma) * 100, 2)
                valores["percentual_b2b"] = p_b2b
                valores["percentual_b2c"] = round(100.0 - p_b2b, 2)
                valores["origem_b2b"] = "A10_AUDITADO"
        elif "CNPJ" in texto and "CPF" not in texto:
            valores["percentual_b2b"] = 80.0
            valores["percentual_b2c"] = 20.0
            valores["origem_b2b"] = "A10_AUDITADO"
        elif "percentual_b2b" in valores:
            valores["origem_b2b"] = "A10_AUDITADO"

        return valores

    @classmethod
    def _extrair_dados_dominio_saidas(cls, texto: str) -> Dict[str, float]:
        """
        Extrai faturamento de produtos/mercadorias, ICMS destacado e apura
        o mix B2B vs B2C nota a nota a partir do relatório
        'Acompanhamento de Saídas' do Domínio Sistemas.
        """
        valores: Dict[str, float] = {}
        if not texto:
            return valores

        # 1. Total Geral de Saídas
        fat_produtos = 0.0
        icms_destacado = 0.0
        base_icms = 0.0

        idx_tg = texto.upper().find("TOTAL GERAL")
        if idx_tg != -1:
            bloco_tg = texto[idx_tg:idx_tg + 1500]
            # No Domínio Saídas: após 'ICMS' vem o Valor Contábil Total
            m_icms_tg = re.search(r"ICMS\s+([\d.,]+)", bloco_tg, re.IGNORECASE)
            if m_icms_tg:
                fat_produtos = parse_float_br(m_icms_tg.group(1))

            m_det = re.search(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
            if m_det:
                icms_destacado = parse_float_br(m_det.group(1))
                base_icms = parse_float_br(m_det.group(2))
            else:
                m_det_unico = re.search(r"([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
                if m_det_unico:
                    icms_destacado = parse_float_br(m_det_unico.group(1))
        else:
            m_tot = re.search(r"(?:Total\s+Geral\s+das\s+Sa[ií]das|Total\s+Geral\s+Sa[ií]das)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
            if m_tot:
                fat_produtos = parse_float_br(m_tot.group(1))

        if fat_produtos > 0:
            valores["faturamento_produtos"] = fat_produtos
            valores["faturamento_anual_total"] = fat_produtos

        if icms_destacado > 0 and fat_produtos > 0:
            aliq = round((icms_destacado / fat_produtos) * 100, 2)
            if 0 < aliq < 35:
                valores["aliquota_icms_media_atual"] = aliq
                valores["icms_total_apurado"] = icms_destacado

        # 2. Varredura nota a nota de CNPJ (B2B) vs CPF (B2C)
        cnpj_regex = re.compile(r"(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})")
        cpf_regex = re.compile(r"(\d{3}\.\d{3}\.\d{3}-\d{2})")
        m_emitente = re.search(r"CNPJ:\s*[:|;,\t=]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})", texto, re.IGNORECASE)
        cnpj_emitente = m_emitente.group(1) if m_emitente else None

        total_pj = 0.0
        total_pf = 0.0

        for line in texto.split("\n"):
            line_up = line.upper()
            if "TOTAL GERAL" in line_up or "TOTAL CLIENTE" in line_up or "ACOMPANHAMENTO DE SA" in line_up:
                continue

            cnpjs = cnpj_regex.findall(line)
            cpfs = cpf_regex.findall(line)
            if cnpj_emitente:
                cnpjs = [c for c in cnpjs if c != cnpj_emitente]

            if not cnpjs and not cpfs:
                continue

            nums = [parse_float_br(n) for n in re.findall(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b", line)]
            if nums:
                val = max(nums)
                if cnpjs:
                    total_pj += val
                else:
                    total_pf += val

        soma = total_pj + total_pf
        if soma > 0:
            p_b2b = round((total_pj / soma) * 100, 2)
            p_b2c = round(100.0 - p_b2b, 2)
            valores["percentual_b2b"] = p_b2b
            valores["percentual_b2c"] = p_b2c
            valores["origem_b2b"] = "DOMINIO_SAIDAS_AUDITADO"
            valores["total_faturamento_pj"] = round(total_pj, 2)
            valores["total_faturamento_pf"] = round(total_pf, 2)

        return valores

    @classmethod
    def _extrair_dados_dominio_entradas(cls, texto: str) -> Dict[str, float]:
        """
        Extrai compras de insumos e matérias-primas a partir do relatório
        'Acompanhamento de Entradas' do Domínio Sistemas.
        """
        valores: Dict[str, float] = {}
        if not texto:
            return valores

        val_entradas = 0.0
        idx_tg = texto.upper().find("TOTAL GERAL")
        if idx_tg != -1:
            bloco_tg = texto[idx_tg:idx_tg + 1500]
            # No Domínio Entradas, o Valor Contábil vem imediatamente antes de 'ICMS'
            # Ex: 15.710,484.994.515,247.430.424,12 ICMS
            m_e1 = re.search(r"(?:,\d{2}|\s|^)([\d]{1,3}(?:\.[\d]{3})*,\d{2})\s*ICMS", bloco_tg)
            if m_e1:
                val_entradas = parse_float_br(m_e1.group(1))

            m_e_depois = re.search(r"ICMS\s+([\d.,]+)", bloco_tg)
            if m_e_depois:
                v_depois = parse_float_br(m_e_depois.group(1))
                if v_depois > val_entradas:
                    val_entradas = v_depois

        if val_entradas == 0.0:
            m_tot = re.search(r"(?:Total\s+Geral\s+das\s+Entradas|Total\s+Geral\s+Entradas|Total\s+de\s+Compras)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
            if m_tot:
                val_entradas = parse_float_br(m_tot.group(1))

        if val_entradas > 0:
            valores["compras_insumos_com_credito"] = val_entradas

        return valores

    @classmethod
    def _extrair_dados_jettax_entradas(cls, texto: str) -> Dict[str, float]:
        """Extrai compras de insumos e percentual estimado de fornecedores Simples."""
        valores: Dict[str, float] = {}
        
        m_entradas = re.search(r"(?:Total\s+(?:Geral\s+)?das\s+Entradas|Total\s+Valor\s+Cont[aá]bil|Total\s+de\s+Compras)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_entradas:
            valores["compras_insumos_com_credito"] = parse_float_br(m_entradas.group(1))

        m_simples = re.search(r"(?:Fornecedores\s+Simples|Optantes\s+Simples)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_simples and m_entradas:
            v_simples = parse_float_br(m_simples.group(1))
            v_total = parse_float_br(m_entradas.group(1))
            if v_total > 0:
                valores["percentual_compras_simples"] = round((v_simples / v_total) * 100, 2)

        return valores

    @classmethod
    def _extrair_dados_jettax_apuracao(cls, texto: str) -> Dict[str, float]:
        """Extrai alíquotas médias apuradas de ISS e ICMS."""
        valores: Dict[str, float] = {}
        m_iss = re.search(r"Al[ií]quota\s+(?:M[eé]dia\s+)?ISS\s*[:|;,\t=]?\s*([\d.,]+)\s*%", texto, re.IGNORECASE)
        if m_iss:
            valores["aliquota_iss_atual"] = parse_float_br(m_iss.group(1))

        m_icms = re.search(r"Al[ií]quota\s+(?:M[eé]dia\s+)?ICMS\s*[:|;,\t=]?\s*([\d.,]+)\s*%", texto, re.IGNORECASE)
        if m_icms:
            valores["aliquota_icms_media_atual"] = parse_float_br(m_icms.group(1))
        return valores

    @classmethod
    def _extrair_dados_pgdas(cls, texto: str) -> Dict[str, float]:
        """Extrai dados do extrato do PGDAS-D (Receita Bruta Acumulada, Serviços vs Comércio)."""
        valores: Dict[str, float] = {}
        
        m_rpa = re.search(r"Receita\s+Bruta\s+Acumulada\s+(?:nos\s+doze\s+meses\s+anteriores|RPA)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_rpa:
            valores["faturamento_anual_total"] = parse_float_br(m_rpa.group(1))

        m_serv = re.search(r"(?:Presta[çc][aã]o\s+de\s+Servi[çc]os|Anexo\s+III|Anexo\s+IV|Anexo\s+V)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_serv:
            valores["faturamento_servicos"] = parse_float_br(m_serv.group(1))

        m_com = re.search(r"(?:Com[eé]rcio|Ind[uú]stria|Anexo\s+I|Anexo\s+II)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_com:
            valores["faturamento_produtos"] = parse_float_br(m_com.group(1))

        # Alíquota efetiva apurada no PGDAS-D
        padroes_aliq = [
            r"Al[ií]quota\s+Efetiva\s*[:|;,\t=]?\s*([\d.,]+)\s*%",
            r"Al[ií]quota\s+(?:Total|do\s+Simples)\s*[:|;,\t=]?\s*([\d.,]+)\s*%",
            r"Al[ií]quota\s+Apurada\s*[:|;,\t=]?\s*([\d.,]+)\s*%"
        ]
        for p in padroes_aliq:
            m_aliq = re.search(p, texto, re.IGNORECASE)
            if m_aliq:
                a = parse_float_br(m_aliq.group(1))
                if 0 < a < 40:
                    valores["aliquota_das_atual"] = a
                    valores["aliquota_iss_atual"] = a
                    break

        # Valor Devido do DAS apurado
        m_das = re.search(r"(?:Valor\s+do\s+DAS|Total\s+do\s+DAS|Valor\s+Devido\s+Simples|Total\s+Devido)\s*[:|;,\t=]?\s*([R$\s\d.,]+)", texto, re.IGNORECASE)
        if m_das:
            v_das = parse_float_br(m_das.group(1))
            if v_das > 0:
                valores["das_total_apurado"] = v_das
                fat = valores.get("faturamento_anual_total", 0.0)
                if fat > 0 and "aliquota_das_atual" not in valores:
                    a = round((v_das / fat) * 100, 2)
                    if 0 < a < 40:
                        valores["aliquota_das_atual"] = a
                        valores["aliquota_iss_atual"] = a

        return valores

    @classmethod
    def _extrair_dados_dominio_servicos(cls, texto: str) -> Dict[str, float]:
        """
        Extrai faturamento e apura com exatidão o mix B2B vs B2C a partir do relatório
        'Acompanhamento de Serviços' do sistema Domínio.
        Executa apuração estrita linha a linha por notas fiscais emitidas,
        descartando somatórias intermediárias ('Total Cliente') para evitar duplicação.
        """
        valores: Dict[str, float] = {}
        if not texto:
            return valores

        # 1. CNPJ do emitente no cabeçalho (para não classificar o prestador como seu tomador)
        m_emitente = re.search(r"CNPJ:\s*[:|;,\t=]?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})", texto, re.IGNORECASE)
        cnpj_emitente = m_emitente.group(1) if m_emitente else None

        # 2. Total Geral de Serviços (ISS) do rodapé
        fat_servicos = 0.0
        idx_tg = texto.upper().find("TOTAL GERAL")
        if idx_tg != -1:
            bloco_tg = texto[idx_tg:idx_tg + 1200]
            m_iss_tg = re.search(r"ISS\s+([\d.,]+)", bloco_tg, re.IGNORECASE)
            if m_iss_tg:
                fat_servicos = parse_float_br(m_iss_tg.group(1))
            if fat_servicos == 0.0:
                nums_tg = [parse_float_br(n) for n in re.findall(r"\b\d{1,3}(?:\.\d{3})*,\d{2}\b", bloco_tg)]
                if nums_tg:
                    fat_servicos = max(nums_tg)

        # 3. Apuração estrita linha a linha por notas fiscais individuais
        total_pj = 0.0
        total_pf = 0.0

        cnpj_regex = re.compile(r"(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})")
        cpf_regex = re.compile(r"(\d{3}\.\d{3}\.\d{3}-\d{2})")
        # Padrão da linha da nota: após UF (2 letras) vem o Valor Contábil seguido por tributos (ISS, IRRF, etc.)
        nota_pattern = re.compile(r"\b([A-Z]{2})\s+([\d.,]+)\s+[\d.,]+\s+[\d.,]+\s+[\d.,]*\s*(?:ISS|IRRF|PIS|COFINS|CSOC)", re.IGNORECASE)

        for line in texto.split("\n"):
            line_up = line.upper()
            if "TOTAL GERAL" in line_up or "TOTAL CLIENTE" in line_up or "ACOMPANHAMENTO DE SERVI" in line_up:
                continue

            cnpjs = cnpj_regex.findall(line)
            cpfs = cpf_regex.findall(line)

            if cnpj_emitente:
                cnpjs = [c for c in cnpjs if c != cnpj_emitente]

            # Caso especial: Tomador estrangeiro (UF EX) sem CPF/CNPJ
            if not cnpjs and not cpfs:
                m_ex = re.search(r"\bEX\s+([\d.,]+)", line)
                if m_ex:
                    total_pf += parse_float_br(m_ex.group(1))
                continue

            # Extrai o valor contábil da nota fiscal
            m = nota_pattern.search(line)
            if m:
                val = parse_float_br(m.group(2))
                if cnpjs:
                    total_pj += val
                else:
                    total_pf += val
            else:
                # Fallback: se nota tem CPF/CNPJ mas a formatação do tributo variou,
                # busca o primeiro número decimal após a sigla de UF de 2 letras
                m_uf = re.search(r"\b([A-Z]{2})\s+([\d]{1,3}(?:\.[\d]{3})*,\d{2})", line)
                if m_uf:
                    val = parse_float_br(m_uf.group(2))
                    if cnpjs:
                        total_pj += val
                    else:
                        total_pf += val

        soma_notas = total_pj + total_pf
        if fat_servicos == 0.0 and soma_notas > 0:
            fat_servicos = soma_notas

        if soma_notas > 0:
            p_b2b = round((total_pj / soma_notas) * 100, 2)
            p_b2c = round(100.0 - p_b2b, 2)
        else:
            p_b2b = 50.0
            p_b2c = 50.0

        valores["faturamento_servicos"] = fat_servicos
        valores["faturamento_anual_total"] = fat_servicos
        valores["percentual_b2b"] = p_b2b
        valores["percentual_b2c"] = p_b2c
        valores["total_faturamento_pj"] = round(total_pj, 2)
        valores["total_faturamento_pf"] = round(total_pf, 2)
        valores["origem_b2b"] = "DOMINIO_SERVICOS_AUDITADO"

        return valores

    @classmethod
    def consolidar_relatorios(
        cls,
        resultados_individuais: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Consolida as extrações de múltiplos relatórios, detecta períodos conflitantes
        e gera a proposta unificada de preenchimento para a tela de conferência prévia.
        
        Regras de Precedência (P0):
        1. Balancete Consolidado (12 meses): Valor de Despesas com Pessoal DEVE PREVALECER
           como fechamento contábil oficial, não sendo sobrescrito por extrações parciais de folha.
        2. DRE / Balancete: Precedência para Faturamento Anual Total e Insumos Operacionais.
        3. A10: Precedência para apuração auditada do mix B2B vs B2C.
        """
        dados_consolidados: Dict[str, float] = {
            "faturamento_anual_total": 0.0,
            "faturamento_servicos": 0.0,
            "faturamento_produtos": 0.0,
            "compras_insumos_com_credito": 0.0,
            "despesas_folha_salarios": 0.0,
            "percentual_b2b": 50.0,
            "percentual_b2c": 50.0,
            "percentual_compras_simples": 30.0,
            "aliquota_iss_atual": 5.0,
            "aliquota_icms_media_atual": 18.0
        }

        campos_detectados = set()
        periodos_encontrados = {}
        avisos_inconsistencia: List[str] = []

        # 1. Identifica relatórios por tipo estrutural
        balancete_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_BALANCETE"), None)
        dre_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_DRE"), None)
        folha_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "DOMINIO_FOLHA"), None)
        servicos_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_SERVICOS", "FATURAMENTO_DESTINATARIOS")), None)
        saidas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_SAIDAS", "A10_FATURAMENTO")), None)
        entradas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") in ("DOMINIO_ENTRADAS", "JETTAX_ENTRADAS")), None)

        # 2. Varredura base de todos os relatórios válidos
        for item in resultados_individuais:
            if not item.get("sucesso"):
                continue

            tipo = item.get("tipo_relatorio", "OUTROS")
            periodo = item.get("periodo_detectado")
            if periodo:
                periodos_encontrados[tipo] = periodo

            dados = item.get("dados_extraidos", {})
            for campo, valor in dados.items():
                if isinstance(valor, (int, float)) and valor > 0:
                    dados_consolidados[campo] = valor
                    campos_detectados.add(campo)
                elif isinstance(valor, str):
                    dados_consolidados[campo] = valor

        # 3. REGRA SOBERANA DE CONSOLIDAÇÃO DE FOLHA (P0):
        # Quando houver Resumo Oficial da Folha (DOMINIO_FOLHA), ele reflete com exatidão
        # analítica todos os empregados, pró-labore e encargos patronais (sem direito a crédito).
        # Deve prevalecer soberanamente sobre subcontas parciais de pessoal do balancete!
        if folha_rel and folha_rel.get("dados_extraidos", {}).get("despesas_folha_salarios", 0.0) > 0:
            dados_consolidados["despesas_folha_salarios"] = folha_rel["dados_extraidos"]["despesas_folha_salarios"]
            campos_detectados.add("despesas_folha_salarios")
        elif balancete_rel:
            bal_dados = balancete_rel.get("dados_extraidos", {})
            folha_balancete = bal_dados.get("despesas_folha_salarios", 0.0)
            if folha_balancete > 0:
                dados_consolidados["despesas_folha_salarios"] = folha_balancete
                campos_detectados.add("despesas_folha_salarios")

        # 4. Faturamento de Produtos, Serviços e Total:
        fat_p = saidas_rel.get("dados_extraidos", {}).get("faturamento_produtos", 0.0) if saidas_rel else 0.0
        fat_s = servicos_rel.get("dados_extraidos", {}).get("faturamento_servicos", 0.0) if servicos_rel else 0.0

        if fat_p > 0:
            dados_consolidados["faturamento_produtos"] = fat_p
            campos_detectados.add("faturamento_produtos")

        if fat_s > 0:
            dados_consolidados["faturamento_servicos"] = fat_s
            campos_detectados.add("faturamento_servicos")

        # Se houver Saídas de produtos mas não houver Serviços, zera faturamento_servicos (evita que balancete contamine)
        if fat_p > 0 and not servicos_rel:
            dados_consolidados["faturamento_servicos"] = 0.0

        if fat_p > 0 or fat_s > 0:
            dados_consolidados["faturamento_anual_total"] = round(fat_p + fat_s, 2) if (fat_p > 0 and fat_s > 0) else (fat_p or fat_s)
            campos_detectados.add("faturamento_anual_total")
        elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("faturamento_anual_total", 0.0) > 0:
            dados_consolidados["faturamento_anual_total"] = balancete_rel["dados_extraidos"]["faturamento_anual_total"]
            campos_detectados.add("faturamento_anual_total")
        elif dre_rel and dre_rel.get("dados_extraidos", {}).get("faturamento_anual_total", 0.0) > 0:
            dados_consolidados["faturamento_anual_total"] = dre_rel["dados_extraidos"]["faturamento_anual_total"]
            campos_detectados.add("faturamento_anual_total")

        # 5. Compras de Insumos com Crédito (Entradas):
        if entradas_rel and entradas_rel.get("dados_extraidos", {}).get("compras_insumos_com_credito", 0.0) > 0:
            dados_consolidados["compras_insumos_com_credito"] = entradas_rel["dados_extraidos"]["compras_insumos_com_credito"]
            campos_detectados.add("compras_insumos_com_credito")
        elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("compras_insumos_com_credito", 0.0) > 0:
            if dados_consolidados["compras_insumos_com_credito"] == 0.0:
                dados_consolidados["compras_insumos_com_credito"] = balancete_rel["dados_extraidos"]["compras_insumos_com_credito"]
                campos_detectados.add("compras_insumos_com_credito")

        # Alíquota de ICMS apurada nas saídas
        if saidas_rel and saidas_rel.get("dados_extraidos", {}).get("aliquota_icms_media_atual"):
            dados_consolidados["aliquota_icms_media_atual"] = saidas_rel["dados_extraidos"]["aliquota_icms_media_atual"]
            campos_detectados.add("aliquota_icms_media_atual")

        # 6. Mix B2B vs B2C: Auditoria Documental via Domínio Saídas, Domínio Serviços ou A10
        tem_a10 = any(
            (r.get("sistema_origem") == "A10" or r.get("tipo_relatorio") == "A10_FATURAMENTO" or "A10" in str(r.get("nome_arquivo", "")).upper())
            for r in resultados_individuais if r.get("sucesso")
        )
        tem_dom_servicos = servicos_rel is not None
        tem_dom_saidas = saidas_rel is not None and saidas_rel.get("tipo_relatorio") == "DOMINIO_SAIDAS"

        if saidas_rel and servicos_rel:
            # Empresa mista: calcula média ponderada pelo faturamento de produtos e serviços
            p_b2b_saidas = saidas_rel["dados_extraidos"].get("percentual_b2b", 50.0)
            p_b2b_servicos = servicos_rel["dados_extraidos"].get("percentual_b2b", 50.0)
            total_fat = fat_p + fat_s
            if total_fat > 0:
                p_b2b_ponderado = round(((fat_p * p_b2b_saidas) + (fat_s * p_b2b_servicos)) / total_fat, 2)
            else:
                p_b2b_ponderado = 50.0
            dados_consolidados["percentual_b2b"] = p_b2b_ponderado
            dados_consolidados["percentual_b2c"] = round(100.0 - p_b2b_ponderado, 2)
            dados_consolidados["origem_b2b"] = "MISTO_SAIDAS_SERVICOS_AUDITADO"
            campos_detectados.add("percentual_b2b")
            campos_detectados.add("percentual_b2c")
        elif saidas_rel and saidas_rel.get("dados_extraidos", {}).get("percentual_b2b"):
            dados_consolidados["percentual_b2b"] = saidas_rel["dados_extraidos"]["percentual_b2b"]
            dados_consolidados["percentual_b2c"] = saidas_rel["dados_extraidos"].get("percentual_b2c", round(100.0 - saidas_rel["dados_extraidos"]["percentual_b2b"], 2))
            dados_consolidados["origem_b2b"] = "DOMINIO_SAIDAS_AUDITADO"
            campos_detectados.add("percentual_b2b")
            campos_detectados.add("percentual_b2c")
        elif servicos_rel and servicos_rel.get("dados_extraidos", {}).get("percentual_b2b"):
            dados_consolidados["percentual_b2b"] = servicos_rel["dados_extraidos"]["percentual_b2b"]
            dados_consolidados["percentual_b2c"] = servicos_rel["dados_extraidos"].get("percentual_b2c", round(100.0 - servicos_rel["dados_extraidos"]["percentual_b2b"], 2))
            dados_consolidados["origem_b2b"] = "DOMINIO_SERVICOS_AUDITADO"
            campos_detectados.add("percentual_b2b")
            campos_detectados.add("percentual_b2c")
        elif tem_a10:
            dados_consolidados["origem_b2b"] = "A10_AUDITADO"
            campos_detectados.add("percentual_b2b")
            campos_detectados.add("percentual_b2c")

        # 7. REGRA SOBERANA DE ALÍQUOTA DO SIMPLES NACIONAL / GUIA DAS (P0):
        # Se Balancete Analítico ou Extrato PGDAS apurou recolhimento ou alíquota real do DAS:
        # Prevalece com prioridade absoluta sobre alíquotas genéricas!
        pgdas_rel = next((r for r in resultados_individuais if r.get("sucesso") and r.get("tipo_relatorio") == "PGDAS_EXTRATO"), None)
        if balancete_rel and balancete_rel.get("dados_extraidos", {}).get("aliquota_das_atual"):
            aliq_bal = balancete_rel["dados_extraidos"]["aliquota_das_atual"]
            dados_consolidados["aliquota_das_atual"] = aliq_bal
            dados_consolidados["aliquota_iss_atual"] = aliq_bal
            campos_detectados.add("aliquota_das_atual")
            campos_detectados.add("aliquota_iss_atual")
            if balancete_rel["dados_extraidos"].get("das_total_apurado"):
                dados_consolidados["das_total_apurado"] = balancete_rel["dados_extraidos"]["das_total_apurado"]
                campos_detectados.add("das_total_apurado")
        elif balancete_rel and balancete_rel.get("dados_extraidos", {}).get("aliquota_efetiva_consumo_atual"):
            aliq_bal = balancete_rel["dados_extraidos"]["aliquota_efetiva_consumo_atual"]
            dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_bal
            dados_consolidados["aliquota_iss_atual"] = aliq_bal
            campos_detectados.add("aliquota_iss_atual")
            campos_detectados.add("aliquota_efetiva_consumo_atual")
            if balancete_rel["dados_extraidos"].get("aliquota_icms_media_atual"):
                dados_consolidados["aliquota_icms_media_atual"] = balancete_rel["dados_extraidos"]["aliquota_icms_media_atual"]
                campos_detectados.add("aliquota_icms_media_atual")
            if balancete_rel["dados_extraidos"].get("icms_total_apurado"):
                dados_consolidados["icms_total_apurado"] = balancete_rel["dados_extraidos"]["icms_total_apurado"]
            if balancete_rel["dados_extraidos"].get("iss_total_apurado"):
                dados_consolidados["iss_total_apurado"] = balancete_rel["dados_extraidos"]["iss_total_apurado"]
            dados_consolidados["origem_aliquota"] = "BALANCETE_ICMS_ISS"
        elif pgdas_rel and pgdas_rel.get("dados_extraidos", {}).get("aliquota_das_atual"):
            aliq_pg = pgdas_rel["dados_extraidos"]["aliquota_das_atual"]
            dados_consolidados["aliquota_das_atual"] = aliq_pg
            dados_consolidados["aliquota_iss_atual"] = aliq_pg
            campos_detectados.add("aliquota_das_atual")
            campos_detectados.add("aliquota_iss_atual")
            if pgdas_rel["dados_extraidos"].get("das_total_apurado"):
                dados_consolidados["das_total_apurado"] = pgdas_rel["dados_extraidos"]["das_total_apurado"]
                campos_detectados.add("das_total_apurado")
        else:
            # Apuração de Consumo para Lucro Presumido / Real (Saídas ICMS e/ou Serviços ISS)
            aliq_icms = saidas_rel.get("dados_extraidos", {}).get("aliquota_icms_media_atual") if saidas_rel else None
            icms_apurado = saidas_rel.get("dados_extraidos", {}).get("icms_total_apurado", 0.0) if saidas_rel else 0.0
            aliq_iss = servicos_rel.get("dados_extraidos", {}).get("aliquota_iss_atual") if servicos_rel else None
            iss_apurado = servicos_rel.get("dados_extraidos", {}).get("iss_total_apurado", 0.0) if servicos_rel else 0.0

            if aliq_icms is not None:
                dados_consolidados["aliquota_icms_media_atual"] = aliq_icms
                campos_detectados.add("aliquota_icms_media_atual")
            if icms_apurado > 0:
                dados_consolidados["icms_total_apurado"] = icms_apurado

            if aliq_iss is not None:
                dados_consolidados["aliquota_iss_atual"] = aliq_iss
                campos_detectados.add("aliquota_iss_atual")
            if iss_apurado > 0:
                dados_consolidados["iss_total_apurado"] = iss_apurado

            fat_tot = dados_consolidados.get("faturamento_anual_total", 0.0)
            fat_p_val = dados_consolidados.get("faturamento_produtos", 0.0)
            fat_s_val = dados_consolidados.get("faturamento_servicos", 0.0)

            if fat_p_val > 0 and fat_s_val == 0.0:
                dados_consolidados["aliquota_iss_atual"] = 0.0
                if aliq_icms is not None:
                    dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_icms
                    dados_consolidados["origem_aliquota"] = "DOMINIO_SAIDAS_ICMS"
                    campos_detectados.add("aliquota_efetiva_consumo_atual")
            elif fat_p_val > 0 and fat_s_val > 0:
                if (icms_apurado > 0 or iss_apurado > 0) and fat_tot > 0:
                    dados_consolidados["aliquota_efetiva_consumo_atual"] = round(((icms_apurado + iss_apurado) / fat_tot) * 100, 2)
                elif aliq_icms is not None:
                    dados_consolidados["aliquota_efetiva_consumo_atual"] = round(((fat_p_val * aliq_icms) + (fat_s_val * (aliq_iss or 5.0))) / fat_tot, 2) if fat_tot > 0 else aliq_icms
                dados_consolidados["origem_aliquota"] = "MISTO_ICMS_ISS"
                campos_detectados.add("aliquota_efetiva_consumo_atual")
            elif aliq_icms is not None:
                dados_consolidados["aliquota_efetiva_consumo_atual"] = aliq_icms
                dados_consolidados["origem_aliquota"] = "DOMINIO_SAIDAS_ICMS"
                campos_detectados.add("aliquota_efetiva_consumo_atual")

        # Validação temporal entre relatórios
        periodos_unicos = set(periodos_encontrados.values())
        if len(periodos_unicos) > 1:
            detalhes = [f"{tipo}: {p}" for tipo, p in periodos_encontrados.items()]
            avisos_inconsistencia.append(
                f"Divergência de competência temporal detectada entre os relatórios: {', '.join(detalhes)}. Verifique se as datas correspondem ao mesmo exercício antes de confirmar."
            )

        if not tem_a10 and not tem_dom_servicos and not tem_dom_saidas:
            avisos_inconsistencia.append(
                "Relatório analítico de destinatários/clientes (Domínio Saídas, Domínio Serviços ou A10) não anexado: O mix de vendas B2B adotado é uma estimativa preliminar. "
                "Somente com o relatório analítico é possível apurar com exatidão matemática o percentual de clientes interessados em créditos tributários na Reforma."
            )

        # Competência sugerida: prioriza período do Balancete Consolidado ou DRE se disponível
        if balancete_rel and balancete_rel.get("periodo_detectado"):
            competencia_sugerida = balancete_rel["periodo_detectado"]
        elif dre_rel and dre_rel.get("periodo_detectado"):
            competencia_sugerida = dre_rel["periodo_detectado"]
        elif servicos_rel and servicos_rel.get("periodo_detectado"):
            competencia_sugerida = servicos_rel["periodo_detectado"]
        elif folha_rel and folha_rel.get("periodo_detectado"):
            competencia_sugerida = folha_rel["periodo_detectado"]
        elif periodos_unicos:
            competencia_sugerida = next(iter(periodos_unicos))
        else:
            competencia_sugerida = "LTM - Últimos 12 Meses"

        campos_principais = [
            "faturamento_anual_total",
            "faturamento_servicos",
            "faturamento_produtos",
            "compras_insumos_com_credito",
            "despesas_folha_salarios"
        ]
        campos_pendentes = [c for c in campos_principais if c not in campos_detectados or dados_consolidados[c] == 0.0]

        return {
            "dados_consolidados": dados_consolidados,
            "competencia_base": competencia_sugerida,
            "campos_detectados": list(campos_detectados),
            "campos_pendentes": campos_pendentes,
            "avisos_inconsistencia": avisos_inconsistencia,
            "relatorios_processados": resultados_individuais,
            "total_processados": len(resultados_individuais)
        }
