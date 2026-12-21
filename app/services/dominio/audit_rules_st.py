"""
Auditoria Preventiva de ICMS-ST por Produto: Saída em ST × Entrada em ST (janela de 6 meses).
"""
from decimal import Decimal
from typing import Any, Dict, List

from app.models.dominio import DominioFiscalProdutoST

CFOPS_SAIDA_ST = ("5403", "5405", "6404")
CSTS_SAIDA_ST = ("060", "60", "500")

CFOPS_ENTRADA_ST = (
    "1401", "1403", "1406", "1407", "1410", "1411",
    "2401", "2403", "2406", "2407", "2410", "2411",
)
CSTS_ENTRADA_ST = ("010", "10", "060", "60", "070", "70", "201", "202", "203", "500")


def competencias_janela_retroativa(competencia: str, meses: int = 6) -> List[str]:
    """Retorna lista de competências MM/AAAA incluindo a atual e os (meses - 1) meses anteriores."""
    partes = (competencia or "").strip().split("/")
    if len(partes) != 2 or not partes[0].isdigit() or not partes[1].isdigit():
        return [competencia]
    mes = int(partes[0])
    ano = int(partes[1])
    if not (1 <= mes <= 12):
        return [competencia]

    resultado: List[str] = []
    for _ in range(max(1, meses)):
        resultado.append(f"{mes:02d}/{ano:04d}")
        mes -= 1
        if mes == 0:
            mes = 12
            ano -= 1
    return resultado


def _saida_em_st(item: DominioFiscalProdutoST) -> bool:
    cfop = (item.cfop or "").strip()
    cst = (item.cst_csosn or "").strip()
    return cfop in CFOPS_SAIDA_ST or cst in CSTS_SAIDA_ST


def _entrada_em_st(item: DominioFiscalProdutoST) -> bool:
    cfop = (item.cfop or "").strip()
    cst = (item.cst_csosn or "").strip()
    return cfop in CFOPS_ENTRADA_ST or cst in CSTS_ENTRADA_ST or Decimal(str(item.valor_icms_st or 0)) > 0


def avaliar_regras_icms_st_produto(
    saidas_competencia: List[DominioFiscalProdutoST],
    entradas_janela: List[DominioFiscalProdutoST],
) -> List[Dict[str, Any]]:
    """
    Valida que todo produto vendido com ICMS-ST na competência teve ao menos uma
    entrada na condição de Substituição Tributária na janela retroativa (6 meses).
    """
    saidas_st = [s for s in saidas_competencia if (s.tipo_op or "").upper() == "SAIDA" and _saida_em_st(s)]
    if not saidas_st:
        if not saidas_competencia and entradas_janela:
            return [
                {
                    "regra_codigo": "PROD_ICMS_ST_BASE_SAIDA_AUSENTE",
                    "severidade": "ATENCAO",
                    "impacto_financeiro_estimado": 0.0,
                    "explicacao": {
                        "titulo": "Auditoria ICMS-ST pendente: nenhuma saída por produto carregada na competência",
                        "acao_recomendada": (
                            "Há histórico de entradas nos últimos 6 meses, mas nenhuma saída por produto foi recebida "
                            "para esta competência (ex.: apenas Carga Entradas ST 6M executada). "
                            "Execute SYNC_COMPETENCIA real para validar as vendas em ST."
                        ),
                    },
                    "evidencias": [
                        {
                            "motivo": "SEM_SAIDAS_PRODUTO_NA_COMPETENCIA",
                            "qtd_entradas_janela_6m": len(entradas_janela),
                        }
                    ],
                }
            ]
        return []

    entradas_por_produto: Dict[str, List[DominioFiscalProdutoST]] = {}
    for ent in entradas_janela:
        if (ent.tipo_op or "").upper() != "ENTRADA":
            continue
        cod = (ent.codigo_produto or "").strip()
        if cod:
            entradas_por_produto.setdefault(cod, []).append(ent)

    divergencias: List[Dict[str, Any]] = []
    valor_saidas_divergentes = Decimal("0.00")

    for s in saidas_st:
        cod = (s.codigo_produto or "").strip()
        if not cod:
            continue
        historico = entradas_por_produto.get(cod, [])
        if any(_entrada_em_st(ent) for ent in historico):
            continue

        val_saida = Decimal(str(s.valor_contabil or 0))
        valor_saidas_divergentes += val_saida
        ultima_ent = historico[-1] if historico else None
        divergencias.append(
            {
                "codigo_produto": cod,
                "descricao_produto": s.descricao_produto,
                "ncm": s.ncm,
                "cfop": s.cfop,
                "cst": s.cst_csosn,
                "qtd_docs": int(s.qtd_docs or 0),
                "quantidade_saida": float(s.quantidade or 0),
                "valor_contabil_saida": float(val_saida),
                "motivo": "ENTRADA_TRIBUTADA_NORMAL" if historico else "SEM_HISTORICO_ENTRADA_6M",
                "ultima_entrada_cfop": ultima_ent.cfop if ultima_ent else None,
                "ultima_entrada_cst": ultima_ent.cst_csosn if ultima_ent else None,
                "ultima_entrada_competencia": ultima_ent.competencia if ultima_ent else None,
            }
        )

    if not divergencias:
        return []

    impacto_estimado = round(float(valor_saidas_divergentes * Decimal("0.18")), 2)
    return [
        {
            "regra_codigo": "PROD_ICMS_ST_SEM_ENTRADA_ST",
            "severidade": "CRITICO",
            "impacto_financeiro_estimado": impacto_estimado,
            "explicacao": {
                "titulo": "Produto vendido com ICMS-ST sem entrada em Substituição Tributária (6 meses)",
                "acao_recomendada": (
                    "Conferir as notas de entrada dos últimos 6 meses para os produtos listados "
                    "(ou executar Carga de Entradas ST 6M) e corrigir CST/CSOSN/CFOP da venda."
                ),
            },
            "evidencias": divergencias[:50],
        }
    ]
