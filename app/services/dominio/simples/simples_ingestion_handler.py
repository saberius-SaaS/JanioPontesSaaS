"""
Handler de ingestão de Q14_SIMPLES_APURACAO_MENSAL.
Agrupa os registros do Domínio por empresa (codi_emp) e aciona
processar_calculo_simples() em modo DRY_RUN para popular a prévia
do PGDAS-D em apuracoes_simples_nacional.
"""
from decimal import Decimal
import re
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.dominio import DominioEmpresaVinculo
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesReceitaAnexoItem,
)
from app.services.dominio.simples.simples_orchestrator import (
    processar_calculo_simples,
)

_ANEXO_MAP = {
    1: "I",
    2: "II",
    3: "III",
    4: "IV",
    5: "V",
    "1": "I",
    "2": "II",
    "3": "III",
    "4": "IV",
    "5": "V",
    "I": "I",
    "II": "II",
    "III": "III",
    "IV": "IV",
    "V": "V",
}


def _normalizar_competencia_simples(comp: str) -> str:
    txt = (comp or "").strip()
    if re.match(r"^\d{2}/\d{4}$", txt):
        return f"{txt[3:7]}-{txt[0:2]}"
    return txt


def _normalizar_anexo(raw: Any) -> str:
    if raw is None:
        return "I"
    key = raw.strip().upper() if isinstance(raw, str) else raw
    return _ANEXO_MAP.get(key, "I")


def _to_decimal(val: Any) -> Decimal:
    try:
        return Decimal(str(val or 0))
    except Exception:
        return Decimal("0")


def registrar_simples_apuracao_mensal(
    db: Session,
    tenant_id: UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """
    Agrupa linhas de Q14_SIMPLES_APURACAO_MENSAL por codi_emp e persiste
    a prévia do PGDAS-D via processar_calculo_simples().
    Retorna o número de empresas processadas.
    """
    comp_norm = _normalizar_competencia_simples(competencia)
    if not re.match(r"^\d{4}-\d{2}$", comp_norm):
        return 0

    por_empresa: Dict[int, List[Dict[str, Any]]] = {}
    for rec in records:
        codi_raw = rec.get("codi_emp")
        if codi_raw is None:
            continue
        try:
            codi_emp = int(codi_raw)
        except (TypeError, ValueError):
            continue
        por_empresa.setdefault(codi_emp, []).append(rec)

    if not por_empresa:
        return 0

    vinculos = {
        v.codi_emp: v.cliente_id
        for v in db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.codi_emp.in_(list(por_empresa.keys())),
            )
        )
        .scalars()
        .all()
    }

    processadas = 0
    for codi_emp, rows in por_empresa.items():
        cliente_id = vinculos.get(codi_emp)
        if not cliente_id:
            continue

        receitas_segregadas: Dict[tuple, Dict[str, Decimal]] = {}
        das_dominio_total = Decimal("0")
        for row in rows:
            if row.get("anexo") in (0, "0"):
                continue
            anexo = _normalizar_anexo(row.get("anexo"))
            secao = int(row["secao"]) if row.get("secao") is not None else None
            tabela = int(row["tabela"]) if row.get("tabela") is not None else None
            tipo_receita = str(row["tipo_receita"]).strip() if row.get("tipo_receita") is not None else None
            base = _to_decimal(row.get("basen")) + _to_decimal(row.get("bases")) + _to_decimal(row.get("basee"))
            valor = _to_decimal(row.get("valorn")) + _to_decimal(row.get("valors")) + _to_decimal(row.get("valore"))
            chave = (anexo, secao, tabela, tipo_receita)
            bucket = receitas_segregadas.setdefault(chave, {"base": Decimal("0"), "valor": Decimal("0")})
            bucket["base"] += base
            bucket["valor"] += valor
            das_dominio_total += valor

        itens_receita: List[SimplesReceitaAnexoItem] = []
        for (anexo, secao, tabela, tipo_receita), bucket in receitas_segregadas.items():
            base = bucket["base"]
            valor = bucket["valor"]
            if base <= 0:
                continue
            aliq_efetiva_dom = (valor / base).quantize(Decimal("0.000001")) if valor > 0 else Decimal("0.000000")
            itens_receita.append(
                SimplesReceitaAnexoItem(
                    anexo=anexo,
                    receita_mes=base.quantize(Decimal("0.01")),
                    secao=secao,
                    tabela=tabela,
                    tipo_receita=tipo_receita,
                    aliquota_efetiva_dominio=aliq_efetiva_dom,
                    das_dominio_item=valor.quantize(Decimal("0.01")),
                )
            )
        if not itens_receita:
            continue

        existente = db.execute(
            select(ApuracaoSimplesNacional).where(
                ApuracaoSimplesNacional.tenant_id == tenant_id,
                ApuracaoSimplesNacional.cliente_id == cliente_id,
                ApuracaoSimplesNacional.competencia == comp_norm,
            )
        ).scalar_one_or_none()
        rbt12_existente = Decimal(str(existente.rbt12 or 0)) if existente else Decimal("0")
        folha_12m_existente = Decimal(str(existente.folha_12m or 0)) if existente else Decimal("0")

        payload = SimplesCalculoInput(
            cliente_id=cliente_id,
            competencia=comp_norm,
            codi_emp=str(codi_emp),
            rbt12=rbt12_existente.quantize(Decimal("0.01")),
            folha_12m=folha_12m_existente.quantize(Decimal("0.01")),
            das_dominio=das_dominio_total.quantize(Decimal("0.01")),
            itens_receita=itens_receita,
        )
        processar_calculo_simples(db=db, tenant_id=tenant_id, payload=payload)
        processadas += 1

    return processadas


