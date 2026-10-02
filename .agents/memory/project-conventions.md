---
type: project
created: 2026-05-25
updated: 2026-05-25
---

# Project Conventions

## Git Workflow
- Always create a new dedicated branch for major code changes.
- Branch name format should follow: `feature/[task-slug]` or `fix/[bug-slug]`.

## Database Migrations (Alembic)
- **Revisão Manual Obrigatória:** Todo arquivo de migração autogerado em `alembic/versions/` deve ser revisado manualmente por humanos e IAs antes de qualquer commit ou deploy.
- **Detecção e Remoção de Drops Espúrios:** O gerador automático do Alembic falha ao mapear certas regras de RLS. Você DEVE remover manualmente qualquer instrução de `drop_constraint`, `drop_column` ou `alter_column` gerada incorretamente (especialmente associada a `tenant_id`, `cliente_id` ou constraints críticas).
- **Abordagem Defensiva:** Prefira aplicar modificações críticas e criação de tabelas de forma redundante e segura utilizando SQL direto com cláusulas `IF NOT EXISTS` no método `ensure_schema_updates` da inicialização da aplicação (`app/main.py`).

## Frontend & UI
- **Alertas Personalizados (Obrigatório):** O uso do `alert()` nativo do navegador é estritamente proibido. Toda e qualquer notificação na interface deve utilizar o sistema global de Toast através da função padronizada `showToast(title, message, type)`.
  - Tipos disponíveis: `'success'`, `'error'`, `'warning'`, `'info'`.

## 🧪 Testes Automatizados & Performance (P0)
- **PROIBIÇÃO TOTAL DE REQUISIÇÕES HTTP REAIS (ZERO NETWORK CALLS - Obrigatório):** Todo teste que acessar serviços externos (Chatwoot, Meta Cloud API, GCP, e-mails) DEVE obrigatoriamente mockar 100% dos métodos de comunicação assíncronos e clientes HTTP (`chatwoot_service._request`, etc.). É proibida qualquer chamada HTTP real para fora do ambiente de teste. O guardião global em `tests/conftest.py` intercepta chamadas não mockadas para evitar timeouts de 10s.
- **Validação de Duração de Teste:** Cada teste novo ou modificado deve ser validado com `pytest --durations=10`. Nenhum teste individual pode exceder o tempo de **0.50s (500ms)**.


