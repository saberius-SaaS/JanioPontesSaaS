# 📐 Plano de Refatoração Modular: Frontend da Central & Suítes de Testes

> **Status:** Planejado para Execução Futura (Não Bloqueante)  
> **Diretriz Máxima:** Zero disrupção na operação ativa em produção, preservação total de namespaces e contratos, isolamento de testes (< 500ms).

---

## 🎯 1. Diagnóstico e Justificativa

Após a eliminação de 100% dos monólitos de backend em `app/` (todos os módulos Python $\le 500$ linhas), os pontos de atenção remanescentes concentram-se no frontend da Central de Atendimento e em suítes de testes consolidadas.

### 1.1 Resumo dos Alvos Identificados

| Arquivo | Tamanho Atual | Domínio | Classificação de Risco |
| :--- | :---: | :---: | :--- |
| `app/static/js/central_atendimento.js` | 1.783 linhas | Frontend (Legado) | **Eliminado ✅** (Código morto, removido com segurança) |
| `app/static/js/central/chat.js` | 1.202 linhas | Frontend (Central) | 🟡 Médio (Produção ativa / Múltiplas responsabilidades) |
| `app/static/js/central/conversations.js` | 803 linhas | Frontend (Central) | 🟢 Moderado (Lista lateral e filtros) |
| `app/static/js/central/main.js` | 570 linhas | Frontend (Central) | 🟢 Baixo (Coordenação de inicialização) |
| `tests/test_central_atendimento.py` | 1.263 linhas | Testes Backend | ⚪ Informativo (Sem impacto em runtime) |
| `tests/test_reforma_tributaria_relatorios.py` | 887 linhas | Testes Backend | ⚪ Informativo (Sem impacto em runtime) |
| `tests/test_ai_triage_service.py` | 753 linhas | Testes Backend | ⚪ Informativo (Sem impacto em runtime) |
| `tests/test_mei_core.py` | 625 linhas | Testes Backend | ⚪ Informativo (Sem impacto em runtime) |

---

## 🎨 2. Roadmap: Frontend da Central de Atendimento

A Central de Atendimento opera com clientes e atendentes reais em tempo real. A refatoração do frontend **não** deve reescrever a arquitetura nem introduzir bundlers pesados, mantendo o padrão Vanilla JS estruturado sob o namespace `window.CentralAtendimento` (CA).

### Fase F1: Modularização de `app/static/js/central/chat.js` (1.202 linhas ➔ $\le 300$ linhas)

O módulo `chat.js` acumula atualmente 6 responsabilidades. Ele será fatiado em 3 sub-módulos especialistas, mantendo `chat.js` como Facade coordenador:

```mermaid
graph TD
    CA["window.CentralAtendimento"] --> ChatFacade["chat.js (Facade Coordenador ~150 lin)"]
    ChatFacade --> M1["chat_messages.js (~350 lin)<br/>• renderMessages()<br/>• _isSystemNoise()<br/>• _renderPrivateNoteCard()<br/>• formatMessageText()"]
    ChatFacade --> M2["chat_composer.js (~380 lin)<br/>• handleSendMessage()<br/>• addFiles() / attachments<br/>• applyWindowExpiredState()<br/>• expandQuickRepliesInInput()"]
    ChatFacade --> M3["chat_agents.js (~200 lin)<br/>• loadAccountAgents()<br/>• handleAssignAgent()<br/>• handleTransfer()"]
```

#### Regras de Execução da Fase F1:
1. **Preservação de API Pública**: Métodos como `CA.chat.loadMessages()`, `CA.chat.handleSendMessage()`, etc., continuam sendo invocados exatamente da mesma forma pelo HTML e pelos outros scripts.
2. **Inclusão no Template**: Adicionar as tags `<script src="/static/js/central/chat_messages.js?v=...">` em `atendimento.html` respeitando a ordem de dependências antes de `chat.js`.
3. **Auditoria em Tela**: Testar envio de texto, anexos, notas privadas, transferência de departamento e balões em ambiente controlado antes de validação final.

---

### Fase F2: Modularização de `app/static/js/central/conversations.js` (803 linhas ➔ $\le 300$ linhas)

Dividir a gestão da lista lateral de conversas:
1. `conversations_render.js` (~350 lin): Renderização dos cards de conversa, formatação de badges, preview de última mensagem e indicadores de canal (WhatsApp/Meta).
2. `conversations_filter.js` (~200 lin): Filtros por departamento (`currentArea`), status (`open`/`resolved`) e busca de contatos.
3. `conversations.js` (~250 lin): Polling, atualização de estado ativo e sincronização SWR.

---

## 🧪 3. Roadmap: Fatiamento de Suítes de Testes

Os testes automatizados não impactam o runtime de produção e já estão em conformidade com o P0 (100% isolados, sem chamadas HTTP externas e $\le 500$ms por teste). A divisão deve ocorrer **organicamente** sob demanda de desenvolvimento:

### Fatiamento Proposto para `tests/test_central_atendimento.py` (1.263 linhas)

| Novo Arquivo de Teste | Foco de Cobertura | Linhas Estimadas |
| :--- | :--- | :---: |
| `tests/central/test_central_chat_messages.py` | Envio de mensagens, templates HSM, anexos e notas privadas | ~350 lin |
| `tests/central/test_central_assignment.py` | Atribuição de atendentes, transferências e filtros departamentais | ~300 lin |
| `tests/central/test_central_webhooks_router.py` | Roteamento de webhooks e injeção Meta | ~300 lin |
| `tests/central/test_central_raiox_metrics.py` | Integração do Raio-X e indicadores de SLA | ~300 lin |

---

## 🛡️ 4. Protocolo de Segurança e Ativação

- Cada etapa de fatiamento frontend só deve ser iniciada fora do horário de pico de atendimento ou em janela técnica.
- Todo commit deve passar obrigatoriamente pela validação local via `.\deploy.ps1`.
