---
type: project
created: 2026-08-03
updated: 2026-08-03
---

# Migração Geral de IDs — CONCLUÍDA

## Status: ✅ IMPLEMENTADO (2026-08-03)

### O que foi feito

#### Fase 1: Catálogo de Obrigações
- Tabela `obrigacoes` criada como catálogo unificado (306 obrigações populadas).
- `obrigacao_id` (FK) adicionado em: `RegraObrigacao`, `Tarefa`, `Protocolo`, `HistoricoTarefa`.
- `fase_atual_id` e `proxima_fase_id` (FK) adicionados em `Workflow`.
- Backfill em lote executado: 62 regras, 4962 tarefas, 5320 protocolos, 5343 históricos, 18+14 workflows.
- Task engine e routers atualizados para propagar `obrigacao_id`.

#### Fase 2: Justificativas por ID
- `tarefa_id` (FK) adicionado em `TicketJustificativa`.
- Backfill: 12 tickets associados a tarefas.
- Router `criar_justificativa` atualizado para preencher `tarefa_id`.

#### Fase 3: Auditoria por Usuário
- `usuario_id` (FK) adicionado em `LogSistema` e `FrequenciaAcesso`.
- Backfill: 227 registros de frequência associados.
- Router de telemetria atualizado para gravar `usuario_id`.

### Migrações Alembic Aplicadas
1. `fed54f639edd` — create_obrigacoes_table
2. `2659f751e61c` — add_obrigacao_id_fks
3. `1cd8dc65b4b2` — add_tarefa_id_to_justificativas
4. `8ae71ea28501` — add_usuario_id_to_logs_and_frequencia

### Decisões
- Colunas textuais antigas (`obrigacao`, `email`, `id_controle_tarefa`) mantidas temporariamente para rollback seguro.
- Modelo `Obrigacao` usa `nome` como campo de texto + `departamento` + `status`.
