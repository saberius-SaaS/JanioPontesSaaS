---
type: project
created: 2026-06-15
updated: 2026-08-03
---

# Migração cliente_id — CONCLUÍDA

## Status: ✅ IMPLEMENTADO (2026-08-03)

### O que foi feito
1. **Backfill de dados:** Script `app/core/backfill_clientes.py` executado com sucesso.
   - 2 tarefas, 17 protocolos e 25 registros de histórico atualizados.
   - Cliente "Cliente Legado" (INATIVO) criado para registros órfãos sem correspondência.
2. **Models atualizados:** `ForeignKey("clientes.id")` e `relationship("Cliente")` adicionados em:
   - `Tarefa`, `Protocolo`, `HistoricoTarefa`, `Solicitacao` (tarefa.py)
   - `BalanceteAnalise` (balancete.py)
   - `SessaoChatCFO` (chat_cfo.py)
3. **Migração Alembic aplicada:** `03093b581c88_add_cliente_id_foreign_keys_and_constraints.py`
   - Foreign keys com `ondelete="CASCADE"` (ou `SET NULL` para histórico).
   - Coluna textual `cliente` mantida temporariamente para segurança.
4. **Testes:** 24/24 passando. Lint limpo.

### Decisões
- Coluna textual `cliente` será removida em deploy futuro, após ciclo de validação.
- O atributo de relacionamento chama-se `cliente_obj` para evitar conflito com a coluna `cliente`.

### Próximos Passos (Futuros)
- Remover coluna textual `cliente` das tabelas operacionais quando seguro.
- Migrar referências de `obrigacao` (texto) para `obrigacao_id` (FK para regras_obrigacoes).
