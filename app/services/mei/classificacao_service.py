"""
Serviço de Auto-Classificação Inteligente de Extratos Bancários.
Aplica regras aprendidas do banco e dicionário nativo de padrões bancários.
"""
import re
import unicodedata
from decimal import Decimal
from typing import Dict, Any, List, Optional

from app.models.mei import MeiRegraClassificacao


class MeiClassificacaoService:
    # Dicionário de padrões out-of-the-box para extratos bancários brasileiros
    PADROES_NATIVOS = [
        # Tributos e Guias
        {
            "regex": r"\b(DAS|SIMPLES\s*NACIONAL|PGTO\s*TRIBUTO|GUIA\s*DAS|RECEITA\s*FEDERAL|RECEITA\s*FED)\b",
            "tipo": "SAIDA",
            "natureza_saida": "TRIBUTO_DAS",
            "categoria": "Impostos e Tributos (DAS)",
            "confianca": "ALTA"
        },
        # Tarifas e Despesas Bancárias
        {
            "regex": r"\b(TARIFA|TAXA\s*CONTA|MANUT\s*CONTA|PACOTE\s*SERVICO|IOF|ENCARGOS|TAXA\s*PIX|MENSALIDADE\s*CONTA)\b",
            "tipo": "SAIDA",
            "natureza_saida": "DESPESA_OPERACIONAL",
            "categoria": "Despesas Bancárias",
            "confianca": "ALTA"
        },
        # Combustível e Transporte
        {
            "regex": r"\b(POSTO|IPIRANGA|SHELL|PETROBRAS|BR\s*DISTRIBUIDORA|AUTO\s*POSTO|COMBUSTIVEL|ABASTECIMENTO)\b",
            "tipo": "SAIDA",
            "natureza_saida": "DESPESA_OPERACIONAL",
            "categoria": "Combustível e Transporte",
            "confianca": "ALTA"
        },
        # Utilidades / Telefonia / Internet / Energia
        {
            "regex": r"\b(ENEL|CEMIG|CPFL|LIGHT|ENERGISA|SABESP|COPASA|SANEPAR|VIVO|CLARO|TIM|OI\s*MOVEL|EMBRATEL)\b",
            "tipo": "SAIDA",
            "natureza_saida": "DESPESA_OPERACIONAL",
            "categoria": "Utilidades e Telecomunicações",
            "confianca": "ALTA"
        },
        # Adquirentes / Maquininhas de Cartão (Receitas)
        {
            "regex": r"\b(CIELO|REDE|STONE|PAGSEGURO|PAGS|SUMUP|GETNET|MERCADO\s*PAGO|TON|INFINITEPAY)\b",
            "tipo": "ENTRADA",
            "origem_receita": "SERVICO_SEM_NF",
            "categoria": "Vendas com Cartão / Maquininha",
            "confianca": "ALTA"
        },
        # Retiradas do Titular / Transferências Pessoais
        {
            "regex": r"\b(MESMA\s*TITULARIDADE|TRANSFERENCIA\s*PARA\s*CONTA\s*CORRENTE|TRANSF\s*MESMO\s*TITULAR)\b",
            "tipo": "SAIDA",
            "natureza_saida": "RETIRADA_TITULAR",
            "categoria": "Retirada do Titular / Pró-Labore",
            "confianca": "MEDIA"
        }
    ]

    @staticmethod
    def normalizar_texto(texto: str) -> str:
        """Remove acentuação, caracteres especiais e converte para maiúsculas."""
        if not texto:
            return ""
        nfkd = unicodedata.normalize("NFKD", texto)
        sem_acento = "".join([c for c in nfkd if not unicodedata.combining(c)])
        limpo = re.sub(r"[^A-Za-z0-9\s]", " ", sem_acento)
        return " ".join(limpo.upper().split())

    @classmethod
    def classificar_transacao(
        cls,
        descricao: str,
        valor: Decimal,
        tipo_bancario: str = "INDEFINIDO",
        regras_customizadas: Optional[List[MeiRegraClassificacao]] = None
    ) -> Dict[str, Any]:
        """
        Classifica uma linha do extrato bancário.
        Ordem de precedência:
          1. Regras do próprio cliente / escritório cadastradas no banco (prioridade decrescente)
          2. Dicionário nativo de padrões de extratos brasileiros
          3. Heurística padrão baseada no tipo (ENTRADA vs SAÍDA)
        """
        desc_norm = cls.normalizar_texto(descricao)
        val = abs(Decimal(str(valor)))

        # 1. Regras Customizadas do Banco
        if regras_customizadas:
            regras_ordenadas = sorted(
                regras_customizadas,
                key=lambda r: (getattr(r, "prioridade", 10) or 10),
                reverse=True
            )
            for regra in regras_ordenadas:
                if not regra.ativo or not regra.padrao_texto:
                    continue
                termo_regra = cls.normalizar_texto(regra.padrao_texto)
                if termo_regra in desc_norm:
                    return {
                        "tipo": regra.tipo,
                        "origem_receita": regra.origem_receita,
                        "natureza_saida": regra.natureza_saida,
                        "categoria": regra.categoria or "Personalizada",
                        "confianca": "ALTA",
                        "regra_origem": "REQUISITO_APRENDIDO"
                    }

        # 2. Dicionário Nativo
        for padrao in cls.PADROES_NATIVOS:
            if re.search(padrao["regex"], desc_norm, re.IGNORECASE):
                resultado = {
                    "tipo": padrao["tipo"],
                    "categoria": padrao["categoria"],
                    "confianca": padrao["confianca"],
                    "regra_origem": "DICIONARIO_NATIVO"
                }
                if padrao["tipo"] == "ENTRADA":
                    resultado["origem_receita"] = padrao.get("origem_receita", "SERVICO_SEM_NF")
                    resultado["natureza_saida"] = None
                else:
                    resultado["origem_receita"] = None
                    resultado["natureza_saida"] = padrao.get("natureza_saida", "DESPESA_OPERACIONAL")
                return resultado

        # 3. Heurística Padrão (Sem Match)
        tipo = "ENTRADA" if tipo_bancario.upper() in ["ENTRADA", "CREDITO", "C"] else "SAIDA"
        if tipo == "ENTRADA":
            return {
                "tipo": "ENTRADA",
                "origem_receita": "SERVICO_SEM_NF",
                "natureza_saida": None,
                "categoria": "Receitas Operacionais",
                "confianca": "BAIXA",
                "regra_origem": "HEURISTICA_PADRAO"
            }
        else:
            return {
                "tipo": "SAIDA",
                "origem_receita": None,
                "natureza_saida": "DESPESA_OPERACIONAL",
                "categoria": "Despesas Gerais",
                "confianca": "BAIXA",
                "regra_origem": "HEURISTICA_PADRAO"
            }
