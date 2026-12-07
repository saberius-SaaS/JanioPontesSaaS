"""Sincronização de NFS-e emitidas na Omie para o espelho financeiro local."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro import FinanceiroNFSe, OmieClienteVinculo, OmieSyncLog
from app.services.omie.client import OmieClient
from app.services.omie.sync_service import variantes_documento


def _parse_data(valor: Optional[str]) -> Optional[date]:
    if not valor:
        return None
    parte = str(valor).strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(parte, fmt).date()
        except ValueError:
            continue
    return None


def _mapear_status_nfse(status_omie: Optional[str]) -> str:
    s = (status_omie or "").strip().upper()
    if s in ("CANCELADA", "C", "CANCELADO"):
        return "cancelada"
    return "emitida"


class OmieNFSeSync:
    """Sincroniza Notas Fiscais de Serviço (NFS-e) da Omie para o banco local."""

    def __init__(self, client: Optional[OmieClient] = None):
        self.client = client or OmieClient()

    def _mapa_vinculos(self, db: Session, tenant_id: UUID) -> tuple[Dict[str, UUID], Dict[str, UUID]]:
        vinculos = (
            db.query(OmieClienteVinculo)
            .filter(OmieClienteVinculo.tenant_id == tenant_id)
            .all()
        )
        por_codigo: Dict[str, UUID] = {}
        por_doc: Dict[str, UUID] = {}
        for v in vinculos:
            if v.codigo_cliente_omie:
                por_codigo[str(v.codigo_cliente_omie).strip()] = v.cliente_id
            for dv in variantes_documento(getattr(v, "cnpj_cpf", None)):
                por_doc.setdefault(dv, v.cliente_id)
        return por_codigo, por_doc

    async def sincronizar_nfse(
        self,
        db: Session,
        tenant_id: UUID,
        executado_por: str = "sistema",
    ) -> Dict[str, int]:
        pagina = 1
        vinculados = 0
        ignorados = 0
        mapa_clientes, mapa_docs = self._mapa_vinculos(db, tenant_id)

        try:
            while True:
                resp = await self.client.listar_nfse(pagina=pagina, registros_por_pagina=50)
                notas = resp.get("nfseEncontradas") or resp.get("nfse_lista") or []
                if not notas:
                    break

                for item in notas:
                    cab = item.get("Cabecalho") or item.get("cabecalho") or item
                    dest = (
                        item.get("Destinatario")
                        or item.get("destinatario")
                        or item.get("Tomador")
                        or item.get("tomador")
                        or {}
                    )
                    codigo_nfse = str(
                        cab.get("nCodNF")
                        or cab.get("nCodNFSe")
                        or cab.get("codigo_nfse_omie")
                        or item.get("nCodNF")
                        or ""
                    ).strip()
                    codigo_cli = str(
                        cab.get("nCodCli")
                        or cab.get("nCodigoCliente")
                        or cab.get("codigo_cliente")
                        or dest.get("nCodCli")
                        or dest.get("nCodigoCliente")
                        or dest.get("codigo_cliente")
                        or item.get("nCodCli")
                        or ""
                    ).strip()
                    cliente_id = mapa_clientes.get(codigo_cli)
                    if not cliente_id:
                        doc_dest = (
                            dest.get("cCNPJCPF")
                            or dest.get("cCNPJ")
                            or dest.get("cnpj_cpf")
                            or cab.get("cCNPJDest")
                        )
                        for dv in variantes_documento(doc_dest):
                            cliente_id = mapa_docs.get(dv)
                            if cliente_id:
                                break

                    if not codigo_nfse or not cliente_id:
                        ignorados += 1
                        continue

                    emissao = item.get("Emissao") or item.get("emissao") or {}
                    links = item.get("Links") or item.get("links") or {}
                    numero_nfse = str(cab.get("nNumeroNFSe") or cab.get("numero_nfse") or "").strip()
                    rps = str(cab.get("nNumRPS") or cab.get("rps") or "").strip() or None
                    valor = Decimal(str(cab.get("nValorNFSe") or cab.get("valor") or 0))
                    data_emissao = _parse_data(
                        cab.get("dDtEmissao")
                        or cab.get("dDtEmiss")
                        or cab.get("cDataEmissao")
                        or cab.get("dDataEmissao")
                        or cab.get("data_emissao")
                        or emissao.get("cDataEmissao")
                        or emissao.get("dDtEmissao")
                        or item.get("dDtEmissao")
                    )
                    status_local = _mapear_status_nfse(cab.get("cStatusNFSe") or cab.get("status"))
                    url_pdf = (
                        cab.get("cLinkDanfe")
                        or cab.get("cLinkNfse")
                        or links.get("cLinkDanfe")
                        or links.get("cLinkNfse")
                        or cab.get("url_pdf")
                        or item.get("cLinkDanfe")
                    )
                    url_xml = cab.get("cLinkXml") or cab.get("url_xml") or item.get("cLinkXml")

                    existente = (
                        db.query(FinanceiroNFSe)
                        .filter(
                            FinanceiroNFSe.tenant_id == tenant_id,
                            FinanceiroNFSe.codigo_nfse_omie == codigo_nfse,
                        )
                        .first()
                    )
                    if existente:
                        existente.cliente_id = cliente_id
                        existente.numero_nfse = numero_nfse
                        existente.rps = rps
                        existente.valor = valor
                        existente.data_emissao = data_emissao
                        existente.status = status_local
                        existente.url_pdf = url_pdf
                        existente.url_xml = url_xml
                        existente.atualizado_em = agora_br()
                    else:
                        db.add(
                            FinanceiroNFSe(
                                tenant_id=tenant_id,
                                cliente_id=cliente_id,
                                codigo_nfse_omie=codigo_nfse,
                                numero_nfse=numero_nfse,
                                rps=rps,
                                valor=valor,
                                data_emissao=data_emissao,
                                status=status_local,
                                url_pdf=url_pdf,
                                url_xml=url_xml,
                                atualizado_em=agora_br(),
                            )
                        )
                    vinculados += 1

                total_paginas = int(resp.get("nTotPaginas") or resp.get("total_de_paginas") or 1)
                if pagina >= total_paginas:
                    break
                pagina += 1

            db.add(
                OmieSyncLog(
                    tenant_id=tenant_id,
                    tipo_sync="nfse",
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
                    tipo_sync="nfse",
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
