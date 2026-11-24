import pytest
from app.routers import portal
from app.routers.portal import (
    router as pkg_router,
    templates,
    validar_documento,
    meses_pt,
    is_cliente_mei,
    acesso_magico,
    portal_login,
    portal_auth,
    portal_logout,
    portal_dashboard,
    portal_documento,
    portal_download,
    portal_repositorio,
    portal_solicitacoes_list,
    portal_solicitacao_view,
    portal_solicitacao_reply,
    portal_analise_financeira,
    portal_preview_dashboard,
    portal_preview_repositorio,
    portal_preview_solicitacoes,
    portal_preview_solicitacao_view,
    portal_preview_analise_financeira,
    portal_meu_mei,
    portal_preview_meu_mei,
    portal_meu_mei_upload_extrato,
)
from app.routers.portal.auth_routes import router as auth_router
from app.routers.portal.documentos_routes import router as doc_router
from app.routers.portal.solicitacoes_routes import router as solic_router
from app.routers.portal.financeiro_routes import router as fin_router
from app.routers.portal.preview_routes import router as prev_router
from app.routers.portal.mei_routes import router as mei_router

def test_portal_facade_reexports():
    """Valida se o Facade reexporta todas as funcoes e roteadores originais."""
    assert portal.router is not None
    assert portal.templates is not None
    assert callable(portal.validar_documento)
    assert isinstance(portal.meses_pt, dict)
    assert len(portal.meses_pt) == 12

    # Verifica se os handlers publicos existem no Facade
    handlers = [
        portal.acesso_magico,
        portal.portal_login,
        portal.portal_auth,
        portal.portal_logout,
        portal.portal_dashboard,
        portal.portal_documento,
        portal.portal_download,
        portal.portal_repositorio,
        portal.portal_solicitacoes_list,
        portal.portal_solicitacao_view,
        portal.portal_solicitacao_reply,
        portal.portal_analise_financeira,
        portal.portal_preview_dashboard,
        portal.portal_preview_repositorio,
        portal.portal_preview_solicitacoes,
        portal.portal_preview_solicitacao_view,
        portal.portal_preview_analise_financeira,
        portal.portal_meu_mei,
        portal.portal_preview_meu_mei,
        portal.portal_meu_mei_upload_extrato,
    ]
    for h in handlers:
        assert callable(h)

def test_portal_subrouters_mounted():
    """Valida se todas as rotas esperadas estao montadas no roteador mestre."""
    routes_paths = {route.path for route in portal.router.routes}
    
    expected_paths = {
        "/acesso/{protocolo_id}",
        "/portal/login",
        "/portal/auth",
        "/portal/logout",
        "/portal",
        "/portal/documento/{id}",
        "/portal/download",
        "/portal/repositorio",
        "/portal/solicitacoes",
        "/portal/solicitacoes/{id_legado}",
        "/portal/analise-financeira",
        "/portal/preview/{cliente_id}",
        "/portal/preview/{cliente_id}/repositorio",
        "/portal/preview/{cliente_id}/solicitacoes",
        "/portal/preview/{cliente_id}/solicitacoes/{id_legado}",
        "/portal/preview/{cliente_id}/analise-financeira",
        "/portal/meu-mei",
        "/portal/preview/{cliente_id}/meu-mei",
        "/portal/meu-mei/upload-extrato",
    }
    
    for path in expected_paths:
        assert path in routes_paths, f"Rota {path} ausente no portal.router"

def test_portal_validar_documento():
    """Valida a funcao de validacao de CPF/CNPJ."""
    assert validar_documento("11144477735") == "11144477735"
    assert validar_documento("12345678000195") == "12345678000195"
    with pytest.raises(ValueError):
        validar_documento("00000000000")


def test_acesso_magico_sanitizacao_meta_variable():
    """Valida se acesso_magico trata prefixos literais da Meta como {{1}}PRT-..."""
    import asyncio
    from unittest.mock import MagicMock
    from app.routers.portal.auth_routes import acesso_magico

    mock_db = MagicMock()
    mock_request = MagicMock()
    mock_request.url = "https://app.janiopontes.com.br/acesso/%7B%7B1%7D%7DPRT-20261120-3BD4D3"
    mock_request.cookies = {}

    mock_proto = MagicMock()
    mock_proto.id = "c3b88b0a-1111-2222-3333-444455556666"
    mock_proto.protocolo = "PRT-20261120-3BD4D3"
    mock_proto.cliente = "Cliente Teste"
    mock_proto.tenant_id = "00000000-0000-0000-0000-000000000001"
    mock_proto.email = "teste@cliente.com"
    mock_proto.conf_recto = None

    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query
    mock_query.first.return_value = mock_proto

    resp = asyncio.run(acesso_magico(
        request=mock_request,
        protocolo_id="{{1}}PRT-20261120-3BD4D3",
        db=mock_db
    ))

    assert resp.status_code == 302
    assert "/portal/documento/" in resp.headers.get("location", "")


def test_is_cliente_mei_logica():
    """Valida identificacao de cliente MEI por regime ou perfis_ativos."""
    from unittest.mock import MagicMock

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query

    # Cenário 1: Regime MEI
    c1 = MagicMock(regime="MEI", perfis_ativos="BASICO")
    mock_query.first.return_value = c1
    assert is_cliente_mei(mock_db, "id-1") is True

    # Cenário 2: perfis_ativos contém MEI
    c2 = MagicMock(regime="SIMPLES", perfis_ativos="MEI, FISCAL")
    mock_query.first.return_value = c2
    assert is_cliente_mei(mock_db, "id-2") is True

    # Cenário 3: Não é MEI
    c3 = MagicMock(regime="SIMPLES NACIONAL", perfis_ativos="PADRAO")
    mock_query.first.return_value = c3
    assert is_cliente_mei(mock_db, "id-3") is False

    # Cenário 4: Cliente não encontrado
    mock_query.first.return_value = None
    assert is_cliente_mei(mock_db, "id-inexistente") is False


def test_portal_meu_mei_redirects_non_mei():
    """Valida que cliente nao-MEI e redirecionado para /portal ao tentar acessar /portal/meu-mei."""
    import asyncio
    from unittest.mock import MagicMock
    from fastapi import status

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_query
    
    # Cliente Simples Nacional (não MEI)
    cliente_nao_mei = MagicMock(regime="LUCRO PRESUMIDO", perfis_ativos="FINANCEIRO")
    mock_query.first.return_value = cliente_nao_mei

    mock_request = MagicMock()
    cliente_data = {
        "cliente": "Empresa Grande Ltda",
        "tenant_id": "00000000-0000-0000-0000-000000000001",
        "cliente_id": "00000000-0000-0000-0000-000000000002"
    }

    resp = asyncio.run(portal_meu_mei(
        request=mock_request,
        db=mock_db,
        cliente_data=cliente_data
    ))

    assert resp.status_code == status.HTTP_303_SEE_OTHER
    assert resp.headers.get("location") == "/portal"

