# Plano de Migração: migracao-ids-completa

## Overview
Este plano visa modernizar a segurança e integridade do banco de dados do sistema, substituindo referências textuais (`cliente`) pelo identificador único (`cliente_id` - UUID) em todas as tabelas relacionadas, seguido por uma padronização de chaves estrangeiras para todas as demais relações (ex: obrigações por ID).

---

## Project Type
WEB / BACKEND (FastAPI / PostgreSQL)

---

## Success Criteria
- [ ] Todas as tabelas operacionais utilizam chaves estrangeiras UUID baseadas na tabela `clientes` (`cliente_id` é obrigatório e validado).
- [ ] Remoção completa da coluna textual `cliente` sem qualquer perda de dados válidos.
- [ ] Operação do sistema e portal do cliente funcionando perfeitamente sem interrupções.
- [ ] Ausência de bugs ou regressions nas rotas de API e no motor de geração de tarefas.

---

## Tech Stack
- Python 3.12
- FastAPI
- SQLAlchemy / Alembic
- PostgreSQL

---

## File Structure
- `app/models/` (modelos de dados)
- `app/routers/` (rotas de API)
- `app/core/` (scripts de suporte e motor de tarefas)
- `alembic/versions/` (migrações de banco)

---

## Task Breakdown

### Fase 1: Análise e Script de Backfill
- **Task ID:** `T1_BACKFILL_ANALYSIS`
- **Name:** Construção e Validação do Script de Backfill
- **Agent:** `database-architect`
- **Skills:** `database-design`
- **Priority:** High
- **Dependencies:** Nenhuma
- **INPUT:** Nome textual e UUIDs existentes no DB.
- **OUTPUT:** Script `app/core/backfill_clientes.py` que associa os registros com segurança.
- **VERIFY:** Executar em modo Dry Run no DB e verificar se o mapeamento é 100% preciso.

### Fase 2: Adaptação do Código Operacional
- **Task ID:** `T2_CODE_ADAPTATION`
- **Name:** Adaptação de Routers e Models para cliente_id
- **Agent:** `backend-specialist`
- **Skills:** `clean-code`
- **Priority:** High
- **Dependencies:** `T1_BACKFILL_ANALYSIS`
- **INPUT:** Código usando referências a `cliente` textual.
- **OUTPUT:** Código modificado usando `cliente_id` e carregando `cliente.cliente` sob demanda.
- **VERIFY:** Executar suite de testes locais `pytest`.

### Fase 3: Migração Alembic e Remoção de Coluna Textual
- **Task ID:** `T3_ALEMBIC_MIGRATION`
- **Name:** Geração da Migração de Schema
- **Agent:** `database-architect`
- **Skills:** `database-design`
- **Priority:** High
- **Dependencies:** `T2_CODE_ADAPTATION`
- **INPUT:** Schema atual com coluna textual e FK nula.
- **OUTPUT:** Versão alembic aplicando `NOT NULL`, FK e removendo a coluna textual.
- **VERIFY:** Revisão manual do arquivo de migração gerado conforme as regras do projeto.

---

## Phase X: Final Verification
- [ ] `pytest` executado com sucesso.
- [ ] `python .agents/scripts/checklist.py .` executado e aprovado.
- [ ] Sem cores proibidas (Purple ban) e em total conformidade.
