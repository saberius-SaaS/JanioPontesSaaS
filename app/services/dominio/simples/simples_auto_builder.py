"""
Construtor automático de prévia do PGDAS-D a partir dos dados já ingeridos do Domínio.
Consolida receita mensal, RBT12, folha 12m e eventual DAS apurado no Domínio
para alimentar o motor LC 123/2006 (`processar_calculo_simples`).
"""
from decimal import Decimal
from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
    DominioFolhaResumo,
)
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesReceitaAnexoItem,
)
from app.services.dominio.simples.simples_orchestrator import processar_calculo_simples


def _normalizar_competencia_iso(competencia: str) -> str:
    raw = (competencia or "").strip()
    if "/" in raw and len(raw) == 7:
        mes, ano = raw.split("/", 1)
        return f"{ano}-{mes}"
    return raw


def _variantes_competencia(comp_iso: str) -> List[str]:
    if "-" in comp_iso and len(comp_iso) == 7:
        ano, mes = comp_iso.split("-", 1)
        return [f"{ano}-{mes}", f"{mes}/{ano}"]
    return [comp_iso]


def _ultimos_12_meses_iso(comp_iso: str) -> List[str]:
    """Retorna os 12 meses imediatamente anteriores à competência YYYY-MM."""
    ano, mes = map(int, comp_iso.split("-"))
    meses: List[str] = []
    for _ in range(12):
        mes -= 1
        if mes == 0:
            mes = 12
            ano -= 1
        meses.append(f"{ano:04d}-{mes:02d}")
    return meses


def _variantes_lista(comps_iso: List[str]) -> List[str]:
    todas: List[str] = []
    for c in comps_iso:
        todas.extend(_variantes_competencia(c))
    return todas


def _classificar_anexo_operacao(tipo_op: str, cfop: Optional[str]) -> Tuple[str, bool]:
    """Classificação inicial segura: SERVICO -> III (sujeito Fator R); demais -> I (Comércio)."""
    op = (tipo_op or "").upper()
    if op in ("SERVICO", "SERVICO_RETENCAO"):
        return "III", True
    cfop_str = (cfop or "").strip()
    if cfop_str.startswith(("5101", "6101", "5102", "6102", "5405", "6405")):
        return "I", False
    return "I", False


