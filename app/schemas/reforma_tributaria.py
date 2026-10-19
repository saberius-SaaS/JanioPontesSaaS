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
    aliquota_iss_atual: float = 5.0
    aliquota_icms_atual: float = 18.0
    aliquota_das_atual: float = 10.0
    aliquota_padrao_reforma: Optional[float] = 26.50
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
    regime_apurado: str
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
    aliquota_iss_atual: float = 5.0
    aliquota_icms_media_atual: float = 18.0
    dados_complementares: Optional[Dict[str, Any]] = None


class SalvarSnapshotInput(BaseModel):
    cliente_id: str
    titulo: str = "Diagnóstico Reforma Tributária"
    regime_apurado: str
    cenario_aplicado: str = "BASE"
    dados_entrada_snapshot: Dict[str, Any]
    resultado_consolidado: Dict[str, Any]
    cronograma_transicao: List[Dict[str, Any]]
    memoria_calculo: List[Dict[str, Any]]
    indicadores_credito: Optional[Dict[str, Any]] = None
    decisao_simples: Optional[Dict[str, Any]] = None
    status_aprovacao: str = "RASCUNHO"
    observacoes_internas: Optional[str] = None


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
    aliquota_iss_atual: float = 5.0
    aliquota_icms_media_atual: float = 18.0
