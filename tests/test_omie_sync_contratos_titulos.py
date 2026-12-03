"""Testes unitários isolados para sincronização de contratos e títulos Omie (100% mockados, síncronos)."""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

from app.services.omie.sync_contratos_titulos import OmieContratosTitulosSync


def test_sincronizar_contratos_cria_contrato_e_log():
    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    vinculo_mock = MagicMock()
    vinculo_mock.codigo_cliente_omie = "1001"
    vinculo_mock.cliente_id = cliente_id

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [vinculo_mock]
    db_mock.query.return_value.filter.return_value.first.return_value = None

    omie_client_mock = MagicMock()
    omie_client_mock.listar_contratos = AsyncMock(
        return_value={
            "pagina": 1,
            "total_de_paginas": 1,
            "contratoCadastro": [
                {
                    "cabecalho": {
                        "nCodCtr": 500,
                        "nCodCli": 1001,
                        "cNumCtr": "CTR-01",
                        "nValTotMes": 1500.00,
                        "nDiaFat": 10,
                        "cCodSit": "10",
                        "dVigInicial": "01/01/2026",
                    }
                }
            ],
        }
    )

    service = OmieContratosTitulosSync(client=omie_client_mock)
    res = asyncio.run(service.sincronizar_contratos(db_mock, tenant_id, executado_por="admin@teste.com"))

    assert res == {"vinculados": 1, "ignorados": 0}
    assert db_mock.add.call_count == 2  # 1 contrato + 1 OmieSyncLog
    db_mock.commit.assert_called_once()


def test_sincronizar_titulos_cria_titulo_e_log():
    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    vinculo_mock = MagicMock()
    vinculo_mock.codigo_cliente_omie = "1001"
    vinculo_mock.cliente_id = cliente_id

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [vinculo_mock]
    db_mock.query.return_value.filter.return_value.first.return_value = None

    omie_client_mock = MagicMock()
    omie_client_mock.listar_contas_receber = AsyncMock(
        return_value={
            "pagina": 1,
            "total_de_paginas": 1,
            "conta_receber_cadastro": [
                {
                    "codigo_lancamento_omie": 9001,
                    "codigo_cliente_fornecedor": 1001,
                    "numero_documento": "DOC-01",
                    "valor_documento": 1500.00,
                    "data_vencimento": "10/12/2026",
                    "status_titulo": "RECEBIDO",
                    "data_pagamento": "10/12/2026",
                }
            ],
        }
    )

    service = OmieContratosTitulosSync(client=omie_client_mock)
    res = asyncio.run(service.sincronizar_titulos(db_mock, tenant_id, executado_por="admin@teste.com"))

    assert res == {"vinculados": 1, "ignorados": 0}
    assert db_mock.add.call_count == 2  # 1 titulo + 1 OmieSyncLog
    db_mock.commit.assert_called_once()
