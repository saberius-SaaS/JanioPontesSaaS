import os

router_path = r'g:\Meu Drive\JanioPontesSaas\app\routers\cliente.py'
with open(router_path, 'r', encoding='utf-8') as f:
    content = f.read()

old_tarefa_query = '''    # Tarefas
    q_tarefas = db.query(models.Tarefa).filter(models.Tarefa.cliente == nome)
    if data_limite:'''

new_tarefa_query = '''    # Tarefas
    q_tarefas = db.query(models.Tarefa).filter(
        models.Tarefa.cliente == nome,
        models.Tarefa.vencimento <= hoje.date()
    )
    if data_limite:'''

old_hist_query = '''    # Historico
    q_hist = db.query(models.HistoricoTarefa).filter(models.HistoricoTarefa.cliente == nome)
    if data_limite:'''

new_hist_query = '''    # Historico
    q_hist = db.query(models.HistoricoTarefa).filter(
        models.HistoricoTarefa.cliente == nome,
        models.HistoricoTarefa.vencimento <= hoje.date()
    )
    if data_limite:'''

if old_tarefa_query in content:
    content = content.replace(old_tarefa_query, new_tarefa_query)
    content = content.replace(old_hist_query, new_hist_query)
    with open(router_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Filter for future tasks applied!")
else:
    print("Could not find the query strings.")
