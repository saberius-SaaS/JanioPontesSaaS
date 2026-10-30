"""
Motor Principal de Apuração Tributária (Reforma Tributária vs. Situação Vigente).
Engine determinística, auditável e multiparamétrica da Reforma Tributária (EC 132/2023).
"""
from typing import Dict, Any, Optional

from app.services.reforma_tributaria.sector_rules_engine import SectorRulesEngine
from app.services.reforma_tributaria.transition_timeline import TransitionTimeline
from app.services.reforma_tributaria.credit_analyzer import CreditAnalyzer
from app.services.reforma_tributaria.simples_decision_engine import SimplesDecisionEngine
from app.services.reforma_tributaria.audit_trail import AuditTrail


class ReformaTributariaEngine:
    """Motor central de cálculo comparativo e diagnóstico da Reforma Tributária."""

    @classmethod
    def calcular_diagnostico_completo(
        cls,
        regime: str,
        faturamento_servicos: float = 0.0,
        faturamento_produtos: float = 0.0,
        compras_insumos_com_credito: float = 0.0,
        despesas_folha_salarios: float = 0.0,
        percentual_b2b: float = 50.0,
        percentual_compras_simples: float = 30.0,
        percentual_compras_mei_sem_credito: float = 0.0,
        setor_chave: Optional[str] = "GERAL",
        cnae: Optional[str] = None,
        aliquota_iss_atual: float = 5.0,
        aliquota_icms_atual: float = 18.0,
        aliquota_das_atual: float = 10.0,
        aliquota_padrao_reforma: float = 26.50,
        cenario: str = "BASE",
        origem_b2b: Optional[str] = "ESTIMADO_SEM_A10"
    ) -> Dict[str, Any]:
        """
        Executa a apuração tributária de ponta a ponta com rigor matemático e jurídico.
        """
        regime_norm = (regime or "LUCRO PRESUMIDO").strip().upper()
        faturamento_total = faturamento_servicos + faturamento_produtos

        if faturamento_total <= 0:
            raise ValueError("O faturamento anual total deve ser maior que zero para o cálculo.")

        # 1. ENQUADRAMENTO SETORIAL E ALÍQUOTA EFETIVA FUTURA
        if not setor_chave or setor_chave == "GERAL":
            if cnae:
                setor_chave = SectorRulesEngine.identificar_setor_por_cnae(cnae)
            else:
                setor_chave = "GERAL"

        info_setorial = SectorRulesEngine.calcular_aliquota_efetiva(
            aliquota_padrao=aliquota_padrao_reforma,
            setor_chave=setor_chave
        )
        aliquota_efetiva_futura = info_setorial["aliquota_efetiva"]
        reducao_setorial = info_setorial["percentual_reducao"]

        # 2. APURAÇÃO DA SITUAÇÃO ATUAL (PIS, COFINS, ICMS, ISS OU DAS)
        apuracao_atual = cls._calcular_tributos_atuais(
            regime=regime_norm,
            faturamento_servicos=faturamento_servicos,
            faturamento_produtos=faturamento_produtos,
            compras_insumos=compras_insumos_com_credito,
            aliquota_iss=aliquota_iss_atual,
            aliquota_icms=aliquota_icms_atual,
            aliquota_das=aliquota_das_atual,
            setor_chave=setor_chave
        )

        # 3. APURAÇÃO NOVO MODELO (IBS E CBS PLENOS - 2033)
        imposto_bruto_futuro = faturamento_total * (aliquota_efetiva_futura / 100.0)

        # Créditos sobre insumos no novo modelo (não-cumulatividade plena sobre aquisições)
        # Pondera o mix de fornecedores do Regime Normal, Simples Nacional e MEI/Sem Crédito
        auditoria_fornecedores = CreditAnalyzer.auditar_mix_fornecedores_simples(
            total_compras=compras_insumos_com_credito,
            percentual_compras_simples=percentual_compras_simples,
            percentual_compras_mei_sem_credito=percentual_compras_mei_sem_credito,
            aliquota_padrao=aliquota_padrao_reforma
        )
        creditos_apropriados = auditoria_fornecedores["credito_real_apurado"]

        imposto_liquido_futuro = max(0.0, imposto_bruto_futuro - creditos_apropriados)
        saldo_credor_acumulado = round(max(0.0, creditos_apropriados - imposto_bruto_futuro), 2)
        tem_saldo_credor = saldo_credor_acumulado > 0.0

        # 4. COMPARAÇÃO E IMPACTO ECONÔMICO
        total_atual = apuracao_atual["total_tributos_atuais"]
        delta_nominal = imposto_liquido_futuro - total_atual
        variacao_tributo_pct = (delta_nominal / total_atual * 100.0) if total_atual > 0 else 0.0

        # Impacto na margem bruta (pontos percentuais sobre a receita)
        carga_atual_pct = (total_atual / faturamento_total) * 100.0
        carga_futura_pct = (imposto_liquido_futuro / faturamento_total) * 100.0
        impacto_margem_pp = round(carga_futura_pct - carga_atual_pct, 2)

        # 5. FERRAMENTAS ANALÍTICAS DE CRÉDITO
        termometro_folha = CreditAnalyzer.analisar_termometro_folha_vs_insumos(
            despesas_insumos_com_credito=compras_insumos_com_credito,
            despesas_folha_salarios=despesas_folha_salarios,
            percentual_compras_simples=percentual_compras_simples,
            percentual_compras_mei_sem_credito=percentual_compras_mei_sem_credito
        )

        ponto_equilibrio = CreditAnalyzer.calcular_ponto_equilibrio(
            faturamento_anual=faturamento_total,
            imposto_atual_anual=total_atual,
            aliquota_efetiva_futura=aliquota_efetiva_futura,
            creditos_atuais_apurados=creditos_apropriados,
            aliquota_media_credito_compras=auditoria_fornecedores.get("aliquota_media_credito_ponderada", aliquota_padrao_reforma),
            compras_reais_apuradas=compras_insumos_com_credito
        )

        # 6. DECISÃO SIMPLES NACIONAL (SE APLICÁVEL)
        decisao_simples = None
        if "SIMPLES" in regime_norm:
            decisao_simples = SimplesDecisionEngine.avaliar_cenarios_simples(
                faturamento_anual=faturamento_total,
                aliquota_das_atual=aliquota_das_atual if aliquota_das_atual > 0 else 8.50,
                percentual_b2b=percentual_b2b,
                compras_anuais_com_credito=compras_insumos_com_credito,
                aliquota_padrao_reforma=aliquota_efetiva_futura
            )

        # 7. CRONOGRAMA DE TRANSIÇÃO (2026-2033)
        cronograma_transicao = TransitionTimeline.gerar_curva_transicao(
            tributo_antigo_anual=total_atual,
            imposto_futuro_pleno_anual=imposto_liquido_futuro,
            pis_cofins_atual=apuracao_atual.get("pis_cofins", 0.0),
            icms_iss_atual=apuracao_atual.get("icms_iss", 0.0),
            aliquota_efetiva_futura=aliquota_efetiva_futura
        )

        # 8. MEMORIAL DE CÁLCULO AUDITÁVEL
        memoria_calculo = AuditTrail.gerar_memoria_calculo(
            faturamento_bruto=faturamento_total,
            regime_atual=regime_norm,
            setor_chave=info_setorial["nome_setor"],
            aliquota_padrao=aliquota_padrao_reforma,
            reducao_setorial_pct=reducao_setorial,
            aliquota_efetiva=aliquota_efetiva_futura,
            imposto_bruto=imposto_bruto_futuro,
            creditos_apropriados=creditos_apropriados,
            imposto_liquido=imposto_liquido_futuro,
            tributo_atual=total_atual,
            amparo_legal_setor=info_setorial["amparo_legal"]
        )

        return {
            "resumo": {
                "regime": regime_norm,
                "setor": info_setorial["nome_setor"],
                "cenario": cenario,
                "faturamento_anual": round(faturamento_total, 2),
                "tributo_atual_anual": round(total_atual, 2),
                "carga_atual_percentual": round(carga_atual_pct, 2),
                "tributo_futuro_anual": round(imposto_liquido_futuro, 2),
                "saldo_credor_acumulado": saldo_credor_acumulado,
                "tem_saldo_credor": tem_saldo_credor,
                "carga_futura_percentual": round(carga_futura_pct, 2),
                "variacao_nominal_anual": round(delta_nominal, 2),
                "variacao_percentual_imposto": round(variacao_tributo_pct, 2),
                "impacto_margem_pontos_percentuais": impacto_margem_pp,
                "aliquota_efetiva_aplicada": aliquota_efetiva_futura
            },
            "detalhamento_atual": apuracao_atual,
            "detalhamento_futuro": {
                "aliquota_padrao": aliquota_padrao_reforma,
                "reducao_setorial_pct": reducao_setorial,
                "aliquota_efetiva": aliquota_efetiva_futura,
                "imposto_bruto": round(imposto_bruto_futuro, 2),
                "creditos_insumos": round(creditos_apropriados, 2),
                "imposto_liquido": round(imposto_liquido_futuro, 2),
                "saldo_credor_acumulado": saldo_credor_acumulado,
                "tem_saldo_credor": tem_saldo_credor
            },
            "indicadores_credito": {
                "termometro_folha": termometro_folha,
                "auditoria_fornecedores": auditoria_fornecedores,
                "ponto_equilibrio": ponto_equilibrio
            },
            "decisao_simples": decisao_simples,
            "origem_b2b": origem_b2b,
            "cronograma_transicao": cronograma_transicao,
            "memoria_calculo": memoria_calculo
        }

    @classmethod
    def _calcular_tributos_atuais(
        cls,
        regime: str,
        faturamento_servicos: float,
        faturamento_produtos: float,
        compras_insumos: float,
        aliquota_iss: float,
        aliquota_icms: float,
        aliquota_das: float,
        setor_chave: Optional[str] = None
    ) -> Dict[str, Any]:
        """Calcula os tributos atualmente suportados com base no regime da empresa e particularidades setoriais."""
        faturamento_total = faturamento_servicos + faturamento_produtos

        if "SIMPLES" in regime:
            das_total = faturamento_total * (aliquota_das / 100.0)
            return {
                "regime": "SIMPLES NACIONAL",
                "pis_cofins": round(das_total * 0.25, 2),
                "icms_iss": round(das_total * 0.40, 2),
                "outros_tributos_das": round(das_total * 0.35, 2),
                "total_tributos_atuais": round(das_total, 2)
            }

        elif "PRESUMIDO" in regime:
            # PIS cumulativo (0,65%) e COFINS cumulativa (3,00%)
            pis = faturamento_total * 0.0065
            cofins = faturamento_total * 0.0300
            iss = faturamento_servicos * (aliquota_iss / 100.0)
            icms = faturamento_produtos * (aliquota_icms / 100.0)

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

        else:  # LUCRO REAL
            # Verifica se o setor possui previsão legal de regime CUMULATIVO no Lucro Real (Art. 10 da Lei nº 10.833/2003)
            # como Serviços Médico-Hospitalares (XXX), Educação (V) ou Construção Civil (XX)
            is_cumulativo_setorial = SectorRulesEngine.is_pis_cofins_cumulativo_lucro_real(setor_chave)

            if is_cumulativo_setorial:
                # Regime Cumulativo Setorial no Lucro Real: PIS 0,65% e COFINS 3,00% (sem créditos)
                pis = faturamento_total * 0.0065
                cofins = faturamento_total * 0.0300
                iss = faturamento_servicos * (aliquota_iss / 100.0)
                icms = faturamento_produtos * (aliquota_icms / 100.0)

                total = pis + cofins + iss + icms
                return {
                    "regime": "LUCRO REAL",
                    "modalidade_pis_cofins": "CUMULATIVO_SETORIAL",
                    "amparo_legal_pis_cofins": "Art. 10 da Lei nº 10.833/2003 (Exceção de Cumulatividade no Lucro Real)",
                    "pis": round(pis, 2),
                    "cofins": round(cofins, 2),
                    "pis_cofins": round(pis + cofins, 2),
                    "iss": round(iss, 2),
                    "icms": round(icms, 2),
                    "icms_iss": round(iss + icms, 2),
                    "total_tributos_atuais": round(total, 2)
                }
            else:
                # PIS não-cumulativo padrão (1,65%) e COFINS não-cumulativa (7,60%) = 9,25% com crédito
                pis_debito = faturamento_total * 0.0165
                cofins_debito = faturamento_total * 0.0760
                
                # Crédito atual de PIS/COFINS sobre compras
                pis_credito = compras_insumos * 0.0165
                cofins_credito = compras_insumos * 0.0760

                pis_liquido = max(0.0, pis_debito - pis_credito)
                cofins_liquido = max(0.0, cofins_debito - cofins_credito)

                iss = faturamento_servicos * (aliquota_iss / 100.0)
                icms = faturamento_produtos * (aliquota_icms / 100.0)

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
