---
type: project
created: 2026-08-07
updated: 2026-08-07
status: ⏳ PENDENTE IMPLEMENTAÇÃO (Executar fora do horário comercial)
---

# Plano de Saneamento de IDs Legados (Armadilha 1)

Este plano visa sanar a duplicidade de campos textuais (`cliente` e `obrigacao`) nas tabelas do sistema, assegurando integridade e evitando inconsistências de dados.

## Decisão de Arquitetura e Auditoria

1. **Tabelas Ativas (`tarefas`, `solicitacoes`, `sessoes_chat_cfo`, `balancetes_analise`):**
   - Remover os campos textuais (`cliente` / `obrigacao`).
   - Tornar o relacionamento de ID obrigatório (`cliente_id` e `obrigacao_id` com `nullable=False`).
   - Manter compatibilidade de código através de propriedades dinâmicas (`@property` nos modelos) para não quebrar rotas que dependem desses campos textuais.

2. **Tabelas Históricas (`protocolos`, `historico_tarefas`):**
   - **Manter** as colunas textuais ativas como um *snapshot* imutável do nome do cliente/obrigação na data da entrega.
   - Isso protege o histórico contábil contra deleções e alterações de nome de clientes no futuro.
   - Manter `cliente_id` como opcional nestas tabelas (`nullable=True` com `ondelete="SET NULL"`).

## Riscos Identificados para Execução
- **Registros Órfãos:** Necessário rodar query de validação prévia para garantir que nenhuma tarefa ativa tenha `cliente_id` ou `obrigacao_id` nulo.
- **Janela de Manutenção:** Executar em horário de baixo tráfego para rodar `alembic upgrade head` concomitante ao deploy do código para evitar descompasso.

## Resumo das Alterações Propostas

### 1. Modelos (SQLAlchemy)
- `app/models/tarefa.py` (`Tarefa`, `Solicitacao`)
- `app/models/chat_cfo.py` (`SessaoChatCFO`)
- `app/models/balancete.py` (`BalanceteAnalise`)

### 2. Migração do Banco de Dados (Alembic)
- Script para aplicar `NOT NULL` nos campos de ID e dropar as colunas textuais nas tabelas ativas.
