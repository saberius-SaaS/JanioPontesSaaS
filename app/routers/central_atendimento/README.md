# Central de Atendimento - Camada HTTP (Routers)

Este diretório contém os endpoints HTTP enxutos da Central de Atendimento, responsáveis exclusivamente por validação de requisição, autenticação, RBAC e delegação para os serviços em `app/services/central_atendimento/`.

---

## 🗺️ Mapa de Routers & Endpoints

| Arquivo | Prefixo / Escopo | Endpoints Principais |
| :--- | :--- | :--- |
| [`conversations.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/conversations.py) | `/api/central` | `GET /conversas`<br>`POST /conversas/{acc}/{id}/status`<br>`POST /conversas/{acc}/{id}/transferir`<br>`POST /conversas/{acc}/{id}/atribuir-agente`<br>`GET /agentes/{acc}` |
| [`messages.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/messages.py) | `/api/central` | `GET /conversas/{acc}/{id}/mensagens`<br>`POST /conversas/{acc}/{id}/responder`<br>`GET /templates/{acc}` |
| [`contacts.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/contacts.py) | `/api/central` | `GET /contatos`<br>`POST /contatos`<br>`PUT /contatos/{id}`<br>`DELETE /contatos/{id}`<br>`POST /contatos/importar-chatwoot`<br>`POST /iniciar-conversa` |
| [`helpers.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/helpers.py) | Utilitários | Re-export limpo de `app.services.central_atendimento.helpers` para compatibilidade retroativa. |

---

## 💡 Diretrizes para Novos Endpoints / Inovações

1. **Routers Enxutos (< 100 linhas por router)**: Mantenha a rota focada em receber parâmetros e retornar JSON. Lógicas de negócio devem ser adicionadas no serviço correspondente em `app/services/central_atendimento/`.
2. **Autenticação & RBAC**: Sempre use `_obter_usuario_atual(request, db)` e `_validar_permissao_conta(user, account_id, db)` antes de acessar dados setoriais.
