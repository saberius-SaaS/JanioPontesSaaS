"""
Serviço de Cálculo da Parcela Isenta do IRPF do Titular MEI.
Base Legal: Art. 14 da Lei Complementar nº 123/2006 e Resolução CGSN nº 140/2018.
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any


class MeiIrpfService:
    ALIQUOTAS_PRESUMIDAS = {
        "COMERCIO": Decimal("8.00"),
        "INDUSTRIA": Decimal("8.00"),
        "TRANSPORTE_PASSAGEIROS": Decimal("16.00"),
        "TRANSPORTE_CARGAS": Decimal("8.00"),
        "SERVICO": Decimal("32.00")
    }

    @classmethod
    def calcular_demonstrativo_irpf(
        cls,
        receita_bruta_anual: Decimal,
        despesas_comprovadas: Decimal,
        tipo_atividade: str = "SERVICO"
    ) -> Dict[str, Any]:
        """
        Gera a memória de cálculo para a Declaração de Ajuste Anual do IRPF do titular.
        Compara a regra sem escrituração (presunção) com a regra de escrituração do Livro Caixa (100% isento).
        """
        receita = Decimal(str(receita_bruta_anual))
        despesas = Decimal(str(despesas_comprovadas))
        atividade = tipo_atividade.upper() if tipo_atividade else "SERVICO"

        aliquota_pct = cls.ALIQUOTAS_PRESUMIDAS.get(atividade, Decimal("32.00"))
        fator_presuncao = aliquota_pct / Decimal("100.00")

        # 1. Lucro Contábil Efetivo da Empresa no Exercício
        lucro_efetivo = max(Decimal("0.00"), receita - despesas)

        # 2. Cenário A: Sem escrituração contábil (Presunção Pura da Lei)
        # Parcela Isenta = Receita Bruta * Alíquota de Presunção
        parcela_isenta_presumida = (receita * fator_presuncao).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        # O valor isento não pode ultrapassar o lucro efetivo gerado
        parcela_isenta_efetiva = min(lucro_efetivo, parcela_isenta_presumida)

        # Rendimento Tributável = Lucro Efetivo - Parcela Isenta
        rendimento_tributavel_presumido = max(
            Decimal("0.00"),
            lucro_efetivo - parcela_isenta_efetiva
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # 3. Cenário B: Com Escrituração do Livro Caixa pelo Escritório (Regra de Ouro)
        # 100% do lucro efetivo comprovado é ISENTO de IRPF na Pessoa Física
        parcela_isenta_com_contabilidade = lucro_efetivo
        rendimento_tributavel_com_contabilidade = Decimal("0.00")

        # Economia tributária proporcionada pelo trabalho contábil
        lucro_protegido_tributacao = rendimento_tributavel_presumido

        return {
            "receita_bruta_anual": receita,
            "despesas_comprovadas": despesas,
            "lucro_efetivo": lucro_efetivo,
            "tipo_atividade": atividade,
            "aliquota_presuncao_pct": aliquota_pct,
            # Cenário Sem Contabilidade
            "cenario_presumido": {
                "parcela_isenta": parcela_isenta_efetiva,
                "rendimento_tributavel": rendimento_tributavel_presumido
            },
            # Cenário Com Contabilidade (SaaS JP)
            "cenario_contabil": {
                "parcela_isenta": parcela_isenta_com_contabilidade,
                "rendimento_tributavel": rendimento_tributavel_com_contabilidade
            },
            # Benefício Gerado
            "economia_rendimento_protegido": lucro_protegido_tributacao
        }
