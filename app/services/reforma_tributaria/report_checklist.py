"""
Catálogo e Regras de Checklist de Relatórios Fiscais/Contábeis por Regime.
Mapeia os relatórios necessários dos sistemas Domínio, Jettax e A10
para alimentação e apuração do Dossiê da Reforma Tributária (EC 132/2023).
"""
from typing import List, Dict, Any, Optional


CATALOGO_RELATORIOS = {
    "DOMINIO_FOLHA": {
        "id": "DOMINIO_FOLHA",
        "sistema": "Domínio Sistemas",
        "codigo_sistema": "DOMINIO",
        "titulo": "Resumo da Folha de Pagamento e Encargos",
        "descricao": "Total anual de salários, pró-labore, FGTS e encargos sociais. Essencial para avaliar o impacto da folha (custo sem direito a crédito na CBS/IBS) e termômetro folha/insumos.",
        "caminho_exportacao": "Domínio Folha > Relatórios > Mensais > Resumo da Folha (Acumulado 12 meses)",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["despesas_folha_salarios"]
    },
    "DOMINIO_DRE": {
        "id": "DOMINIO_DRE",
        "sistema": "Domínio Sistemas",
        "codigo_sistema": "DOMINIO",
        "titulo": "Demonstração do Resultado do Exercício (DRE Analítica)",
        "descricao": "DRE detalhada contendo receitas brutas, deduções, custos e despesas operacionais para apuração de insumos e margem.",
        "caminho_exportacao": "Domínio Contábil > Relatórios > Demonstrativos > DRE Analítica",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["faturamento_anual_total", "faturamento_servicos", "faturamento_produtos", "compras_insumos_com_credito"]
    },
    "DOMINIO_BALANCETE": {
        "id": "DOMINIO_BALANCETE",
        "sistema": "Domínio Sistemas",
        "codigo_sistema": "DOMINIO",
        "titulo": "Balancete de Verificação Analítico Completo (inclui DRE)",
        "descricao": "Balancete contábil analítico completo contendo receitas operacionais brutas, custos de aquisição/insumos com créditos de IBS/CBS, despesas operacionais e folha de salários com encargos (dispensa DRE e folha avulsas).",
        "caminho_exportacao": "Domínio Contábil > Relatórios > Balancetes > Balancete Analítico",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["compras_insumos_com_credito", "faturamento_anual_total", "despesas_folha_salarios"]
    },
    "DOMINIO_SERVICOS": {
        "id": "DOMINIO_SERVICOS",
        "sistema": "Domínio Sistemas",
        "codigo_sistema": "DOMINIO",
        "titulo": "Relatório de Serviços Prestados (Domínio)",
        "descricao": "Relatório analítico de serviços emitidos discriminando notas fiscais, tomadores por CNPJ/CPF e valor contábil. Determina o percentual de serviços prestados para PJ (% B2B) vs PF (% B2C).",
        "caminho_exportacao": "Domínio Escrita Fiscal > Relatórios > Acompanhamentos > Serviços Prestados",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["faturamento_servicos", "percentual_b2b", "percentual_b2c"],
        "equivalentes": ["FATURAMENTO_DESTINATARIOS", "A10_FATURAMENTO"]
    },
    "A10_FATURAMENTO": {
        "id": "A10_FATURAMENTO",
        "sistema": "A10",
        "codigo_sistema": "A10",
        "titulo": "Relatório de Vendas e Faturamento por Destinatário",
        "descricao": "Demonstrativo detalhado de faturamento com segregação entre operações B2B (empresas/CNPJ) e B2C (consumidor final/CPF), além de serviços vs mercadorias.",
        "caminho_exportacao": "A10 > Vendas / Faturamento > Relatório Analítico de Vendas por Período",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["faturamento_servicos", "faturamento_produtos", "percentual_b2b", "percentual_b2c"]
    },
    "JETTAX_ENTRADAS": {
        "id": "JETTAX_ENTRADAS",
        "sistema": "Jettax",
        "codigo_sistema": "JETTAX",
        "titulo": "Relatório Analítico de Entradas / Compras por CFOP e Fornecedor",
        "descricao": "Mapa analítico das notas fiscais de entrada, segregando aquisições de insumos com crédito e identificando compras de fornecedores optantes pelo Simples Nacional.",
        "caminho_exportacao": "Jettax > Módulo Fiscal > Relatórios > Entradas Analíticas por CFOP/CST",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["compras_insumos_com_credito", "percentual_compras_simples"]
    },
    "JETTAX_APURACAO": {
        "id": "JETTAX_APURACAO",
        "sistema": "Jettax",
        "codigo_sistema": "JETTAX",
        "titulo": "Mapa Consolidado de Apuração Fiscal (PIS, COFINS, ICMS e ISS)",
        "descricao": "Resumo das apurações de impostos sobre o consumo no modelo atual para comparação direta com a carga IBS/CBS futura.",
        "caminho_exportacao": "Jettax > Módulo Fiscal > Apuração de Tributos > Resumo Anual de Apuração",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["aliquota_iss_atual", "aliquota_icms_media_atual"]
    },
    "PGDAS_EXTRATO": {
        "id": "PGDAS_EXTRATO",
        "sistema": "Domínio / Receita Federal",
        "codigo_sistema": "DOMINIO",
        "titulo": "Extrato PGDAS-D Acumulado (Últimos 12 Meses)",
        "descricao": "Extrato de apuração do Simples Nacional por anexo (I, II, III, IV, V), com segregação de receitas e alíquotas efetivas de ICMS e ISS.",
        "caminho_exportacao": "Domínio Fiscal > Relatórios > Simples Nacional > Extrato PGDAS-D",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["faturamento_servicos", "faturamento_produtos", "aliquota_iss_atual", "aliquota_icms_media_atual"]
    },
    "FATURAMENTO_DESTINATARIOS": {
        "id": "FATURAMENTO_DESTINATARIOS",
        "sistema": "Domínio Sistemas",
        "codigo_sistema": "DOMINIO",
        "titulo": "Relatório de Serviços Prestados (Domínio)",
        "descricao": "Demonstrativo detalhado discriminando tomadores por CNPJ (PJ) e CPF (PF). Essencial para determinar o volume de vendas para empresas e simular a decisão do Simples Tradicional vs Simples Misto.",
        "caminho_exportacao": "Domínio Escrita Fiscal > Relatórios > Acompanhamentos > Serviços Prestados",
        "formatos_aceitos": [".pdf", ".xlsx", ".csv"],
        "campos_alimentados": ["faturamento_servicos", "percentual_b2b", "percentual_b2c"],
        "equivalentes": ["DOMINIO_SERVICOS", "A10_FATURAMENTO"]
    }
}


