"""Testes unitários síncronos e mockados para sincronização de movimentos da conta Omie."""
import asyncio
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.services.omie.sync_movimentos import OmieMovimentosSync


def test_sincronizar_movimentos_omie_deduplica_e_aplica_regras():
    tenant_id = uuid.uuid4()
    conta_omie = SimpleNamespace(id=uuid.uuid4(), nome="Conta Omie Cobrança")
    plano_tarifa = uuid.uuid4()
    regra = SimpleNamespace(texto_contem="TARIFA", tipo_movimento="saida", plano_conta_id=plano_tarifa)

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = conta_omie
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = [regra]
    db_mock.query.return_value.filter.return_value.all.side_effect = [
        [],  # DeParaOmie
        [("omie:9001",)],  # Já existente
    ]

    omie_client = MagicMock()
    omie_client.listar_movimentos = AsyncMock(
        return_value={
            "nTotPaginas": 1,
            "movimentos": [
                {
                    "detalhes": {
                        "nCodMovCC": 9001,
                        "cNatureza": "C",
                        "nValorMovCC": 1500.00,
                        "dDtPagamento": "05/12/2026",
                        "cObs": "Recebimento já importado",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": 9002,
                        "cNatureza": "D",
                        "nValorMovCC": 12.50,
                        "dDtPagamento": "06/12/2026",
                        "cObs": "TARIFA BOLETO OMIE",
                    }
                },
            ],
        }
    )

    service = OmieMovimentosSync(client=omie_client)
    res = asyncio.run(
        service.sincronizar_movimentos(
            db=db_mock, tenant_id=tenant_id, executado_por="admin@teste.com"
        )
    )

    assert res == {"vinculados": 1, "ignorados": 1}
    mov_criado = db_mock.add.call_args_list[0].args[0]
    assert mov_criado.origem == "omie"
    assert mov_criado.tipo == "saida"
    assert mov_criado.valor == Decimal("12.5")
    assert mov_criado.plano_conta_id == plano_tarifa
    assert mov_criado.conciliado is True


def test_sincronizar_movimentos_omie_respeita_data_corte_e_cancelados():
    tenant_id = uuid.uuid4()
    conta_omie = SimpleNamespace(id=uuid.uuid4(), nome="Omie - Cobrança")

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.first.return_value = conta_omie
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = []
    db_mock.query.return_value.filter.return_value.all.side_effect = [[], []]

    omie_client = MagicMock()
    omie_client.listar_movimentos = AsyncMock(
        return_value={
            "nTotPaginas": 1,
            "movimentos": [
                {
                    "detalhes": {
                        "nCodMovCC": 1001,
                        "cNatureza": "D",
                        "nValorMovCC": 5000.00,
                        "dDtPagamento": "30/11/2026",
                        "cObs": "Movimento antigo antes do corte",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": 1002,
                        "cNatureza": "C",
                        "cStatus": "CANCELADO",
                        "nValorMovCC": 900.00,
                        "dDtPagamento": "02/12/2026",
                        "cObs": "Título cancelado",
                    }
                },
                {
                    "detalhes": {
                        "nCodMovCC": 1003,
                        "cNatureza": "C",
                        "nValorMovCC": 1200.00,
                        "dDtPagamento": "01/12/2026",
                        "cObs": "Recebimento válido no corte",
                    }
                },
            ],
        }
    )

    service = OmieMovimentosSync(client=omie_client)
    res = asyncio.run(
        service.sincronizar_movimentos(
            db=db_mock, tenant_id=tenant_id, executado_por="admin@teste.com"
        )
    )

    assert res == {"vinculados": 1, "ignorados": 2}
    omie_client.listar_movimentos.assert_awaited_once_with(
        pagina=1,
        registros_por_pagina=50,
        data_inicio="01/12/2026",
        data_fim=None,
    )


def test_omie_client_listar_movimentos_usa_tags_mflistarrequest():
    from app.services.omie.client import OmieClient

    client = OmieClient(app_key="k", app_secret="s")
    client.call = AsyncMock(return_value={"movimentos": []})

    asyncio.run(
        client.listar_movimentos(
            pagina=1,
            registros_por_pagina=50,
            data_inicio="01/12/2026",
            data_fim="31/12/2026",
        )
    )

    client.call.assert_awaited_once_with(
        "financas/mf/",
        "ListarMovimentos",
        {
            "nPagina": 1,
            "nRegPorPagina": 50,
            "dDtPagtoDe": "01/12/2026",
            "dDtPagtoAte": "31/12/2026",
        },
    )
