"""
Motor de Regras Setoriais da Reforma Tributária (EC 132/2023 - PLP 68/2024).
Mapeamento de alíquotas favorecidas (redução 60%, 30%, alíquota zero) e regimes específicos.
"""
from typing import Dict, Any, Optional

# Catálogo oficial de enquadramentos setoriais
SETORES_CONFIG = {
    "SAUDE": {
        "nome": "Serviços de Saúde e Hospitais",
        "reducao_aliquota": 60.00,  # paga 40% da alíquota padrão
        "amparo_legal": "Art. 8º, I da EC 132/2023 e Art. 120 do PLP 68/2024",
        "pis_cofins_cumulativo_no_lucro_real": True,
        "amparo_legal_pis_cofins_atual": "Art. 10, XXX da Lei nº 10.833/2003 e Art. 8º, XXX da Lei nº 10.637/2002 (Serviços Médico-Hospitalares)",
        "descricao": "Atendimento hospitalar, serviços médicos ambulatoriais, diagnósticos, clínicas e terapias.",
        "cnaes_padrao": ["8610-1", "8621-6", "8622-4", "8630-5", "8640-2", "8650-0", "8690-9"]
    },
    "EDUCACAO": {
        "nome": "Serviços de Educação",
        "reducao_aliquota": 60.00,  # paga 40% da alíquota padrão
        "amparo_legal": "Art. 8º, II da EC 132/2023 e Art. 130 do PLP 68/2024",
        "pis_cofins_cumulativo_no_lucro_real": True,
        "amparo_legal_pis_cofins_atual": "Art. 10, V da Lei nº 10.833/2003 e Art. 8º, V da Lei nº 10.637/2002 (Serviços de Educação)",
        "descricao": "Ensino infantil, fundamental, médio, técnico, superior e pós-graduação.",
        "cnaes_padrao": ["8511-2", "8512-1", "8513-9", "8520-1", "8531-7", "8532-5", "8533-3", "8541-4", "8542-2"]
    },
    "PROFISSAO_REGULAMENTADA": {
        "nome": "Sociedades Uniprofissionais Regulamentadas",
        "reducao_aliquota": 30.00,  # paga 70% da alíquota padrão
        "amparo_legal": "Art. 9º da EC 132/2023 e Art. 140 do PLP 68/2024",
        "descricao": "Sociedades de profissionais com conselho de classe (advocacia, contabilidade, medicina, engenharia, etc.).",
        "cnaes_padrao": ["6911-7", "6920-6", "7111-1", "7112-0", "7119-7", "7500-1"]
    },
    "CESTA_BASICA": {
        "nome": "Cesta Básica Nacional (Alíquota Zero)",
        "reducao_aliquota": 100.00,  # isenção total
        "amparo_legal": "Art. 8º, § 1º da EC 132/2023 e Anexo I do PLP 68/2024",
        "descricao": "Produtos essenciais de consumo humano e alimentos fundamentais.",
        "cnaes_padrao": []
    },
    "IMOBILIARIO": {
        "nome": "Regime Específico de Operações Imobiliárias",
        "reducao_aliquota": 0.00,
        "regime_especifico": True,
        "redutor_base_calculo": 20.00,  # redutor geral sobre operações de locação/venda
        "amparo_legal": "Art. 156-A, § 5º da CF/88 e Art. 240 do PLP 68/2024",
        "pis_cofins_cumulativo_no_lucro_real": True,
        "amparo_legal_pis_cofins_atual": "Art. 10, XX da Lei nº 10.833/2003 (Construção Civil e Atividades Imobiliárias)",
        "descricao": "Locação, intermediação, loteamento e incorporação de bens imóveis.",
        "cnaes_padrao": ["6810-2", "6821-8", "6822-6", "4110-7"]
    },
    "GERAL": {
        "nome": "Regime Regular Geral (Sem Redução)",
        "reducao_aliquota": 0.00,
        "amparo_legal": "Art. 156-A e 195, V da CF/88",
        "descricao": "Comércio em geral, indústrias e serviços comuns sem benefício específico.",
        "cnaes_padrao": []
    }
}


