"""Serviço bidirecional de Contratos de Serviço e Faturamento Recorrente (SaaS <-> Omie)."""
from __future__ import annotations

import calendar
import uuid
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID
from sqlalchemy import extract
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro import (
    FinanceiroContrato,
    FinanceiroTitulo,
    OmieClienteVinculo,
    OmieSyncLog,
)
from app.models.financeiro_gerencial import FinanceiroContaBancaria
from app.services.omie.client import OmieAPIError, OmieClient


def _fmt_data_omie(d: Optional[date]) -> Optional[str]:
    return d.strftime("%d/%m/%Y") if d else None


class OmieContratosBillingService:
    """Orquestra criação/edição de contratos na Omie, faturamento recorrente e boletos/Pix."""

    def __init__(self, client: Optional[OmieClient] = None):
        self.client = client or OmieClient()

    def _conta_omie_codigo(self, db: Session, tenant_id: UUID) -> Optional[int]:
        conta = (
            db.query(FinanceiroContaBancaria)
            .filter(
                FinanceiroContaBancaria.tenant_id == tenant_id,
                FinanceiroContaBancaria.ativa.is_(True),
                FinanceiroContaBancaria.codigo_conta_omie.isnot(None),
                FinanceiroContaBancaria.codigo_conta_omie != "",
            )
            .first()
        )
        if conta and str(conta.codigo_conta_omie).isdigit():
            return int(conta.codigo_conta_omie)
        return None

    async def criar_contrato(
        self,
        db: Session,
        tenant_id: UUID,
        cliente_id: UUID,
        valor_mensal: Decimal,
        dia_vencimento: int = 10,
        numero_contrato: Optional[str] = None,
        descricao: Optional[str] = None,
        plano_conta_id: Optional[UUID] = None,
        vigencia_inicio: Optional[date] = None,
        vigencia_fim: Optional[date] = None,
        enviar_omie: bool = True,
        codigo_categoria_omie: Optional[str] = None,
    ) -> FinanceiroContrato:
        cod_ctr_omie: Optional[str] = None
        origem = "saas"
        vig_ini = vigencia_inicio or agora_br().date()
        num_ctr = (numero_contrato or "").strip() or f"CTR-{str(uuid.uuid4())[:6].upper()}"

        if enviar_omie:
            vinculo = (
                db.query(OmieClienteVinculo)
                .filter(
                    OmieClienteVinculo.tenant_id == tenant_id,
                    OmieClienteVinculo.cliente_id == cliente_id,
                )
                .first()
            )
            if not vinculo:
                raise ValueError(
                    "Cliente ainda não vinculado à Omie. Vincule o cliente na aba Integrações antes de enviar o contrato."
                )

            cab: Dict = {
                "cCodIntCtr": f"SAAS-{str(uuid.uuid4())[:12]}",
                "nCodCli": int(vinculo.codigo_cliente_omie)
                if str(vinculo.codigo_cliente_omie).isdigit()
                else vinculo.codigo_cliente_omie,
                "cNumCtr": num_ctr[:30],
                "cCodSit": "10",
                "dVigInicial": _fmt_data_omie(vig_ini),
                "nDiaFat": max(1, min(28, int(dia_vencimento or 10))),
                "cTipoFat": "01",
                "nValTotMes": float(abs(valor_mensal)),
            }
            if vigencia_fim:
                cab["dVigFinal"] = _fmt_data_omie(vigencia_fim)
            n_cod_cc = self._conta_omie_codigo(db, tenant_id)
            if n_cod_cc:
                cab["nCodCC"] = n_cod_cc

            inf_adic: Dict = {}
            if codigo_categoria_omie:
                inf_adic["cCodCateg"] = codigo_categoria_omie
            if descricao:
                inf_adic["cObsContrato"] = descricao[:500]

            payload_omie: Dict = {"cabecalho": cab}
            if inf_adic:
                payload_omie["infAdic"] = inf_adic

            resp = await self.client.incluir_contrato(payload_omie)
            cod_ctr_omie = str(resp.get("nCodCtr") or "").strip() or None
            origem = "omie"

        contrato = FinanceiroContrato(
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            origem=origem,
            codigo_contrato_omie=cod_ctr_omie,
            numero_contrato=num_ctr[:64],
            descricao=(descricao or "").strip()[:255] or None,
            plano_conta_id=plano_conta_id,
            valor_mensal=abs(Decimal(valor_mensal)),
            dia_vencimento=max(1, min(28, int(dia_vencimento or 10))),
            status="ativo",
            vigencia_inicio=vig_ini,
            vigencia_fim=vigencia_fim,
            atualizado_em=agora_br(),
        )
        db.add(contrato)
        db.commit()
        db.refresh(contrato)
        return contrato

    async def atualizar_contrato(
        self,
        db: Session,
        tenant_id: UUID,
        contrato_id: UUID,
        dados: Dict,
        enviar_omie: bool = True,
    ) -> FinanceiroContrato:
        contrato = (
            db.query(FinanceiroContrato)
            .filter(FinanceiroContrato.id == contrato_id, FinanceiroContrato.tenant_id == tenant_id)
            .first()
        )
        if not contrato:
            raise ValueError("Contrato não encontrado.")

        for campo in ("numero_contrato", "descricao", "plano_conta_id", "dia_vencimento", "status", "vigencia_inicio", "vigencia_fim"):
            if campo in dados and dados[campo] is not None:
                setattr(contrato, campo, dados[campo])
        if dados.get("valor_mensal") is not None:
            contrato.valor_mensal = abs(Decimal(dados["valor_mensal"]))

        if enviar_omie and getattr(contrato, "codigo_contrato_omie", None):
            cod_num = int(contrato.codigo_contrato_omie) if str(contrato.codigo_contrato_omie).isdigit() else contrato.codigo_contrato_omie
            cab_alter: Dict = {
                "nCodCtr": cod_num,
                "nValTotMes": float(contrato.valor_mensal or 0),
                "nDiaFat": int(contrato.dia_vencimento or 10),
                "cCodSit": "10" if contrato.status == "ativo" else "20",
            }
            if contrato.vigencia_fim:
                cab_alter["dVigFinal"] = _fmt_data_omie(contrato.vigencia_fim)
            await self.client.alterar_contrato({"cabecalho": cab_alter})

        contrato.atualizado_em = agora_br()
        db.commit()
        return contrato

    async def faturar_competencia(
        self,
        db: Session,
        tenant_id: UUID,
        ano: int,
        mes: int,
        contrato_ids: Optional[List[UUID]] = None,
        enviar_omie: bool = True,
        executado_por: str = "sistema",
    ) -> Dict:
        """Gera cobranças da competência (idempotente por contrato/mês) e aciona faturamento Omie."""
        q = db.query(FinanceiroContrato).filter(
            FinanceiroContrato.tenant_id == tenant_id,
            FinanceiroContrato.status == "ativo",
        )
        if contrato_ids:
            q = q.filter(FinanceiroContrato.id.in_(contrato_ids))
        contratos = q.all()

        faturados = 0
        ignorados_idempotencia = 0
        erros: List[str] = []
        ultimo_dia = calendar.monthrange(ano, mes)[1]

        for ctr in contratos:
            ja_existe = (
                db.query(FinanceiroTitulo.id)
                .filter(
                    FinanceiroTitulo.tenant_id == tenant_id,
                    FinanceiroTitulo.contrato_id == ctr.id,
                    FinanceiroTitulo.status != "cancelado",
                    extract("year", FinanceiroTitulo.data_vencimento) == ano,
                    extract("month", FinanceiroTitulo.data_vencimento) == mes,
                )
                .first()
            )
            if ja_existe:
                ignorados_idempotencia += 1
                continue

            dia = max(1, min(ultimo_dia, int(ctr.dia_vencimento or 10)))
            venc = date(ano, mes, dia)

            if enviar_omie and getattr(ctr, "codigo_contrato_omie", None):
                try:
                    lote_id = f"SAAS-{ano}{mes:02d}-{str(ctr.id)[:8]}"
                    n_cod = int(ctr.codigo_contrato_omie) if str(ctr.codigo_contrato_omie).isdigit() else None
                    if n_cod is not None:
                        await self.client.faturar_lote_contrato(codigo_lote=lote_id, n_cod_ctr=n_cod)
                except OmieAPIError as exc:
                    erros.append(f"Contrato {ctr.numero_contrato or ctr.id}: {exc}")
                    continue

            doc = f"CTR-{ctr.numero_contrato or str(ctr.id)[:6]}-{mes:02d}{ano}"
            db.add(
                FinanceiroTitulo(
                    tenant_id=tenant_id,
                    natureza="receber",
                    origem="omie" if (enviar_omie and ctr.codigo_contrato_omie) else (ctr.origem or "saas"),
                    cliente_id=ctr.cliente_id,
                    contrato_id=ctr.id,
                    plano_conta_id=getattr(ctr, "plano_conta_id", None),
                    numero_documento=doc[:64],
                    descricao=ctr.descricao or f"Honorários {mes:02d}/{ano}",
                    valor=ctr.valor_mensal,
                    data_vencimento=venc,
                    status="aberto",
                    atualizado_em=agora_br(),
                )
            )
            faturados += 1

        db.add(
            OmieSyncLog(
                tenant_id=tenant_id,
                tipo_sync="faturamento_contratos",
                status="sucesso" if not erros else "erro",
                vinculados=faturados,
                ignorados=ignorados_idempotencia,
                erro_detalhe="; ".join(erros)[:1000] if erros else None,
                executado_por=executado_por,
                executado_em=agora_br(),
            )
        )
        db.commit()
        return {
            "faturados": faturados,
            "ignorados_ja_faturados": ignorados_idempotencia,
            "erros": erros,
        }

    async def obter_boleto_omie_titulo(
        self,
        db: Session,
        tenant_id: UUID,
        titulo_id: UUID,
        gerar_se_ausente: bool = True,
    ) -> Dict:
        """Obtém (ou solicita geração) do boleto e Pix de um título sincronizado com a Omie."""
        titulo = (
            db.query(FinanceiroTitulo)
            .filter(FinanceiroTitulo.id == titulo_id, FinanceiroTitulo.tenant_id == tenant_id)
            .first()
        )
        if not titulo:
            raise ValueError("Título não encontrado.")
        if not getattr(titulo, "codigo_lancamento_omie", None):
            raise ValueError("Este título não possui lançamento vinculado na Omie.")

        n_cod = int(titulo.codigo_lancamento_omie)
        try:
            resp = await self.client.obter_boleto(n_cod)
        except OmieAPIError:
            if not gerar_se_ausente:
                raise
            resp = await self.client.gerar_boleto(n_cod)

        titulo.link_boleto = resp.get("cLinkBoleto") or titulo.link_boleto
        titulo.codigo_barras = resp.get("cCodBarras") or titulo.codigo_barras
        titulo.pix_copia_cola = resp.get("cPix") or titulo.pix_copia_cola
        titulo.atualizado_em = agora_br()
        db.commit()

        return {
            "titulo_id": str(titulo.id),
            "link_boleto": titulo.link_boleto,
            "codigo_barras": titulo.codigo_barras,
            "pix_copia_cola": titulo.pix_copia_cola,
        }
