# Arquitetura e Roteamento Multi-Conta Chatwoot & Typebot

Este documento especifica o funcionamento completo, as regras de negócio, as restrições técnicas da Meta/Chatwoot e o histórico de soluções implementadas para o roteamento de mensagens WhatsApp entre contas no Chatwoot.

---

## 1. Visão Geral da Arquitetura

O sistema opera com **1 único número oficial do WhatsApp Cloud API** (`+553433186219`) conectado à **Conta 1 (Principal)** no Chatwoot. O atendimento é distribuído para contas isoladas do Chatwoot representando departamentos da empresa.

### Mapeamento Oficial de Contas, Inboxes e Telefones

| Departamento | Conta Chatwoot | Inbox ID | Telefone Registrado no Chatwoot | Observação |
| :--- | :--- | :--- | :--- | :--- |
| **Triagem / Principal** | **Conta 1** | **1** | `+553433186219` | Linha Física WhatsApp Cloud API + Typebot |
| **Diretoria** | **Conta 2** | **13** | `+5534331862192` | WhatsApp Cloud API (Credenciais Meta) |
| **Societário** | **Conta 3** | **14** | `+5534331862193` | WhatsApp Cloud API (Credenciais Meta) |
| **Pessoal** | **Conta 4** | **15** | `+5534331862194` | WhatsApp Cloud API (Credenciais Meta) |
| **Fiscal** | **Conta 5** | **16** | `+5534331862195` | WhatsApp Cloud API (Credenciais Meta) |
| **Contábil** | **Conta 6** | **17** | `+5534331862196` | WhatsApp Cloud API (Credenciais Meta) |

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
     (Cliente clica: ex. "Pessoal")
                 │
                 ▼
    [Typebot chama API /api/chatwoot/rotear-area]
                 │
                 ▼
   ┌───────────────────────────────────────────────────────────────────┐
   │                  Backend FastAPI (`chatwoot_router.py`)           │
   ├───────────────────────────────────────────────────────────────────┤
   │ 1. Localiza/cria o contato na Conta do Departamento (Ex: Conta 4)│
   │ 2. Cria/Garante conversa ABERTA na Conta do Departamento.         │
   │ 3. Injeta mensagem via Meta Webhook endpoint (`+5534331862194`).  │
   │    -> Ativa Janela 24h (`can_reply: True`) e libera Templates Meta.│
   │ 4. Na Conta 1: Mantém conversa OPEN com rótulo "sistema/proativo"│
   │    -> Desativa o Agent Bot (Typebot) na Conta 1 durante o chat.   │
   └───────────────────────────────────────────────────────────────────┘
                 │
                 ▼
[Mensagens subsequentes do Cliente no WhatsApp]
                 │
                 ▼
   [Webhook /webhook/chatwoot intercepta]
                 │
                 ├──> Encaminha mensagem nativa para o Departamento ativo.
                 └──> Mantém Typebot desativado sem re-exibir o menu.
```

---

## 3. Principais Soluções Técnicas Aplicadas

### A. Liberação da Janela de 24 Horas em Inboxes WhatsApp via Injeção de Meta Webhook
- **Desafio Arquitetural**: As contas dos departamentos (Conta 2 a 6) usam o tipo de caixa de entrada **WhatsApp (Cloud API)** para permitir o uso de **Modelos/Templates Oficiais da Meta** pelos atendentes. O Chatwoot exige mensagens `incoming` nativas para calcular `can_reply: True` e abrir a janela de 24 horas. Tentativas de enviar `message_type: "incoming"` via API REST normal do Chatwoot eram rejeitadas com `HTTP 422 ("Incoming messages are only allowed in Api inboxes")`.
- **Solução Definitiva (`inject_incoming_whatsapp_message`)**: O backend FastAPI dispara o payload no formato oficial do **Meta Webhook** diretamente para o endpoint interno do Chatwoot (`POST /webhooks/whatsapp/{inbox_phone}`). Isso registra a mensagem do cliente como mensagem nativa de WhatsApp na caixa do departamento, ativando `can_reply: True`, liberando a caixa de texto e os templates oficiais Meta.

### B. Prevenção do Loop de Reabertura do Menu Typebot
- **Problema**: Se a conversa na Conta 1 fosse encerrada durante a transferência, qualquer nova resposta do cliente ("OK") abria uma nova conversa na Conta 1 com status `bot`, ativando o Typebot novamente.
- **Solução**: Durante o atendimento no departamento, a conversa na Conta 1 **permanece em status `open` com um agente atribuído e etiquetas `["sistema", "proativo"]`**, desativando o Agent Bot da Conta 1. 

### C. Transferência entre Departamentos (Comandos Rápidos & Etiquetas)
- **Atalhos no Chat**: Atendentes podem transferir atendimentos diretamente digitando no chat:
  - `#f` ou `#fiscal` → Setor Fiscal
  - `#p` ou `#pessoal` → Setor Pessoal
  - `#s` ou `#societario` → Setor Societário
  - `#c` ou `#contabil` → Setor Contábil
  - `#d` ou `#diretoria` → Diretoria
