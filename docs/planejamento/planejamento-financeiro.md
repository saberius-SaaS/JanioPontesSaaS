# Planejamento Mestre: Sistema de Gestão Financeira do SaaS

> **Princípio Central:** O **SaaS é o núcleo da gestão financeira do negócio**. Parceiros e instituições como **Omie**, **Banco Itaú**, **Caixa Econômica Federal (CEF)** e lançamentos internos são **conectores/origens** que alimentam uma estrutura única de contas bancárias, movimentações, contratos, títulos (a receber e a pagar), plano de contas e relatórios gerenciais.

---

## 1. Premissas Arquiteturais e Regras de Produção

* **Protagonismo do Negócio (Agnóstico de Parceiro):** Nenhuma tela principal, relatório ou tabela central deve depender exclusivamente da Omie. Hoje a cobrança opera via **Omie** com repasse por **PIX para o Itaú**, mas o sistema deve permitir trocar o gestor de cobrança (Omie, Itaú, CEF, etc.) a qualquer momento sem perder histórico, contratos ou relatórios.
* **Fluxo Real de Cobrança e Repasse (Sem Duplicidade na DRE):**
  * O recebimento do cliente na Omie baixa o **Título a Receber** e reconhece a **Receita** no Plano de Contas (Competência/Caixa).
  * O **PIX de repasse (Omie → Itaú)** é tratado como **Transferência entre Contas** (`afeta_resultado = False`), ajustando os saldos da Conta Omie e da Conta Itaú sem duplicar receita no resultado.
* **Conciliação e Classificação 100% Obrigatórias:** Toda movimentação bancária deve estar **conciliada** (vinculada a título a receber/pagar, transferência ou lançamento direto) e **classificada** no Plano de Contas (exceto transferências entre contas), garantindo controle real de resultado por período.
* **Acesso Estrito (RBAC):** Todo o Painel Financeiro (`/financeiro` e `/api/financeiro/*`) é restrito a usuários `ADMIN` / `MASTER`.
* **Multi-tenancy & Fuso Horário:** Todas as tabelas possuem `tenant_id` (RLS) e utilizam `app.core.timezone` (`agora_br` / `para_brasilia`, UTC-3) para competência, caixa, vencimentos e logs.
* **Modularidade (Regra P0):** Novos arquivos em `app/` devem respeitar o teto rígido de **500 linhas** (ideal 150–300 linhas), separando conectores, serviços de domínio, rotas e importadores.
* **Qualidade e Testes (Regra P0):** Testes síncronos (`def test_...()` + `asyncio.run(...)`), zero chamadas HTTP reais (`httpx` / Omie / APIs bancárias 100% mockadas) e tempo individual `< 0.50s`.

---

## 2. Inventário do Que Já Existe no Código

| Camada | Arquivos Existentes | O que já entrega |
| :--- | :--- | :--- |
| **Modelos Omie / Títulos** | `app/models/financeiro.py` | `OmieClienteVinculo`, `FinanceiroContrato`, `FinanceiroTitulo`, `FinanceiroNFSe`, `OmieWebhookLog`, `OmieSyncLog` |
| **Modelos Gerenciais** | `app/models/financeiro_gerencial.py` | `FinanceiroContaBancaria`, `FinanceiroPlanoConta`, `FinanceiroDeParaOmie`, `FinanceiroMovimentacao` |
| **Serviços Bancários/Plano** | `app/services/financeiro/ofx_importer.py`, `plano_contas_importer.py` | Parser/importador OFX básico e importador de Plano de Contas |
| **Conector Omie** | `app/services/omie/` (`client.py`, `sync_service.py`, `sync_contratos_titulos.py`, `sync_nfse.py`) + `app/routers/omie_webhook.py` | Sync de clientes, contratos, títulos, NFS-e e webhook receiver |
| **Rotas & UI** | `app/routers/financeiro_admin.py`, `financeiro_gerencial.py`, `financeiro_consultas.py`, `app/templates/financeiro_admin.html` | Painel `/financeiro` com abas Visão, Títulos, NFS-e, Bancos, Plano de Contas, Movimentações e DRE inicial |

