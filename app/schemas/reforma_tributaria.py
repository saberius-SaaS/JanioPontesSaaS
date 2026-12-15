"""
Schemas Pydantic para a Reforma Tributária.
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, model_validator
import uuid


class SimularReformaInput(BaseModel):
    cliente_id: Optional[str] = None
    regime: str = "LUCRO PRESUMIDO"
    setor_chave: Optional[str] = "GERAL"
    cnae: Optional[str] = None
    faturamento_servicos: float = 0.0
    faturamento_produtos: float = 0.0
    compras_insumos_com_credito: float = 0.0
    despesas_folha_salarios: float = 0.0
    percentual_b2b: float = 50.0
    percentual_compras_simples: float = 30.0
    percentual_compras_mei_sem_credito: float = 0.0
    outras_despesas_operacionais: float = 0.0
    total_despesas_balancete: float = 0.0
    aliquota_iss_atual: float = 5.0
    aliquota_icms_atual: float = 18.0
    aliquota_das_atual: float = 10.0
    aliquota_padrao_reforma: Optional[float] = None
    aliquota_cbs: Optional[float] = None
    aliquota_ibs: Optional[float] = None
    cenario: str = "BASE"

    @model_validator(mode="before")
    @classmethod
    def harmonizar_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Normalizar regime
            if "regime_atual" in data and ("regime" not in data or not data["regime"]):
                data["regime"] = data["regime_atual"]
            
            # Se vier receita_bruta_anual unificada e não vier faturamento_servicos/produtos
            if "receita_bruta_anual" in data:
                val = float(data.get("receita_bruta_anual") or 0.0)
                servicos = float(data.get("faturamento_servicos") or 0.0)
                produtos = float(data.get("faturamento_produtos") or 0.0)
                if servicos == 0.0 and produtos == 0.0 and val > 0:
                    data["faturamento_servicos"] = val
            
            if "folha_salarios_anual" in data and "despesas_folha_salarios" not in data:
                data["despesas_folha_salarios"] = float(data.get("folha_salarios_anual") or 0.0)
            
            if "compras_insumos_anual" in data and "compras_insumos_com_credito" not in data:
                data["compras_insumos_com_credito"] = float(data.get("compras_insumos_anual") or 0.0)

            if "percentual_vendas_b2b" in data and "percentual_b2b" not in data:
                data["percentual_b2b"] = float(data.get("percentual_vendas_b2b") or 50.0)

            if "percentual_fornecedores_simples" in data and "percentual_compras_simples" not in data:
                data["percentual_compras_simples"] = float(data.get("percentual_fornecedores_simples") or 0.0)

            if "percentual_fornecedores_mei" in data and "percentual_compras_mei_sem_credito" not in data:
                data["percentual_compras_mei_sem_credito"] = float(data.get("percentual_fornecedores_mei") or 0.0)

            if "aliquota_efetiva_atual" in data:
                aliq = float(data.get("aliquota_efetiva_atual") or 0.0)
                reg_str = str(data.get("regime", "")).upper()
                if "SIMPLES" in reg_str:
                    data.setdefault("aliquota_das_atual", aliq)
                else:
                    data.setdefault("aliquota_iss_atual", aliq)
        return data


class SalvarDossieInput(BaseModel):
    cliente_id: str
    regime_apurado: str = "SIMPLES NACIONAL"
    setor_atuacao: Optional[str] = "GERAL"
    cnae_principal: Optional[str] = None
    competencia_base: Optional[str] = "LTM - Últimos 12 Meses"
    faturamento_anual_total: float = 0.0
    faturamento_servicos: float = 0.0
    faturamento_produtos: float = 0.0
    percentual_b2b: float = 50.0
    percentual_b2c: float = 50.0
    compras_insumos_com_credito: float = 0.0
    despesas_folha_salarios: float = 0.0
    percentual_compras_simples: float = 30.0
    percentual_compras_mei_sem_credito: float = 0.0
    outras_despesas_operacionais: float = 0.0
    total_despesas_balancete: float = 0.0
    aliquota_iss_atual: float = 5.0
    aliquota_icms_media_atual: float = 18.0
    dados_complementares: Optional[Dict[str, Any]] = None

    @model_validator(mode="before")
    @classmethod
    def harmonizar_dossie_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Normalização de regime
            if not data.get("regime_apurado"):
                data["regime_apurado"] = data.get("regime_atual") or data.get("regime") or "SIMPLES NACIONAL"

            # Faturamentos
            if "faturamento_anual" in data and "faturamento_anual_total" not in data:
                val = float(data["faturamento_anual"] or 0)
                data["faturamento_anual_total"] = val
                if "faturamento_servicos" not in data:
                    data["faturamento_servicos"] = val

            # Folha
            if "folha_anual" in data and "despesas_folha_salarios" not in data:
                data["despesas_folha_salarios"] = float(data["folha_anual"] or 0)

            # Insumos
            if "compras_insumos_anual" in data and "compras_insumos_com_credito" not in data:
                data["compras_insumos_com_credito"] = float(data["compras_insumos_anual"] or 0)

            # Alíquotas
            if "aliquota_efetiva_atual" in data and "aliquota_iss_atual" not in data:
                data["aliquota_iss_atual"] = float(data["aliquota_efetiva_atual"] or 0)

            # Percentuais B2B / B2C
            if "percentual_vendas_b2b" in data and "percentual_b2b" not in data:
                b2b = float(data["percentual_vendas_b2b"] or 0)
                data["percentual_b2b"] = b2b
                if "percentual_b2c" not in data:
                    data["percentual_b2c"] = max(0.0, 100.0 - b2b)

            # Fornecedores Simples / MEI
            if "percentual_fornecedores_simples" in data and "percentual_compras_simples" not in data:
                data["percentual_compras_simples"] = float(data["percentual_fornecedores_simples"] or 0)
            if "percentual_fornecedores_mei" in data and "percentual_compras_mei_sem_credito" not in data:
                data["percentual_compras_mei_sem_credito"] = float(data["percentual_fornecedores_mei"] or 0)

            # CNAE e Setor
            if "cnae" in data and "cnae_principal" not in data:
                data["cnae_principal"] = data["cnae"]
            if "setor" in data and "setor_atuacao" not in data:
                data["setor_atuacao"] = data["setor"]

        return data


class SalvarSnapshotInput(BaseModel):
    cliente_id: str
    titulo: str = "Diagnóstico Reforma Tributária"
    regime_apurado: str = "SIMPLES NACIONAL"
    cenario_aplicado: str = "BASE"
    dados_entrada_snapshot: Dict[str, Any] = Field(default_factory=dict)
    resultado_consolidado: Dict[str, Any] = Field(default_factory=dict)
    cronograma_transicao: List[Dict[str, Any]] = Field(default_factory=list)
    memoria_calculo: List[Dict[str, Any]] = Field(default_factory=list)
    indicadores_credito: Optional[Dict[str, Any]] = None
    decisao_simples: Optional[Dict[str, Any]] = None
    status_aprovacao: str = "RASCUNHO"
    observacoes_internas: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def harmonizar_snapshot_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Se vier dados_entrada em vez de dados_entrada_snapshot
            if "dados_entrada" in data and "dados_entrada_snapshot" not in data:
                data["dados_entrada_snapshot"] = data["dados_entrada"]

            # Se vier resultado_apuracao em vez de resultado_consolidado
            res_apuracao = data.get("resultado_apuracao") or {}
            if "resultado_apuracao" in data and "resultado_consolidado" not in data:
                data["resultado_consolidado"] = res_apuracao

            res_cons = data.get("resultado_consolidado") or res_apuracao

            # Se regime_apurado não foi enviado, infere de resultado_consolidado.resumo ou dados_entrada
            if "regime_apurado" not in data or not data["regime_apurado"]:
                reg = res_cons.get("resumo", {}).get("regime") or data.get("dados_entrada_snapshot", {}).get("regime")
                data["regime_apurado"] = reg or "SIMPLES NACIONAL"

            # Se cenario_aplicado não foi enviado
            if "cenario_aplicado" not in data or not data["cenario_aplicado"]:
                cen = res_cons.get("resumo", {}).get("cenario")
                data["cenario_aplicado"] = cen or "BASE"

            # Se cronograma_transicao não foi enviado no nível raiz
            if "cronograma_transicao" not in data or not data["cronograma_transicao"]:
                data["cronograma_transicao"] = res_cons.get("cronograma_transicao") or []

            # Se memoria_calculo não foi enviado ou veio como memorial_auditavel
            if "memoria_calculo" not in data or not data["memoria_calculo"]:
                if "memorial_calculo" in data:
                    mc = data["memorial_calculo"]
                    if isinstance(mc, dict) and "passos" in mc:
                        data["memoria_calculo"] = mc["passos"]
                    elif isinstance(mc, list):
                        data["memoria_calculo"] = mc
                elif "memorial_auditavel" in res_cons and isinstance(res_cons["memorial_auditavel"], dict):
                    data["memoria_calculo"] = res_cons["memorial_auditavel"].get("passos", [])
                elif "memoria_calculo" in res_cons:
                    data["memoria_calculo"] = res_cons["memoria_calculo"]
                else:
                    data["memoria_calculo"] = []
            elif isinstance(data["memoria_calculo"], dict) and "passos" in data["memoria_calculo"]:
                data["memoria_calculo"] = data["memoria_calculo"]["passos"]

            # Indicadores de crédito
            if "indicadores_credito" not in data or not data["indicadores_credito"]:
                data["indicadores_credito"] = res_cons.get("indicadores_credito")

            # Decisão Simples
            if "decisao_simples" not in data or not data["decisao_simples"]:
                data["decisao_simples"] = res_cons.get("decisao_simples")

        return data


class AtualizarParametrosInput(BaseModel):
    aliquota_cbs: float
    aliquota_ibs: float
    aliquota_total_padrao: float
    aliquota_otimista: float
    aliquota_estressada: float
    reducao_saude_educacao: float
    reducao_profissoes_regulamentadas: float


class ConfirmarExtracaoInput(BaseModel):
    competencia_base: str = "LTM - Últimos 12 Meses"
    faturamento_anual_total: float = 0.0
    faturamento_servicos: float = 0.0
    faturamento_produtos: float = 0.0
    percentual_b2b: float = 50.0
    percentual_b2c: float = 50.0
    compras_insumos_com_credito: float = 0.0
    despesas_folha_salarios: float = 0.0
    percentual_compras_simples: float = 30.0
    percentual_compras_mei_sem_credito: float = 0.0
    outras_despesas_operacionais: float = 0.0
    total_despesas_balancete: float = 0.0
    aliquota_iss_atual: float = 5.0
    aliquota_icms_media_atual: float = 18.0
