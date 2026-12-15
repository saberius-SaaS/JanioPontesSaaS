"""
Regras de Auditoria Preventiva — Lucro Presumido e Lucro Real (Marco 3).
"""
from decimal import Decimal
from typing import Any, Dict, List

from app.models.dominio import DominioFiscalResumoTributario

CFOPS_VENDA_TRIBUTADA = ("5101", "5102", "6101", "6102")
CSTS_ISENCAO_OU_NAO_TRIB = ("40", "41", "50")


def avaliar_regras_lucro(resumos: List[DominioFiscalResumoTributario]) -> List[Dict[str, Any]]:
    achados: List[Dict[str, Any]] = []
    incoerencias = []
    impacto = Decimal("0.00")

    for r in resumos:
        if (r.tipo_op or "").upper() != "SAIDA":
            continue
        cfop = (r.cfop or "").strip()
        cst = (r.cst_csosn or "").strip()

        if cfop in CFOPS_VENDA_TRIBUTADA and cst in CSTS_ISENCAO_OU_NAO_TRIB:
            val = Decimal(str(r.valor_contabil or 0))
            impacto += val * Decimal("0.18")
            incoerencias.append(
                {
                    "cfop": cfop,
                    "cst": cst,
                    "ncm": r.ncm,
                    "qtd_docs": int(r.qtd_docs or 0),
                    "valor_contabil": float(val),
                }
            )

    if incoerencias:
        achados.append(
            {
                "regra_codigo": "LP_LR_CFOP_CST_INCOERENTE",
                "severidade": "CRITICO",
                "impacto_financeiro_estimado": float(round(impacto, 2)),
                "explicacao": {
                    "titulo": "Incoerência entre CFOP de venda tributada e CST de isenção/não-tributada",
                    "acao_recomendada": "Validar parametrização fiscal do produto/CFOP antes da apuração e EFD.",
                },
                "evidencias": incoerencias[:20],
            }
        )
    return achados
