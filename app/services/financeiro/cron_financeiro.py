"""Rotina agendada do Módulo Financeiro: atualização de vencidos e sync incremental Omie."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Dict
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.timezone import hoje_br
from app.models.financeiro import OmieClienteVinculo
from app.models.financeiro_gerencial import FinanceiroContaBancaria
from app.services.financeiro.titulos_contratos_service import atualizar_titulos_vencidos
from app.services.omie.sync_contratos_titulos import OmieContratosTitulosSync
from app.services.omie.sync_movimentos import OmieMovimentosSync
from app.services.omie.sync_nfse import OmieNFSeSync

log = logging.getLogger(__name__)


async def executar_rotina_financeira_agendada(db: Session) -> Dict:
    """Atualiza títulos vencidos e sincroniza dados recentes da Omie para tenants configurados."""
    vencidos_atualizados = atualizar_titulos_vencidos(db=db, tenant_id=None)
    resumo = {
        "titulos_marcados_vencidos": vencidos_atualizados,
        "tenants_sincronizados": 0,
        "erros": [],
    }

    if not (settings.OMIE_APP_KEY and settings.OMIE_APP_SECRET):
        return resumo

    tenants_omie = {
        row[0]
        for row in db.query(FinanceiroContaBancaria.tenant_id)
        .filter(
            FinanceiroContaBancaria.ativa.is_(True),
            FinanceiroContaBancaria.codigo_conta_omie.isnot(None),
        )
        .all()
    } | {
        row[0] for row in db.query(OmieClienteVinculo.tenant_id).distinct().all()
    }

    data_recente = (hoje_br() - timedelta(days=7)).strftime("%d/%m/%Y")
    for tid in tenants_omie:
        try:
            ct_sync = OmieContratosTitulosSync()
            await ct_sync.sincronizar_titulos(db=db, tenant_id=tid, executado_por="scheduler")
            await OmieNFSeSync().sincronizar_nfse(db=db, tenant_id=tid, executado_por="scheduler")
            try:
                await OmieMovimentosSync().sincronizar_movimentos(
                    db=db,
                    tenant_id=tid,
                    executado_por="scheduler",
                    data_inicio=data_recente,
                )
            except ValueError:
                pass
            resumo["tenants_sincronizados"] += 1
        except Exception as exc:
            log.warning(f"[FINANCEIRO CRON] Erro ao sincronizar tenant {tid}: {exc}")
            resumo["erros"].append(str(exc)[:200])

    return resumo
