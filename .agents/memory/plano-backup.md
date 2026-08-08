---
type: project
created: 2026-08-07
updated: 2026-08-08
status: ✅ CONCLUÍDO (Migração para GCS e automação VM finalizada)
---

# Plano de Backups

Este plano detalha a futura arquitetura de backup unificado para o Core SaaS e os serviços na VM (Chatwoot/Typebot).

## Arquitetura Proposta

*   **Core SaaS (Cloud SQL)**:
    *   Substituir a integração antiga com o Google Drive (GAS) no `backup_service.py` por upload para um bucket seguro do Google Cloud Storage (`jp-saas-backups-producao/core-saas/`).
    *   Acionar a rota `/scheduler/backup-database` através do Cloud Scheduler diariamente.
*   **Chatwoot & Typebot (VM)**:
    *   Criação de um shell script (`/opt/jpsaas/backup.sh`) acionado via cronjob.
    *   O script fará o `pg_dump` dos bancos Postgres nos containers do Docker e compactará o diretório de mídias `/data/storage`.
    *   O backup final compactado será enviado via CLI (`gcloud storage cp`) para o GCS (`jp-saas-backups-producao/chatwoot-typebot/`).
*   **Políticas do GCS**:
    *   Habilitar versionamento de objetos.
    *   Políticas de ciclo de vida: Standard por 30 dias, transição para Nearline/Coldline até 90 dias, exclusão definitiva após 90 dias.
