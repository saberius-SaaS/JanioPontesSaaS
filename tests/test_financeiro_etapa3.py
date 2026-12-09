"""Testes unitários síncronos e mockados para Etapa 3: Títulos, Fornecedores, Contratos Omie e Webhook."""
import asyncio
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.services.financeiro.cron_financeiro import executar_rotina_financeira_agendada
from app.services.financeiro.titulos_contratos_service import (
    atualizar_titulos_vencidos,
    baixar_titulo_gerencial,
    cancelar_titulo_gerencial,
    estornar_baixa_titulo,
)
from app.services.omie.contratos_billing_service import OmieContratosBillingService


def test_baixar_com_juros_e_desconto_e_estornar_baixa():
    titulo_id = uuid.uuid4()
    titulo = SimpleNamespace(
        id=titulo_id,
        natureza="pagar",
        origem="manual",
        cliente_id=None,
        fornecedor_nome="CEMIG",
        plano_conta_id=uuid.uuid4(),
        conta_bancaria_id=None,
        numero_documento="FAT-1",
        descricao="Energia",
        valor=Decimal("500.00"),
        juros=Decimal("0"),
        desconto=Decimal("0"),
        valor_pago=None,
        data_vencimento=date(2030, 12, 10),
        data_pagamento=None,
        status="aberto",
        atualizado_em=None,
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = titulo

    res = baixar_titulo_gerencial(
        db=db_mock,
        tenant_id=uuid.uuid4(),
        titulo_id=titulo_id,
        data_pagamento=date(2030, 12, 12),
        valor_pago=None,
        conta_bancaria_id=uuid.uuid4(),
        criado_por="admin@teste.com",
        juros=Decimal("25.00"),
        desconto=Decimal("10.00"),
    )
    assert res.status == "pago"
    assert res.valor_pago == Decimal("515.00")

    mov_gerada = SimpleNamespace(id=uuid.uuid4(), identificador_externo=None, titulo_id=titulo_id, conciliado=True)
    db_mock.query.return_value.filter.return_value.all.return_value = [mov_gerada]
    res_est = estornar_baixa_titulo(db=db_mock, tenant_id=uuid.uuid4(), titulo_id=titulo_id)
    assert res_est.status == "aberto"
    assert res_est.valor_pago is None
    db_mock.delete.assert_called_once_with(mov_gerada)


def test_cancelar_e_atualizar_titulos_vencidos():
    titulo = SimpleNamespace(id=uuid.uuid4(), status="aberto", atualizado_em=None)
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = titulo
    res = cancelar_titulo_gerencial(db=db_mock, tenant_id=uuid.uuid4(), titulo_id=titulo.id)
    assert res.status == "cancelado"

    db_mock.query.return_value.filter.return_value.update.return_value = 4
    qtd = atualizar_titulos_vencidos(db=db_mock)
    assert qtd == 4


def test_omie_criar_contrato_e_faturar_competencia_idempotente():
    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()
    vinculo = SimpleNamespace(codigo_cliente_omie="1234", cliente_id=cliente_id)
    conta_omie = SimpleNamespace(codigo_conta_omie="987")

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.side_effect = [vinculo, conta_omie]

    omie_client = MagicMock()
    omie_client.incluir_contrato = AsyncMock(return_value={"nCodCtr": 777001})
    omie_client.faturar_lote_contrato = AsyncMock(return_value={"cCodStatus": "0"})

    service = OmieContratosBillingService(client=omie_client)
    ctr = asyncio.run(
        service.criar_contrato(
            db=db_mock,
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            valor_mensal=Decimal("2200.00"),
            dia_vencimento=15,
            enviar_omie=True,
        )
    )
    assert ctr.codigo_contrato_omie == "777001"
    assert ctr.origem == "omie"

    ctr_existente = SimpleNamespace(
        id=uuid.uuid4(),
        cliente_id=cliente_id,
        origem="omie",
        codigo_contrato_omie="777001",
        numero_contrato="CTR-01",
        descricao="Honorários",
        plano_conta_id=None,
        valor_mensal=Decimal("2200.00"),
        dia_vencimento=15,
    )
    db_mock.query.return_value.filter.return_value.all.return_value = [ctr_existente]
    db_mock.query.return_value.filter.return_value.first.side_effect = [None]

    fat = asyncio.run(
        service.faturar_competencia(
            db=db_mock,
            tenant_id=tenant_id,
            ano=2026,
            mes=12,
            enviar_omie=True,
            executado_por="admin@teste.com",
        )
    )
    assert fat["faturados"] == 1
    assert fat["erros"] == []
    omie_client.faturar_lote_contrato.assert_awaited_once()


def test_obter_boleto_omie_titulo_persiste_link_e_pix():
    titulo = SimpleNamespace(
        id=uuid.uuid4(),
        codigo_lancamento_omie="888999",
        link_boleto=None,
        codigo_barras=None,
        pix_copia_cola=None,
        atualizado_em=None,
    )
    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = titulo

    omie_client = MagicMock()
    omie_client.obter_boleto = AsyncMock(
        return_value={
            "cLinkBoleto": "https://omie.com.br/boleto.pdf",
            "cCodBarras": "34191.09008",
            "cPix": "000201010212...",
        }
    )

    service = OmieContratosBillingService(client=omie_client)
    res = asyncio.run(
        service.obter_boleto_omie_titulo(
            db=db_mock,
            tenant_id=uuid.uuid4(),
            titulo_id=titulo.id,
        )
    )
    assert res["link_boleto"] == "https://omie.com.br/boleto.pdf"
    assert titulo.pix_copia_cola == "000201010212..."
    db_mock.commit.assert_called()


def test_executar_rotina_financeira_agendada_atualiza_vencidos():
    db_mock = MagicMock()
    with patch("app.services.financeiro.cron_financeiro.atualizar_titulos_vencidos", return_value=3), \
         patch("app.services.financeiro.cron_financeiro.settings") as mock_settings:
        mock_settings.OMIE_APP_KEY = ""
        mock_settings.OMIE_APP_SECRET = ""
        res = asyncio.run(executar_rotina_financeira_agendada(db_mock))
    assert res["titulos_marcados_vencidos"] == 3
    assert res["tenants_sincronizados"] == 0
