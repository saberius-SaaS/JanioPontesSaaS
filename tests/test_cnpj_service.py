"""
Testes automatizados do serviço de consulta de CNPJ/CNAE e enquadramento setorial.
Conformidade estrita com P0: Zero requisições HTTP reais (mocks 100%) e execução < 0.50s.
"""
import pytest
import uuid
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock
import httpx

from app.services.cnpj_service import CNPJService
from app.models.tenant import Tenant
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.reforma_tributaria import ClienteDossieReforma
from app.api.deps import require_login


def test_sanitizacao_e_formatacao_cnpj_cnae():
    """Valida funções puras de sanitização de CNPJ e formatação de CNAE."""
    assert CNPJService.sanitizar_cnpj("12.345.678/0001-95") == "12345678000195"
    assert CNPJService.sanitizar_cnpj("12345678000195") == "12345678000195"
    assert CNPJService.sanitizar_cnpj("123") is None
    assert CNPJService.sanitizar_cnpj(None) is None

    assert CNPJService.formatar_cnae(6920601) == "6920-6/01"
    assert CNPJService.formatar_cnae("6920601") == "6920-6/01"
    assert CNPJService.formatar_cnae("8610-1/01") == "8610-1/01"
    assert CNPJService.formatar_cnae(None) == ""


def _criar_mock_async_client(mock_resp=None, side_effect=None):
    """Cria um mock completo para httpx.AsyncClient evitando inicialização de sockets de rede."""
    mock_instance = MagicMock()
    if side_effect:
        mock_instance.get = AsyncMock(side_effect=side_effect)
    else:
        mock_instance.get = AsyncMock(return_value=mock_resp)

    mock_client_class = MagicMock()
    mock_client_class.return_value.__aenter__ = AsyncMock(return_value=mock_instance)
    mock_client_class.return_value.__aexit__ = AsyncMock(return_value=None)
    return mock_client_class


