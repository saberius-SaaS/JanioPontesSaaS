---
type: feature
created: 2026-09-14
updated: 2026-09-14
---

# Guia Pós-Implementação: Chatwoot Multi-Conta & Typebot

O código de integração para o roteamento por área (5 contas isoladas: Diretoria, Societário, Pessoal, Fiscal, Contábil) e transferência entre contas via etiquetas (`transferir_[area]`) já foi totalmente codificado e testado no repositório.

## Arquivos de Instrução Salvos:
- Guia Completo de Ativação Manual: [guia_pos_implementacao_chatwoot.md](file:///C:/Users/jpontes/.gemini/antigravity-ide/brain/1a8898ff-ecee-45d1-8a7d-324d56a4d496/guia_pos_implementacao_chatwoot.md)
- Plano Arquitetural: [implementation_plan.md](file:///C:/Users/jpontes/.gemini/antigravity-ide/brain/1a8898ff-ecee-45d1-8a7d-324d56a4d496/implementation_plan.md)

## Mapeamento de Contas Criadas (Account IDs & Inbox IDs):
- **Diretoria**: Account ID `2` | Inbox ID `8`
- **Societário**: Account ID `3` | Inbox ID `9`
- **Pessoal**: Account ID `4` | Inbox ID `10`
- **Fiscal**: Account ID `5` | Inbox ID `11`
- **Contábil**: Account ID `6` | Inbox ID `12`

## Status da Integração:
- [x] Contas e Inboxes vinculadas no Cloud Run e testadas com sucesso (`/api/chatwoot/rotear-area`).
- [x] Typebot configurado com os blocos HTTP de roteamento direto.

## Status das Pendências:
- [x] Etiquetas de transferência criadas nas 5 contas (`transferir_[area]`).
- [x] Cadastro do Webhook `https://app.janiopontes.com.br/webhook/chatwoot` (com `Message Created` e `Conversation Updated`) configurado.

