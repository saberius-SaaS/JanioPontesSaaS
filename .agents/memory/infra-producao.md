# Infraestrutura e Produção (Sob Demanda)

## GCP & Serviços
- **GCP**: `jp-saas-producao` | **GCS**: `janio-pontes-saas-docs-us`
- **Cloud Run**: `jp-saas-app` (us-east1, port 8080, 2 workers, max 10 inst)
- **Cloud SQL**: `jp-saas-producao:us-east1:jpsaas-db-us` (PostgreSQL, user: `app_user`, db: `postgres`, via unix socket)
- **VM Secundária (Chatwoot & Typebot)**: `chatwoot-server-us` (us-east1-c, e2-medium). Acesso via `gcloud compute ssh chatwoot-server-us --zone=us-east1-c --project=jp-saas-producao`. Deploy via Docker Compose nativo (`janiopontes-rails-1`, `typebot-typebot-builder-1`, etc.).
- **Domínio**: `app.janiopontes.com.br` (Firebase Hosting -> Cloud Run) | Chatwoot: `chat.janiopontes.com.br`
- **SA**: `jpsaas-backend@jp-saas-producao.iam.gserviceaccount.com`
- **Secrets**: `JPSAAS_DB_PASSWORD`, `JPSAAS_SECRET_KEY`, `JPSAAS_GOOGLE_CLIENT_SECRET`, `JPSAAS_GCP_CREDENTIALS`
- **Email**: Gmail delegated (`janiopontes@janiopontes.com.br`, `EMAIL_MODE=production`)
- **Monitoramento**: Alert Policy no Cloud Monitoring (HTTP 5xx > 0 em `jp-saas-app`) notificando `janiopontes@janiopontes.com.br`.

## Cronjobs (Cloud Scheduler - southamerica-east1)
- `job-check-overdue` (`1 0 * * *`) -> `/scheduler/check-overdue`
- `job-daily-report` (`0 18 * * 1-5`) -> `/scheduler/daily-report`
- `job-whatsapp-reminders` (`0 9 * * 1-5` / `is_dia_util`) -> `/scheduler/whatsapp-reminders`
- `job-run-engine` (`0 1 1 * *`) -> `/scheduler/run-engine`
- `job-cron-solicitacoes` (`0 8 * * 1-5`) -> `/scheduler/run-cron-solicitacoes`
- `job-dominio-health-check` (`*/15 8-17 * * 1-5`) -> `/scheduler/dominio/health-check`
- `job-dominio-sync-noturno` (`0 2 * * *`) -> `/scheduler/dominio/sync-noturno`

## Agente Local Domínio (`JP_Dominio_Sync_Agent`)
- **Host de execução contínua (24/7):** Estação Windows `JP01`, tarefa agendada `JP_Dominio_Sync_Agent` (`-Continuous`, `AtStartup`, `--interval 60`), rodando fora do Google Drive em **`C:\Projetos\JanioPontesSaaS`** (`scripts/dominio_service_setup.ps1`), conectando via LAN ao Sybase Linux **`192.168.0.3`** (`dmcontabil`).
- **Atenção em deploys:** Sempre que `agent_dominio/` ou `scripts/dominio_service_setup.ps1` forem alterados em `G:\Meu Drive\JanioPontesSaas`, espelhar para `C:\Projetos\JanioPontesSaaS` e reiniciar a tarefa `JP_Dominio_Sync_Agent`.

## Tech Stack & Entry Point
- **Stack**: Python 3.12, FastAPI, SQLAlchemy, Alembic, Jinja2, Tailwind v4, Uvicorn
- **Entry point**: `app/main.py` (`app.main:app`), `ENVIRONMENT=production`
