# Plano de Implementação: CFO Virtual e Auditoria de Balancetes

> **Decisões confirmadas:** Modelo Híbrido (cálculos Python + chat IA Interativo), Inputs Estruturados (formulário manual), Portal do Cliente com notificação por e-mail. Digitação desacoplada do fluxo de tarefas. **Opção B Ativada (Ambição): Chat CFO Virtual Integrado.**

---

## 📋 Overview

### O Problema
O empresário muitas vezes não entende a linguagem contábil e as demonstrações estáticas não respondem às suas dúvidas específicas. Falhas na comunicação reduzem a percepção de valor.

### A Solução (CFO Virtual)
Uma plataforma onde o contador insere dados fundamentais do balancete, e o sistema os transforma em inteligência de negócios. Além de ver um dashboard com gráficos históricos, o cliente interage com um **Chatbot CFO Virtual**.
A IA responderá **exclusivamente** com base nos dados fornecidos pelo contador, sob regras estritas de "aterramento" (grounding) para garantir **zero alucinação e precisão absoluta**.

### Diretrizes de Segurança Extrema (Confiança do Cliente)
Para garantir precisão e evitar perda de confiança:
1. **Zero Achismos (Temperatura Baixa):** A IA será configurada com `temperature = 0.1` para ser analítica e factual, sem criatividade arriscada.
2. **Prompt Restritivo:** A IA receberá instruções estritas: *"Responda apenas com base nos números fornecidos. Se a resposta não estiver nos dados, diga 'Não possuo essa informação nos dados contábeis fornecidos para este mês'."*
3. **Bloqueio de Assuntos:** O sistema bloqueará (via prompt) respostas a perguntas não relacionadas a finanças/negócios ou ao balancete.
4. **Isolamento de Dados (RLS):** Cada sessão de chat será amarrada rigorosamente ao `tenant_id` e ao ID do cliente logado.

---

## 🏗️ Stack Tecnológica

- **Tipo**: WEB (FastAPI + Jinja2 + Tailwind v4)
- **Banco**: PostgreSQL (SQLAlchemy + Alembic, com RLS)
- **IA**: Gemini API (`gemini-2.5-flash` para chat de baixa latência e baixo custo)
- **Gráficos**: Chart.js v4 (CDN)

---

## 📁 Estrutura de Arquivos

```plaintext
app/
├── core/
│   └── ia_service.py                  # [NOVO] Integração Gemini API e prompts estritos
├── models/
│   ├── balancete.py                   # [NOVO] Modelo BalanceteAnalise
│   └── chat_cfo.py                    # [NOVO] Modelos SessaoChat e MensagemChat
├── routers/
│   ├── balancete.py                   # [NOVO] CRUD admin + disponibilização
│   ├── chat.py                        # [NOVO] Endpoint de streaming de respostas da IA
│   └── portal.py                      # [ALTERADO] Rotas do dashboard e interface de chat
└── templates/
    ├── balancete.html                 # [NOVO] Tela admin de digitação (rascunho)
    ├── portal/
    │   ├── analise_financeira.html    # [NOVO] Dashboard de gráficos Chart.js
    │   └── partials/chat_cfo.html     # [NOVO] Interface do chat interativo
    └── emails/
        └── analise_balancete.html     # [NOVO] E-mail corporativo de notificação
```

---

## 🗺️ Task Breakdown

### FASE 0 — Banco de Dados: Dados Financeiros e Chat

- **T1: Modelos de Dados Financeiros** (`app/models/balancete.py`)
  - Criação da tabela `BalanceteAnalise` com RLS, guardando Faturamento, Custos, EBITDA, Lucro, Ativo, Passivo (e índices calculados).
- **T2: Modelos do Chat Interativo** (`app/models/chat_cfo.py`)
  - Criação de `SessaoChat` (id, cliente_id, data) e `MensagemChat` (id, sessao_id, role [user/model], conteudo).
- **T3: Migração Alembic**
  - Gerar e aplicar migrações para as novas tabelas.

### FASE 1 — Motor de IA e Segurança Restritiva

- **T4: Serviço de IA CFO** (`app/core/ia_service.py`)
  - Criar função de geração de resumo inicial (para e-mail/dashboard).
  - Criar função de chat `responder_cliente(mensagem, historico_chat, dados_financeiros_cliente)`.
  - **Foco Absoluto:** Criar o System Prompt "CFO Blindado" com restrições extremas contra alucinações.

### FASE 2 — Interface Administrativa (Contador)

- **T5: Tela e Rotas de Digitação** (`app/routers/balancete.py` e `balancete.html`)
  - Painel onde apenas o ADMIN digita os 14 campos do mês.
  - O sistema calcula os 18 indicadores matematicamente e salva como "Rascunho".
- **T6: Fluxo de Disponibilização e E-mail**
  - Botão "Disponibilizar ao Cliente". Gera o resumo estático, altera o status e envia o e-mail premium em HTML informando que o painel e o CFO Virtual estão disponíveis.

### FASE 3 — Portal do Cliente (UAU Factor)

- **T7: Dashboard de Análise** (`analise_financeira.html`)
  - Renderizar os 18 indicadores e os gráficos de evolução (Chart.js) para os meses já disponíveis.
- **T8: Interface do Chat CFO Virtual** (`chat.py` e `chat_cfo.html`)
  - Criar a interface de chat na lateral ou rodapé do dashboard.
  - Implementar comunicação assíncrona (AJAX/Fetch) para a IA responder baseada nos gráficos que o cliente está vendo.

---

## 🏁 Phase X: Validação de Segurança e Qualidade

Além das validações padrão (Testes, Linter, Segurança, UX, RLS):

### 🛑 Auditoria de Confiança (Simulação Red Team)
Antes de liberar para os clientes, faremos testes de estresse contra a IA:
1. **Teste de Alucinação:** Perguntar à IA o faturamento de meses não digitados (Ela DEVE se recusar a responder).
2. **Teste de Escopo:** Perguntar sobre conselhos de investimento na bolsa de valores (Ela DEVE dizer que é restrita aos dados da empresa).
3. **Teste de Sigilo:** Tentar aplicar "prompt injection" pedindo para ignorar as regras anteriores.
