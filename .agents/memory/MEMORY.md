# Memory Index

## ⚠️ LEITURA OBRIGATÓRIA (P0)
- [session] **LER ANTES DE QUALQUER AÇÃO** → SESSION_RULES.md
- [diretriz-mestra] **Princípio da Realidade, Transparência e Precisão (Fatos reais, zero fantasia/suposição)** → AGENTS.md

## Arquiteturas e Convenções Ativas (P0)

- [operacao-ativa] **Central de Atendimento em Operação Real**: Rigor máximo em qualquer mudança para garantir zero disrupção em produção → AGENTS.md
- [chatwoot] Arquitetura e Roteamento Multi-Conta Chatwoot, Meta Webhook Injection e Atalhos de Transferência → chatwoot-multiaccount.md
- [central] Arquitetura Modular dos Serviços e Routers da Central de Atendimento (app/services/central_atendimento & app/routers/central_atendimento) → chatwoot-multiaccount.md
- [central-metrics] Módulo de Analytics & Métricas da Central (SLA 5 min, Alertas, Modal Rápido na Central, Dashboard `/atendimento/metricas` e segregação RBAC ADMIN vs Times) → chatwoot-multiaccount.md
- [project] Always create a new dedicated branch for major code changes → project-conventions.md
- [deploy] O usuário sempre executa os deploys manualmente (nunca disparar scripts de deploy de forma autônoma).


## Histórico de Conclusões (Arquivado)
- [2026-10-15] Correção da Trava Anti-Bot no Typebot Bridge (`/opt/typebot_bridge.py`): eliminação definitiva de mensagens indevidas do Typebot em templates outbound e atendimentos humanos ativos.
- [2026-10-07] Módulo de Analytics & SLA da Central de Atendimento (Modal Rápido + Dashboard Executivo `/atendimento/metricas`)
- [2026-09-23] Liberação da Janela de 24h & Templates Meta nas 5 contas secundárias do Chatwoot (100% Operacional)