- **Etiquetas**: Inserir etiquetas `transferir_fiscal`, `transferir_pessoal`, etc. no Chatwoot.
- O sistema realiza a migração do atendimento, transfere o histórico em Nota Privada, injeta a mensagem no novo inbox via Meta Webhook (`can_reply: True`), abre a conversa de destino e encerra a conversa no departamento de origem.

### D. Sincronização de Encerramento
- Quando o atendente da conta de departamento finaliza o atendimento e clica em **Resolver** no Chatwoot (`status: "resolved"`), a função `sincronizar_encerramento_de_conversa` intercepta o webhook e encerra a conversa correspondente na Conta 1 automaticamente.

### E. Trava Definitiva Anti-Bot no Typebot Bridge (`/opt/typebot_bridge.py`)
- **Causa Raiz Descoberta**: O webhook do Chatwoot para o AgentBot do Inbox 1 dispara para a ponte Python `/opt/typebot_bridge.py` (porta 8002). Anteriormente, a ponte não inspecionava se a conversa na Conta 1 já estava `open`, com etiquetas `["sistema", "proativo"]` ou com atendente atribuído, nem limpava a sessão SQLite (`/opt/typebot_sessions.db`). Isso fazia o Typebot responder *"Desculpe, não entendi..."* a qualquer mensagem de texto livre quando um template outbound era enviado ou um atendimento assumido.
- **Solução Implementada**: A ponte `/opt/typebot_bridge.py` agora verifica ativamente se a conversa possui `labels` contendo `sistema`/`proativo`, status `open` ou atendente atribuído. Se verdadeiro, limpa a sessão em `typebot_sessions.db` e ignora o processamento do Typebot imediatamente, liberando o fluxo limpo entre o cliente e o departamento. Além disso, eventos de `conversation_resolved` e `conversation_status_changed` limpam a sessão SQLite automaticamente.

---

## 4. Endpoints Principais

* `POST /api/chatwoot/rotear-area`: Chamado pelo Typebot para realizar a transferência inicial de departamento.
* `POST /webhook/chatwoot`: Recebe eventos do Chatwoot em tempo real (mensagens criadas, atualizações de conversas, etiquetas e trocas de status) para realizar a sincronização bidirecional entre contas.

---

## 5. Arquivos de Código Envolvidos
 
 ### Camada de Serviços Core (`app/services/central_atendimento/`)
 * [`lifecycle.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/lifecycle.py): `lifecycle_service` (Status, Trava Anti-Bot Conta 1, Rótulos `["sistema", "proativo"]`).
 * [`outbound_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/outbound_service.py): `outbound_service` (Abertura ativa com templates Meta aprovados e auto-lock).
 * [`relay_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/relay_service.py): `relay_service` (Roteamento Conta 1 -> Departamentos via Meta Webhook Injection).
 * [`command_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/command_service.py): `command_service` (Atalhos `#f`, `#p`, `#s`, `#c`, `#d` e transferências por etiqueta).
 * [`messaging_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/messaging_service.py): `messaging_service` (Envio de mensagens públicas, privadas e anexos).
 * [`helpers.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/central_atendimento/helpers.py): Validação de permissões RBAC e normalização de departamentos.

