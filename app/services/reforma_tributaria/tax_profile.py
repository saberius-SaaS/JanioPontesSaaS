"""
TaxProfile e TaxCalculationStrategy para a Reforma Tributária (EC 132/2023).
Arquitetura desacoplada e modular baseada no Strategy Pattern para blindagem fiscal.
Garante que perfis distintos (Simples, Presumido, Real, com/sem ICMS/ISS/IPI)
tenham regras isoladas, com risco zero de regressão cruzada.
"""
from dataclasses import dataclass, field
from typing import Dict, Any, Optional
from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine


@dataclass(frozen=True)
class TaxProfile:
    """Perfil tributário e econômico determinístico da empresa."""
    regime: str  # "SIMPLES NACIONAL", "LUCRO PRESUMIDO", "LUCRO REAL"
    setor_chave: str  # "SAUDE", "EDUCACAO", "PROFISSAO_REGULAMENTADA", "GERAL", etc.
    cnae: Optional[str] = None
    tem_servicos: bool = False
    tem_produtos: bool = False
    tem_icms: bool = False
    tem_iss: bool = False
    tem_ipi: bool = False
    modalidade_pis_cofins: str = "UNIFICADO_DAS"  # "UNIFICADO_DAS", "CUMULATIVO_GERAL", "CUMULATIVO_SETORIAL", "NAO_CUMULATIVO_PLENO"
    reducao_setorial_pct: float = 0.0
    aliquota_efetiva_reforma: float = 26.50
    amparo_legal_setor: str = ""
    amparo_legal_pis_cofins: str = ""

    @property
    def is_simples(self) -> bool:
        return "SIMPLES" in self.regime.upper()

    @property
    def is_presumido(self) -> bool:
        return "PRESUMIDO" in self.regime.upper()

    @property
    def is_real(self) -> bool:
        return "REAL" in self.regime.upper()

    @property
    def tem_beneficio_setorial(self) -> bool:
        return self.reducao_setorial_pct > 0.0


class TaxProfileClassifier:
    """Classificador algorítmico do Perfil Fiscal da empresa."""

    @classmethod
    def classificar(
        cls,
        regime: str,
        faturamento_servicos: float,
        faturamento_produtos: float,
        cnae: Optional[str] = None,
        setor_chave: Optional[str] = None,
        aliquota_padrao_reforma: float = 26.50
    ) -> TaxProfile:
        """Determina com precisão jurídica e contábil o TaxProfile ativo."""
        regime_norm = (regime or "LUCRO PRESUMIDO").strip().upper()
        if "SIMPLES" in regime_norm:
            regime_tipo = "SIMPLES NACIONAL"
        elif "REAL" in regime_norm:
            regime_tipo = "LUCRO REAL"
        else:
            regime_tipo = "LUCRO PRESUMIDO"

        # 1. Enquadramento Setorial
        if not setor_chave or setor_chave == "GERAL":
            if cnae:
                setor_chave = SectorRulesEngine.identificar_setor_por_cnae(cnae)
            else:
                setor_chave = "GERAL"

        info_setorial = SectorRulesEngine.calcular_aliquota_efetiva(
            aliquota_padrao=aliquota_padrao_reforma,
            setor_chave=setor_chave
        )
        aliquota_efetiva = info_setorial["aliquota_efetiva"]
        reducao_pct = info_setorial["percentual_reducao"]
        amparo_setor = info_setorial["amparo_legal"]

        # 2. Atividades e Incidências de Tributos Antigos
        tem_servicos = faturamento_servicos > 0
        tem_produtos = faturamento_produtos > 0

        # Regras de incidência: serviços geram ISS; produtos/mercadorias geram ICMS
        tem_iss = tem_servicos
        tem_icms = tem_produtos

        # 3. Modalidade de PIS/COFINS
        amparo_pis_cofins = ""
        if regime_tipo == "SIMPLES NACIONAL":
            modalidade_pis_cofins = "UNIFICADO_DAS"
            amparo_pis_cofins = "Lei Complementar nº 123/2006 (DAS Único)"
        elif regime_tipo == "LUCRO PRESUMIDO":
            modalidade_pis_cofins = "CUMULATIVO_GERAL"
            amparo_pis_cofins = "Art. 8º da Lei nº 9.718/1998 (PIS 0,65% e COFINS 3,00%)"
        else:  # LUCRO REAL
            is_cumulativo_setorial = SectorRulesEngine.is_pis_cofins_cumulativo_lucro_real(setor_chave)
            if is_cumulativo_setorial:
                modalidade_pis_cofins = "CUMULATIVO_SETORIAL"
                amparo_pis_cofins = SectorRulesEngine.obter_amparo_legal_pis_cofins_atual(setor_chave)
            else:
                modalidade_pis_cofins = "NAO_CUMULATIVO_PLENO"
                amparo_pis_cofins = "Leis nº 10.637/2002 e nº 10.833/2003 (PIS 1,65% e COFINS 7,60% com créditos)"

        return TaxProfile(
            regime=regime_tipo,
            setor_chave=setor_chave,
            cnae=cnae,
            tem_servicos=tem_servicos,
            tem_produtos=tem_produtos,
            tem_icms=tem_icms,
            tem_iss=tem_iss,
            tem_ipi=False,
            modalidade_pis_cofins=modalidade_pis_cofins,
            reducao_setorial_pct=reducao_pct,
            aliquota_efetiva_reforma=aliquota_efetiva,
            amparo_legal_setor=amparo_setor,
            amparo_legal_pis_cofins=amparo_pis_cofins
        )