def test_consultar_cnpj_sucesso_saude():
    """Valida consulta de CNPJ na BrasilAPI para clínica médica com enquadramento em Saúde (-60%)."""
    mock_payload = {
        "cnpj": "12345678000195",
        "razao_social": "CLINICA MEDICA EXEMPLO LTDA",
        "nome_fantasia": "CLINICA EXEMPLO",
        "descricao_situacao_cadastral": "ATIVA",
        "cnae_fiscal": 8610101,
        "cnae_fiscal_descricao": "Atividades de atendimento hospitalar",
        "cnaes_secundarios": [
            {
                "codigo": 8630503,
                "descricao": "Atividade médica ambulatorial restrita a consultas"
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient", _criar_mock_async_client(mock_resp)):
        resultado = asyncio.run(CNPJService.consultar_cnpj("12.345.678/0001-95"))

    assert resultado is not None
    assert resultado["sucesso"] is True
    assert resultado["cnae_principal"] == "8610-1/01"
    assert resultado["setor_sugerido"] == "SAUDE"
    assert resultado["regras_setor"]["percentual_reducao"] == 60.00
    assert len(resultado["cnaes_secundarios"]) == 1
    assert resultado["cnaes_secundarios"][0]["setor"] == "SAUDE"


def test_consultar_cnpj_sucesso_profissao_regulamentada():
    """Valida enquadramento de advocacia/contabilidade em Sociedade Uniprofissional (-30%)."""
    mock_payload = {
        "cnpj": "98765432000110",
        "razao_social": "PONTES ADVOGADOS ASSOCIADOS",
        "descricao_situacao_cadastral": "ATIVA",
        "cnae_fiscal": 6911701,
        "cnae_fiscal_descricao": "Serviços advocatícios",
        "cnaes_secundarios": []
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient", _criar_mock_async_client(mock_resp)):
        resultado = asyncio.run(CNPJService.consultar_cnpj("98765432000110"))

    assert resultado is not None
    assert resultado["setor_sugerido"] == "PROFISSAO_REGULAMENTADA"
    assert resultado["regras_setor"]["percentual_reducao"] == 30.00


def test_consultar_cnpj_nao_encontrado_e_timeout():
    """Garante resiliência para 404 ou erro de rede sem lançar exceções não tratadas."""
    mock_resp_404 = MagicMock()
    mock_resp_404.status_code = 404

    with patch("httpx.AsyncClient", _criar_mock_async_client(mock_resp_404)):
        assert asyncio.run(CNPJService.consultar_cnpj("00000000000199")) is None

    with patch("httpx.AsyncClient", _criar_mock_async_client(side_effect=httpx.ConnectTimeout("Timeout simulado"))):
        assert asyncio.run(CNPJService.consultar_cnpj("11222333000188")) is None


def test_endpoint_consultar_cnpj_direto(client, db):
    """Testa o endpoint GET /reforma-tributaria/cnpj/{cnpj}/consultar."""
    mock_cnpj_data = {
        "sucesso": True,
        "cnpj": "22333444000155",
        "razao_social": "Escola Saber Mais LTDA",
        "nome_fantasia": "Saber Mais",
        "situacao_cadastral": "ATIVA",
        "cnae_principal": "8511-2/00",
        "cnae_principal_limpo": "8511200",
        "cnae_principal_descricao": "Educação infantil",
        "setor_sugerido": "EDUCACAO",
        "regras_setor": {
            "nome": "Serviços de Educação",
            "percentual_reducao": 60.00,
            "amparo_legal": "Art. 8º, II da EC 132/2023"
        },
        "cnaes_secundarios": []
    }

    with patch.object(CNPJService, "consultar_cnpj", new_callable=AsyncMock) as mock_srv:
        mock_srv.return_value = mock_cnpj_data
        resp = client.get("/reforma-tributaria/cnpj/22333444000155/consultar")
        assert resp.status_code == 200
        data = resp.json()
        assert data["setor_sugerido"] == "EDUCACAO"
        assert data["cnae_principal"] == "8511-2/00"


def test_auto_preenchimento_dossie_com_cnae(client, db):
    """Garante auto-preenchimento e persistência do CNAE/Setor ao consultar o cliente."""
    tenant = Tenant(
        id=uuid.uuid4(),
        razao_social="Tenant Teste Dossiê",
        cnpj="44555666000177",
        ativo=True
    )
    db.add(tenant)
    db.commit()

    user = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Consultor Especialista",
        email=f"especialista_{uuid.uuid4().hex[:6]}@teste.com",
        nivel="USER",
        ativo=True
    )
    db.add(user)

    cliente = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Hospital Vida LTDA",
        cnpj="77888999000122",
        regime="LUCRO REAL",
        status="ATIVO"
    )
    db.add(cliente)
    db.commit()

    client.app.dependency_overrides[require_login] = lambda: user

    mock_cnpj_data = {
        "sucesso": True,
        "cnpj": "77888999000122",
        "razao_social": "Hospital Vida LTDA",
        "nome_fantasia": "Hospital Vida",
        "situacao_cadastral": "ATIVA",
        "cnae_principal": "8610-1/01",
        "cnae_principal_limpo": "8610101",
        "cnae_principal_descricao": "Atividades hospitalares",
        "setor_sugerido": "SAUDE",
        "regras_setor": {
            "nome": "Serviços de Saúde e Hospitais",
            "percentual_reducao": 60.00,
            "amparo_legal": "Art. 8º, I da EC 132/2023"
        },
        "cnaes_secundarios": []
    }

    with patch.object(CNPJService, "consultar_cnpj", new_callable=AsyncMock) as mock_srv:
        mock_srv.return_value = mock_cnpj_data
        resp_cliente = client.get(f"/reforma-tributaria/cliente/{cliente.id}")
        assert resp_cliente.status_code == 200
        cliente_resp = resp_cliente.json()["cliente"]
        assert cliente_resp["cnae"] == "8610-1/01"
        assert cliente_resp["setor_sugerido"] == "SAUDE"
        assert cliente_resp["regras_setor"]["percentual_reducao"] == 60.00

        # Verifica persistência no banco
        dossie = db.query(ClienteDossieReforma).filter_by(cliente_id=cliente.id).first()
        assert dossie is not None
        assert dossie.cnae_principal == "8610-1/01"
        assert dossie.setor_atuacao == "SAUDE"


def test_consultar_cnpj_com_data_abertura_e_opcao_mei():
    """Valida extração de data_inicio_atividade e método obter_data_abertura."""
    import datetime
    mock_payload = {
        "cnpj": "11222333000144",
        "razao_social": "JOAO SILVA ELETRICA MEI",
        "descricao_situacao_cadastral": "ATIVA",
        "data_inicio_atividade": "2021-06-15",
        "opcao_pelo_simples": True,
        "opcao_pelo_mei": True,
        "cnae_fiscal": 4321500,
        "cnae_fiscal_descricao": "Instalação e manutenção elétrica",
        "cnaes_secundarios": []
    }

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = mock_payload

    with patch("httpx.AsyncClient", _criar_mock_async_client(mock_resp)):
        resultado = asyncio.run(CNPJService.consultar_cnpj("11.222.333/0001-44"))
        data_abertura = asyncio.run(CNPJService.obter_data_abertura("11.222.333/0001-44"))

    assert resultado is not None
    assert resultado["data_inicio_atividade"] == "2021-06-15"
    assert resultado["opcao_pelo_mei"] is True
    assert data_abertura == datetime.date(2021, 6, 15)