def _agrupar_por_empresa(records: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    por_empresa: Dict[int, List[Dict[str, Any]]] = {}
    for rec in records:
        codi_raw = rec.get("codi_emp")
        if codi_raw is None:
            continue
        try:
            codi_emp = int(codi_raw)
        except (TypeError, ValueError):
            continue
        por_empresa.setdefault(codi_emp, []).append(rec)
    return por_empresa


def _obter_ou_criar_apuracao(
    db: Session,
    tenant_id: UUID,
    cliente_id: UUID,
    competencia: str,
    codi_emp: int,
) -> ApuracaoSimplesNacional:
    apuracao = db.execute(
        select(ApuracaoSimplesNacional).where(
            ApuracaoSimplesNacional.tenant_id == tenant_id,
            ApuracaoSimplesNacional.cliente_id == cliente_id,
            ApuracaoSimplesNacional.competencia == competencia,
        )
    ).scalar_one_or_none()
    if apuracao is None:
        apuracao = ApuracaoSimplesNacional(
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            competencia=competencia,
            codi_emp=str(codi_emp),
            status="PENDENTE_CALCULO",
            modo_execucao="DRY_RUN",
        )
        db.add(apuracao)
        db.flush()
    return apuracao


def registrar_simples_rbt12_anterior(
    db: Session,
    tenant_id: UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Persiste o RBT12 oficial vindo de Q15_SIMPLES_RBT12_ANTERIOR."""
    comp_norm = _normalizar_competencia_simples(competencia)
    if not re.match(r"^\d{4}-\d{2}$", comp_norm):
        return 0

    por_empresa = _agrupar_por_empresa(records)
    if not por_empresa:
        return 0

    vinculos = {
        v.codi_emp: v.cliente_id
        for v in db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.codi_emp.in_(list(por_empresa.keys())),
            )
        )
        .scalars()
        .all()
    }

    atualizadas = 0
    for codi_emp, rows in por_empresa.items():
        cliente_id = vinculos.get(codi_emp)
        if not cliente_id:
            continue

        total_rbt12 = Decimal("0")
        for row in rows:
            valor = _to_decimal(row.get("valor"))
            if valor <= 0:
                valor = _to_decimal(row.get("receita_mercado_interno")) + _to_decimal(
                    row.get("receita_exportacao")
                )
            total_rbt12 += valor

        apuracao = _obter_ou_criar_apuracao(db, tenant_id, cliente_id, comp_norm, codi_emp)
        apuracao.rbt12 = total_rbt12.quantize(Decimal("0.01"))
        db.flush()
        from app.services.dominio.simples.simples_auto_builder import calcular_simples_a_partir_do_dominio
        calcular_simples_a_partir_do_dominio(
            db=db,
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            competencia=comp_norm,
        )
        atualizadas += 1

    return atualizadas


def registrar_simples_folha_anterior(
    db: Session,
    tenant_id: UUID,
    competencia: str,
    records: List[Dict[str, Any]],
) -> int:
    """Persiste a Folha 12m oficial vinda de Q16_SIMPLES_FOLHA_ANTERIOR."""
    comp_norm = _normalizar_competencia_simples(competencia)
    if not re.match(r"^\d{4}-\d{2}$", comp_norm):
        return 0

    por_empresa = _agrupar_por_empresa(records)
    if not por_empresa:
        return 0

    vinculos = {
        v.codi_emp: v.cliente_id
        for v in db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.codi_emp.in_(list(por_empresa.keys())),
            )
        )
        .scalars()
        .all()
    }

    atualizadas = 0
    for codi_emp, rows in por_empresa.items():
        cliente_id = vinculos.get(codi_emp)
        if not cliente_id:
            continue

        total_folha = Decimal("0")
        for row in rows:
            total_folha += _to_decimal(row.get("valor")) + _to_decimal(row.get("valor_inss_cpp"))

        apuracao = _obter_ou_criar_apuracao(db, tenant_id, cliente_id, comp_norm, codi_emp)
        apuracao.folha_12m = total_folha.quantize(Decimal("0.01"))
        db.flush()
        from app.services.dominio.simples.simples_auto_builder import calcular_simples_a_partir_do_dominio
        calcular_simples_a_partir_do_dominio(
            db=db,
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            competencia=comp_norm,
        )
        atualizadas += 1

    return atualizadas
