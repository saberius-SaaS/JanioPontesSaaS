"""
Serviço de Prévia Validada — EFD-Contribuições / SPED Fiscal / Contábil (Fase D).
Cruza Receita Fiscal × Contábil, identifica créditos vedados de PIS/COFINS,
saldos invertidos em Caixa/Bancos e contas transitórias não zeradas.
"""
from decimal import Decimal
import unicodedata
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dominio import (
    DominioContabilSaldo,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
)

CFOPS_VEDADOS_CREDITO = ("1556", "2556", "1551", "2551", "1407", "2407")
CSTS_CREDITO_PIS_COFINS = ("50", "51", "52", "53", "54", "55", "56")
TOLERANCIA_RECEITA = Decimal("1.00")


def _normalizar_texto(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)
    )
    return sem_acento.upper()


def _normalizar_competencias(competencia: str) -> List[str]:
    raw = (competencia or "").strip()
    if "-" in raw and len(raw) == 7:
        ano, mes = raw.split("-", 1)
        return [f"{ano}-{mes}", f"{mes}/{ano}"]
    if "/" in raw and len(raw) == 7:
        mes, ano = raw.split("/", 1)
        return [f"{ano}-{mes}", f"{mes}/{ano}"]
    return [raw]


def _buscar_vinculo(db: Session, tenant_id: UUID, cliente_id: UUID) -> Optional[DominioEmpresaVinculo]:
    stmt = select(DominioEmpresaVinculo).where(
        DominioEmpresaVinculo.tenant_id == tenant_id,
        DominioEmpresaVinculo.cliente_id == cliente_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def _is_receita_fiscal_row(resumo: DominioFiscalResumoTributario) -> bool:
    tipo = (resumo.tipo_op or "").upper()
    if tipo in ("SAIDA", "SERVICO"):
        return True
    if tipo == "SERVICO_RETENCAO":
        # Na Q11 (efservicos), cfop armazena o CFPS; serviços tomados (prefixos 1/2/3)
        # não compõem a Receita Fiscal (evita inflar faturamento em hospitais/tomadores).
        cfps = (resumo.cfop or "").strip()
        if cfps and cfps[0] in ("1", "2", "3"):
            return False
        return True
    return False


def _is_receita_bruta_contabil(saldo: DominioContabilSaldo) -> bool:
    """Identifica contas de Receita Bruta ignorando custos (4.*), deduções (3.1.2/(-)) e financeiras/não operacionais."""
    if (saldo.grupo_canonico or "").upper() != "RECEITA_BRUTA":
        return False
    clas = (getattr(saldo, "classificacao", None) or "").strip()
    clas_digits = clas.replace(".", "")
    nome = (getattr(saldo, "nome_conta", None) or "").upper().lstrip()
    if nome.startswith("(-)"):
        return False
    if clas_digits and clas_digits.startswith(("4", "312", "313", "32")):
        return False
    if any(k in nome for k in ("NAO OPERACIONA", "NÃO OPERACIONA", "DESCONTO FINANCEIR", "JUROS ")):
        return False
    return True


def montar_previa_sped(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
) -> Dict[str, Any]:
    """Monta a prévia validada de EFD-Contribuições / SPED Fiscal / Contábil."""
    vinculo = _buscar_vinculo(db, tenant_id, cliente_id)
    comps = _normalizar_competencias(competencia)
    comp_canon = comps[0]
    regime = ((vinculo.regime_dominio if vinculo else None) or "").upper()

    resumos: List[DominioFiscalResumoTributario] = []
    saldos: List[DominioContabilSaldo] = []

    if vinculo is not None:
        codi_emp = vinculo.codi_emp
        resumos = list(
            db.execute(
                select(DominioFiscalResumoTributario).where(
                    DominioFiscalResumoTributario.tenant_id == tenant_id,
                    DominioFiscalResumoTributario.codi_emp == codi_emp,
                    DominioFiscalResumoTributario.competencia.in_(comps),
                )
            ).scalars().all()
        )
        saldos = list(
            db.execute(
                select(DominioContabilSaldo).where(
                    DominioContabilSaldo.tenant_id == tenant_id,
                    DominioContabilSaldo.codi_emp == codi_emp,
                    DominioContabilSaldo.competencia.in_(comps),
                )
            ).scalars().all()
        )

    receita_fiscal = sum(
        (
            Decimal(str(r.valor_contabil or 0))
            for r in resumos
            if _is_receita_fiscal_row(r)
        ),
        Decimal("0.00"),
    )
    receita_contabil = sum(
        (
            Decimal(str(s.creditos or 0)) - Decimal(str(s.debitos or 0))
            for s in saldos
            if _is_receita_bruta_contabil(s)
        ),
        Decimal("0.00"),
    )
    diferenca_receita = (
        abs(receita_fiscal - receita_contabil)
        if (receita_fiscal > 0 and receita_contabil > 0)
        else Decimal("0.00")
    )

    creditos_vedados_pc = Decimal("0.00")
    if "PRESUMIDO" in regime or "REAL" in regime:
        for r in resumos:
            if (r.tipo_op or "").upper() != "ENTRADA":
                continue
            cst = (r.cst_csosn or "").strip()
            cfop = (r.cfop or "").strip()
            pc_val = Decimal(str(r.valor_pis or 0)) + Decimal(str(r.valor_cofins or 0))
            if pc_val <= 0:
                continue
            vedado_presumido = "PRESUMIDO" in regime and (cst in CSTS_CREDITO_PIS_COFINS or pc_val > 0)
            vedado_real = "REAL" in regime and cfop in CFOPS_VEDADOS_CREDITO
            if vedado_presumido or vedado_real:
                creditos_vedados_pc += pc_val

    caixas_neg = [
        s for s in saldos
        if s.grupo_canonico == "CAIXA_EQUIVALENTES" and Decimal(str(s.saldo_atual or 0)) < 0
    ]
    saldos_invertidos_valor = sum((abs(Decimal(str(s.saldo_atual or 0))) for s in caixas_neg), Decimal("0.00"))

    transitorias = [
        s for s in saldos
        if any(k in _normalizar_texto(s.nome_conta or "") for k in ("TRANSITORIA", "PENDENTE"))
        and abs(Decimal(str(s.saldo_atual or 0))) > Decimal("0.01")
    ]
    transitorias_valor = sum((abs(Decimal(str(s.saldo_atual or 0))) for s in transitorias), Decimal("0.00"))

    divergencias: List[Dict[str, Any]] = []
    if receita_fiscal > 0 and receita_contabil > 0 and diferenca_receita > TOLERANCIA_RECEITA:
        divergencias.append(
            {
                "codigo": "SPED_RECEITA_DIVERGENTE",
                "severidade": "CRITICO",
                "o_que_aconteceu": "A Receita Fiscal (notas de saída) diverge da Receita registrada na Contabilidade.",
                "impacto_rs": round(float(diferenca_receita), 2),
                "o_que_fazer": "Conciliar lançamentos de receita, devoluções e cancelamentos antes de transmitir EFD-Contribuições/ECD.",
            }
        )
    elif (receita_fiscal > 0) != (receita_contabil > 0):
        lado_ausente = "Receita Contábil" if receita_fiscal > 0 else "Receita Fiscal (notas de saída)"
        divergencias.append(
            {
                "codigo": "SPED_RECEITA_PARCIAL",
                "severidade": "ALTO",
                "o_que_aconteceu": f"Conciliação incompleta: apenas um lado possui valor; {lado_ausente} está zerada na competência.",
                "impacto_rs": round(float(abs(receita_fiscal - receita_contabil)), 2),
                "o_que_fazer": "Confirmar a escrituração e sincronização do lado ausente no Domínio antes de transmitir EFD-Contribuições/ECD.",
            }
        )
    elif (resumos or saldos) and receita_fiscal == 0 and receita_contabil == 0:
        divergencias.append(
            {
                "codigo": "SPED_SEM_BASE_CONCILIACAO",
                "severidade": "MEDIO",
                "o_que_aconteceu": "Não foram encontrados valores de Receita Fiscal (saídas) nem de Receita Contábil na competência para conciliar.",
                "impacto_rs": 0.0,
                "o_que_fazer": "Verificar se as notas de saída/serviços e os lançamentos contábeis do mês já foram fechados e sincronizados no Domínio.",
            }
        )
    if creditos_vedados_pc > 0:
        divergencias.append(
            {
                "codigo": "EFD_CONTRIB_CREDITO_VEDADO",
                "severidade": "CRITICO",
                "o_que_aconteceu": "Foram detectados créditos de PIS/COFINS vedados em entradas compatíveis com uso/consumo ou regime.",
                "impacto_rs": round(float(creditos_vedados_pc), 2),
                "o_que_fazer": "Estornar os créditos de PIS/COFINS incompatíveis no Domínio antes da EFD-Contribuições.",
            }
        )
    if caixas_neg:
        divergencias.append(
            {
                "codigo": "ECD_CAIXA_CREDOR",
                "severidade": "CRITICO",
                "o_que_aconteceu": f"{len(caixas_neg)} conta(s) de Caixa/Bancos apresentam saldo credor (invertido).",
                "impacto_rs": round(float(saldos_invertidos_valor), 2),
                "o_que_fazer": "Regularizar suprimentos, pagamentos não contabilizados ou conciliação bancária.",
            }
        )
    if transitorias:
        divergencias.append(
            {
                "codigo": "ECD_TRANSITORIA_NAO_ZERADA",
                "severidade": "MEDIO",
                "o_que_aconteceu": f"{len(transitorias)} conta(s) transitória(s)/pendente(s) não foram zeradas na competência.",
                "impacto_rs": round(float(transitorias_valor), 2),
                "o_que_fazer": "Classificar os lançamentos pendentes antes do fechamento contábil mensal.",
            }
        )

    possui_dados = bool(resumos or saldos)
    status_previa = "PENDENCIA" if divergencias else ("PRONTO" if possui_dados else "SEM_DADOS")

    return {
        "declaracao": "EFD-Contribuições / SPED / Contábil",
        "cliente_id": str(cliente_id),
        "codi_emp": vinculo.codi_emp if vinculo else None,
        "competencia": comp_canon,
        "status": status_previa,
        "possui_dados": possui_dados,
        "memoria": {
            "receita_fiscal": round(float(receita_fiscal), 2),
            "receita_contabil": round(float(receita_contabil), 2),
            "diferenca_receita": round(float(diferenca_receita), 2),
            "creditos_vedados_pc": round(float(creditos_vedados_pc), 2),
            "saldos_invertidos_qtd": len(caixas_neg),
            "saldos_invertidos_valor": round(float(saldos_invertidos_valor), 2),
            "transitorias_qtd": len(transitorias),
            "transitorias_valor": round(float(transitorias_valor), 2),
        },
        "divergencias": divergencias,
    }
