"""
Serviço de Calibração Cadastral e Sinais Operacionais (Domínio <-> SaaS).
"""
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.dominio import DominioEmpresaVinculo


def normalizar_regime_dominio(regime_bruto: Optional[str]) -> Optional[str]:
    if not regime_bruto:
        return None
    val = str(regime_bruto).strip().upper()
    if "MEI" in val:
        return "MEI"
    if "SIMPLES" in val or val in ("SN", "2"):
        return "SIMPLES NACIONAL"
    if "PRESUMIDO" in val or val in ("LP", "5"):
        return "LUCRO PRESUMIDO"
    if "REAL" in val or val in ("LR", "1", "3"):
        return "LUCRO REAL"
    if "FISICA" in val or "FÍSICA" in val or val in ("PF", "8"):
        return "PESSOA FISICA"
    if "ISENT" in val or "IMUNE" in val or val == "9":
        return "ISENTO/IMUNE"
    return val


def normalizar_status_dominio(situacao: Optional[str]) -> Optional[str]:
    if not situacao:
        return None
    val = str(situacao).strip().upper()
    if val in ("A", "ATIVA", "ATIVO", "M"):
        return "ATIVO"
    if val in ("I", "INATIVA", "INATIVO", "B", "BAIXADA", "S", "SUSPENSA"):
        return "INATIVO"
    return None


def _parse_tags(perfis_ativos: Optional[str]) -> List[str]:
    if not perfis_ativos:
        return []
    return [t.strip().upper() for t in perfis_ativos.split(",") if t.strip()]


def _format_tags(tags: List[str]) -> str:
    vistos = []
    for t in tags:
        u = t.strip().upper()
        if u and u not in vistos:
            vistos.append(u)
    return ", ".join(vistos)


def listar_divergencias_cadastrais(db: Session, tenant_id: uuid.UUID) -> List[Dict[str, Any]]:
    """Compara cadastro do Domínio com Cliente no SaaS sem alterar dados automaticamente."""
    vinculos = (
        db.execute(
            select(DominioEmpresaVinculo)
            .where(DominioEmpresaVinculo.tenant_id == tenant_id)
            .order_by(DominioEmpresaVinculo.codi_emp.asc())
        )
        .scalars()
        .all()
    )

    divergencias: List[Dict[str, Any]] = []
    for v in vinculos:
        cliente = v.cliente_obj
        if not cliente:
            continue

        status_dom = normalizar_status_dominio(v.situacao_dominio)
        regime_dom = normalizar_regime_dominio(v.regime_dominio)
        status_saas = (cliente.status or "").strip().upper()
        regime_saas = (cliente.regime or "").strip().upper()
        regime_saas_norm = normalizar_regime_dominio(regime_saas) or regime_saas

        diffs: List[str] = []
        if status_dom and status_dom != status_saas:
            diffs.append(f"Status: SaaS={status_saas or '-'} -> Domínio={status_dom}")
        if regime_dom and regime_dom != regime_saas_norm:
            diffs.append(f"Regime: SaaS={regime_saas or '-'} -> Domínio={regime_dom}")

        if diffs:
            divergencias.append(
                {
                    "vinculo_id": str(v.id),
                    "cliente_id": str(cliente.id),
                    "cliente_nome": cliente.cliente,
                    "codi_emp": v.codi_emp,
                    "bloquear_sobrescrita_manual": v.bloquear_sobrescrita_manual,
                    "status_saas": status_saas,
                    "status_dominio": status_dom,
                    "regime_saas": regime_saas,
                    "regime_dominio": regime_dom,
                    "diferencas": diffs,
                }
            )
    return divergencias


