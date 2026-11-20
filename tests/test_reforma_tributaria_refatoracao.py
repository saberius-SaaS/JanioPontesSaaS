"""
Testes de integridade da refatoração modular do roteador de Reforma Tributária.
Valida o Padrão Facade, a reexportação de handlers e a montagem de sub-roteadores.
Execução síncrona, zero network calls e tempo < 0.50s.
"""
import pytest
from app.routers import reforma_tributaria
from app.routers.reforma_tributaria import (
    router as pkg_router,
    templates,
    _obter_ou_criar_parametros,
    pagina_reforma_tributaria,
    obter_dados_cliente,
    consultar_dados_cnpj,
    obter_checklist_relatorios,
    upload_relatorios,
    reprocessar_relatorios,
    confirmar_extracao,
    remover_relatorio,
    simular_impacto_reforma,
    salvar_dossie_cliente,
    salvar_snapshot,
    toggle_portal_cliente,
    homologar_simulacao,
    excluir_simulacao,
    sincronizar_normas_oficiais,
    baixar_parecer_pdf,
)
from app.routers.reforma_tributaria.analise_routes import router as analise_router
from app.routers.reforma_tributaria.relatorios_routes import router as relatorios_router
from app.routers.reforma_tributaria.simulador_routes import router as simulador_router
from app.routers.reforma_tributaria.parecer_routes import router as parecer_router


def test_reforma_facade_reexports():
    """Valida se o Facade reexporta todas as funções e roteadores originais."""
    assert reforma_tributaria.router is not None
    assert reforma_tributaria.templates is not None
    assert callable(reforma_tributaria._obter_ou_criar_parametros)

    handlers = [
        reforma_tributaria.pagina_reforma_tributaria,
        reforma_tributaria.obter_dados_cliente,
        reforma_tributaria.consultar_dados_cnpj,
        reforma_tributaria.obter_checklist_relatorios,
        reforma_tributaria.upload_relatorios,
        reforma_tributaria.reprocessar_relatorios,
        reforma_tributaria.confirmar_extracao,
        reforma_tributaria.remover_relatorio,
        reforma_tributaria.simular_impacto_reforma,
        reforma_tributaria.salvar_dossie_cliente,
        reforma_tributaria.salvar_snapshot,
        reforma_tributaria.toggle_portal_cliente,
        reforma_tributaria.homologar_simulacao,
        reforma_tributaria.excluir_simulacao,
        reforma_tributaria.sincronizar_normas_oficiais,
        reforma_tributaria.baixar_parecer_pdf,
    ]
    for h in handlers:
        assert callable(h), f"Handler {h} deve ser chamável"


def test_reforma_subrouters_mounted():
    """Valida se todas as rotas esperadas estão montadas no roteador mestre com prefixo."""
    routes_paths = {route.path for route in reforma_tributaria.router.routes}

    expected_paths = {
        "/reforma-tributaria",
        "/reforma-tributaria/cliente/{cliente_id}",
        "/reforma-tributaria/cnpj/{cnpj}/consultar",
        "/reforma-tributaria/cliente/{cliente_id}/checklist-relatorios",
        "/reforma-tributaria/cliente/{cliente_id}/upload-relatorios",
        "/reforma-tributaria/cliente/{cliente_id}/reprocessar-relatorios",
        "/reforma-tributaria/cliente/{cliente_id}/confirmar-extracao",
        "/reforma-tributaria/cliente/{cliente_id}/relatorios/{relatorio_id}",
        "/reforma-tributaria/simular",
        "/reforma-tributaria/salvar-dossie",
        "/reforma-tributaria/salvar-snapshot",
        "/reforma-tributaria/simulacao/{simulacao_id}/toggle-portal",
        "/reforma-tributaria/simulacao/{simulacao_id}/homologar",
        "/reforma-tributaria/simulacao/{simulacao_id}",
        "/reforma-tributaria/sincronizar-normas",
        "/reforma-tributaria/simulacao/{simulacao_id}/pdf",
    }

    for path in expected_paths:
        assert path in routes_paths, f"Rota {path} ausente no reforma_tributaria.router"
