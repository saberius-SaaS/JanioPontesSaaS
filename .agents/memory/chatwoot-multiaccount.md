# Arquitetura e Roteamento Multi-Conta Chatwoot & Typebot

Este documento especifica o funcionamento completo, as regras de negócio, as restrições técnicas da Meta/Chatwoot e o histórico de soluções implementadas para o roteamento de mensagens WhatsApp entre contas no Chatwoot.

---

## 1. Visão Geral da Arquitetura

O sistema opera com **1 único número oficial do WhatsApp Cloud API** conectado à **Conta 1 (Principal)** no Chatwoot. O atendimento é distribuído para contas isoladas do Chatwoot representando departamentos da empresa.

### Mapeamento de Contas e Departamentos

| Departamento | Conta Chatwoot | Observação |
| :--- | :--- | :--- |
| **Triagem / Principal** | **Conta 1** | Linha Física WhatsApp Cloud API + Typebot |
| **Diretoria** | **Conta 2** | Conta de área / diretoria |
| **Societário** | **Conta 3** | Conta do setor Societário |
| **Pessoal** | **Conta 4** | Conta do setor Pessoal / RH |
| **Fiscal** | **Conta 5** | Conta do setor Fiscal |
| **Contábil** | **Conta 6** | Conta do setor Contábil |

---

## 2. Fluxo da Jornada do Atendimento

```
[Cliente envia mensagem no WhatsApp]
                 │
                 ▼
     [Conta 1 (Principal) - Chatwoot] ◄──── (Linha física oficial Meta API)
                 │
                 ▼
       [Typebot: Menu de Opções]
                 │
     (Cliente clica: ex. "Fiscal")
                 │
                 ▼
    [Typebot chama API /api/chatwoot/rotear-area]
                 │
                 ▼
   ┌────────────────────────────────────────────────────────┐
   │                  Backend FastAPI                       │
   ├────────────────────────────────────────────────────────┤
   │ 1. Localiza/cria o contato na Conta de Destino.         │
   │ 2. Cria conversa no Departamento (ex: Conta 5 Fiscal). │
   │ 3. Adiciona histórico como Nota Privada (private=True).│
   │ 4. MANTÉM a conversa ABERTA na Conta 1 (Linha Meta).   │
   └────────────────────────────────────────────────────────┘
                 │
                 ▼
[Mensagens subsequentes do Cliente no WhatsApp]
                 │
                 ▼
  [Webhook /webhook/chatwoot intercepta]
                 │
                 ├──> Identifica conversa ativa no Departamento.
                 ├──> Envia Nota Privada para a conta do Departamento.
                 └──> Bloqueia re-execução do Typebot (evita loop do menu).
```

---

## 3. Principais Soluções Técnicas Aplicadas

### A. Liberação da Janela de 24 Horas em Inboxes WhatsApp via Injeção de Meta Webhook
- **Desafio Arquitetural**: As contas dos departamentos (Conta 2 a 6) usam o tipo de caixa de entrada **WhatsApp (Cloud API)** para permitir o uso de **Modelos/Templates Oficiais da Meta** pelos atendentes. O Chatwoot exige mensagens `incoming` nativas para calcular `can_reply: True` e abrir a janela de 24 horas. Tentativas de enviar `message_type: "incoming"` via API REST normal do Chatwoot eram rejeitadas com `HTTP 422 ("Incoming messages are only allowed in Api inboxes")`.
- **Solução Definitiva (`inject_incoming_whatsapp_message`)**: O backend FastAPI agora dispara o payload no formato oficial do **Meta Webhook** diretamente para o endpoint interno do Chatwoot (`POST /webhooks/whatsapp/{inbox_phone}`). Isso registra a mensagem do cliente como mensagem nativa de WhatsApp na caixa do departamento, ativando `can_reply: True`, liberando o campo de texto dos atendentes e permitindo o envio de mensagens e templates oficiais Meta.

### B. Prevenção de Loop de Reabertura do Menu Typebot
- **Problema**: Ao encerrar a conversa na Conta 1 durante a transferência, qualquer nova resposta do cliente ("OK") abria um novo atendimento na Conta 1, ativando o Typebot novamente.
- **Solução**: A conversa na Conta 1 **permanece aberta e vinculada**, permitindo que o webhook encaminhe as respostas diretamente para o departamento ativo sem disparar a triagem inicial.

### C. Validação Tolerante a Falhas do Webhook do Typebot (`/api/chatwoot/rotear-area`)
- **Problema**: Incompatibilidades de JSON (`HTTP 422 Unprocessable Entity`) ao receber payloads dinâmicos do Typebot ou ausência do parâmetro `phone`.
- **Solução**: Implementado `@model_validator` com fallbacks automáticos para chaves alternativas e recuperação secundária do telefone através da conversa ativa na Conta 1.

---

## 4. Endpoints Principais

* `POST /api/chatwoot/rotear-area`: Chamado pelo Typebot para realizar a transferência de departamento.
* `POST /webhook/chatwoot`: Recebe eventos do Chatwoot (mensagens criadas, atualizações de conversas) e realiza a sincronização transparente de mensagens e estados entre contas.

---

## 5. Arquivos de Código Envolvidos

* [app/routers/webhook.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/webhook.py): Webhook do Chatwoot e roteamento em background.
* [app/routers/chatwoot_router.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/chatwoot_router.py): Endpoint de roteamento chamado pelo Typebot.
* [app/core/config.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/core/config.py): Mapeamento de IDs de contas e inboxes do Chatwoot.
* [app/core/chatwoot_service.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/core/chatwoot_service.py): Métodos de comunicação HTTP com a API REST do Chatwoot.

