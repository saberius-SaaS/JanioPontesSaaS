"""
Serviço de Vínculo Cadastral (cliente_id <-> codi_emp) com validação cruzada por CNPJ.
"""
import re
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.cliente import Cliente
from app.models.dominio import DominioEmpresaVinculo


def normalizar_cnpj(valor: Optional[str]) -> str:
    """Remove máscara e mantém apenas dígitos do CNPJ/CPF."""
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))


def vincular_empresa_manual(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    cliente_id: uuid.UUID,
    codi_emp: int,
    cnpj_dominio: str,
    razao_social_dominio: str = None,
    situacao_dominio: str = None,
    regime_dominio: str = None,
    bloquear_sobrescrita_manual: bool = False,
) -> DominioEmpresaVinculo:
    """Cria ou atualiza vínculo validando estritamente que o CNPJ do Domínio bate com o Cliente."""
    cliente = (
        db.execute(
            select(Cliente).where(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
        )
        .scalars()
        .first()
    )
    if not cliente:
        raise ValueError("Cliente não encontrado para este escritório.")

    cnpj_cliente_norm = normalizar_cnpj(cliente.cnpj)
    cnpj_dom_norm = normalizar_cnpj(cnpj_dominio)
    if not cnpj_dom_norm:
        raise ValueError("CNPJ do Domínio é obrigatório para validação do vínculo.")
    if cnpj_cliente_norm and cnpj_cliente_norm != cnpj_dom_norm:
        raise ValueError(
            f"Divergência de CNPJ: cliente ({cnpj_cliente_norm}) != Domínio ({cnpj_dom_norm})."
        )

    vinculo = (
        db.execute(
            select(DominioEmpresaVinculo).where(
                DominioEmpresaVinculo.tenant_id == tenant_id,
                DominioEmpresaVinculo.codi_emp == codi_emp,
            )
        )
        .scalars()
        .first()
    )

    agora = agora_br()
    if vinculo:
        vinculo.cliente_id = cliente.id
        vinculo.cnpj = cnpj_dom_norm
        vinculo.razao_social_dominio = razao_social_dominio or vinculo.razao_social_dominio
        vinculo.situacao_dominio = situacao_dominio or vinculo.situacao_dominio
        vinculo.regime_dominio = regime_dominio or vinculo.regime_dominio
        vinculo.bloquear_sobrescrita_manual = bloquear_sobrescrita_manual
        vinculo.ultimo_sync_em = agora
    else:
        vinculo = DominioEmpresaVinculo(
            tenant_id=tenant_id,
            cliente_id=cliente.id,
            codi_emp=codi_emp,
            cnpj=cnpj_dom_norm,
            razao_social_dominio=razao_social_dominio,
            situacao_dominio=situacao_dominio,
            regime_dominio=regime_dominio,
            bloquear_sobrescrita_manual=bloquear_sobrescrita_manual,
            ultimo_sync_em=agora,
        )
        db.add(vinculo)

    db.commit()
    db.refresh(vinculo)
    return vinculo


def auto_vincular_por_lote_cadastro(
    db: Session,
    tenant_id: uuid.UUID,
    records: List[Dict[str, Any]],
) -> Dict[str, int]:
    """Associa automaticamente registros Q02 ao cadastro de clientes pelo CNPJ normalizado."""
    clientes = (
        db.execute(select(Cliente).where(Cliente.tenant_id == tenant_id))
        .scalars()
        .all()
    )
    mapa_cnpj = {normalizar_cnpj(c.cnpj): c for c in clientes if normalizar_cnpj(c.cnpj)}

    existentes = (
        db.execute(
            select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
        )
        .scalars()
        .all()
    )
    mapa_codi = {v.codi_emp: v for v in existentes}

    criados = 0
    atualizados = 0
    nao_encontrados = 0
    agora = agora_br()

    for rec in records:
        codi_emp = rec.get("codi_emp")
        cnpj_norm = normalizar_cnpj(rec.get("cgce_emp") or rec.get("cnpj"))
        if not codi_emp or not cnpj_norm:
            continue

        cliente = mapa_cnpj.get(cnpj_norm)
        if not cliente:
            nao_encontrados += 1
            continue

        vinculo = mapa_codi.get(int(codi_emp))
        modulos = {
            "fiscal": rec.get("uefi"),
            "contabil": rec.get("ucta"),
            "folha": rec.get("ufol"),
        }
        if vinculo:
            if not vinculo.bloquear_sobrescrita_manual:
                vinculo.cliente_id = cliente.id
                vinculo.cnpj = cnpj_norm
                vinculo.razao_social_dominio = rec.get("nome_emp") or rec.get("razao_social")
                vinculo.situacao_dominio = rec.get("stat_emp") or rec.get("situacao")
                vinculo.regime_dominio = rec.get("regime_dominio") or rec.get("regime")
                vinculo.modulos_ativos_json = modulos
            vinculo.ultimo_sync_em = agora
            atualizados += 1
        else:
            novo = DominioEmpresaVinculo(
                tenant_id=tenant_id,
                cliente_id=cliente.id,
                codi_emp=int(codi_emp),
                cnpj=cnpj_norm,
                razao_social_dominio=rec.get("nome_emp") or rec.get("razao_social"),
                situacao_dominio=rec.get("stat_emp") or rec.get("situacao"),
                regime_dominio=rec.get("regime_dominio") or rec.get("regime"),
                modulos_ativos_json=modulos,
                ultimo_sync_em=agora,
            )
            db.add(novo)
            mapa_codi[int(codi_emp)] = novo
            criados += 1

    return {"criados": criados, "atualizados": atualizados, "nao_encontrados": nao_encontrados}