def aprovar_calibracao_cliente(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    vinculo_id: uuid.UUID,
    aplicar_status: bool = True,
    aplicar_regime: bool = True,
) -> Cliente:
    """Aplica calibração aprovada pelo gestor respeitando trava manual."""
    vinculo = (
        db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.id == vinculo_id,
                DominioEmpresaVinculo.tenant_id == tenant_id,
            )
        )
        .scalars()
        .first()
    )
    if not vinculo or not vinculo.cliente_obj:
        raise ValueError("Vínculo ou cliente não encontrado.")
    if vinculo.bloquear_sobrescrita_manual:
        raise ValueError("Cliente possui trava manual (bloquear_sobrescrita_manual=True).")

    cliente = vinculo.cliente_obj
    if aplicar_status:
        st = normalizar_status_dominio(vinculo.situacao_dominio)
        if st:
            cliente.status = st
    if aplicar_regime:
        rg = normalizar_regime_dominio(vinculo.regime_dominio)
        if rg:
            cliente.regime = rg

    db.commit()
    db.refresh(cliente)
    return cliente


def aprovar_calibracao_em_lote(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    vinculo_ids: Optional[List[uuid.UUID]] = None,
    aplicar_status: bool = True,
    aplicar_regime: bool = True,
) -> Dict[str, int]:
    """Aplica calibração cadastral em lote respeitando bloquear_sobrescrita_manual."""
    stmt = select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
    if vinculo_ids:
        stmt = stmt.where(DominioEmpresaVinculo.id.in_(vinculo_ids))
    vinculos = db.execute(stmt).scalars().all()

    aprovados = 0
    ignorados_trava = 0
    sem_divergencia = 0

    for v in vinculos:
        cliente = v.cliente_obj
        if not cliente:
            continue
        if v.bloquear_sobrescrita_manual:
            ignorados_trava += 1
            continue

        alterado = False
        if aplicar_status:
            st = normalizar_status_dominio(v.situacao_dominio)
            if st and st != (cliente.status or "").strip().upper():
                cliente.status = st
                alterado = True
        if aplicar_regime:
            rg = normalizar_regime_dominio(v.regime_dominio)
            rg_atual = normalizar_regime_dominio(cliente.regime) or (cliente.regime or "").strip().upper()
            if rg and rg != rg_atual:
                cliente.regime = rg
                alterado = True

        if alterado:
            aprovados += 1
        else:
            sem_divergencia += 1

    db.commit()
    return {
        "aprovados": aprovados,
        "ignorados_trava": ignorados_trava,
        "sem_divergencia": sem_divergencia,
    }


def calibrar_sinais_competencia(
    db: Session,
    tenant_id: uuid.UUID,
    sinais_records: List[Dict[str, Any]],
) -> Dict[str, int]:
    """Atualiza tags operacionais (COM_MOVIMENTO / SEM_MOVIMENTO / FOLHA_ATIVA) em clientes destravados."""
    vinculos = (
        db.execute(
            select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
        )
        .scalars()
        .all()
    )
    mapa_codi = {v.codi_emp: v for v in vinculos}

    calibrados = 0
    ignorados_trava = 0

    for rec in sinais_records:
        codi_emp = rec.get("codi_emp")
        if not codi_emp:
            continue
        vinculo = mapa_codi.get(int(codi_emp))
        if not vinculo or not vinculo.cliente_obj:
            continue
        if vinculo.bloquear_sobrescrita_manual:
            ignorados_trava += 1
            continue

        tem_fiscal = (
            int(rec.get("qtd_entradas") or 0)
            + int(rec.get("qtd_saidas") or 0)
            + int(rec.get("qtd_servicos") or 0)
        ) > 0
        tem_folha = int(rec.get("qtd_folha") or 0) > 0

        tags = [t for t in _parse_tags(vinculo.cliente_obj.perfis_ativos) if t not in ("COM_MOVIMENTO", "SEM_MOVIMENTO", "FOLHA_ATIVA")]
        tags.append("COM_MOVIMENTO" if tem_fiscal else "SEM_MOVIMENTO")
        if tem_folha:
            tags.append("FOLHA_ATIVA")

        vinculo.cliente_obj.perfis_ativos = _format_tags(tags)
        calibrados += 1

    return {"calibrados": calibrados, "ignorados_trava": ignorados_trava}
