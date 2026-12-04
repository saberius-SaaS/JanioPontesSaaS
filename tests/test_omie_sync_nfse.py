"""Testes unitários isolados para OmieNFSeSync (100% mockados, síncronos)."""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

from app.services.omie.sync_nfse import OmieNFSeSync


def test_sincronizar_nfse_cria_registro_para_cliente_vinculado():
    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    vinculo_mock = MagicMock()
    vinculo_mock.codigo_cliente_omie = "1001"
    vinculo_mock.cliente_id = cliente_id

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.all.return_value = [vinculo_mock]
    db_mock.query.return_value.filter.return_value.first.return_value = None

    omie_client_mock = MagicMock()
    omie_client_mock.listar_nfse = AsyncMock(
        return_value={
            "nTotPaginas": 1,
            "nfseEncontradas": [
                {
                    "Cabecalho": {
                        "nCodNF": 555,
                        "nCodCli": 1001,
                        "nNumeroNFSe": "2026001",
                        "nNumRPS": "10",
                        "nValorNFSe": 1500.0,
                        "dDtEmissao": "04/12/2026",
                        "cStatusNFSe": "EMITIDA",
                    }
                },
                {
                    "Cabecalho": {
                        "nCodNF": 556,
                        "nCodCli": 9999,
                        "nNumeroNFSe": "2026002",
                    }
                },
            ],
        }
    )

    service = OmieNFSeSync(client=omie_client_mock)
    resumo = asyncio.run(service.sincronizar_nfse(db_mock, tenant_id, executado_por="admin@teste.com"))

    assert resumo == {"vinculados": 1, "ignorados": 1}
    assert db_mock.add.call_count == 2
    db_mock.commit.assert_called_once()
