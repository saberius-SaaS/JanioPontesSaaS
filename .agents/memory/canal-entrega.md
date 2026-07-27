---
type: project
created: 2026-07-24
updated: 2026-07-24
---

# Canal de Entrega: Email vs WhatsApp (Escolha do Cliente)

## Status: ⏳ PENDENTE IMPLEMENTAÇÃO

## Decisão
Permitir que o cliente escolha receber notificações de documentos via Email, WhatsApp ou Ambos.
Portal do Cliente continua como fonte única da verdade (armazenamento + histórico + auditoria).

## Análise Completa
Artefato detalhado salvo em: `analise_canal_entrega.md` (sessão c8d3b2d1)

## Resumo de Implementação

### Model
- `clientes.canal_entrega` → `String(20)`, default `"EMAIL"`, valores: `EMAIL | WHATSAPP | AMBOS`

### Arquivos Impactados
1. `app/models/cliente.py` — nova coluna `canal_entrega`
2. `app/routers/tarefa.py` (~L166) — check canal antes de enviar
3. `app/routers/protocolo.py` (~L191) — check canal no envio de protocolo
4. `app/routers/historico.py` (~L151) — check canal no reenvio
5. `app/core/chatwoot_service.py` — novo método de entrega (não só lembrete)
6. `app/routers/cliente.py` — campo de seleção no cadastro
7. Alembic migration — `ALTER TABLE clientes ADD canal_entrega`

### Requisito Externo
- Aprovar novo template WhatsApp na Meta (entrega de documento, não apenas lembrete)

### Complexidade
🟢 Baixa (~1-2 dias)

### Regra Crítica
WhatsApp **NÃO envia arquivo direto** — envia link para o Portal (segurança, Signed URL expira, rastreabilidade via `conf_recto`).
