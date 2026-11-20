"""
Facade de Compatibilidade Retroativa para o Roteador da Reforma Tributária.
O código foi refatorado e modularizado no pacote app/routers/reforma_tributaria/
"""
from app.routers.reforma_tributaria._shared import (
    templates,
    _obter_ou_criar_parametros,
)
from app.routers.reforma_tributaria.analise_routes import (
    pagina_reforma_tributaria,
    obter_dados_cliente,
    consultar_dados_cnpj,
)
from app.routers.reforma_tributaria.relatorios_routes import (
    obter_checklist_relatorios,
    upload_relatorios,
    reprocessar_relatorios,
    confirmar_extracao,
    remover_relatorio,
)
from app.routers.reforma_tributaria.simulador_routes import (
    simular_impacto_reforma,
    salvar_dossie_cliente,
)
from app.routers.reforma_tributaria.parecer_routes import (
    salvar_snapshot,
    toggle_portal_cliente,
    homologar_simulacao,
    excluir_simulacao,
    sincronizar_normas_oficiais,
    baixar_parecer_pdf,
)
from app.routers.reforma_tributaria import router

__all__ = [
    "router",
    "templates",
    "_obter_ou_criar_parametros",
    "pagina_reforma_tributaria",
    "obter_dados_cliente",
    "consultar_dados_cnpj",
    "obter_checklist_relatorios",
    "upload_relatorios",
    "reprocessar_relatorios",
    "confirmar_extracao",
    "remover_relatorio",
    "simular_impacto_reforma",
    "salvar_dossie_cliente",
    "salvar_snapshot",
    "toggle_portal_cliente",
    "homologar_simulacao",
    "excluir_simulacao",
    "sincronizar_normas_oficiais",
    "baixar_parecer_pdf",
]
