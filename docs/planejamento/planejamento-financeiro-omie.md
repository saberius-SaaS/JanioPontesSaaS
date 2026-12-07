# Planejamento: Conector Omie (Módulo Financeiro)

> **Nota de Alinhamento (07/12/2026):** O planejamento mestre do sistema financeiro completo (multi-banco Itaú/CEF/Omie, Contas a Pagar/Receber, Contratos, Plano de Contas e Relatórios Gerenciais) foi consolidado em [`docs/planejamento/planejamento-financeiro.md`](planejamento-financeiro.md). Este documento permanece como referência técnica específica da integração/conector **Omie**.

## 1. Visão Geral e Premissas

* **Fonte da Verdade Fiscal/Financeira:** A **Omie** permanece responsável pela gestão oficial de contratos de serviço, emissão de NFS-e e baixa bancária de honorários.
* **Papel do SaaS:** Espelhar os dados em tempo real (via API + Webhooks), oferecer visibilidade gerencial para a equipe, autoatendimento no Portal do Cliente e automação de cobrança/entrega de notas via WhatsApp.
* **Arquitetura Modular (Regra P0):** Todos os novos arquivos em `app/` devem respeitar o teto de **500 linhas** (ideal 150–300 linhas), com separação clara entre cliente HTTP Omie, serviço de sincronização, rotas internas, rotas do portal e webhooks.
* **Multi-tenancy & Fuso Horário:** Todas as tabelas financeiras devem possuir `tenant_id` (RLS) e utilizar `app.core.timezone` (`agora_br` / `para_brasilia`, UTC-3) para datas de vencimento, logs e régua de cobrança.

---

## 2. Arquitetura de Integração (SaaS ⇄ Omie)

### 2.1 Autenticação e Segurança
* Credenciais armazenadas em variáveis de ambiente / Secret Manager: `OMIE_APP_KEY`, `OMIE_APP_SECRET` e `OMIE_WEBHOOK_TOKEN`.
* Comunicação via `httpx.AsyncClient` com timeout configurado, retry exponencial para erros transitórios (429/5xx) e tratamento explícito de falhas sem travar fluxos da Central de Atendimento.

### 2.2 Modelo de Dados Local (Espelho)
1. **`omie_clientes_vinculo`**
   * `id`, `tenant_id`, `cliente_id` (FK `clientes.id`), `codigo_cliente_omie` (BigInt/String), `cnpj_cpf`, `sincronizado_em`.
2. **`financeiro_contratos`**
   * `id`, `tenant_id`, `cliente_id`, `codigo_contrato_omie`, `numero_contrato`, `valor_mensal`, `dia_vencimento`, `status` (`ativo`, `suspenso`, `cancelado`), `vigencia_inicio`, `vigencia_fim`, `atualizado_em`.
3. **`financeiro_titulos`** (Contas a Receber)
   * `id`, `tenant_id`, `cliente_id`, `contrato_id` (opcional), `codigo_lancamento_omie`, `numero_documento`, `valor`, `data_vencimento`, `data_pagamento`, `status` (`aberto`, `pago`, `vencido`, `cancelado`), `codigo_barras`, `link_boleto`, `pix_copia_cola`, `atualizado_em`.
4. **`financeiro_nfse`**
   * `id`, `tenant_id`, `cliente_id`, `titulo_id` (opcional), `codigo_nfse_omie`, `numero_nfse`, `rps`, `valor`, `data_emissao`, `status` (`emitida`, `cancelada`), `url_pdf`, `url_xml`, `atualizado_em`.
5. **`omie_webhook_logs`**
   * `id`, `tenant_id`, `evento`, `payload_resumo`, `processado`, `erro`, `recebido_em`.

---

## 3. Roadmap em Fases

### Fase 1 — Fundação, Sync Omie & Painel Interno
* **Cliente HTTP Omie (`app/services/omie/client.py`):** Encapsula chamadas JSON-RPC da API Omie (Clientes, Contratos, Contas a Receber, Boleto/Pix, NFS-e).
* **Serviço de Sincronização (`app/services/omie/sync_service.py`):**
  * Vinculação automática de clientes por CNPJ/CPF.
  * Carga inicial e sincronização incremental de contratos, títulos e NFS-e.
* **Webhook Receiver (`app/routers/omie_webhook.py`):**
  * Endpoint `POST /api/webhooks/omie` para receber eventos de baixa de pagamento, alteração de contrato e emissão de NFS-e em tempo real.
* **Painel Financeiro Interno (`app/routers/financeiro_admin.py`):**
  * Visão de recebimentos do mês (previsto vs. realizado), lista de inadimplentes, contratos ativos e status de vínculo com a Omie.

### Fase 2 — Portal do Cliente (Autoatendimento)
* **Rotas do Portal (`app/routers/portal/cobrancas_routes.py`):**
  * Nova aba **"Financeiro / Faturas"** no Portal do Cliente.
  * Listagem de faturas em aberto, vencidas e pagas.
  * Botão para copiar **Pix Copia e Cola**, copiar **linha digitável** ou abrir o **PDF do boleto**.
  * Download direto do **PDF da NFS-e** vinculada.

### Fase 3 — Automação na Central de Atendimento / WhatsApp
* **Indicador na Central:** Exibir badge discreta de adimplência/inadimplência no card do cliente durante o atendimento.
* **Régua de Cobrança Automática:**
  * Lembrete amigável antes do vencimento (ex.: D-2) com link/Pix.
  * Aviso de título em aberto após o vencimento (ex.: D+3, D+7) respeitando janela 24h / templates HSM da Meta.
* **Entrega Automática de NFS-e:** Ao receber webhook de NFS-e autorizada na Omie, enviar automaticamente o PDF/link para o contato financeiro do cliente no WhatsApp.

