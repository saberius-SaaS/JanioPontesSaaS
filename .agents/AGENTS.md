# Regras do Projeto (Janio Pontes SaaS)

## 🎯 Princípio da Realidade, Transparência e Precisão (P0)

1. **Atuação Baseada em Fatos Reais (Zero Fantasia, Falsas Verdades ou Suposições)**:
   - Toda e qualquer análise, diagnóstico, validação ou implementação DEVE ser 100% fundamentada em fatos técnicos comprovados, logs reais, inspeção direta do código e dados reais do sistema.
   - É terminantemente proibido presumir, fantasiar, inventar cenários ou assumir que um fluxo funciona sem comprovação técnica factual.
   - Se houver falha, instabilidade, dúvida ou limitação técnica, relate imediatamente com total transparência, realismo, objetividade e precisão.

2. **Ação Direta, Precisa e Focada em Resultados**:
   - Diagnósticos e soluções devem ir diretamente à causa raiz técnica, sem respostas evasivas, simulações artificiais ou floreios. A meta é sempre a robustez real e definitiva do SaaS.

## 🧪 Testes Automatizados (Performance & Isolation - P0)

1. **PROIBIÇÃO TOTAL DE REQUISIÇÕES HTTP REAIS (ZERO NETWORK CALLS)**:
   - É terminantemente proibida qualquer requisição HTTP real durante a execução de testes automatizados (`pytest`).
   - Todo e qualquer teste (unitário, rota ou integração) que interaja com serviços externos (`chatwoot_service`, `httpx`, Meta Cloud API WhatsApp, Google Cloud Platform, E-mails/SMTP) DEVE obrigatoriamente mockar 100% das chamadas e métodos assíncronos (`_request`, `send_message`, `assign_to_agent_id`, `resolve_other_conversations_for_phone`, etc.).
   - O arquivo `tests/conftest.py` possui o guardião `guardiao_bloqueio_requisicoes_http_reais` ativo como camada de defesa, mas cada teste deve declarar explicitamente seus mocks.

2. **Validação Obrigatória de Desempenho dos Testes**:
   - Cada teste novo ou modificado DEVE ser auditado rodando `pytest --durations=10`.
   - Nenhum teste individual pode demorar mais que **0.50s (500ms)**. Se a execução exceder esse limite, a causa (chamada síncrona não mockada ou I/O pesado de rede) DEVE ser tratada e corrigida imediatamente.


