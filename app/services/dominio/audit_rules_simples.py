"""
Regras de Auditoria Preventiva — Simples Nacional (Marco 3).
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.models.dominio import DominioFiscalResumoTributario

NCM_MONOFASICOS_PREFIXOS = (
    "2201", "2202", "2203",  # Bebidas frias
    "2710",                  # Combustíveis
    "3003", "3004",          # Farmácia
    "3303", "3304", "3305",  # Perfumaria
    "4011", "8708",          # Pneus e autopeças
)
CFOPS_ICMS_ST = ("5403", "5405", "6404")


def avaliar_regras_simples(
    resumos: List[DominioFiscalResumoTributario],
    *,
    folha_12m: Optional[Decimal] = None,
    rbt12: Optional[Decimal] = None,
) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []

    monof_docs = []
    monof_valor = Decimal("0.00")
    st_docs = []
    st_valor = Decimal("0.00")

    for r in resumos:
        if (r.tipo_op or "").upper() != "SAIDA":
            continue
        ncm = (r.ncm or "").strip()
        cfop = (r.cfop or "").strip()
        cst = (r.cst_csosn or "").strip()

        if ncm.startswith(NCM_MONOFASICOS_PREFIXOS) and (
            float(r.valor_pis or 0) > 0 or float(r.valor_cofins or 0) > 0 or cst not in ("04", "06")
        ):
            pis_cof = Decimal(str(r.valor_pis or 0)) + Decimal(str(r.valor_cofins or 0))
            if pis_cof > 0:
                monof_valor += pis_cof
                monof_docs.append({"cfop": cfop, "ncm": ncm, "valor_contabil": float(r.valor_contabil or 0)})

        if (cfop in CFOPS_ICMS_ST or cst == "500") and float(r.valor_icms or 0) > 0:
            st_valor += Decimal(str(r.valor_icms or 0))
            st_docs.append({"cfop": cfop, "cst": cst, "valor_icms": float(r.valor_icms or 0)})

    if monof_docs:
        achados.append(
            {
                "regra_codigo": "SN_MONOFASICO_SEM_SEGREGACAO",
                "severidade": "CRITICO",
                "impacto_financeiro_estimado": float(monof_valor),
                "explicacao": {
                    "titulo": "PIS/COFINS Monofásico sem segregação no Simples Nacional",
                    "acao_recomendada": "Segregar receitas de NCMs monofásicos no PGDAS-D para evitar bitributação.",
                },
                "evidencias": monof_docs[:20],
            }
        )

    if st_docs:
        achados.append(
            {
                "regra_codigo": "SN_ICMS_ST_SEM_SEGREGACAO",
                "severidade": "CRITICO",
                "impacto_financeiro_estimado": float(st_valor),
                "explicacao": {
                    "titulo": "ICMS-ST apurado sem segregação no DAS",
                    "acao_recomendada": "Conferir CFOPs 5405/5403/6404 ou CSOSN 500 marcados com destaque indevido de ICMS.",
                },
                "evidencias": st_docs[:20],
            }
        )

    if folha_12m is not None and rbt12 and rbt12 > 0:
        fator_r = folha_12m / rbt12
        if Decimal("0.25") <= fator_r < Decimal("0.29"):
            achados.append(
                {
                    "regra_codigo": "SN_FATOR_R_ALERTA",
                    "severidade": "ALTO",
                    "impacto_financeiro_estimado": float((rbt12 * Decimal("0.095")) / Decimal("12")),
                    "explicacao": {
                        "titulo": f"Fator R na faixa crítica ({float(fator_r * 100):.2f}%)",
                        "acao_recomendada": "Avaliar pró-labore/folha antes do fechamento para assegurar Anexo III (28%).",
                    },
                    "evidencias": [{"fator_r_pct": round(float(fator_r * 100), 2)}],
                }
            )

    return achados
