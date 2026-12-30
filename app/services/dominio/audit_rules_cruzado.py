"""
Regras de Auditoria Cruzada Inter-Módulos (Fiscal x Contábil x Folha x SaaS).
"""
from decimal import Decimal
from typing import Any, Dict, List

from app.models.dominio import (
    DominioContabilSaldo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.tarefa import Tarefa


def avaliar_regras_cruzadas(
    resumos_fiscais: List[DominioFiscalResumoTributario],
    saldos_contabeis: List[DominioContabilSaldo],
    folha_resumos: List[DominioFolhaResumo],
    tarefas_competencia: List[Tarefa],
) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []

    # 1) Receita Bruta Fiscal vs Contábil
    receita_fiscal = sum(
        Decimal(str(r.valor_contabil or 0))
        for r in resumos_fiscais
        if (r.tipo_op or "").upper() in ("SAIDA", "SERVICO", "SERVICO_RETENCAO")
    )
    receita_contabil = sum(
        Decimal(str(s.creditos or 0)) - Decimal(str(s.debitos or 0))
        for s in saldos_contabeis
        if s.grupo_canonico == "RECEITA_BRUTA"
    )

    if saldos_contabeis and resumos_fiscais:
        diff = abs(receita_fiscal - receita_contabil)
        if diff > Decimal("1.00"):
            achados.append(
                {
                    "regra_codigo": "CRUZ_RECEITA_FISCAL_CONTABIL",
                    "severidade": "CRITICO",
                    "impacto_financeiro_estimado": float(round(diff, 2)),
                    "explicacao": {
                        "titulo": "Divergência entre Receita Bruta Fiscal e Contábil",
                        "acao_recomendada": "Conferir integração fiscal -> contábil (notas não contabilizadas ou estornos).",
                    },
                    "evidencias": [
                        {
                            "receita_fiscal": float(receita_fiscal),
                            "receita_contabil": float(receita_contabil),
                            "diferenca": float(diff),
                        }
                    ],
                }
            )

    # 2) Cobertura de Obrigações (Movimento no Domínio sem tarefa no SaaS)
    tem_movimento = bool(resumos_fiscais) or any(f.qtd_ativos > 0 for f in folha_resumos)
    if tem_movimento and not tarefas_competencia:
        achados.append(
            {
                "regra_codigo": "CRUZ_COBERTURA_OBRIGACOES",
                "severidade": "ALTO",
                "impacto_financeiro_estimado": 0.0,
                "explicacao": {
                    "titulo": "Empresa com movimento no Domínio sem tarefas geradas no SaaS",
                    "acao_recomendada": "Verificar cadastro de obrigações/regras da empresa para a competência.",
                },
                "evidencias": [{"qtd_resumos_fiscais": len(resumos_fiscais), "qtd_tarefas_saas": 0}],
            }
        )

    return achados