### Camada de Routers HTTP (`app/routers/central_atendimento/` e `app/routers/`)
 * [`app/routers/webhook.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/webhook.py): Dispatcher enxuto (< 70 linhas) que delega eventos para os serviços.
 * [`conversations.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/conversations.py): Listagem e status de conversas.
 * [`messages.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/messages.py): Envio e leitura de mensagens.
 * [`contacts.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/contacts.py): CRUD e importação de contatos.
 * [`app/schemas/central_atendimento.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/schemas/central_atendimento.py): Schemas Pydantic puros (elimina ciclos de importação).

### Interface & Cliente
 * [`app/models/resposta_rapida.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/models/resposta_rapida.py): Modelo SQLAlchemy de respostas rápidas com isolamento por usuário e tenant.
 * [`app/templates/atendimento.html`](file:///g:/Meu%20Drive/JanioPontesSaas/app/templates/atendimento.html): Dashboard nativo 3 colunas (sem iFrame).
 * [`app/static/js/central/`](file:///g:/Meu%20Drive/JanioPontesSaas/app/static/js/central/): Módulos JavaScript frontend (`api.js`, `chat.js`, `conversations.js`, `modals.js`, `state.js`, `main.js`).

---

## 6. Central de Atendimento Nativa (Headless Chatwoot)

### A. Interface 3 Colunas Integrada
- **Coluna 1 (Navegação & Lista)**: Abas dinâmicas de departamentos (filtradas por permissão), alternador Abertos/Resolvidos, busca instantânea.
- **Coluna 2 (Chat & Composer)**:
  - Alternador entre Mensagem Pública (WhatsApp) e Nota Privada (Equipe).
  - Popover de Respostas Rápidas (⚡).
  - Seletor de Templates Meta WhatsApp.
  - Transferência rápida e Encerramento/Reabertura.
- **Coluna 3 (Raio-X do Cliente)**: Ficha cadastral com CNPJ, Razão Social, Regime, Responsáveis e links diretos no SaaS.

### B. Controle de Acesso por Departamento/Caixa (RBAC)
- Usuários comuns (`USER`) operam exclusivamente as caixas dos setores dos quais fazem parte (`UsuarioEquipe`).
- Usuários `ADMIN` e `MASTER` possuem visão e controle total sobre todas as contas do escritório.


### D. Conta de Serviço e Atribuição de Atendentes (2026-10-05)
- **Usuário de Serviço/Automação**: `Sistema SaaS` (`tecnologia@janiopontes.com.br`, User ID 12).
- **Token de API (`CHATWOOT_API_TOKEN`)**: `9S8RDe522bi2dHkcyT3s497Z`.
- **Comportamento das Atividades**: Ações automáticas de infraestrutura (etiquetas `["sistema", "proativo"]`, sincronização de encerramento, rotas e travas anti-bot) são registradas no Chatwoot sob o nome de "Sistema SaaS".
- **Atribuição das Conversas**: Ao iniciar conversas, reabrir ou responder pela Central de Atendimento, o sistema busca e atribui estritamente o `agent_id` do operador conectado (via e-mail `@janiopontes.com.br`), eliminando fallbacks arbitrários.

---

## 7. Dimensionamento de Conexões de Banco de Dados (Cloud SQL db-f1-micro) - Opção A

- **Contexto**: A instância PostgreSQL `jpsaas-db-us` opera em tier `db-f1-micro` (teto seguro de ~25-50 conexões totais).
- **Ajustes Aplicados em `/home/janiopontes/.env` (VM `chatwoot-server-us`)**:
  - `RAILS_MAX_THREADS=5` (reduzido de 15)
  - `SIDEKIQ_CONCURRENCY=5` (reduzido do padrão 15)
  - `WEB_CONCURRENCY=1` (reduzido de 2 workers)
- **Consumo Real Medido**:
  - Chatwoot Rails: 6 conexões
  - Sidekiq: 5 conexões
  - Cloud Run FastAPI: 3 a 5 conexões (`DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`)
  - Conexões internas PostgreSQL / Cloud SQL Agent: 15
  - Total estável medido: **27 conexões** (completamente seguro e livre de saturação).

---

## 8. Fluidez de Atendimento e Sincronização em Tempo Real (2026-10-15)

- **Problema Resolvido**: Mensagens retidas na Conta 1 quando o cliente respondia a um atendimento setorial recém-encerrado (<24h), e injeções desordenadas sem marcação temporal ao rodar diagnóstico.
- **Auto-Cura no Webhook (`relay_service.py`)**:
  - Ao receber mensagem na Conta 1 sem conversa aberta, avalia se existe conversa encerrada em departamento secundário há **menos de 24 horas** (`find_latest_conversation_by_phone`).
  - Em caso positivo, reabre automaticamente o chamado no setor de origem (`garantir_conversa_aberta`), injeta a mensagem em tempo real e trava o Typebot na Conta 1.
- **Alerta Inline no Chat (`atendimento.html`, `chat.js`, `api.js`)**:
  - Checagem assíncrona não-bloqueante (`GET /api/central/conversas/{acc}/{conv}/sync-status`).
  - Exibição de banner discreto no topo do chat quando `missing_count > 0`.
  - Botão de sincronização rápida (`POST /api/central/conversas/{acc}/{conv}/sincronizar`).
- **Preservação Cronológica**:
  - Mensagens recuperadas recebem o prefixo com horário real: `🕒 [Enviada pelo cliente em DD/MM/AAAA às HH:MM]: {conteúdo}`.