### Gaps identificados entre o estado atual e o sistema completo
1. **Modelos de Contratos e Títulos acoplados à Omie:** `codigo_contrato_omie` e `codigo_lancamento_omie` ainda são obrigatórios (`nullable=False`), impedindo cadastrar contratos e títulos nativos do SaaS (Itaú/CEF/internos).
2. **Ausência de Contas a Pagar:** `FinanceiroTitulo` hoje cobre apenas Contas a Receber.
3. **Movimentos Bancários sem deduplicação e sem transferência pareada:** `ofx_importer.py` não grava hash/FITID para evitar duplicidade ao reimportar extratos, e não há fluxo de transferência entre contas (que precisa ser neutra na DRE).
4. **Falta de Conciliação Bancária & Regras Automáticas:** Falta vincular movimentações do extrato a títulos (baixa automática) e aplicar regras por histórico/descrição.
5. **Relatórios Gerenciais incompletos:** Falta Fluxo de Caixa (Realizado + Previsto por banco e consolidado), DRE comparativa (Competência vs. Caixa) com drill-down e Aging de Inadimplência.
6. **Aba principal centrada na Omie:** A aba `Visão` do `/financeiro` hoje destaca vínculos e logs Omie em vez da saúde financeira consolidada do escritório.

---

## 3. Arquitetura dos 4 Núcleos do Sistema

### Núcleo 1 — Bancos, Movimentações e Conciliação (Itaú, CEF, Omie, Caixa)
* **Contas Bancárias (`financeiro_contas_bancarias`):**
  * Suporte a todas as contas reais (Itaú, CEF, Conta Omie, Caixa Interno, Aplicações).
  * Cálculo automático de **Saldo Atual** (`saldo_inicial + entradas - saídas` até a data) e **Saldo Conciliado**.
* **Movimentos Bancários (`financeiro_movimentacoes`):**
  * Tela dedicada de **Extrato por Banco** com filtros por conta, período, tipo (`entrada`/`saida`), origem (`ofx`, `csv`, `omie`, `manual`, `transferencia`) e status (`conciliado`/`pendente`).
  * **Deduplicação de Extratos:** Adição de `identificador_externo` (FITID do OFX ou hash `conta + data + valor + descricao`) para impedir lançamentos duplicados em reimportações.
  * **Importadores:** Evolução do importador **OFX** + novo importador **CSV/XLSX** (layouts Itaú e CEF).
  * **Transferência entre Contas (ex.: Repasse PIX Omie → Itaú):** Operação única que gera saída na conta origem e entrada na conta destino com `transferencia_grupo_id` e flag `afeta_resultado=False` (não distorce a DRE). Quando o extrato OFX/CSV do Itaú trouxer o PIX de repasse da Omie, o usuário pode conciliar/parear diretamente como transferência.
  * **Classificação e Regras Automáticas:** Regras configuráveis (`texto_contem` → `plano_conta_id`) para pré-classificar tarifas, Pix recorrentes, impostos e recebimentos no momento da importação.
  * **Conciliação Bancária:** Ação de vincular uma movimentação do extrato a um ou mais títulos (`receber` ou `pagar`), efetuando a baixa automática do título, ou parear com uma transferência entre contas. O painel deve destacar **movimentos pendentes de conciliação/classificação** para fechamento seguro do período.

### Núcleo 2 — Contratos, Cobranças e Contas a Receber / Pagar
* **Desacoplamento de Origem (`origem`):**
  * `FinanceiroContrato` e `FinanceiroTitulo` passam a ter `origem` (`saas`, `omie`, `itau`, `cef`, `manual`) e `codigo_*_omie` opcional (`nullable=True`).
* **Contas a Receber e Contas a Pagar:**
  * Campo `natureza` (`receber` | `pagar`), suporte a `cliente_id` (para recebimentos) ou `fornecedor_nome`/`cpf_cnpj` (para pagamentos), `plano_conta_id`, `conta_bancaria_prevista_id`, parcela (`1/12`), recorrência e status (`aberto`, `pago`, `parcial`, `vencido`, `cancelado`).
  * Baixa manual ou via conciliação bancária registrando `data_pagamento`, `valor_pago` (juros/desconto) e gerando/vinculando a `FinanceiroMovimentacao`.
* **Contratos de Serviço:**
  * Gestão completa no SaaS (criar, editar, reajustar, suspender, encerrar) com geração automática de títulos mensais (competência/vencimento), podendo sincronizar com a Omie apenas quando o contrato for marcado como gerido pela Omie.

### Núcleo 3 — Plano de Contas & Relatórios Gerenciais
* **Plano de Contas Gerencial (`financeiro_plano_contas`):**
  * Estrutura hierárquica própria (Receitas, Deduções, Custos, Despesas Operacionais, Despesas Financeiras, Impostos, Transferências/Não-Operacional, Resultado).
  * De-Para (`financeiro_depara_omie`) mantendo compatibilidade para entradas vindas da Omie.
