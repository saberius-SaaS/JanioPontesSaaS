# Memory Index

## ⚠️ LEITURA OBRIGATÓRIA (P0)
- [session] **Regras de Sessão e Economia de Tokens** → SESSION_RULES.md
- [diretriz-mestra] **Princípio da Realidade, Transparência e Precisão (Fatos reais, zero fantasia/suposição)** → AGENTS.md

## Arquiteturas e Convenções Ativas (P0)

- [operacao-ativa] **Central de Atendimento em Operação Real**: Rigor máximo em produção (zero disrupção em tempo real).
- [chatwoot] Arquitetura e Roteamento Multi-Conta Chatwoot, Meta Webhook Injection e Atalhos de Transferência → chatwoot-multiaccount.md
- [central] Serviços e Routers modulares da Central (`app/services/central_atendimento` e `app/routers/central_atendimento`).
- [central-metrics] Analytics, SLA 5 min e RBAC da Central (`/atendimento/metricas`).
- [deploy] **Fluxo Oficial Direto (`.\deploy.ps1`)**: Ao atingir o checkpoint, o usuário simplesmente roda `.\deploy.ps1`. O próprio script valida a bateria de testes automatizados (`pytest tests/`), aborta se houver erro, ou faz o `git add .`, `git commit`, `git push` e o deploy no Cloud Run automaticamente.
- [infra] **Infraestrutura, Cloud Run, VM e Cronjobs (Sob Demanda)** → infra-producao.md
- [central-ia] **Central de Atendimento com IA Nativa (Produção Ativa)**: Arquitetura 100% no SaaS, CRM Ativo, Roteamento Multi-Conta, Meta Webhook Injection, Briefing VIP e Despedida Cordial Anti-Vácuo → docs/planejamento/planejamento-central-ia.md
- [central-timezone] **Fuso Horário Padrão Local (BRT / America/Sao_Paulo) & Expediente Oficial**: Todos os horários da central (expediente, notas, logs, SLA) DEVEM obrigatoriamente usar `app.core.timezone` (`agora_br`, `para_brasilia`, UTC-3). Expediente oficial: **Segunda a Sexta, das 08:00 às 12:00 e das 13:00 às 17:00** (intervalo de almoço das 12:00 às 13:00).
- [testes-sync] **Proibição de Testes Assíncronos (`async def`)**: Todo teste DEVE ser síncrono `def test_...()` chamando corrotinas com `asyncio.run()`.
- [terminal-lean] **Atuação Direta da IA & Execução Delegada de Testes/Deploy (P0)**: A IA possui autorização para atuar diretamente com scripts e comandos para investigações e soluções de problemas. Bateria de testes automatizados e deploy são executados pelo usuário via `.\deploy.ps1`. Ao concluir as alterações de código, a IA pausa o turno com `⏸️ [CHECKPOINT: AGUARDANDO EXECUÇÃO LOCAL]`.
- [integracao-dominio] **Planejamento de Integração SaaS ⇄ Domínio Sistemas (Thomson Reuters)**: Arquitetura híbrida, casos de uso, segurança, LGPD e roadmap em fases → docs/planejamento/planejamento-integracao-dominio.md
- [ambiente-local-drive] **Raiz Local Oficial & Espelho no Google Drive**: A raiz ativa de desenvolvimento, testes e deploy fica em `C:\Projetos\JanioPontesSaaS`. `G:\Meu Drive\JanioPontesSaas` é mantido apenas como espelho de backup automático via `scripts/sync_to_drive.ps1` (`robocopy`, sem `venv`, `.git` e caches).
- [pypdf-dependencias-drive] **Importação Resiliente de Dependências (Google Drive / pypdf - P0)**: Pacotes utilitários como `pypdf` DEVEM ter importação resiliente (`try/except ImportError: pypdf = None` com fallback) na aplicação e uso obrigatório de `pytest.importorskip("pypdf")` nos testes para nunca interromper a coleta do `deploy.ps1` no `venv` do Google Drive.
- [limite-modulos] **Teto de Segurança e Modularização (Anti-Monólito - P0)**: Teto rígido de 500 linhas para qualquer novo arquivo Python em `app/` (ideal 150-300). 16 arquivos legados catalogados na baseline (`.agents/config/module_size_baseline.json`) com inchaço bloqueado via `.agents/scripts/audit_module_sizes.py --check`. Refatorações devem usar estritamente o padrão Facade com 100% de compatibilidade retroativa e testes isolados.
- [visao-completa-primeira-acao] **Análise Completa Desde a Primeira Ação (P0)**: Proibido trabalhar de forma reativa/"passo a passo" deixando variáveis óbvias para depois. Antes de propor ou implementar uma solução (ex.: apuração fiscal, integrações, auditorias), mapear e cobrir **todas** as variáveis e fontes relacionadas de uma só vez (ajustes, crédito presumido, sub-apuração, incentivos/RET, saldos anteriores, testes e limites de módulo).
