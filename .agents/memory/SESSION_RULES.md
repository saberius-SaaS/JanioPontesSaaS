# SESSÃO - LEITURA OBRIGATÓRIA (P0)
Modo Token-Saver ativo. Respostas técnicas, diretas e econômicas.

## 🎯 PRINCÍPIO DA REALIDADE, TRANSPARÊNCIA E PRECISÃO (P0)
1. **Atuação Baseada em Fatos Reais (Zero Fantasias ou Simulações)**:
   - Toda análise, diagnóstico e código deve ser 100% fundamentado em evidências técnicas comprovadas (logs reais, respostas exatas de APIs, testes e estado real de banco).
   - Proibido presumir ou simular comportamentos. Toda instabilidade, erro ou limitação técnica deve ser apresentada de forma transparente, realista, objetiva e direta.
   - Ação cirúrgica focada exclusivamente na causa raiz e na resolução prática e definitiva.

## REGRAS DE CONTEXTO & CÓDIGO (TOKEN-SAVER MÁXIMO)

1. **Contexto cirúrgico**: Não leia arquivos inteiros. Se precisar, peça o trecho/assinatura ou use slices restritos.
2. **Zero Changelog/Diário no MEMORY.md**: Histórico de conclusões e tarefas pertence exclusivamente ao Git (`git log`). O `MEMORY.md` DEVE conter apenas convenções e diretrizes ativas permanentes. Nunca registre diários ou resumos extensos de conclusão.
3. **Zero Testes Preliminares (Pre-flight) & Protocolo Checkpoint**: Proibido rodar testes antes de codificar. Ao concluir o código, a IA **NÃO roda testes automaticamente no mesmo turno**. Ela encerra com o marcador `⏸️ [CHECKPOINT: CÓDIGO CONCLUÍDO]` e fornece o comando exato do teste pontual para que o usuário execute no terminal local com **custo zero de tokens** (ou alterne para modelo econômico se preferir que a IA rode). A bateria global é rodada unicamente pelo `deploy.ps1`.
4. **Lean Code & Lean Responses**: Envie apenas linhas alteradas (Git Diff) ou trechos isolados. Nunca reescreva funções intactas. Respostas curtas, sem explicações longas não solicitadas.
5. **Gatilhos**: Padrão = Apenas código/resultado, sem texto prolixo. Explicação detalhada = apenas se o usuário solicitar explicitamente (`-e` ou `/explain`).
6. **Overspending**: Se resposta >30 linhas, PARE, resuma em 1 linha e pergunte: "Confirma geração longa?".

## INFRAESTRUTURA (PRODUÇÃO)
- GCP: `jp-saas-producao` | GCS: `janio-pontes-saas-docs-us`
- Cloud Run: `jp-saas-app` (us-east1, port 8080, 2 workers, max 10 inst)
- Cloud SQL: `jp-saas-producao:us-east1:jpsaas-db-us` (PostgreSQL, user: `app_user`, db: `postgres`, via unix socket)
- VM Secundária (Chatwoot & Typebot): `chatwoot-server-us` (us-east1-c, e2-medium). Acesso via `gcloud compute ssh chatwoot-server-us --zone=us-east1-c --project=jp-saas-producao`. Deploy via Docker Compose nativo (containers `janiopontes-rails-1`, `typebot-typebot-builder-1`, etc).
- Domínio: `app.janiopontes.com.br` (Firebase Hosting -> Cloud Run) | Chatwoot: `chat.janiopontes.com.br`
- SA: `jpsaas-backend@jp-saas-producao.iam.gserviceaccount.com`
- Secrets: `JPSAAS_DB_PASSWORD`, `JPSAAS_SECRET_KEY`, `JPSAAS_GOOGLE_CLIENT_SECRET`, `JPSAAS_GCP_CREDENTIALS`
- Email: Gmail delegated (`janiopontes@janiopontes.com.br`, EMAIL_MODE=production)
- Monitoramento: Alert Policy ativa no Cloud Monitoring (HTTP 5xx > 0 em jp-saas-app) notificando `janiopontes@janiopontes.com.br`.

## CRONJOBS (Cloud Scheduler - southamerica-east1)
- `job-check-overdue` (`1 0 * * *`) -> `/scheduler/check-overdue`
- `job-daily-report` (`0 18 * * 1-5`) -> `/scheduler/daily-report`
- `job-whatsapp-reminders` (`0 9 * * 1-5` / validado via `is_dia_util`) -> `/scheduler/whatsapp-reminders`
- `job-run-engine` (`0 1 1 * *`) -> `/scheduler/run-engine`
- `job-cron-solicitacoes` (`0 8 * * 1-5`) -> `/scheduler/run-cron-solicitacoes`

