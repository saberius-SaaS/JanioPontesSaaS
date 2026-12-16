"""
Cronograma Oficial de Transição da Reforma Tributária (2026 a 2033).
Regras constitucionais de transição gradual dos tributos atuais (PIS, COFINS, ICMS, ISS, IPI)
para os novos tributos (CBS, IBS e IS) conforme a EC 132/2023.
"""
from typing import Dict, Any, List


class TransitionTimeline:
    """Motor de cálculo evolutivo ano a ano para a transição 2026-2033."""

    # Proporções constitucionais de transição ano a ano
    PESOS_TRANSICAO = {
        2026: {
            "fase": "Teste de Calibração",
            "peso_tributos_antigos": 1.0,
            "peso_cbs": 0.0,       # CBS teste 0.9% compensável no PIS/COFINS
            "peso_ibs": 0.0,       # IBS teste 0.1% compensável
            "cbs_aliquota": 0.90,
            "ibs_aliquota": 0.10,
            "extincao_antiga_pct": 0.0,
            "descricao": "Início do teste com 0,9% CBS e 0,1% IBS compensáveis de PIS/COFINS."
        },
        2027: {
            "fase": "Extinção PIS/COFINS e Início CBS Plena",
            "peso_pis_cofins": 0.0, # PIS e COFINS extintos
            "peso_icms_iss": 1.0,   # ICMS e ISS mantidos em 100%
            "peso_cbs": 1.0,       # CBS plena em vigor (-0,1 p.p. p/ acomodar IBS 0,1%)
            "peso_ibs": 0.0,       # IBS 0,10% compensado na redução de 0,10 p.p. da CBS
            "cbs_aliquota_base": 8.70,
            "ibs_aliquota_base": 0.10,
            "extincao_antiga_pct": 100.0,
            "descricao": "Extinção total de PIS e COFINS. Vigência da CBS (-0,1 p.p.) com manutenção de 0,1% do IBS (ADCT art. 127 / LC 214/2025)."
        },
        2028: {
            "fase": "Manutenção CBS Plena",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 1.0,
            "peso_cbs": 1.0,
            "peso_ibs": 0.0,
            "cbs_aliquota_base": 8.70,
            "ibs_aliquota_base": 0.10,
            "extincao_antiga_pct": 100.0,
            "descricao": "Segundo ano da CBS (-0,1 p.p.) com 0,1% do IBS e ICMS/ISS inalterados."
        },
        2029: {
            "fase": "Início da Transição ICMS/ISS para IBS (10%)",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 0.90,  # Redução de 10%
            "peso_cbs": 1.0,
            "peso_ibs": 0.10,      # Introdução de 10% do IBS
            "cbs_aliquota_base": 8.80,
            "ibs_aliquota_base": 1.77,
            "extincao_antiga_pct": 10.0,
            "descricao": "Redução de 10% nas alíquotas de ICMS e ISS com introdução de 10% do IBS."
        },
        2030: {
            "fase": "Transição ICMS/ISS para IBS (20%)",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 0.80,  # Redução de 20%
            "peso_cbs": 1.0,
            "peso_ibs": 0.20,      # Introdução de 20% do IBS
            "cbs_aliquota_base": 8.80,
            "ibs_aliquota_base": 3.54,
            "extincao_antiga_pct": 20.0,
            "descricao": "Redução de 20% de ICMS e ISS com introdução de 20% do IBS."
        },
        2031: {
            "fase": "Transição ICMS/ISS para IBS (30%)",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 0.70,  # Redução de 30%
            "peso_cbs": 1.0,
            "peso_ibs": 0.30,      # Introdução de 30% do IBS
            "cbs_aliquota_base": 8.80,
            "ibs_aliquota_base": 5.31,
            "extincao_antiga_pct": 30.0,
            "descricao": "Redução de 30% de ICMS e ISS com introdução de 30% do IBS."
        },
        2032: {
            "fase": "Transição ICMS/ISS para IBS (40%)",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 0.60,  # Redução de 40%
            "peso_cbs": 1.0,
            "peso_ibs": 0.40,      # Introdução de 40% do IBS
            "cbs_aliquota_base": 8.80,
            "ibs_aliquota_base": 7.08,
            "extincao_antiga_pct": 40.0,
            "descricao": "Último ano da transição: ICMS/ISS em 60% e IBS em 40%."
        },
        2033: {
            "fase": "Vigência Plena e Definitiva",
            "peso_pis_cofins": 0.0,
            "peso_icms_iss": 0.0,   # Extinção definitiva de ICMS e ISS
            "peso_cbs": 1.0,       # 100% CBS
            "peso_ibs": 1.0,       # 100% IBS
            "cbs_aliquota_base": 8.80,
            "ibs_aliquota_base": 17.70,
            "extincao_antiga_pct": 100.0,
            "descricao": "Vigência plena da Reforma Tributária. Extinção total de ICMS, ISS e PIS/COFINS."
        }
    }

    @classmethod
    def gerar_curva_transicao(
        cls,
        tributo_antigo_anual: float,
        imposto_futuro_pleno_anual: float,
        pis_cofins_atual: float = 0.0,
        icms_iss_atual: float = 0.0,
        aliquota_efetiva_futura: float = 26.50,
        aliquota_padrao_reforma: float = 26.50,
        aliquota_cbs: float = 8.80,
        aliquota_ibs: float = 17.70
    ) -> List[Dict[str, Any]]:
        """
        Gera a série anual (2026-2033) demonstrando a evolução financeira do desembolso tributário
        e os percentuais constitucionais vigentes de CBS, IBS e extinção de tributos antigos.
        """
        # Se os tributos antigos não forem segregados, estima proporção padrão (30% PIS/COFINS, 70% ICMS/ISS)
        if pis_cofins_atual <= 0.0 and icms_iss_atual <= 0.0 and tributo_antigo_anual > 0:
            pis_cofins_atual = tributo_antigo_anual * 0.30
            icms_iss_atual = tributo_antigo_anual * 0.70

        curva = []
        aliquota_total_ref = (aliquota_cbs + aliquota_ibs) if (aliquota_cbs + aliquota_ibs) > 0 else aliquota_padrao_reforma
        cbs_fatia = imposto_futuro_pleno_anual * (aliquota_cbs / aliquota_total_ref) if aliquota_total_ref > 0 else 0.0
        ibs_fatia = imposto_futuro_pleno_anual * (aliquota_ibs / aliquota_total_ref) if aliquota_total_ref > 0 else 0.0

        fator_setorial = (aliquota_efetiva_futura / aliquota_total_ref) if (aliquota_efetiva_futura > 0 and aliquota_total_ref > 0) else 1.0

        for ano, config in sorted(cls.PESOS_TRANSICAO.items()):
            if ano == 2026:
                total_ano = tributo_antigo_anual
                cbs_pct = config["cbs_aliquota"]
                ibs_pct = config["ibs_aliquota"]
                extincao_pct = config["extincao_antiga_pct"]
            elif ano in (2027, 2028):
                # PIS/COFINS zerados, ICMS/ISS 100%, CBS reduzida em 0,10 p.p. + IBS 0,10% (ADCT art. 127 / LC 214/2025 art. 347)
                total_ano = (icms_iss_atual * config["peso_icms_iss"]) + (cbs_fatia * config["peso_cbs"])
                cbs_ajustada = max(0.0, aliquota_cbs - 0.10)
                cbs_pct = round(cbs_ajustada * fator_setorial, 2)
                ibs_pct = round(0.10 * fator_setorial, 2)
                extincao_pct = float(config["extincao_antiga_pct"])
            elif ano in (2029, 2030, 2031, 2032):
                # ICMS/ISS reduzindo progressivamente + CBS 100% + IBS entrando proporcional
                total_ano = (
                    (icms_iss_atual * config["peso_icms_iss"]) +
                    (cbs_fatia * config["peso_cbs"]) +
                    (ibs_fatia * config["peso_ibs"])
                )
                cbs_pct = round(aliquota_cbs * fator_setorial, 2)
                ibs_pct = round((aliquota_ibs * config["peso_ibs"]) * fator_setorial, 2)
                extincao_pct = float(config["extincao_antiga_pct"])
            else:  # 2033
                total_ano = imposto_futuro_pleno_anual
                cbs_pct = round(aliquota_cbs * fator_setorial, 2)
                ibs_pct = round(aliquota_ibs * fator_setorial, 2)
                extincao_pct = float(config["extincao_antiga_pct"])

            delta_nominal = total_ano - tributo_antigo_anual
            variacao_pct = (delta_nominal / tributo_antigo_anual * 100.0) if tributo_antigo_anual > 0 else 0.0

            curva.append({
                "ano": ano,
                "fase": config["fase"],
                "descricao": config["descricao"],
                "aliquota_cbs_percentual": cbs_pct,
                "aliquota_ibs_percentual": ibs_pct,
                "percentual_extincao_tributos_antigos": extincao_pct,
                "valor_estimado_tributo": round(total_ano, 2),
                "total_recolher": round(total_ano, 2),
                "delta_nominal": round(delta_nominal, 2),
                "variacao_percentual": round(variacao_pct, 2)
            })

        return curva