* **Relatórios Gerenciais:**
  1. **DRE Gerencial:** Visão por **Regime de Competência** (`data_competencia`) e **Regime de Caixa** (`data_caixa`), comparativo mês a mês (Jan–Dez), análise vertical (`%` sobre Receita Líquida), drill-down até as movimentações/títulos e **alerta de lançamentos não classificados** no período (para garantir 100% de precisão no resultado).
  2. **Fluxo de Caixa:** Visão diária e mensal, consolidada e por conta bancária, combinando **Realizado** (movimentações) + **Previsto** (títulos em aberto a receber/pagar) e projeção de saldo.
  3. **Inadimplência & Aging de Recebíveis:** Títulos vencidos agrupados por faixa de atraso (1–15d, 16–30d, 31–60d, +60d) e por cliente.
  4. **Exportação:** Exportação dos relatórios em CSV/Excel e PDF para reuniões gerenciais.

### Núcleo 4 — Conectores Externos e Autoatendimento
* **Conector Omie:** Mantido como integrador especializado (sync de clientes, contratos, títulos, NFS-e e webhooks), movido para a aba **Integrações** no painel.
* **Conectores Bancários (Itaú / CEF):**
  * Curto prazo: importação assistida OFX/CSV.
  * Médio prazo: integração direta via API (ex.: Itaú Developers com mTLS para extrato automático e webhook Pix).
* **Portal do Cliente & Central de Atendimento:**
  * Aba financeira no Portal do Cliente (faturas, Pix/boleto, NFS-e) e badge de adimplência/régua de cobrança na Central (respeitando janela 24h e templates HSM da Meta).

---

## 4. Reorganização da Interface (`/financeiro`)

A navegação do Painel Financeiro passa a refletir o negócio, e não um fornecedor:

1. **Visão Geral (Home Financeira):** Saldos consolidados por banco (Itaú, CEF, Omie), Resumo do Mês (Recebido, Pago, A Receber, A Pagar, Saldo Projetado) e alertas de vencimento/conciliação pendente.
2. **Bancos & Movimentações:** Cadastro de contas, importação OFX/CSV, extrato filtrado por banco, transferências entre contas, classificação em lote e conciliação.
3. **Contas a Receber & Pagar:** Gestão unificada de títulos (filtros por natureza, status, vencimento, origem), criação manual/recorrente e baixa.
4. **Contratos:** Carteira de contratos do escritório (nativos e vinculados à Omie) e geração de faturamento.
5. **Plano de Contas:** Árvore gerencial, importação e regras automáticas de classificação + De-Para Omie.
6. **Relatórios Gerenciais:** DRE (Competência/Caixa + comparativo), Fluxo de Caixa (Realizado vs. Previsto) e Aging de Inadimplência.
7. **Integrações:** Status da Omie (vínculos, sync manual, logs de webhook) e futuras credenciais bancárias (Itaú/CEF).

---

## 5. Roadmap de Execução em Fases

### Fase 1 — Bancos, Movimentações e Conciliação Sólida
* Adicionar `identificador_externo` (deduplicação OFX/CSV) e `transferencia_grupo_id` / `afeta_resultado` em `financeiro_movimentacoes`.
* Criar cálculo de saldo atual por conta bancária, fluxo de transferência entre contas e importador CSV/XLSX (Itaú e CEF).
* Evoluir a tela de **Movimentos Bancários** (extrato por banco, filtros, classificação em lote e regras automáticas de categorização).

### Fase 2 — Núcleo Próprio de Contratos, Receber e Pagar
* Evoluir `financeiro_contratos` e `financeiro_titulos`: tornar campos Omie opcionais, adicionar `origem`, `natureza` (`receber`/`pagar`), `fornecedor_nome`, `plano_conta_id` e dados de baixa.
* Construir CRUD de **Contas a Receber & Pagar** e **Contratos** diretamente no SaaS.
* Implementar **Conciliação Bancária** (vincular movimento do extrato ao título dando baixa automática).

### Fase 3 — Relatórios Gerenciais Completos & Nova Home `/financeiro`
* Reorganizar a aba `Visão Geral` para métricas consolidadas do negócio e mover logs/sync Omie para a aba `Integrações`.
* Evoluir o motor de **DRE** (Competência vs. Caixa, comparativo mensal, análise vertical, drill-down).
* Implementar **Fluxo de Caixa** (Realizado + Previsto, consolidado e por banco) e **Aging de Inadimplência**, com exportação CSV/PDF.

### Fase 4 — Autoatendimento, Régua WhatsApp e APIs Bancárias Diretas
* Portal do Cliente (consulta de faturas, Pix/boleto, PDF NFS-e).
* Régua de cobrança e entrega de NFS-e na Central de Atendimento (respeitando regras Meta).
* Integração API direta Itaú (mTLS) / CEF para captura automática de extratos e conciliação em tempo real.
