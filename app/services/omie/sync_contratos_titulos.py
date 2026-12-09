"""Sincronização de Contratos de Serviço e Contas a Receber (Títulos) da Omie."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro import (
    FinanceiroContrato,
    FinanceiroTitulo,
    OmieClienteVinculo,
    OmieSyncLog,
)
from app.services.omie.client import OmieClient


def _parse_data_omie(valor: Optional[str]) -> Optional[date]:
    if not valor:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(valor).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _mapear_status_titulo(status_omie: Optional[str], data_venc: Optional[date]) -> str:
    s = (status_omie or "").strip().upper()
    if s in ("RECEBIDO", "LIQUIDADO", "PAGO", "BAIXADO"):
        return "pago"
    if s in ("CANCELADO",):
        return "cancelado"
    if data_venc and data_venc < agora_br().date():
        return "vencido"
    return "aberto"


class OmieContratosTitulosSync:
    """Sincroniza contratos e contas a receber da Omie para o espelho local."""

    def __init__(self, client: Optional[OmieClient] = None):
        self.client = client or OmieClient()

    def _mapa_vinculos(self, db: Session, tenant_id: UUID) -> Dict[str, UUID]:
        vinculos = db.query(OmieClienteVinculo).filter(OmieClienteVinculo.tenant_id == tenant_id).all()
        return {v.codigo_cliente_omie: v.cliente_id for v in vinculos}

    async def sincronizar_contratos(
        self,
        db: Session,
        tenant_id: UUID,
        executado_por: str = "sistema",
    ) -> Dict[str, int]:
        pagina = 1
        vinculados = 0
        ignorados = 0
        mapa_clientes = self._mapa_vinculos(db, tenant_id)
        contratos_existentes = {
            c.codigo_contrato_omie: c
            for c in db.query(FinanceiroContrato)
            .filter(FinanceiroContrato.tenant_id == tenant_id)
            .all()
            if getattr(c, "codigo_contrato_omie", None)
        }

        try:
            while True:
                resp = await self.client.listar_contratos(pagina=pagina, registros_por_pagina=500)
                contratos = resp.get("contratoCadastro") or []
                if not contratos:
                    break

                for item in contratos:
                    cab = item.get("cabecalho") or {}
                    codigo_contrato = str(cab.get("nCodCtr") or "").strip()
                    codigo_cli = str(cab.get("nCodCli") or "").strip()
                    cliente_id = mapa_clientes.get(codigo_cli)

                    if not codigo_contrato or not cliente_id:
                        ignorados += 1
                        continue

                    status_omie = str(cab.get("cCodSit") or "").strip()
                    status_local = "ativo" if status_omie in ("10", "ATIVO", "") else "suspenso"
                    valor_mensal = Decimal(str(cab.get("nValTotMes") or 0))

                    existente = contratos_existentes.get(codigo_contrato)
                    if existente:
                        existente.cliente_id = cliente_id
                        existente.numero_contrato = str(cab.get("cNumCtr") or "")
                        existente.valor_mensal = valor_mensal
                        existente.dia_vencimento = cab.get("nDiaFat")
                        existente.status = status_local
                        existente.vigencia_inicio = _parse_data_omie(cab.get("dVigInicial"))
                        existente.vigencia_fim = _parse_data_omie(cab.get("dVigFinal"))
                        existente.atualizado_em = agora_br()
                    else:
                        novo = FinanceiroContrato(
                            tenant_id=tenant_id,
                            cliente_id=cliente_id,
                            codigo_contrato_omie=codigo_contrato,
                            numero_contrato=str(cab.get("cNumCtr") or ""),
                            valor_mensal=valor_mensal,
                            dia_vencimento=cab.get("nDiaFat"),
                            status=status_local,
                            vigencia_inicio=_parse_data_omie(cab.get("dVigInicial")),
                            vigencia_fim=_parse_data_omie(cab.get("dVigFinal")),
                            atualizado_em=agora_br(),
                        )
                        db.add(novo)
                        contratos_existentes[codigo_contrato] = novo
                    vinculados += 1

                total_paginas = int(resp.get("total_de_paginas") or 1)
                if pagina >= total_paginas:
                    break
                pagina += 1

            db.add(
                OmieSyncLog(
                    tenant_id=tenant_id,
                    tipo_sync="contratos",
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
                    tipo_sync="contratos",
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

    async def sincronizar_titulos(
        self,
        db: Session,
        tenant_id: UUID,
        executado_por: str = "sistema",
    ) -> Dict[str, int]:
        pagina = 1
        vinculados = 0
        ignorados = 0
        mapa_clientes = self._mapa_vinculos(db, tenant_id)
        titulos_existentes = {
            t.codigo_lancamento_omie: t
            for t in db.query(FinanceiroTitulo)
            .filter(FinanceiroTitulo.tenant_id == tenant_id)
            .all()
            if getattr(t, "codigo_lancamento_omie", None)
        }

        try:
            while True:
                resp = await self.client.listar_contas_receber(pagina=pagina, registros_por_pagina=500)
                titulos = resp.get("conta_receber_cadastro") or []
                if not titulos:
                    break

                for item in titulos:
                    codigo_lanc = str(item.get("codigo_lancamento_omie") or "").strip()
                    codigo_cli = str(item.get("codigo_cliente_fornecedor") or "").strip()
                    cliente_id = mapa_clientes.get(codigo_cli)
                    data_venc = _parse_data_omie(item.get("data_vencimento"))

                    if not codigo_lanc or not cliente_id or not data_venc:
                        ignorados += 1
                        continue

                    status_local = _mapear_status_titulo(item.get("status_titulo"), data_venc)
                    valor = Decimal(str(item.get("valor_documento") or 0))
                    data_pag = _parse_data_omie(item.get("data_pagamento"))
                    cod_barras = item.get("codigo_barras_ficha_compensacao") or item.get("cCodBarras")
                    link_bol = item.get("cLinkBoleto") or item.get("link_boleto")
                    pix_code = item.get("cPix") or item.get("pix_copia_cola")

                    existente = titulos_existentes.get(codigo_lanc)
                    if existente:
                        existente.cliente_id = cliente_id
                        existente.numero_documento = str(item.get("numero_documento") or "")
                        existente.valor = valor
                        existente.data_vencimento = data_venc
                        existente.data_pagamento = data_pag
                        existente.status = status_local
                        existente.codigo_barras = cod_barras
                        if link_bol:
                            existente.link_boleto = link_bol
                        if pix_code:
                            existente.pix_copia_cola = pix_code
                        existente.atualizado_em = agora_br()
                    else:
                        novo_t = FinanceiroTitulo(
                            tenant_id=tenant_id,
                            cliente_id=cliente_id,
                            codigo_lancamento_omie=codigo_lanc,
                            numero_documento=str(item.get("numero_documento") or ""),
                            valor=valor,
                            data_vencimento=data_venc,
                            data_pagamento=data_pag,
                            status=status_local,
                            codigo_barras=cod_barras,
                            link_boleto=link_bol,
                            pix_copia_cola=pix_code,
                            atualizado_em=agora_br(),
                        )
                        db.add(novo_t)
                        titulos_existentes[codigo_lanc] = novo_t
                    vinculados += 1

                total_paginas = int(resp.get("total_de_paginas") or 1)
                if pagina >= total_paginas:
                    break
                pagina += 1

            db.add(
                OmieSyncLog(
                    tenant_id=tenant_id,
                    tipo_sync="titulos",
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
                    tipo_sync="titulos",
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