class TaxCalculationStrategy:
    """Estratégias de apuração desacopladas por regime tributário."""

    @classmethod
    def calcular_tributos_atuais(
        cls,
        profile: TaxProfile,
        faturamento_servicos: float,
        faturamento_produtos: float,
        compras_insumos: float,
        aliquota_iss: float,
        aliquota_icms: float,
        aliquota_das: float
    ) -> Dict[str, Any]:
        """Roteador polimórfico determinístico para a estratégia correta."""
        if profile.is_simples:
            return cls._calcular_simples(
                faturamento_total=faturamento_servicos + faturamento_produtos,
                aliquota_das=aliquota_das
            )
        elif profile.is_presumido:
            return cls._calcular_lucro_presumido(
                profile=profile,
                faturamento_servicos=faturamento_servicos,
                faturamento_produtos=faturamento_produtos,
                aliquota_iss=aliquota_iss,
                aliquota_icms=aliquota_icms
            )
        else:
            return cls._calcular_lucro_real(
                profile=profile,
                faturamento_servicos=faturamento_servicos,
                faturamento_produtos=faturamento_produtos,
                compras_insumos=compras_insumos,
                aliquota_iss=aliquota_iss,
                aliquota_icms=aliquota_icms
            )

    @classmethod
    def _calcular_simples(cls, faturamento_total: float, aliquota_das: float) -> Dict[str, Any]:
        """Estratégia Simples Nacional: guia unificada DAS com segregação técnica."""
        das_total = faturamento_total * (aliquota_das / 100.0)
        pis_cofins = round(das_total * 0.20, 2)
        icms_iss = round(das_total * 0.3355, 2)
        consumo_total = round(pis_cofins + icms_iss, 2)
        renda_cpp = round(das_total - consumo_total, 2)
        return {
            "regime": "SIMPLES NACIONAL",
            "pis_cofins": pis_cofins,
            "icms_iss": icms_iss,
            "tributos_consumo_das": consumo_total,
            "tributos_renda_cpp_das": renda_cpp,
            "outros_tributos_das": renda_cpp,
            "das_global_total": round(das_total, 2),
            "total_tributos_atuais": round(das_total, 2)
        }

    @classmethod
    def _calcular_lucro_presumido(
        cls,
        profile: TaxProfile,
        faturamento_servicos: float,
        faturamento_produtos: float,
        aliquota_iss: float,
        aliquota_icms: float
    ) -> Dict[str, Any]:
        """Estratégia Lucro Presumido: PIS/COFINS cumulativo (3,65%) + ISS e/ou ICMS."""
        faturamento_total = faturamento_servicos + faturamento_produtos
        pis = faturamento_total * 0.0065
        cofins = faturamento_total * 0.0300

        # ISS apenas se tiver serviços
        iss = faturamento_servicos * (aliquota_iss / 100.0) if profile.tem_servicos else 0.0
        # ICMS apenas se tiver produtos
        icms = faturamento_produtos * (aliquota_icms / 100.0) if profile.tem_produtos else 0.0

        total = pis + cofins + iss + icms
        return {
            "regime": "LUCRO PRESUMIDO",
            "pis": round(pis, 2),
            "cofins": round(cofins, 2),
            "pis_cofins": round(pis + cofins, 2),
            "iss": round(iss, 2),
            "icms": round(icms, 2),
            "icms_iss": round(iss + icms, 2),
            "total_tributos_atuais": round(total, 2)
        }

    @classmethod
    def _calcular_lucro_real(
        cls,
        profile: TaxProfile,
        faturamento_servicos: float,
        faturamento_produtos: float,
        compras_insumos: float,
        aliquota_iss: float,
        aliquota_icms: float
    ) -> Dict[str, Any]:
        """Estratégia Lucro Real: Cumulativo setorial ou Não-cumulativo pleno."""
        faturamento_total = faturamento_servicos + faturamento_produtos
        iss = faturamento_servicos * (aliquota_iss / 100.0) if profile.tem_servicos else 0.0
        icms = faturamento_produtos * (aliquota_icms / 100.0) if profile.tem_produtos else 0.0

        if profile.modalidade_pis_cofins == "CUMULATIVO_SETORIAL":
            # Exceção de cumulatividade (Saúde, Educação, Construção)
            pis = faturamento_total * 0.0065
            cofins = faturamento_total * 0.0300
            total = pis + cofins + iss + icms
            return {
                "regime": "LUCRO REAL",
                "modalidade_pis_cofins": "CUMULATIVO_SETORIAL",
                "amparo_legal_pis_cofins": profile.amparo_legal_pis_cofins,
                "pis": round(pis, 2),
                "cofins": round(cofins, 2),
                "pis_cofins": round(pis + cofins, 2),
                "iss": round(iss, 2),
                "icms": round(icms, 2),
                "icms_iss": round(iss + icms, 2),
                "total_tributos_atuais": round(total, 2)
            }
        else:
            # Não-cumulativo padrão (1,65% e 7,60%) com apropriação de créditos sobre compras
            pis_debito = faturamento_total * 0.0165
            cofins_debito = faturamento_total * 0.0760

            pis_credito = compras_insumos * 0.0165
            cofins_credito = compras_insumos * 0.0760

            pis_liquido = max(0.0, pis_debito - pis_credito)
            cofins_liquido = max(0.0, cofins_debito - cofins_credito)

            total = pis_liquido + cofins_liquido + iss + icms
            return {
                "regime": "LUCRO REAL",
                "modalidade_pis_cofins": "NAO_CUMULATIVO_PADRAO",
                "pis": round(pis_liquido, 2),
                "cofins": round(cofins_liquido, 2),
                "pis_cofins": round(pis_liquido + cofins_liquido, 2),
                "iss": round(iss, 2),
                "icms": round(icms, 2),
                "icms_iss": round(iss + icms, 2),
                "total_tributos_atuais": round(total, 2)
            }
