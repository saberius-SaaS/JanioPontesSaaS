# Regras do Projeto (Janio Pontes SaaS)

## 🎯 Princípio da Realidade, Transparência e Precisão (P0)

1. **Atuação Baseada em Fatos Reais (Zero Fantasia, Falsas Verdades ou Suposições)**:
   - Toda e qualquer análise, diagnóstico, validação ou implementação DEVE ser 100% fundamentada em fatos técnicos comprovados, logs reais, inspeção direta do código e dados reais do sistema.
   - É terminantemente proibido presumir, fantasiar, inventar cenários ou assumir que um fluxo funciona sem comprovação técnica factual.
   - Se houver falha, instabilidade, dúvida ou limitação técnica, relate imediatamente com total transparência, realismo, objetividade e precisão.

2. **Ação Direta, Precisa e Focada em Resultados**:
   - Diagnósticos e soluções devem ir diretamente à causa raiz técnica, sem respostas evasivas, simulações artificiais ou floreios. A meta é sempre a robustez real e definitiva do SaaS.

## 🧪 Testes Automatizados (Performance & Isolation)

1. **Mocking Estrito de Serviços Externos**:
   - Todo e qualquer teste automatizado (unitário ou de rota/integração) que interaja com serviços externos (`chatwoot_service`, APIs Meta WhatsApp, GCP, E-mail, etc.) DEVE obrigatoriamente mockar **todas** as chamadas de rede e métodos assíncronos envolvidos (ex: `send_message`, `assign_to_agent_id`, `_request`).
   - NENHUM teste pode realizar requisições HTTP reais de saída para servidores externos.

2. **Validação Obrigatória de Desempenho dos Testes**:
   - Cada novo teste criado DEVE ser auditado rodando `pytest --durations=10`.
   - Nenhum teste individual pode demorar mais que **0.50s (500ms)**. Se a execução exceder esse limite, a causa (chamada síncrona não mockada ou I/O pesado) DEVE ser tratada e corrigida imediatamente.

