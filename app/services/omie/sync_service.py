"""Serviço de sincronização entre a API da Omie e o espelho financeiro local."""
from __future__ import annotations

import re
from typing import Any, Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.cliente import Cliente
from app.models.financeiro import OmieClienteVinculo, OmieSyncLog
from app.services.omie.client import OmieClient


def normalizar_documento(doc: Optional[str]) -> str:
    """Remove pontuação de CNPJ/CPF mantendo apenas dígitos."""
    if not doc:
        return ""
    return re.sub(r"\D", "", str(doc))


def variantes_documento(doc: Optional[str]) -> list[str]:
    """Gera variantes com zeros à esquerda (11 para CPF, 14 para CNPJ) para evitar falhas de importação."""
    d = normalizar_documento(doc)
    if not d:
        return []
    variantes = [d]
    if len(d) <= 11:
        v11 = d.zfill(11)
        if v11 not in variantes:
            variantes.append(v11)
    if len(d) <= 14:
        v14 = d.zfill(14)
        if v14 not in variantes:
            variantes.append(v14)
    return variantes


class OmieSyncService:
    """Sincroniza clientes, contratos e títulos da Omie para o banco local."""

    def __init__(self, client: Optional[OmieClient] = None):
        self.client = client or OmieClient()

    async def vincular_clientes_por_documento(
        self,
        db: Session,
        tenant_id: UUID,
        executado_por: str = "sistema",
    ) -> Dict[str, int]:
        """Busca clientes na Omie e cria/atualiza vínculos por CNPJ/CPF com log de auditoria."""
        pagina = 1
        vinculados = 0
        ignorados = 0

        try:
            clientes_locais = db.query(Cliente).filter(Cliente.tenant_id == tenant_id).all()
            mapa_local = {}
            for c in clientes_locais:
                raw_doc = getattr(c, "cnpj", None) or getattr(c, "cnpj_cpf", None)
                for doc_var in variantes_documento(raw_doc):
                    mapa_local.setdefault(doc_var, c)

            while True:
                resp = await self.client.listar_clientes(pagina=pagina, registros_por_pagina=50)
                cadastro = resp.get("clientes_cadastro") or []
                if not cadastro:
                    break

                for item in cadastro:
                    doc = normalizar_documento(item.get("cnpj_cpf"))
                    codigo_omie = str(item.get("codigo_cliente_omie") or "").strip()
                    cliente_local = None
                    for dv in variantes_documento(doc):
                        cliente_local = mapa_local.get(dv)
                        if cliente_local:
                            break

                    if not doc or not codigo_omie or not cliente_local:
                        ignorados += 1
                        continue

                    vinculo = (
                        db.query(OmieClienteVinculo)
                        .filter(
                            OmieClienteVinculo.tenant_id == tenant_id,
                            OmieClienteVinculo.cliente_id == cliente_local.id,
                        )
                        .first()
                    )
                    if vinculo:
                        vinculo.codigo_cliente_omie = codigo_omie
                        vinculo.cnpj_cpf = doc
                        vinculo.sincronizado_em = agora_br()
                    else:
                        db.add(
                            OmieClienteVinculo(
                                tenant_id=tenant_id,
                                cliente_id=cliente_local.id,
                                codigo_cliente_omie=codigo_omie,
                                cnpj_cpf=doc,
                                sincronizado_em=agora_br(),
                            )
                        )
                    vinculados += 1

                total_paginas = int(resp.get("total_de_paginas") or 1)
                if pagina >= total_paginas:
                    break
                pagina += 1

            db.add(
                OmieSyncLog(
                    tenant_id=tenant_id,
                    tipo_sync="clientes",
                    status="sucesso",
                    vinculados=vinculados,
                    ignorados=ignorados,
                    executado_por=executado_por,
                    executado_em=agora_br(),
                )
            )
            db.commit()
            return {"vinculados": vinculados, "ignorados": ignorados}
        except Exception as exc:
            db.rollback()
            db.add(
                OmieSyncLog(
                    tenant_id=tenant_id,
                    tipo_sync="clientes",
                    status="erro",
                    vinculados=vinculados,
                    ignorados=ignorados,
                    erro_detalhe=str(exc)[:1000],
                    executado_por=executado_por,
                    executado_em=agora_br(),
                )
            )
            db.commit()
            raise

    async def listar_nao_vinculados(
        self,
        db: Session,
        tenant_id: UUID,
    ) -> Dict[str, Any]:
        """Lista clientes ativos da Omie que ainda não possuem vínculo no SaaS."""
        vinculados_codigos = {
            str(v[0]).strip()
            for v in db.query(OmieClienteVinculo.codigo_cliente_omie)
            .filter(OmieClienteVinculo.tenant_id == tenant_id)
            .all()
            if v and v[0]
        }
        clientes_saas = (
            db.query(Cliente)
            .filter(Cliente.tenant_id == tenant_id)
            .order_by(Cliente.cliente.asc())
            .all()
        )

        pagina = 1
        nao_vinculados = []
        while True:
            resp = await self.client.listar_clientes(pagina=pagina, registros_por_pagina=50)
            cadastro = resp.get("clientes_cadastro") or []
            if not cadastro:
                break

            for item in cadastro:
                if str(item.get("inativo") or "N").upper() == "S":
                    continue
                codigo_omie = str(item.get("codigo_cliente_omie") or "").strip()
                if not codigo_omie or codigo_omie in vinculados_codigos:
                    continue
                doc = normalizar_documento(item.get("cnpj_cpf"))
                nao_vinculados.append(
                    {
                        "codigo_cliente_omie": codigo_omie,
                        "razao_social": item.get("razao_social") or item.get("nome_fantasia") or "Sem nome",
                        "nome_fantasia": item.get("nome_fantasia") or "",
                        "cnpj_cpf": item.get("cnpj_cpf") or "",
                        "motivo": "sem_documento" if not doc else "nao_encontrado_no_saas",
                    }
                )

            total_paginas = int(resp.get("total_de_paginas") or 1)
            if pagina >= total_paginas:
                break
            pagina += 1

        return {
            "nao_vinculados": nao_vinculados,
            "clientes_saas": [
                {"id": str(c.id), "nome": c.cliente, "cnpj": c.cnpj or ""}
                for c in clientes_saas
            ],
        }

    def vincular_cliente_manual(
        self,
        db: Session,
        tenant_id: UUID,
        codigo_cliente_omie: str,
        cnpj_cpf: str,
        cliente_id: UUID,
    ) -> Dict[str, str]:
        """Vincula manualmente um cliente ativo da Omie a um cliente já existente no SaaS."""
        if not cliente_id:
            raise ValueError("Selecione um cliente existente no SaaS para vincular.")

        cliente_existente = (
            db.query(Cliente)
            .filter(Cliente.id == cliente_id, Cliente.tenant_id == tenant_id)
            .first()
        )
        if not cliente_existente:
            raise ValueError("Cliente selecionado não encontrado no SaaS.")

        doc_norm = normalizar_documento(cnpj_cpf) or str(codigo_cliente_omie).strip()
        vinculo = (
            db.query(OmieClienteVinculo)
            .filter(
                OmieClienteVinculo.tenant_id == tenant_id,
                OmieClienteVinculo.cliente_id == cliente_id,
            )
            .first()
        )
        if vinculo:
            vinculo.codigo_cliente_omie = str(codigo_cliente_omie).strip()
            vinculo.cnpj_cpf = doc_norm
            vinculo.sincronizado_em = agora_br()
        else:
            db.add(
                OmieClienteVinculo(
                    tenant_id=tenant_id,
                    cliente_id=cliente_id,
                    codigo_cliente_omie=str(codigo_cliente_omie).strip(),
                    cnpj_cpf=doc_norm,
                    sincronizado_em=agora_br(),
                )
            )
        db.commit()
        return {"cliente_id": str(cliente_id), "codigo_cliente_omie": str(codigo_cliente_omie).strip()}
