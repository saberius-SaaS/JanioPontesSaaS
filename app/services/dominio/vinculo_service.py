"""
Serviço de Vínculo Cadastral (cliente_id <-> codi_emp) com validação cruzada por CNPJ.
"""
import re
import unicodedata
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.cliente import Cliente
from app.models.dominio import DominioEmpresaVinculo, DominioSyncLote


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


def _normalizar_texto(valor: Optional[str]) -> str:
    if not valor:
        return ""
    sem_acento = "".join(
        ch for ch in unicodedata.normalize("NFKD", str(valor)) if not unicodedata.combining(ch)
    )
    return sem_acento.lower().strip()


def buscar_empresas_dominio_similares(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    termo: str,
    limite: int = 10,
) -> List[Dict[str, Any]]:
    """Busca empresas do Domínio (lotes Q02_EMPRESAS_CADASTRO_REGIME e vínculos) por nome, CNPJ ou codi_emp."""
    q = (termo or "").strip()
    if not q:
        return []

    q_norm = _normalizar_texto(q)
    q_dig = normalizar_cnpj(q)
    tokens = [t for t in q_norm.split() if t]

    vinculos = (
        db.execute(
            select(DominioEmpresaVinculo).where(DominioEmpresaVinculo.tenant_id == tenant_id)
        )
        .scalars()
        .all()
    )
    mapa_vinculos = {int(v.codi_emp): v for v in vinculos}

    catalogo: Dict[int, Dict[str, Any]] = {}
    for codi, v in mapa_vinculos.items():
        catalogo[codi] = {
            "codi_emp": codi,
            "razao_social": v.razao_social_dominio or "",
            "cnpj": v.cnpj or "",
            "situacao": v.situacao_dominio or "",
            "regime": v.regime_dominio or "",
            "vinculada": True,
            "cliente_id": str(v.cliente_id) if v.cliente_id else None,
        }

    lotes = (
        db.execute(
            select(DominioSyncLote)
            .where(
                DominioSyncLote.tenant_id == tenant_id,
                DominioSyncLote.query_id == "Q02_EMPRESAS_CADASTRO_REGIME",
            )
            .order_by(desc(DominioSyncLote.criado_em))
            .limit(20)
        )
        .scalars()
        .all()
    )
    for lote in lotes:
        payload = lote.payload_json
        records = payload if isinstance(payload, list) else (payload or {}).get("records", [])
        if not isinstance(records, list):
            continue
        for rec in records:
            if not isinstance(rec, dict):
                continue
            codi_raw = rec.get("codi_emp")
            if codi_raw is None:
                continue
            try:
                codi = int(codi_raw)
            except (TypeError, ValueError):
                continue
            if codi in catalogo and catalogo[codi].get("razao_social"):
                continue
            v = mapa_vinculos.get(codi)
            catalogo[codi] = {
                "codi_emp": codi,
                "razao_social": rec.get("nome_emp") or rec.get("razao_social") or (v.razao_social_dominio if v else "") or "",
                "cnpj": normalizar_cnpj(rec.get("cgce_emp") or rec.get("cnpj") or (v.cnpj if v else "")),
                "situacao": rec.get("stat_emp") or rec.get("situacao") or (v.situacao_dominio if v else "") or "",
                "regime": rec.get("regime_dominio") or rec.get("regime") or (v.regime_dominio if v else "") or "",
                "vinculada": v is not None,
                "cliente_id": str(v.cliente_id) if v and v.cliente_id else None,
            }

    resultados: List[Dict[str, Any]] = []
    for item in catalogo.values():
        codi_str = str(item["codi_emp"])
        nome_norm = _normalizar_texto(item["razao_social"])
        cnpj_dig = normalizar_cnpj(item["cnpj"])

        score = 0
        motivo = ""
        if q_dig and codi_str == q_dig:
            score, motivo = 100, "codi_emp exato"
        elif q_dig and len(q_dig) >= 4 and cnpj_dig == q_dig:
            score, motivo = 100, "CNPJ exato"
        elif q_dig and len(q_dig) >= 4 and q_dig in cnpj_dig:
            score, motivo = 80, "CNPJ similar"
        elif q_dig and q_dig == q and codi_str.startswith(q_dig):
            score, motivo = 75, "codi_emp similar"
        elif q_norm and q_norm in nome_norm:
            score, motivo = 65, "Nome similar"
        elif tokens and all(t in nome_norm for t in tokens):
            score, motivo = 45, "Nome similar"

        if score > 0:
            resultados.append({**item, "score": score, "motivo": motivo})

    resultados.sort(key=lambda x: (-x["score"], x["vinculada"], x["razao_social"].lower(), x["codi_emp"]))
    return resultados[:limite]
