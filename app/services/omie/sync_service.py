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
                doc_local = normalizar_documento(
                    getattr(c, "cnpj", None) or getattr(c, "cnpj_cpf", None)
                )
                if doc_local:
                    mapa_local[doc_local] = c

            while True:
                resp = await self.client.listar_clientes(pagina=pagina, registros_por_pagina=50)
                cadastro = resp.get("clientes_cadastro") or []
                if not cadastro:
                    break

                for item in cadastro:
                    doc = normalizar_documento(item.get("cnpj_cpf"))
                    codigo_omie = str(item.get("codigo_cliente_omie") or "").strip()
                    cliente_local = mapa_local.get(doc)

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