### Fase 4 — Operação Ativa (Gestão de Carteira e Faturamento)
* **Gestão de Contratos pelo SaaS:** Criar, editar, suspender e reajustar contratos de serviço diretamente no SaaS, sincronizando a alteração na Omie.
* **Disparo de Faturamento e NFS-e:** Permitir faturar contratos/OS pelo SaaS (individual ou em lote), acionando a Omie para gerar o título no Contas a Receber, boleto/Pix e emissão da NFS-e.
* **Travas de Segurança Fiscais/Financeiras:**
  * **RBAC estrito:** Apenas perfis autorizados (Admin/Financeiro) podem criar/alterar contratos ou disparar faturamento.
  * **Idempotência:** Chave única por competência/contrato para impedir faturamento duplicado.
  * **Log de Auditoria:** Registro imutável de quem disparou cada operação fiscal/financeira e quando (`app.core.timezone`).

---

## 4. Estratégia de Testes e Qualidade
* **Zero chamadas HTTP reais:** Todos os testes unitários e de rotas devem mockar `httpx.AsyncClient` / `OmieClient` (regra `guardiao_bloqueio_requisicoes_http_reais`).
* **Testes síncronos:** Funções `def test_...()` usando `asyncio.run(...)` para métodos assíncronos, com tempo individual `< 0.50s`.
* **Auditoria de tamanho:** Validar com `python .agents/scripts/audit_module_sizes.py --check`.

---

## 5. Camada Gerencial Própria (Bancos, Plano de Contas, DRE e Relatórios)
* **Acesso Estrito:** Todo o módulo financeiro gerencial é restrito exclusivamente a usuários **ADMIN**.
* **Múltiplas Contas Bancárias (`financeiro_contas_bancarias` e `financeiro_movimentacoes`):**
  * Gestão de saldos e movimentações de todas as contas do escritório (além da Omie).
  * Entradas por sincronização Omie, importação de extratos (**OFX/CSV**) e lançamentos/transferências manuais.
* **Plano de Contas Gerencial & De-Para (`financeiro_plano_contas` e `financeiro_depara_omie`):**
  * Estrutura hierárquica própria (Receitas, Deduções, Custos, Despesas, Impostos, Resultado), independente da estrutura da Omie.
  * Mapeamento automático das categorias da Omie para o Plano de Contas do SaaS.
* **Relatórios Gerenciais:**
  * **DRE Gerencial** (competência e caixa, mensal/anual/comparativa).
  * **Fluxo de Caixa** (consolidado e por conta bancária, realizado vs. previsto).
  * **Inadimplência & Aging de Recebíveis**.
  * **Rentabilidade por Cliente / Contrato**.
* **Integração Bancária (Itaú e CEF):**
  * **Curto Prazo (Imediato):** Importador de extratos **OFX/CSV** (Itaú e CEF) alimentando `financeiro_movimentacoes` com conciliação e classificação no Plano de Contas.
  * **Médio Prazo (API Direta Itaú):** Integração via **Itaú Developers (mTLS)** para consulta automática de extrato/saldo e webhooks de Pix em tempo real.

## 6. Hardening de Segurança (Pré-Fase 1)
1. **Gestão de Segredos:** Confirmar `credentials.json` no `.gitignore` (fora do Git/imagem) e armazenar `OMIE_APP_KEY`, `OMIE_APP_SECRET` e `OMIE_WEBHOOK_TOKEN` exclusivamente em variáveis de ambiente / Secret Manager.
2. **Security Headers HTTP:** Adicionar middleware no FastAPI para `Strict-Transport-Security` (HSTS), `X-Frame-Options: DENY` e `X-Content-Type-Options: nosniff`.
3. **Blindagem das Tabelas e Webhooks:** Todas as tabelas `financeiro_*` e `omie_*` devem nascer com `tenant_id` + RLS ativo; o endpoint `/api/webhooks/omie` deve validar token/assinatura antes de processar eventos.

## 7. Próximos Passos Imediatos
1. Obter `OMIE_APP_KEY` e `OMIE_APP_SECRET` (e definir URL pública para o Webhook na Omie).
2. Validar o mapeamento de CNPJ/CPF entre a base atual de `clientes` no SaaS e a base da Omie.
3. Iniciar a **Fase 1** criando a migration das tabelas espelho e o `OmieClient`.

---

## 8. Progresso Atual (Sessão 03/12/2026)
* [x] **Segurança & Credenciais:** `OMIE_APP_KEY` e `OMIE_APP_SECRET` configurados no `.env` e `deploy.ps1`; headers HTTP e `.gitignore` validados.
* [x] **OmieClient:** `app/services/omie/client.py` implementado e testado.
* [x] **Modelos Espelho & Gerenciais:** `app/models/financeiro.py` e `app/models/financeiro_gerencial.py` criados com auto-criação em `app/core/schema_migrations.py`.
* [x] **Sincronização Omie:** Clientes (`sync_service.py`), Contratos e Títulos (`sync_contratos_titulos.py`) com auditoria `OmieSyncLog`.
* [x] **Webhook Receiver:** `POST /api/webhooks/omie` (`app/routers/omie_webhook.py`).
* [x] **Painel Financeiro Admin:** `/financeiro` (`app/routers/financeiro_admin.py` + `app/templates/financeiro_admin.html`) restrito a `ADMIN`/`MASTER` e adicionado ao menu lateral.
* [x] **API Gerencial:** Contas Bancárias, Plano de Contas e Motor de DRE (`/api/financeiro/gerencial/*` em `app/routers/financeiro_gerencial.py`).
* [ ] **Próxima Sessão:** Sync de NFS-e, Importador OFX/CSV (Itaú + CEF) e abas de Bancos/Plano de Contas/DRE na interface do `/financeiro`.
