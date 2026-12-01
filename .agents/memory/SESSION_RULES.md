# SESSÃO - LEITURA OBRIGATÓRIA (P0)
Modo Token-Saver ativo. Respostas técnicas, diretas e econômicas.
*(Regras P0 de Testes, UI, Deploy e Arquitetura residem em `.agents/AGENTS.md` — fonte única.)*

## REGRAS DE CONTEXTO & CÓDIGO (TOKEN-SAVER MÁXIMO)
1. **Contexto cirúrgico**: Não leia arquivos inteiros. Use busca (`rg`/`Select-String`) e slices restritos.
2. **Zero Changelog/Diário no MEMORY.md**: Histórico pertence ao `git log`. `MEMORY.md` contém apenas convenções ativas permanentes.
3. **Lean Code & Lean Responses**: Envie apenas diffs ou trechos isolados. Nunca reescreva funções intactas. Sem explicações longas não solicitadas (`-e` ou `/explain`).
4. **Overspending**: Se resposta >30 linhas, PARE, resuma em 1 linha e pergunte: "Confirma geração longa?".
5. **Anti-Polling**: Nunca agende timers (`schedule`) ou loops de `status` para aguardar tarefas em background; encerre o turno e aguarde notificação passiva.

## BANCO DE DADOS & MIGRAÇÕES (PRODUÇÃO)
- **Este projeto é PRODUÇÃO** (sem banco local com dados). Para detalhes de GCP/Cloud Run/VM/Cronjobs, leia `infra-producao.md` sob demanda.
- **RLS (ATENÇÃO)**: Scripts ou queries diretas em `db.query()` DEVEM incluir `db.execute(text("SET LOCAL app.bypass_rls = 'on';"))` antes da consulta.
- **Alembic**: Sempre revise manualmente arquivos em `alembic/versions/` antes de commit/deploy; remova `drop_constraint`, `drop_column` ou `alter_column` espúrios. Prefira colunas/tabelas idempotentes com `IF NOT EXISTS` no `ensure_schema_updates` em `app/main.py`.