def montar_input_simples_do_dominio(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
) -> SimplesCalculoInput:
    """Monta SimplesCalculoInput a partir dos resumos fiscais e de folha do Domínio."""
    comp_iso = _normalizar_competencia_iso(competencia)
    comp_vars = _variantes_competencia(comp_iso)
    ultimos_12 = _ultimos_12_meses_iso(comp_iso)
    ultimos_12_vars = _variantes_lista(ultimos_12)

    vinculo = db.execute(
        select(DominioEmpresaVinculo).where(
            DominioEmpresaVinculo.tenant_id == tenant_id,
            DominioEmpresaVinculo.cliente_id == cliente_id,
        )
    ).scalar_one_or_none()

    apuracao_existente = db.execute(
        select(ApuracaoSimplesNacional).where(
            ApuracaoSimplesNacional.tenant_id == tenant_id,
            ApuracaoSimplesNacional.cliente_id == cliente_id,
            ApuracaoSimplesNacional.competencia == comp_iso,
        )
    ).scalar_one_or_none()

    # Preserva receita mensal e segregações oficiais vindas de Q14 (efsdoimp_simples_nacional).
    itens_receita: List[SimplesReceitaAnexoItem] = []
    if apuracao_existente is not None and Decimal(str(apuracao_existente.receita_bruta_mes or 0)) > 0:
        mem = apuracao_existente.memoria_calculo_json
        mem_itens = mem if isinstance(mem, list) else (mem.get("itens") if isinstance(mem, dict) else None)
        if isinstance(mem_itens, list) and mem_itens:
            for item in mem_itens:
                if not isinstance(item, dict):
                    continue
                val = Decimal(str(item.get("receita_mes") or 0))
                if val <= 0:
                    continue
                is_q14_segregada = item.get("origem_calculo") == "DOMINIO_Q14_SEGREGADA"
                aliq_dom = (
                    Decimal(str(item.get("aliquota_efetiva")))
                    if is_q14_segregada and item.get("aliquota_efetiva") is not None
                    else None
                )
                das_item_dom = (
                    Decimal(str(item.get("das_item")))
                    if is_q14_segregada and item.get("das_item") is not None
                    else None
                )
                itens_receita.append(
                    SimplesReceitaAnexoItem(
                        anexo=str(item.get("anexo") or item.get("anexo_original") or apuracao_existente.anexo_principal or "I"),
                        receita_mes=val.quantize(Decimal("0.01")),
                        sujeita_fator_r=bool(item.get("sujeita_fator_r", False)),
                        secao=item.get("secao"),
                        tabela=item.get("tabela"),
                        tipo_receita=item.get("tipo_receita"),
                        aliquota_efetiva_dominio=aliq_dom,
                        das_dominio_item=das_item_dom,
                    )
                )
        if not itens_receita:
            anexo_oficial = str(apuracao_existente.anexo_principal or "I")
            itens_receita = [
                SimplesReceitaAnexoItem(
                    anexo=anexo_oficial,
                    receita_mes=Decimal(str(apuracao_existente.receita_bruta_mes)).quantize(Decimal("0.01")),
                    sujeita_fator_r=(anexo_oficial in ("III", "V")),
                )
            ]

    if not itens_receita:
        resumos_mes = list(
            db.execute(
                select(DominioFiscalResumoTributario).where(
                    DominioFiscalResumoTributario.tenant_id == tenant_id,
                    DominioFiscalResumoTributario.cliente_id == cliente_id,
                    DominioFiscalResumoTributario.competencia.in_(comp_vars),
                )
            ).scalars().all()
        )

        por_anexo: dict[Tuple[str, bool], Decimal] = {}
        for r in resumos_mes:
            if (r.tipo_op or "").upper() not in ("SAIDA", "SERVICO", "SERVICO_RETENCAO"):
                continue
            valor = Decimal(str(r.valor_contabil or 0))
            if valor <= 0:
                continue
            chave = _classificar_anexo_operacao(r.tipo_op, r.cfop)
            por_anexo[chave] = por_anexo.get(chave, Decimal("0.00")) + valor

        itens_receita = [
            SimplesReceitaAnexoItem(
                anexo=anexo,
                receita_mes=valor.quantize(Decimal("0.01")),
                sujeita_fator_r=sujeita_fr,
            )
            for (anexo, sujeita_fr), valor in sorted(por_anexo.items())
        ]

    rbt12_oficial = Decimal(str(apuracao_existente.rbt12 or 0)) if apuracao_existente else Decimal("0.00")
    folha_12m_oficial = Decimal(str(apuracao_existente.folha_12m or 0)) if apuracao_existente else Decimal("0.00")

    resumos_12m = list(
        db.execute(
            select(DominioFiscalResumoTributario).where(
                DominioFiscalResumoTributario.tenant_id == tenant_id,
                DominioFiscalResumoTributario.cliente_id == cliente_id,
                DominioFiscalResumoTributario.competencia.in_(ultimos_12_vars),
            )
        ).scalars().all()
    )
    rbt12_calculado = sum(
        (
            Decimal(str(r.valor_contabil or 0))
            for r in resumos_12m
            if (r.tipo_op or "").upper() in ("SAIDA", "SERVICO", "SERVICO_RETENCAO")
        ),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    rbt12 = rbt12_oficial.quantize(Decimal("0.01")) if rbt12_oficial > 0 else rbt12_calculado

    folhas_12m = list(
        db.execute(
            select(DominioFolhaResumo).where(
                DominioFolhaResumo.tenant_id == tenant_id,
                DominioFolhaResumo.cliente_id == cliente_id,
                DominioFolhaResumo.competencia.in_(ultimos_12_vars),
            )
        ).scalars().all()
    )
    folha_12m_calculada = sum(
        (Decimal(str(f.total_proventos or 0)) for f in folhas_12m),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    folha_12m = folha_12m_oficial.quantize(Decimal("0.01")) if folha_12m_oficial > 0 else folha_12m_calculada

    apuracoes_das = list(
        db.execute(
            select(DominioApuracaoFiscal).where(
                DominioApuracaoFiscal.tenant_id == tenant_id,
                DominioApuracaoFiscal.cliente_id == cliente_id,
                DominioApuracaoFiscal.competencia.in_(comp_vars),
            )
        ).scalars().all()
    )
    das_dominio_soma = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes_das
            if "SIMPLES" in (a.tributo or "").upper() or "DAS" in (a.tributo or "").upper()
        ),
        Decimal("0.00"),
    )
    das_dominio = das_dominio_soma.quantize(Decimal("0.01")) if das_dominio_soma > 0 else None
    if das_dominio is None and apuracao_existente is not None and apuracao_existente.das_dominio is not None:
        das_dom_existente = Decimal(str(apuracao_existente.das_dominio))
        if das_dom_existente > 0:
            das_dominio = das_dom_existente.quantize(Decimal("0.01"))

    return SimplesCalculoInput(
        cliente_id=cliente_id,
        competencia=comp_iso,
        codi_emp=str(vinculo.codi_emp) if vinculo and vinculo.codi_emp else None,
        rbt12=rbt12,
        folha_12m=folha_12m,
        itens_receita=itens_receita,
        das_dominio=das_dominio,
    )


def calcular_simples_a_partir_do_dominio(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
    modo: Optional[str] = None,
) -> ApuracaoSimplesNacional:
    """Constrói os dados a partir do Domínio, calcula/audita o PGDAS-D e persiste a prévia."""
    payload = montar_input_simples_do_dominio(
        db=db,
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        competencia=competencia,
    )
    return processar_calculo_simples(
        db=db,
        tenant_id=tenant_id,
        payload=payload,
        modo=modo,
    )
