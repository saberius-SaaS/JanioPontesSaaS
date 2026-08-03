# Plano de Projeto: migracao-ids-geral

## Overview
Este plano descreve a estratégia para migrar todas as tabelas restantes do sistema que utilizam campos lógicos textuais para relacionamentos formais baseados em IDs (UUID/Foreign Keys), garantindo consistência relacional e segurança contra alterações de nomes de entidades.

---

## Project Type
WEB / BACKEND (FastAPI / PostgreSQL)

---

## Success Criteria
- [ ] Criação do catálogo unificado de obrigações sem duplicidade ou perda de dados.
- [ ] Todas as tarefas, regras, workflows e históricos vinculados por `obrigacao_id` e validados.
- [ ] Relacionamento de tickets de justificativa migrados para `tarefa_id`.
- [ ] Logs do sistema e frequências de acesso vinculados via `usuario_id`.
- [ ] Zero impacto na operação diária durante o backfill e deploys incrementais.

---

## Tech Stack
- Python 3.12
- FastAPI
- SQLAlchemy / Alembic
- PostgreSQL

---

## File Structure
- `app/models/obrigacao.py` (Novo)
- `app/models/` (Modelos existentes atualizados)
- `app/routers/` (Rotas ajustadas para os novos campos de ID)
- `app/core/` (Backfill scripts)

---

## Task Breakdown

### Fase 1: Catálogo de Obrigações
- **Task ID:** `T1_OBRIGACAO_CATALOG`
- **Name:** Criação da tabela e carga inicial de obrigações
- **Agent:** `database-architect`
- **Skills:** `database-design`
- **Priority:** High
- **Dependencies:** Nenhuma
- **INPUT:** Obrigações textuais únicas nas tabelas existentes.
- **OUTPUT:** Modelo `Obrigacao` e script de carga inicial de catálogo.
- **VERIFY:** Consultar tabela no DB confirmando população.

- **Task ID:** `T2_OBRIGACAO_REF_ADAPTATION`
- **Name:** Associação de tabelas operacionais a obrigacao_id
- **Agent:** `backend-specialist`
- **Skills:** `clean-code`
- **Priority:** High
- **Dependencies:** `T1_OBRIGACAO_CATALOG`
- **INPUT:** Tabelas com coluna textual `obrigacao`.
- **OUTPUT:** Migração de schemas incluindo `obrigacao_id` e scripts de backfill executados.
- **VERIFY:** Rodar `pytest` localmente.

---

### Fase 2: Justificativas por ID
- **Task ID:** `T3_JUSTIFICATIVA_FK`
- **Name:** Vincular Tickets de Justificativa ao ID da Tarefa
- **Agent:** `database-architect`
- **Skills:** `database-design`
- **Priority:** Medium
- **Dependencies:** `T2_OBRIGACAO_REF_ADAPTATION`
- **INPUT:** Chave lógica string `id_controle_tarefa`.
- **OUTPUT:** Chave estrangeira física `tarefa_id` preenchida por script e model atualizado.
- **VERIFY:** Rodar testes e checklist de integridade.

---

### Fase 3: Auditoria por ID de Usuário
- **Task ID:** `T4_AUDIT_USER_FK`
- **Name:** Vincular logs e frequência ao ID do Usuário
- **Agent:** `database-architect`
- **Skills:** `database-design`
- **Priority:** Low
- **Dependencies:** `T3_JUSTIFICATIVA_FK`
- **INPUT:** Chave string de e-mail nos logs.
- **OUTPUT:** Chave estrangeira `usuario_id` populada.
- **VERIFY:** Executar `python .agents/scripts/checklist.py .`

---

## Phase X: Final Verification
- [ ] Execução completa de todos os testes unitários (`pytest`).
- [ ] Verificação de integridade relacional no DB de produção.
- [ ] Validação do painel de administração e fluxos operacionais.