class SectorRulesEngine:
    """Motor de inteligência setorial para enquadramento da Reforma Tributária."""

    @classmethod
    def identificar_setor_por_cnae(cls, cnae: Optional[str]) -> str:
        """
        Analisa o CNAE da empresa e retorna a chave do setor mais apropriado.
        Exemplo: '8610-1/01' -> 'SAUDE'.
        """
        if not cnae:
            return "GERAL"

        cnae_limpo = cnae.strip().replace(".", "").replace("/", "").replace("-", "")
        for setor_chave, config in SETORES_CONFIG.items():
            for cnae_padrao in config.get("cnaes_padrao", []):
                padrao_limpo = cnae_padrao.replace(".", "").replace("/", "").replace("-", "")
                if cnae_limpo.startswith(padrao_limpo):
                    return setor_chave

        return "GERAL"

    @classmethod
    def obter_regras_setor(cls, setor_chave: Optional[str], cnae: Optional[str] = None) -> Dict[str, Any]:
        """Retorna o dicionário de parâmetros setoriais aplicáveis."""
        if not setor_chave or setor_chave not in SETORES_CONFIG:
            if cnae:
                setor_chave = cls.identificar_setor_por_cnae(cnae)
            else:
                setor_chave = "GERAL"

        base_cfg = SETORES_CONFIG.get(setor_chave, SETORES_CONFIG["GERAL"])
        regras = dict(base_cfg)
        regras["setor"] = setor_chave
        regras["percentual_reducao"] = regras.get("reducao_aliquota", 0.0)
        return regras

    @classmethod
    def calcular_aliquota_efetiva(cls, aliquota_padrao: float, setor_chave: str) -> Dict[str, Any]:
        """
        Calcula a alíquota líquida efetiva com base no benefício setorial.
        Exemplo: Alíquota padrão 26.5% no setor SAUDE (60% redução) -> 10.60%.
        """
        regras = cls.obter_regras_setor(setor_chave)
        reducao = regras.get("reducao_aliquota", 0.0)

        fator = (100.0 - reducao) / 100.0
        aliquota_efetiva = round(aliquota_padrao * fator, 4)

        return {
            "setor": setor_chave,
            "nome": regras["nome"],
            "nome_setor": regras["nome"],
            "nome_regra": regras["nome"],
            "descricao": regras.get("descricao", "Regra padrão sem redução"),
            "aliquota_padrao": aliquota_padrao,
            "percentual_reducao": reducao,
            "reducao_aliquota": reducao,
            "aliquota_efetiva": aliquota_efetiva,
            "amparo_legal": regras["amparo_legal"],
            "fundamento_legal": regras["amparo_legal"]
        }

    @classmethod
    def is_pis_cofins_cumulativo_lucro_real(cls, setor_chave: Optional[str]) -> bool:
        """
        Verifica se o setor possui previsão legal de manutenção no regime CUMULATIVO
        de PIS (0,65%) e COFINS (3,00%) mesmo quando tributado no Lucro Real.
        Amparo Legal: Art. 10 da Lei nº 10.833/2003 e Art. 8º da Lei nº 10.637/2002.
        """
        if not setor_chave or setor_chave not in SETORES_CONFIG:
            return False
        return bool(SETORES_CONFIG[setor_chave].get("pis_cofins_cumulativo_no_lucro_real", False))

    @classmethod
    def obter_amparo_legal_pis_cofins_atual(cls, setor_chave: Optional[str]) -> str:
        """Retorna o amparo legal da cumulatividade no Lucro Real para o setor."""
        if not setor_chave or setor_chave not in SETORES_CONFIG:
            return "Leis nº 10.637/2002 e nº 10.833/2003"
        return SETORES_CONFIG[setor_chave].get(
            "amparo_legal_pis_cofins_atual",
            "Art. 10 da Lei nº 10.833/2003 (Exceção de Cumulatividade no Lucro Real)"
        )

