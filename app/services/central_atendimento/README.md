# Central de Atendimento - Serviços Especializados (Core Business Logic)

Este diretório contém toda a lógica de negócio, integrações, controle de ciclo de vida e roteamento da Central de Atendimento e do Chatwoot Multi-Conta.

---

## 🗺️ Mapa de Responsabilidades

| Arquivo | Classe / Objeto | Responsabilidade Principal |
| :--- | :--- | :--- |
| [`lifecycle.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/lifecycle.py) | `lifecycle_service` | **Gestão de Status & Trava Anti-Typebot**: Garante status `open`, etiquetas `["sistema", "proativo"]`, atribuição de atendentes e trava em todas as conversas do contato na Conta 1. |
| [`outbound_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/outbound_service.py) | `outbound_service` | **Abertura Ativa de Conversas (Outbound)**: Disparo de templates oficiais aprovados pela Meta com trava automática da Conta 1 e injeção Meta Webhook. |
| [`relay_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/relay_service.py) | `relay_service` | **Roteamento & Injeção de Mensagens**: Recebe mensagens do WhatsApp (Conta 1) e encaminha para as contas de departamento (Contas 2 a 6) via Meta Webhook (liberando a janela 24h). |
| [`command_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/command_service.py) | `command_service` | **Atalhos & Transferências**: Processa comandos digitados no chat (`#f`, `#p`, `#s`, `#c`, `#d`) e etiquetas de transferência departamental (`transferir_[area]`). |
| [`messaging_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/messaging_service.py) | `messaging_service` | **Envio de Mensagens & Anexos**: Envio de mensagens públicas, notas privadas de equipe e upload de arquivos com URLs seguras. |
| [`helpers.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/helpers.py) | Funções puras | **Permissões RBAC & Utilitários**: Normalização de nomes de departamentos e validação de permissões de usuário por equipe/departamento. |

---

## 🛡️ Regras Críticas do Chatwoot & Typebot

1. **Conta 1 (Principal) vs Contas 2-6 (Departamentos)**:
   - Toda mensagem recebida no WhatsApp físico chega primeiro na **Conta 1**.
   - Para que o cliente não receba a mensagem de fallback do Typebot (*"Desculpe, não entendi..."*), todas as conversas desse contato na Conta 1 **devem permanecer com status `open`, atribuídas a atendente humano e com etiquetas `["sistema", "proativo"]`**.
2. **Injeção de Meta Webhook**:
   - Para abrir a janela de 24 horas nos departamentos e permitir envio de mensagens livres, as mensagens são injetadas via `inject_incoming_whatsapp_message`.
3. **Isolamento e Sem Dependências Circulares**:
   - Os serviços **nunca** devem importar módulos de `app.routers`. Todos os contratos de dados residem em [`app/schemas/central_atendimento.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/schemas/central_atendimento.py).
