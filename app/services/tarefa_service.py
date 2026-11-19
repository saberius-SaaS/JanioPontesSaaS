"""
Facade de retrocompatibilidade para servicos de tarefa.
Reexporta todas as funcoes do pacote modular app.services.tarefa.
"""

from app.services.tarefa import (
    processar_workflow,
    verificar_entrega_atrasada,
    aplicar_filtros_permissao_usuario,
    enriquecer_tarefas_com_regras,
    obter_dados_painel_tarefas,
    pesquisar_tarefas_db,
    criar_tarefa_avulsa_db,
    editar_tarefa_avulsa_db,
    executar_baixa_admin,
    executar_finalizacao_tarefa,
)

__all__ = [
    "processar_workflow",
    "verificar_entrega_atrasada",
    "aplicar_filtros_permissao_usuario",
    "enriquecer_tarefas_com_regras",
    "obter_dados_painel_tarefas",
    "pesquisar_tarefas_db",
    "criar_tarefa_avulsa_db",
    "editar_tarefa_avulsa_db",
    "executar_baixa_admin",
    "executar_finalizacao_tarefa",
]
