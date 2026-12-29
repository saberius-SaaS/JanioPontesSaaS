"""
Serviço de Prévia Validada da EFD ICMS/IPI (DAPI Virtual) — Fase C.
(Substituiu a DAPI tradicional em 01/07/2026.)
Consolida débitos, créditos, saldo credor anterior, ST/DIFAL, créditos vedados
e notas canceladas/denegadas a partir dos dados já coletados do Domínio (Q03/Q04/Q05/Q10/Q12).
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.dapi_apuracao import ApuracaoDapi
from app.models.dominio import (
    DominioApuracaoFiscal,
    DominioEmpresaVinculo,
    DominioFiscalDocumento,
    DominioFiscalResumoTributario,
)
from app.models.tarefa import Tarefa

CFOPS_VEDADOS_CREDITO_ICMS = ("1556", "2556", "1551", "2551", "1407", "2407")
CSTS_ISENTOS_ICMS = ("040", "041", "060", "40", "41", "60")
TOLERANCIA_BATIMENTO = Decimal("1.00")

TRIBUTOS_AJUSTE_DEBITO_ICMS = (
    "ICMS_OUTROS_DEBITOS",
    "ICMS_ESTORNO_CREDITO",
)
TRIBUTOS_AJUSTE_CREDITO_ICMS = (
    "ICMS_OUTROS_CREDITOS",
    "ICMS_ESTORNO_DEBITO",
    "ICMS_DEDUCOES",
    "ICMS_CREDITO_PRESUMIDO",
)
TRIBUTOS_NAO_GUIA_ICMS = (
    "ICMS_SALDO_CREDOR_ANT",
    "ICMS_ST",
    "ICMS-ST",
    "ICMS_SUB_APURACAO_RET",
    *TRIBUTOS_AJUSTE_DEBITO_ICMS,
    *TRIBUTOS_AJUSTE_CREDITO_ICMS,
)


def _normalizar_competencias(competencia: str) -> List[str]:
    """Retorna variantes YYYY-MM e MM/YYYY para compatibilidade com a base."""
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


def montar_previa_dapi(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
) -> Dict[str, Any]:
    """Monta a memória de cálculo e o semáforo de validação da EFD ICMS/IPI (DAPI Virtual)."""
    vinculo = _buscar_vinculo(db, tenant_id, cliente_id)
    comps = _normalizar_competencias(competencia)
    comp_canon = comps[0]

    resumos: List[DominioFiscalResumoTributario] = []
    docs: List[DominioFiscalDocumento] = []
    apuracoes: List[DominioApuracaoFiscal] = []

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
        docs = list(
            db.execute(
                select(DominioFiscalDocumento).where(
                    DominioFiscalDocumento.tenant_id == tenant_id,
                    DominioFiscalDocumento.codi_emp == codi_emp,
                    DominioFiscalDocumento.competencia.in_(comps),
                )
            ).scalars().all()
        )
        apuracoes = list(
            db.execute(
                select(DominioApuracaoFiscal).where(
                    DominioApuracaoFiscal.tenant_id == tenant_id,
                    DominioApuracaoFiscal.codi_emp == codi_emp,
                    DominioApuracaoFiscal.competencia.in_(comps),
                )
            ).scalars().all()
        )

    debitos_icms = sum(
        (Decimal(str(r.valor_icms or 0)) for r in resumos if (r.tipo_op or "").upper() == "SAIDA"),
        Decimal("0.00"),
    )
    creditos_icms = sum(
        (Decimal(str(r.valor_icms or 0)) for r in resumos if (r.tipo_op or "").upper() == "ENTRADA"),
        Decimal("0.00"),
    )
    saldo_credor_anterior = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if (a.tributo or "").upper() == "ICMS_SALDO_CREDOR_ANT"
        ),
        Decimal("0.00"),
    )
    ajustes_debitos_apuracao = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if (a.tributo or "").upper() in TRIBUTOS_AJUSTE_DEBITO_ICMS
        ),
        Decimal("0.00"),
    )
    ajustes_creditos_apuracao = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if (a.tributo or "").upper() in TRIBUTOS_AJUSTE_CREDITO_ICMS
        ),
        Decimal("0.00"),
    )
    ajustes_apuracao_liquido = ajustes_debitos_apuracao - ajustes_creditos_apuracao
    icms_apurado_guia = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if "ICMS" in (a.tributo or "").upper()
            and (a.tributo or "").upper() not in TRIBUTOS_NAO_GUIA_ICMS
            and "DIFAL" not in (a.tributo or "").upper()
        ),
        Decimal("0.00"),
    )
    icms_sub_apuracao_ret = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if (a.tributo or "").upper() == "ICMS_SUB_APURACAO_RET"
        ),
        Decimal("0.00"),
    )
    icms_apurado_total = icms_apurado_guia + icms_sub_apuracao_ret
    icms_st_total = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if (a.tributo or "").upper() in ("ICMS_ST", "ICMS-ST", "ICMS ST", "ICMSST")
        ),
        Decimal("0.00"),
    )
    difal_total = sum(
        (
            Decimal(str(a.valor_apurado or 0))
            for a in apuracoes
            if "DIFAL" in (a.tributo or "").upper()
        ),
        Decimal("0.00"),
    )

    creditos_vedados = Decimal("0.00")
    for r in resumos:
        if (r.tipo_op or "").upper() != "ENTRADA":
            continue
        cfop = (r.cfop or "").strip()
        cst = (r.cst_csosn or "").strip()
        icms_ipi = Decimal(str(r.valor_icms or 0)) + Decimal(str(r.valor_ipi or 0))
        if icms_ipi > 0 and (cfop in CFOPS_VEDADOS_CREDITO_ICMS or cst in CSTS_ISENTOS_ICMS):
            creditos_vedados += icms_ipi

    canc_docs = [
        d for d in docs if (d.cancelada or "").upper() == "S" and float(d.valor_contabil or 0) > 0
    ]
    total_canceladas = sum((Decimal(str(d.valor_contabil or 0)) for d in canc_docs), Decimal("0.00"))

    icms_liquido_estimado = max(
        Decimal("0.00"),
        debitos_icms - creditos_icms - saldo_credor_anterior + ajustes_apuracao_liquido,
    )
    diferenca_batimento = abs(icms_liquido_estimado - icms_apurado_total) if icms_apurado_total > 0 else Decimal("0.00")

    divergencias: List[Dict[str, Any]] = []
    if creditos_vedados > 0:
        divergencias.append(
            {
                "codigo": "DAPI_CREDITO_VEDADO",
                "severidade": "CRITICO",
                "o_que_aconteceu": "Foram identificados créditos de ICMS/IPI em entradas de uso/consumo, ativo ou CST isento/ST.",
                "impacto_rs": round(float(creditos_vedados), 2),
                "o_que_fazer": "Estornar os créditos vedados no Domínio e aguardar nova coleta antes de transmitir a EFD ICMS/IPI.",
            }
        )
    if canc_docs:
        divergencias.append(
            {
                "codigo": "DAPI_NOTA_CANCELADA_VALOR",
                "severidade": "ALTO",
                "o_que_aconteceu": f"{len(canc_docs)} nota(s) cancelada(s)/denegada(s) ainda constam com valor na competência.",
                "impacto_rs": round(float(total_canceladas), 2),
                "o_que_fazer": "Conferir se as notas canceladas foram zeradas na apuração da EFD ICMS/IPI no Domínio.",
            }
        )
    if icms_apurado_total > 0 and diferenca_batimento > TOLERANCIA_BATIMENTO:
        divergencias.append(
            {
                "codigo": "DAPI_BATIMENTO_ICMS",
                "severidade": "CRITICO",
                "o_que_aconteceu": "O ICMS líquido calculado pelas notas diverge do valor apurado na guia do Domínio.",
                "impacto_rs": round(float(diferenca_batimento), 2),
                "o_que_fazer": "Conciliar débitos, créditos, saldo credor anterior e ajustes de apuração no Domínio.",
            }
        )

    tem_icms_resumo = any(
        (Decimal(str(r.valor_icms or 0)) != 0)
        or (Decimal(str(r.valor_ipi or 0)) != 0)
        for r in resumos
    )
    tem_icms_apuracao = any(
        ("ICMS" in (a.tributo or "").upper()) or ("DIFAL" in (a.tributo or "").upper())
        for a in apuracoes
    )
    obrigado = tem_icms_resumo or tem_icms_apuracao
    if tem_icms_apuracao:
        motivo_obrigatoriedade = "Empresa possui apuração de ICMS/DIFAL no Domínio."
    elif tem_icms_resumo:
        motivo_obrigatoriedade = "Empresa possui movimentação fiscal com ICMS/IPI no Domínio."
    else:
        motivo_obrigatoriedade = "Sem evidência de ICMS/IPI ou apuração estadual na competência."

    possui_dados = bool(resumos or apuracoes or docs)
    status_previa = (
        "SEM_DADOS"
        if not possui_dados
        else ("NAO_APLICAVEL" if not obrigado else ("PENDENCIA" if divergencias else "PRONTO"))
    )

    aprovacao = db.execute(
        select(ApuracaoDapi).where(
            ApuracaoDapi.tenant_id == tenant_id,
            ApuracaoDapi.cliente_id == cliente_id,
            ApuracaoDapi.competencia == comp_canon,
        )
    ).scalar_one_or_none()

    liberado = bool(aprovacao and aprovacao.liberado_para_dominio)
    aprovado_em_iso = aprovacao.aprovado_em.isoformat() if (aprovacao and aprovacao.aprovado_em) else None

    return {
        "declaracao": "EFD ICMS/IPI (DAPI Virtual)",
        "cliente_id": str(cliente_id),
        "codi_emp": vinculo.codi_emp if vinculo else None,
        "competencia": comp_canon,
        "obrigado": obrigado,
        "motivo_obrigatoriedade": motivo_obrigatoriedade,
        "status": status_previa,
        "possui_dados": possui_dados,
        "liberado_para_dominio": liberado,
        "aprovado_em": aprovado_em_iso,
        "memoria": {
            "debitos_icms": round(float(debitos_icms), 2),
            "creditos_icms": round(float(creditos_icms), 2),
            "saldo_credor_anterior": round(float(saldo_credor_anterior), 2),
            "ajustes_debitos_apuracao": round(float(ajustes_debitos_apuracao), 2),
            "ajustes_creditos_apuracao": round(float(ajustes_creditos_apuracao), 2),
            "ajustes_apuracao_liquido": round(float(ajustes_apuracao_liquido), 2),
            "icms_liquido_estimado": round(float(icms_liquido_estimado), 2),
            "icms_apurado_guia": round(float(icms_apurado_guia), 2),
            "icms_sub_apuracao_ret": round(float(icms_sub_apuracao_ret), 2),
            "icms_apurado_total": round(float(icms_apurado_total), 2),
            "diferenca_batimento": round(float(diferenca_batimento), 2),
            "icms_st_total": round(float(icms_st_total), 2),
            "difal_total": round(float(difal_total), 2),
            "creditos_vedados": round(float(creditos_vedados), 2),
            "notas_canceladas_qtd": len(canc_docs),
            "notas_canceladas_valor": round(float(total_canceladas), 2),
        },
        "divergencias": divergencias,
    }


def aprovar_lote_dapi(
    db: Session,
    tenant_id: UUID,
    cliente_ids: List[UUID],
    competencia: str,
    usuario_id: UUID,
) -> Dict[str, Any]:
    """
    Aprova em lote os clientes PRONTOS da EFD ICMS/IPI (DAPI Virtual).
    Para clientes com divergência, gera tarefa AUDITAR no departamento FISCAL.
    """
    aprovados: List[str] = []
    excecoes_tarefas: List[str] = []
    ignorados: List[str] = []

    for cid in cliente_ids:
        previa = montar_previa_dapi(db, tenant_id, cid, competencia)
        if previa["status"] == "PRONTO":
            existente = db.execute(
                select(ApuracaoDapi).where(
                    ApuracaoDapi.tenant_id == tenant_id,
                    ApuracaoDapi.cliente_id == cid,
                    ApuracaoDapi.competencia == previa["competencia"],
                )
            ).scalar_one_or_none()
            agora = agora_br()
            if existente:
                existente.status = "LIBERADO_DOMINIO"
                existente.liberado_para_dominio = True
                existente.aprovado_em = agora
                existente.aprovado_por_id = usuario_id
                existente.codi_emp = previa["codi_emp"]
            else:
                db.add(
                    ApuracaoDapi(
                        tenant_id=tenant_id,
                        cliente_id=cid,
                        competencia=previa["competencia"],
                        codi_emp=previa["codi_emp"],
                        status="LIBERADO_DOMINIO",
                        liberado_para_dominio=True,
                        aprovado_em=agora,
                        aprovado_por_id=usuario_id,
                    )
                )
            aprovados.append(str(cid))
        elif previa["status"] == "PENDENCIA":
            resumo_div = "; ".join(d["codigo"] for d in previa["divergencias"])
            comp_iso = previa["competencia"]
            mes_ano = f"{comp_iso[5:7]}/{comp_iso[:4]}" if "-" in comp_iso and len(comp_iso) == 7 else comp_iso
            tarefa = Tarefa(
                tenant_id=tenant_id,
                cliente_id=cid,
                mes_ano=mes_ano,
                acao="AUDITAR",
                responsavel=str(usuario_id),
                id_controle=f"DAPI-{comp_iso}-{str(cid)[:8]}",
                departamento="FISCAL",
                status="PENDENTE",
                notas_validacao=f"[AUDITAR EFD ICMS/IPI {comp_iso}] Divergências: {resumo_div}",
            )
            db.add(tarefa)
            excecoes_tarefas.append(str(cid))
        else:
            ignorados.append(str(cid))

    if aprovados or excecoes_tarefas:
        db.commit()

    return {
        "competencia": competencia,
        "aprovados_count": len(aprovados),
        "aprovados": aprovados,
        "tarefas_auditar_count": len(excecoes_tarefas),
        "tarefas_auditar": excecoes_tarefas,
        "ignorados_count": len(ignorados),
        "ignorados": ignorados,
    }
