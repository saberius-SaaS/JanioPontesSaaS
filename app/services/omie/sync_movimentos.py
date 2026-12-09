"""Sincronização de Movimentos Financeiros da conta corrente Omie para FinanceiroMovimentacao."""
from __future__ import annotations

import hashlib
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.core.timezone import agora_br
from app.models.financeiro import OmieSyncLog
from app.models.financeiro_gerencial import (
    FinanceiroContaBancaria,
    FinanceiroDeParaOmie,
    FinanceiroMovimentacao,
)
from app.services.financeiro.movimentos_classifier_helper import (
    eh_linha_saldo_bancario,
    eh_transferencia_automatica,
)
from app.services.financeiro.regras_classificacao_service import (
    carregar_regras_ativas,
    encontrar_plano_por_regra,
)
from app.services.omie.client import OmieClient


def _parse_data(valor: Optional[str]) -> date:
    if valor:
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(valor).strip()[:10], fmt).date()
            except ValueError:
                continue
    return agora_br().date()


def _determinar_tipo_movimento(det: Dict, val_bruto: Decimal) -> str:
    """Determina se o movimento Omie é 'entrada' ou 'saida' a partir de cNatureza, cGrupo e sinal."""
    nat = str(det.get("cNatureza") or "").strip().upper()
    if nat in ("R", "C", "E", "RECEBER", "CREDITO", "ENTRADA"):
        return "entrada"
    if nat in ("P", "D", "S", "PAGAR", "DEBITO", "SAIDA"):
        return "saida"

    grupo = str(det.get("cGrupo") or "").strip().upper()
    if grupo in ("CONTA_A_RECEBER", "CONTA_CORRENTE_REC") or "RECEBER" in grupo or grupo.endswith("_REC"):
        return "entrada"
    if grupo in ("CONTA_A_PAGAR", "CONTA_CORRENTE_PAG") or "PAGAR" in grupo or grupo.endswith("_PAG"):
        return "saida"

    return "entrada" if val_bruto > 0 else "saida"


class OmieMovimentosSync:
    """Importa movimentações da conta Omie com deduplicação e classificação automática."""

    def __init__(self, client: Optional[OmieClient] = None):
        self.client = client or OmieClient()

    def _resolver_conta_omie(self, db: Session, tenant_id: UUID) -> FinanceiroContaBancaria:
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
        if not conta:
            conta = (
                db.query(FinanceiroContaBancaria)
                .filter(
                    FinanceiroContaBancaria.tenant_id == tenant_id,
                    FinanceiroContaBancaria.ativa.is_(True),
                    FinanceiroContaBancaria.nome.ilike("%omie%"),
                )
                .first()
            )
        if not conta:
            raise ValueError(
                "Nenhuma conta bancária ativa vinculada à Omie foi encontrada. Configure o Código Conta Omie."
            )
        return conta

    async def sincronizar_movimentos(
        self,
        db: Session,
        tenant_id: UUID,
        executado_por: str = "sistema",
        data_inicio: Optional[str] = "01/12/2026",
        data_fim: Optional[str] = None,
    ) -> Dict[str, int]:
        vinculados = 0
        ignorados = 0
        data_corte = _parse_data(data_inicio) if data_inicio else None
        try:
            conta = self._resolver_conta_omie(db, tenant_id)
            regras = carregar_regras_ativas(db=db, tenant_id=tenant_id)
            depara = {
                str(d.codigo_categoria_omie).strip(): d.plano_conta_id
                for d in db.query(FinanceiroDeParaOmie)
                .filter(FinanceiroDeParaOmie.tenant_id == tenant_id)
                .all()
            }
            existentes = {
                str(r[0])
                for r in db.query(FinanceiroMovimentacao.identificador_externo)
                .filter(
                    FinanceiroMovimentacao.tenant_id == tenant_id,
                    FinanceiroMovimentacao.conta_bancaria_id == conta.id,
                    FinanceiroMovimentacao.identificador_externo.isnot(None),
                )
                .all()
                if r and isinstance(r[0], str)
            }

            pagina = 1
            while True:
                resp = await self.client.listar_movimentos(
                    pagina=pagina,
                    registros_por_pagina=50,
                    data_inicio=data_inicio,
                    data_fim=data_fim,
                )
                movs = resp.get("movimentos") or []
                if not movs:
                    break

                for item in movs:
                    det = item.get("detalhes") or item
                    resumo = item.get("resumo") or {}
                    if str(det.get("cStatus") or "").upper() == "CANCELADO":
                        ignorados += 1
                        continue
                    grupo_item = str(det.get("cGrupo") or "").strip().upper()
                    if grupo_item in ("CONTA_A_RECEBER", "CONTA_A_PAGAR") or (
                        not det.get("nCodMovCC") and det.get("nCodTitulo")
                    ):
                        ignorados += 1
                        continue
                    cod_cc_alvo = str(getattr(conta, "codigo_conta_omie", "") or "").strip()
                    cod_cc_item = str(det.get("nCodCC") or "").strip()
                    if cod_cc_alvo and cod_cc_item and cod_cc_item != cod_cc_alvo:
                        ignorados += 1
                        continue
                    val_bruto = Decimal(
                        str(det.get("nValorMovCC") or resumo.get("nValPago") or det.get("nValor") or 0)
                    )
                    if val_bruto == Decimal("0"):
                        ignorados += 1
                        continue

                    tipo_mov = _determinar_tipo_movimento(det, val_bruto)
                    valor_abs = abs(val_bruto)
                    data_mov = _parse_data(det.get("dDtPagamento") or det.get("dDtLanc") or det.get("dDtEmissao"))
                    if data_corte and data_mov < data_corte:
                        ignorados += 1
                        continue
                    descricao = (
                        det.get("cObs")
                        or det.get("cHistorico")
                        or det.get("cNumDocFiscal")
                        or "Movimento Omie"
                    ).strip()[:500]
                    if eh_linha_saldo_bancario(descricao):
                        ignorados += 1
                        continue

                    cod_mov = str(det.get("nCodMovCC") or det.get("nCodTitulo") or "").strip()
                    if cod_mov:
                        ext_id = f"omie:{cod_mov}"
                    else:
                        raw = f"{data_mov.isoformat()}|{tipo_mov}|{valor_abs}|{descricao[:150]}"
                        ext_id = f"omie:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]}"

                    if ext_id in existentes:
                        ignorados += 1
                        continue
                    existentes.add(ext_id)

                    eh_transf = eh_transferencia_automatica(
                        descricao,
                        c_grupo=str(det.get("cGrupo") or ""),
                        c_tipo=str(det.get("cTipo") or ""),
                    )
                    cod_cat = str(det.get("cCodCateg") or "").strip()
                    plano_id = (
                        None
                        if eh_transf
                        else (depara.get(cod_cat) or encontrar_plano_por_regra(regras, descricao, tipo_mov))
                    )

                    db.add(
                        FinanceiroMovimentacao(
                            tenant_id=tenant_id,
                            conta_bancaria_id=conta.id,
                            plano_conta_id=plano_id,
                            origem="omie",
                            tipo=tipo_mov,
                            valor=valor_abs,
                            data_competencia=data_mov,
                            data_caixa=data_mov,
                            descricao=descricao,
                            identificador_externo=ext_id,
                            afeta_resultado=not eh_transf,
                            conciliado=eh_transf,
                            criado_por=executado_por,
                            criado_em=agora_br(),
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
                    tipo_sync="movimentos",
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
                    tipo_sync="movimentos",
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