class ReportChecklistService:
    """Gerenciador de checklists dinâmicos por regime tributário e perfil do cliente."""

    @classmethod
    def normalizar_regime(cls, regime: Optional[str]) -> str:
        """Normaliza strings de regimes tributários."""
        if not regime:
            return "SIMPLES NACIONAL"
        r = regime.strip().upper()
        if "REAL" in r:
            return "LUCRO REAL"
        if "PRESUMIDO" in r:
            return "LUCRO PRESUMIDO"
        if "MEI" in r:
            return "MEI"
        return "SIMPLES NACIONAL"

    @classmethod
    def obter_checklist(
        cls,
        regime: Optional[str],
        setor_chave: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Retorna a lista adaptativa de relatórios necessários conforme o regime tributário.
        Cada item contém a chave 'obrigatorio' (bool) indicando se é indispensável.
        """
        regime_norm = cls.normalizar_regime(regime)
        checklist: List[Dict[str, Any]] = []

        if regime_norm == "SIMPLES NACIONAL" or regime_norm == "MEI":
            # Simples Nacional: Somente PGDAS, Balancete Analítico e Serviços Prestados (Domínio)
            checklist = [
                {**CATALOGO_RELATORIOS["PGDAS_EXTRATO"], "obrigatorio": True, "ordem": 1, "motivo_recomendado": "Essencial: captura receita bruta acumulada e alíquota efetiva apurada na guia DAS."},
                {**CATALOGO_RELATORIOS["DOMINIO_BALANCETE"], "obrigatorio": True, "ordem": 2, "motivo_recomendado": "Essencial: captura custos, insumos dedutíveis, despesas operacionais e folha de pagamento."},
                {**CATALOGO_RELATORIOS["DOMINIO_SERVICOS"], "obrigatorio": True, "ordem": 3, "equivalentes": ["FATURAMENTO_DESTINATARIOS", "A10_FATURAMENTO"], "motivo_recomendado": "Essencial: audita nota por nota o percentual de clientes PJ (B2B) vs PF (B2C) para a decisão Simples Tradicional vs Misto."},
            ]

        elif regime_norm == "LUCRO PRESUMIDO":
            # Lucro Presumido: Somente Balancete Analítico Completo (inclui DRE) e Serviços Prestados (Domínio)
            checklist = [
                {**CATALOGO_RELATORIOS["DOMINIO_BALANCETE"], "obrigatorio": True, "ordem": 1, "motivo_recomendado": "Essencial: balancete analítico completo contendo receitas brutas, insumos/custos dedutíveis e folha de salários com encargos (inclui DRE)."},
                {**CATALOGO_RELATORIOS["DOMINIO_SERVICOS"], "obrigatorio": True, "ordem": 2, "equivalentes": ["FATURAMENTO_DESTINATARIOS", "A10_FATURAMENTO"], "motivo_recomendado": "Essencial: determina nota a nota o percentual de serviços prestados para PJ (% B2B) vs PF (% B2C)."},
            ]

        else:  # LUCRO REAL
            # Lucro Real: Somente Balancete Analítico Completo (inclui DRE) e Serviços Prestados (Domínio)
            checklist = [
                {**CATALOGO_RELATORIOS["DOMINIO_BALANCETE"], "obrigatorio": True, "ordem": 1, "motivo_recomendado": "Essencial: balancete analítico completo contendo receitas, custos/insumos geradores de créditos de CBS/IBS e despesas com folha e encargos (inclui DRE)."},
                {**CATALOGO_RELATORIOS["DOMINIO_SERVICOS"], "obrigatorio": True, "ordem": 2, "equivalentes": ["FATURAMENTO_DESTINATARIOS", "A10_FATURAMENTO"], "motivo_recomendado": "Essencial: determina nota a nota o percentual de serviços prestados para PJ (% B2B) vs PF (% B2C)."},
            ]

        return sorted(checklist, key=lambda x: x.get("ordem", 99))

    @classmethod
    def validar_status_envio(
        cls,
        checklist: List[Dict[str, Any]],
        relatorios_enviados: Optional[List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """
        Cruza o checklist com a lista de relatórios já enviados e identifica:
        - Relatórios enviados e seus metadados;
        - Relatórios obrigatórios faltantes;
        - Percentual de conclusão do checklist.
        """
        enviados = relatorios_enviados or []
        tipos_enviados = {r.get("tipo_relatorio") for r in enviados if r.get("tipo_relatorio")}

        checklist_status = []
        obrigatorios_faltantes = []

        for item in checklist:
            item_copy = dict(item)
            equivalentes = item.get("equivalentes") or []
            todos_ids = [item["id"]] + equivalentes

            is_enviado = any(tid in tipos_enviados for tid in todos_ids)
            item_copy["enviado"] = is_enviado
            if is_enviado:
                rel_info = next((r for r in enviados if r.get("tipo_relatorio") in todos_ids), {})
                item_copy["arquivo_nome"] = rel_info.get("nome_arquivo")
                item_copy["enviado_em"] = rel_info.get("enviado_em")
                item_copy["periodo_detectado"] = rel_info.get("periodo_detectado")
            else:
                if item["obrigatorio"]:
                    obrigatorios_faltantes.append(item["titulo"])

            checklist_status.append(item_copy)

        total_obrigatorios = sum(1 for item in checklist if item["obrigatorio"])
        total_obrigatorios_enviados = sum(1 for item in checklist_status if item["obrigatorio"] and item["enviado"])

        percentual = round((total_obrigatorios_enviados / total_obrigatorios * 100), 1) if total_obrigatorios > 0 else 100.0

        return {
            "checklist": checklist_status,
            "total_obrigatorios": total_obrigatorios,
            "total_obrigatorios_enviados": total_obrigatorios_enviados,
            "obrigatorios_faltantes": obrigatorios_faltantes,
            "checklist_completo": len(obrigatorios_faltantes) == 0,
            "percentual_conclusao": percentual
        }
