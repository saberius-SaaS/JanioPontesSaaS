# Roteamento Multi-Conta Chatwoot & Typebot

## Status do Roteamento
- **Deploy:** Realizado no Cloud Run (revisão `jp-saas-app-00314-8c7`).
- **Endpoint:** `/api/chatwoot/rotear-area` (app/routers/chatwoot_router.py).

## Correções Aplicadas
1. **Model Flexível (`RouteAreaRequest`):** `telefone` e `area` tornados opcionais com fallback para impedir erros `HTTP 422`.
2. **Aliases do Typebot:** Normalização automática de `phone`, `number`, `department`, `setor`, etc.
3. **Fallback por Conversa Ativa:** Se o Typebot não enviar telefone, o sistema busca a conversa ativa na Conta 1, obtém o número e transfere para a conta da área resolvendo a anterior.

## Mapeamento de Contas
- Conta 1: Principal / Triagem / Diretoria
- Conta 2: Societário
- Conta 4: Pessoal (Inbox 15) & Fiscal (Inbox 1)
- Conta 5: Contábil