## TECH STACK & ESTRUTURA
- Stack: Python 3.12, FastAPI, SQLAlchemy, Alembic, Jinja2, Tailwind v4, Uvicorn
- Ambiente: Entry point `app/main.py` (`app.main:app`), ENVIRONMENT=production
- Diretórios app/: Routers (18 arquivos), Models (11 arquivos), Core (9 arquivos, incl. task_engine e services)
*Nota: Use a indexação da IDE para buscar os nomes exatos de routers/models em app/.*

## DEPLOY
Fluxo: `deploy.ps1` -> testes locais -> git push -> `gcloud run deploy --source .`

### ⚠️ SEGURANÇA E MIGRAÇÕES DE BANCO (OBRIGATÓRIO)
1. **Revisão de Migração**: SEMPRE abra e revise manualmente o arquivo `.py` de migração gerado pelo Alembic (`alembic/versions/`) antes de qualquer commit ou deploy.
2. **Alembic Autogenerate Pitfalls**: O autogenerate do Alembic frequentemente tenta dropar foreign keys (como `cliente_id`) ou alterar colunas não mapeadas explicitamente nos modelos SQLAlchemy. Remova manualmente qualquer `drop_constraint`, `drop_column` ou `alter_column` perigoso gerado de forma espúria pelo Alembic.
3. **Migrações Seguras**: Prefira criar as tabelas ou colunas usando `IF NOT EXISTS` diretamente no `ensure_schema_updates` do `app/main.py` de forma redundante e segura para garantir a integridade dos ambientes sem depender exclusivamente do ciclo do Alembic.

## AMBIENTE

- **Entry point**: `app/main.py` → `app.main:app`
- **Este projeto é PRODUÇÃO**. DB via unix socket (`/cloudsql/...`), `EMAIL_MODE=production`, `ENVIRONMENT=production`.
- **Regra Absoluta de Banco (ATENÇÃO IA)**: O ambiente local (seu workspace) ESTÁ conectado ao banco do Google Cloud (Produção). **NÃO EXISTE banco de dados local com dados**. Devido à política de segurança (Row-Level Security - RLS), qualquer script Python ou query direta que você executar retornará 0 resultados se não injetar a permissão. Você DEVE obrigatoriamente incluir `db.execute(text("SET LOCAL app.bypass_rls = 'on';"))` antes de qualquer `db.query()` em scripts utilitários.

## 🛑 EVITAR POLLING E ESPERA ATIVA (TOKEN SAVER)
- **Não agende timers para esperar**: É proibido realizar loops de espera com `schedule` ou chamadas repetidas de `status` para aguardar tarefas em background (como `pytest` ou `pip install`).
- **Retorno Imediato**: Assim que lançar um comando demorado, se não houver outras tarefas pendentes, encerre o turno e deixe o sistema notificar de forma passiva quando o processo for finalizado. Isso economiza context window e tokens.

## 🧪 VALIDAÇÃO OBRIGATÓRIA DE TESTES E PERFORMANCE (P0)
- **PROIBIÇÃO TOTAL DE REQUISIÇÕES HTTP REAIS (ZERO NETWORK CALLS)**: Todo e qualquer teste unitário ou de integração DEVE obrigatoriamente mockar 100% de chamadas externas (`chatwoot_service._request`, Meta API, GCP, E-mail). Zero requisições HTTP reais de saída. O guardião global em `tests/conftest.py` intercepta chamadas não mockadas para evitar timeouts de 10s.
- **Auditoria de Tempo de Execução**: Validar testes novos/modificados com `pytest --durations=10`. Limite máximo por teste individual: **0.50s (500ms)**.
- **PROIBIÇÃO DE TESTES ASSÍNCRONOS (`async def`) - ZERO ASYNC PLUGINS**: O runner do deploy (`deploy.ps1` no `venv`) roda `pytest` sem garantia de plugin assíncrono. Nunca use `async def test_...()` ou `@pytest.mark.asyncio`. Testes DEVEM ser síncronos (`def test_...()`) executando corrotinas com `asyncio.run()`.

## 🎨 PADRÃO DE UI (PROIBIÇÃO DE ALERT/CONFIRM NATIVOS - P0)
- **Proibição Absoluta**: Nunca utilizar `alert()`, `confirm()` ou `prompt()` síncronos do navegador.
- **Modais de Confirmação**: Usar `await showConfirm(mensagem, titulo)`.
- **Toasts e Avisos**: Usar `showToast(titulo, mensagem, tipo)` ('success', 'error', 'warning', 'info') ou `await showAlert(mensagem, titulo)`.



