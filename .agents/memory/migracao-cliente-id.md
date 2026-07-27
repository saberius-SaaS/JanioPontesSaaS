# Migração Pendente: Substituição de Nome de Cliente por cliente_id

Esta migração foi planejada e adiada para execução futura.

## Resumo do Plano
- **Fase 1:** Script de backfill (`backfill_clientes.py`) para associar o nome do cliente ao `id` da tabela `clientes` e deletar registros órfãos.
- **Fase 2:** Atualizar routers, models (`Tarefa`, `Protocolo`, `HistoricoTarefa`, `Solicitacao`, `BalanceteAnalise`, `SessaoChatCFO`) e templates frontend para ler/escrever usando `cliente_id`.
- **Fase 3:** Migração Alembic para tornar `cliente_id` não nulo, adicionar chaves estrangeiras e remover a coluna textual `cliente`.
- **Fase 4:** Auditoria e testes.

## Decisões Tomadas
1. A coluna textual `cliente` será removida após a migração.
2. Registros antigos sem correspondência ativa serão excluídos.
3. A migração das tabelas de regras/obrigações para ID será feita em momento posterior, após estabilizar a migração do cliente.

*O plano detalhado original com a lista de arquivos a serem alterados está salvo no histórico da conversa 93395c7d-7299-4cad-9ef4-110b867d5655.*
