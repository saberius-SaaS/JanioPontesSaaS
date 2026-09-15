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

## Próximos Passos Pendentes:
1. Obter o **Inbox ID** de cada caixa de entrada criada dentro de cada uma dessas 5 contas.
2. Criar/obter o **User API Access Token** ou **Bot Token** correspondente a cada conta.
3. Configurar as variáveis de ambiente no serviço Cloud Run (ou `.env` de produção):
   - `CHATWOOT_ACCOUNT_ID_DIRETORIA=2`
   - `CHATWOOT_ACCOUNT_ID_SOCIETARIO=3`
   - `CHATWOOT_ACCOUNT_ID_PESSOAL=4`
   - `CHATWOOT_ACCOUNT_ID_FISCAL=5`
   - `CHATWOOT_ACCOUNT_ID_CONTABIL=6`
   - (e seus respectivos `INBOX_ID` e Tokens).
4. Configurar as webhooks nas contas do Chatwoot direcionadas ao backend do JanioPontesSaas.
5. Alterar a requisição no Typebot para apontar para `https://app.janiopontes.com.br/api/chatwoot/rotear-area`.
