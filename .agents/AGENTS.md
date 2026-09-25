# Regras do Projeto (Janio Pontes SaaS)

## 🧪 Testes Automatizados (Performance & Isolation)

1. **Mocking Estrito de Serviços Externos**:
   - Todo e qualquer teste automatizado (unitário ou de rota/integração) que interaja com serviços externos (`chatwoot_service`, APIs Meta WhatsApp, GCP, E-mail, etc.) DEVE obrigatoriamente mockar **todas** as chamadas de rede e métodos assíncronos envolvidos (ex: `send_message`, `assign_to_agent_id`, `_request`).
   - NENHUM teste pode realizar requisições HTTP reais de saída para servidores externos.

2. **Validação Obrigatoria de Desempenho dos Testes**:
   - Cada novo teste criado DEVE ser auditado rodando `pytest --durations=10`.
   - Nenhum teste individual pode demorar mais que **0.50s (500ms)**. Se a execução exceder esse limite, a causa (chamada síncrona não mockada ou I/O pesado) DEVE ser tratada e corrigida imediatamente.
