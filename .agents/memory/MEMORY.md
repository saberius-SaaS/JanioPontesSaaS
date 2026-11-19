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
- [central-ia] **Central de Atendimento com IA Nativa**: Arquitetura 100% no SaaS, CRM Ativo, Whitelist Admin e Roteamento Multi-Conta → docs/planejamento/planejamento-central-ia.md
- [central-timezone] **Fuso Horário Padrão Local (BRT / America/Sao_Paulo) & Expediente Oficial**: Todos os horários da central (expediente, notas, logs, SLA) DEVEM obrigatoriamente usar `app.core.timezone` (`agora_br`, `para_brasilia`, UTC-3). Expediente oficial: **Segunda a Sexta, das 08:00 às 12:00 e das 13:00 às 17:00** (intervalo de almoço das 12:00 às 13:00).
- [testes-sync] **Proibição de Testes Assíncronos (`async def`)**: Todo teste DEVE ser síncrono `def test_...()` chamando corrotinas com `asyncio.run()`.
- [terminal-lean] **Execução Delegada via Terminal Local (Zero Custo de Tokens - P0)**: Toda e qualquer ação que possa ser executada via terminal (testes `pytest`, commits/status git, auditorias `audit_module_sizes.py`, migrações alembic, scripts) DEVE ser indicada expressamente pela IA com o comando exato, pausando a execução em `[CHECKPOINT]` para aguardar a realização pelo usuário. Somente após a confirmação expressa do usuário ("OK" ou envio do retorno) a IA segue adiante.
- [integracao-dominio] **Planejamento de Integração SaaS ⇄ Domínio Sistemas (Thomson Reuters)**: Arquitetura híbrida, casos de uso, segurança, LGPD e roadmap em fases → docs/planejamento/planejamento-integracao-dominio.md
- [ambiente-local-drive] **Operação Google Drive & Área Local**: O workspace principal está em `g:\Meu Drive\JanioPontesSaas`. Para instalação/download de dependências de arquivos ou operações com I/O intensivo para evitar bloqueios de streaming do Google Drive, utilizar a área local `c:\Projetos\JanioPontesSaaS`.
- [pypdf-dependencias-drive] **Importação Resiliente de Dependências (Google Drive / pypdf - P0)**: Pacotes utilitários como `pypdf` DEVEM ter importação resiliente (`try/except ImportError: pypdf = None` com fallback) na aplicação e uso obrigatório de `pytest.importorskip("pypdf")` nos testes para nunca interromper a coleta do `deploy.ps1` no `venv` do Google Drive.
- [limite-modulos] **Teto de Segurança e Modularização (Anti-Monólito - P0)**: Teto rígido de 500 linhas para qualquer novo arquivo Python em `app/` (ideal 150-300). 16 arquivos legados catalogados na baseline (`.agents/config/module_size_baseline.json`) com inchaço bloqueado via `.agents/scripts/audit_module_sizes.py --check`. Refatorações devem usar estritamente o padrão Facade com 100% de compatibilidade retroativa e testes isolados.
