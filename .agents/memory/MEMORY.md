# Memory Index

## ⚠️ LEITURA OBRIGATÓRIA (P0)
- [session] **Regras de Sessão e Economia de Tokens** → SESSION_RULES.md
- [diretriz-mestra] **Princípio da Realidade, Transparência e Precisão (Fatos reais, zero fantasia/suposição)** → AGENTS.md

## Arquiteturas e Convenções Ativas (P0)

- [operacao-ativa] **Central de Atendimento em Operação Real**: Rigor máximo em produção (zero disrupção em tempo real).
- [chatwoot] Arquitetura e Roteamento Multi-Conta Chatwoot, Meta Webhook Injection e Atalhos de Transferência → chatwoot-multiaccount.md
- [central] Serviços e Routers modulares da Central (`app/services/central_atendimento` e `app/routers/central_atendimento`).
- [central-metrics] Analytics, SLA 5 min e RBAC da Central (`/atendimento/metricas`).
- [deploy] O usuário sempre executa os deploys manualmente via `deploy.ps1` (nunca disparar deploy autônomo).
- [central-ia] **Central de Atendimento com IA Nativa**: Arquitetura 100% no SaaS, CRM Ativo, Whitelist Admin e Roteamento Multi-Conta → planejamento-central-ia.md
- [central-timezone] **Fuso Horário Padrão Local (BRT / America/Sao_Paulo)**: Todos os horários da central de atendimento (expediente, notas, logs, SLA) DEVEM obrigatoriamente usar `app.core.timezone` (`agora_br`, `para_brasilia`, `formatar_brasilia`, UTC-3) para evitar erros de timezone no Cloud Run (UTC).
- [testes-sync] **Proibição de Testes Assíncronos (`async def`)**: Todo teste DEVE ser síncrono `def test_...()` chamando corrotinas com `asyncio.run()`.
- [token-saver] **Zero Diários/Changelogs no MEMORY.md**: Histórico de alterações pertence exclusivamente ao Git. O MEMORY.md armazena apenas convenções e decisões arquiteturais ativas.
- [testes-lean] **Zero Testes Preliminares**: Nunca rodar testes no início de tarefas. Testar apenas pontualmente no final da alteração o arquivo específico afetado.
