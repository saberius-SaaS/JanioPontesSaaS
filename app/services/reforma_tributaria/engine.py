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
from app.services.reforma_tributaria.tax_profile import TaxProfileClassifier, TaxCalculationStrategy, TaxProfile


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
        aliquota_cbs: Optional[float] = None,
        aliquota_ibs: Optional[float] = None,
        cenario: str = "BASE",
        origem_b2b: Optional[str] = "ESTIMADO_SEM_A10",
        outras_despesas_operacionais: float = 0.0,
        total_despesas_balancete: float = 0.0
    ) -> Dict[str, Any]:
        """
        Executa a apuração tributária de ponta a ponta com rigor matemático e jurídico.
        """
        regime_norm = (regime or "LUCRO PRESUMIDO").strip().upper()
        faturamento_total = faturamento_servicos + faturamento_produtos

        if faturamento_total <= 0:
            raise ValueError("O faturamento anual total deve ser maior que zero para o cálculo.")

        # 1. ENQUADRAMENTO E PERFIL FISCAL DETERMINÍSTICO
        tax_profile = TaxProfileClassifier.classificar(
            regime=regime_norm,
            faturamento_servicos=faturamento_servicos,
            faturamento_produtos=faturamento_produtos,
            cnae=cnae,
            setor_chave=setor_chave,
            aliquota_padrao_reforma=aliquota_padrao_reforma
        )
        aliquota_efetiva_futura = tax_profile.aliquota_efetiva_reforma
        reducao_setorial = tax_profile.reducao_setorial_pct
        nome_setor_resolvido = SectorRulesEngine.obter_regras_setor(tax_profile.setor_chave)["nome"]
        amparo_legal_setor = tax_profile.amparo_legal_setor

        # 2. APURAÇÃO DA SITUAÇÃO ATUAL (PIS, COFINS, ICMS, ISS OU DAS)
        apuracao_atual = TaxCalculationStrategy.calcular_tributos_atuais(
            profile=tax_profile,
            faturamento_servicos=faturamento_servicos,
            faturamento_produtos=faturamento_produtos,
            compras_insumos=compras_insumos_com_credito,
            aliquota_iss=aliquota_iss_atual,
            aliquota_icms=aliquota_icms_atual,
            aliquota_das=aliquota_das_atual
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
        is_simples = "SIMPLES" in regime_norm
        das_global_total = apuracao_atual.get("das_global_total", total_atual)
        tributos_consumo_vigente = apuracao_atual.get("tributos_consumo_das", round(total_atual * 0.5355, 2)) if is_simples else total_atual
        tributos_renda_cpp_vigente = apuracao_atual.get("tributos_renda_cpp_das", round(total_atual - tributos_consumo_vigente, 2)) if is_simples else 0.0
        custo_futuro_simples_misto = round(imposto_liquido_futuro + tributos_renda_cpp_vigente, 2) if is_simples else round(imposto_liquido_futuro, 2)

        delta_nominal = imposto_liquido_futuro - (tributos_consumo_vigente if is_simples else total_atual)
        variacao_tributo_pct = (delta_nominal / tributos_consumo_vigente * 100.0) if tributos_consumo_vigente > 0 else 0.0

        # Impacto na margem bruta (pontos percentuais sobre a receita)
        carga_atual_pct = (total_atual / faturamento_total) * 100.0
        carga_consumo_atual_pct = (tributos_consumo_vigente / faturamento_total) * 100.0
        carga_futura_pct = (imposto_liquido_futuro / faturamento_total) * 100.0
        impacto_margem_pp = round(carga_futura_pct - (carga_consumo_atual_pct if is_simples else carga_atual_pct), 2)

        # 5. FERRAMENTAS ANALÍTICAS DE CRÉDITO
        termometro_folha = CreditAnalyzer.analisar_termometro_folha_vs_insumos(
            despesas_insumos_com_credito=compras_insumos_com_credito,
            despesas_folha_salarios=despesas_folha_salarios,
            percentual_compras_simples=percentual_compras_simples,
            percentual_compras_mei_sem_credito=percentual_compras_mei_sem_credito,
            outras_despesas_operacionais=outras_despesas_operacionais,
            total_despesas_balancete=total_despesas_balancete
        )

        ponto_equilibrio = CreditAnalyzer.calcular_ponto_equilibrio(
            faturamento_anual=faturamento_total,
            imposto_atual_anual=tributos_consumo_vigente if is_simples else total_atual,
            aliquota_efetiva_futura=aliquota_efetiva_futura,
            creditos_atuais_apurados=creditos_apropriados,
            aliquota_media_credito_compras=auditoria_fornecedores.get("aliquota_media_credito_ponderada", aliquota_padrao_reforma),
            compras_reais_apuradas=compras_insumos_com_credito,
            aliquota_padrao_reforma=aliquota_padrao_reforma
        )

        # 6. DECISÃO SIMPLES NACIONAL (SE APLICÁVEL)
        decisao_simples = None
        if is_simples:
            decisao_simples = SimplesDecisionEngine.avaliar_cenarios_simples(
                faturamento_anual=faturamento_total,
                aliquota_das_atual=aliquota_das_atual if aliquota_das_atual > 0 else 8.50,
                percentual_b2b=percentual_b2b,
                compras_anuais_com_credito=compras_insumos_com_credito,
                aliquota_padrao_reforma=aliquota_efetiva_futura
            )

        # Resolve fatias CBS e IBS de referência para transição e auditoria
        if aliquota_cbs is not None and aliquota_ibs is not None:
            cbs_resolvida = float(aliquota_cbs)
            ibs_resolvida = float(aliquota_ibs)
        else:
            cbs_resolvida = round(aliquota_padrao_reforma * (8.80 / 26.50), 2)
            ibs_resolvida = round(aliquota_padrao_reforma - cbs_resolvida, 2)

        # 7. CRONOGRAMA DE TRANSIÇÃO (2026-2033)
        cronograma_transicao = TransitionTimeline.gerar_curva_transicao(
            tributo_antigo_anual=tributos_consumo_vigente if is_simples else total_atual,
            imposto_futuro_pleno_anual=imposto_liquido_futuro,
            pis_cofins_atual=apuracao_atual.get("pis_cofins", 0.0),
            icms_iss_atual=apuracao_atual.get("icms_iss", 0.0),
            aliquota_efetiva_futura=aliquota_efetiva_futura,
            aliquota_padrao_reforma=aliquota_padrao_reforma,
            aliquota_cbs=cbs_resolvida,
            aliquota_ibs=ibs_resolvida
        )

        # 8. MEMORIAL DE CÁLCULO AUDITÁVEL
        memoria_calculo = AuditTrail.gerar_memoria_calculo(
            faturamento_bruto=faturamento_total,
            regime_atual=regime_norm,
            setor_chave=nome_setor_resolvido,
            aliquota_padrao=aliquota_padrao_reforma,
            reducao_setorial_pct=reducao_setorial,
            aliquota_efetiva=aliquota_efetiva_futura,
            imposto_bruto=imposto_bruto_futuro,
            creditos_apropriados=creditos_apropriados,
            imposto_liquido=imposto_liquido_futuro,
            tributo_atual=tributos_consumo_vigente if is_simples else total_atual,
            amparo_legal_setor=amparo_legal_setor,
            auditoria_fornecedores=auditoria_fornecedores,
            aliquota_cbs=cbs_resolvida,
            aliquota_ibs=ibs_resolvida
        )

        return {
            "resumo": {
                "regime": regime_norm,
                "is_simples": is_simples,
                "setor": nome_setor_resolvido,
                "cenario": cenario,
                "faturamento_anual": round(faturamento_total, 2),
                "tributo_atual_anual": round(total_atual, 2),
                "das_total_vigente": round(das_global_total, 2) if is_simples else 0.0,
                "tributos_consumo_vigente": round(tributos_consumo_vigente, 2),
                "tributos_renda_cpp_vigente": round(tributos_renda_cpp_vigente, 2),
                "custo_futuro_simples_misto": custo_futuro_simples_misto,
                "carga_futura_simples_misto_pct": round((custo_futuro_simples_misto / faturamento_total * 100.0), 2) if is_simples else round(carga_futura_pct, 2),
                "carga_atual_percentual": round(carga_atual_pct, 2),
                "carga_consumo_atual_pct": round(carga_consumo_atual_pct, 2),
                "tributo_futuro_anual": round(imposto_liquido_futuro, 2),
                "saldo_credor_acumulado": saldo_credor_acumulado,
                "tem_saldo_credor": tem_saldo_credor,
                "carga_futura_percentual": round(carga_futura_pct, 2),
                "variacao_nominal_anual": round(delta_nominal, 2),
                "variacao_percentual_imposto": round(variacao_tributo_pct, 2),
                "impacto_margem_pontos_percentuais": impacto_margem_pp,
                "aliquota_efetiva_aplicada": aliquota_efetiva_futura
            },
            "perfil_fiscal": {
                "regime": tax_profile.regime,
                "setor_chave": tax_profile.setor_chave,
                "modalidade_pis_cofins": tax_profile.modalidade_pis_cofins,
                "tem_servicos": tax_profile.tem_servicos,
                "tem_produtos": tax_profile.tem_produtos,
                "tem_iss": tax_profile.tem_iss,
                "tem_icms": tax_profile.tem_icms,
                "tem_beneficio_setorial": tax_profile.tem_beneficio_setorial,
                "reducao_setorial_pct": tax_profile.reducao_setorial_pct,
                "aliquota_efetiva_reforma": tax_profile.aliquota_efetiva_reforma
            },
            "detalhamento_atual": apuracao_atual,
            "detalhamento_futuro": {
                "aliquota_padrao": aliquota_padrao_reforma,
                "aliquota_cbs": cbs_resolvida,
                "aliquota_ibs": ibs_resolvida,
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
        """Calcula os tributos atualmente suportados delegando para a estratégia tributária especializada."""
        profile = TaxProfileClassifier.classificar(
            regime=regime,
            faturamento_servicos=faturamento_servicos,
            faturamento_produtos=faturamento_produtos,
            setor_chave=setor_chave
        )
        return TaxCalculationStrategy.calcular_tributos_atuais(
            profile=profile,
            faturamento_servicos=faturamento_servicos,
            faturamento_produtos=faturamento_produtos,
            compras_insumos=compras_insumos,
            aliquota_iss=aliquota_iss,
            aliquota_icms=aliquota_icms,
            aliquota_das=aliquota_das
        )
