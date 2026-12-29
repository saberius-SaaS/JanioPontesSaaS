# Planejamento Estratégico & Operacional: Integração Janio Pontes SaaS ⇄ Domínio Sistemas

> **Status:** Infraestrutura e Motores Base em Operação (`Shadow Mode` ativo) | Pivô Operacional Aprovado (`26/12/2026`)  
> **Objetivo Central:** Reduzir drasticamente o trabalho manual da equipe via **Gestão por Exceção + Ação em Lote**, usando o **Cockpit do Cliente** sob demanda para resolver divergências com clareza total.  
> **Classificação:** Arquitetura de Produto, Engenharia de Dados Contábeis, Auditoria Fiscal & Segurança (P0)  
> **Alvo:** Janio Pontes SaaS (`FastAPI` / `PostgreSQL Cloud SQL` / `Cloud Run`) ⇄ Servidor Local Domínio (`SAP SQL Anywhere 17` / `dmcontabil`)

---

## 1. Tese do Novo Plano (Fim da Dispersão)

Já temos a integração com o Domínio operando, dados reais entrando e auditorias funcionando. O problema atual não é falta de motor — é **falta de foco operacional**.

### Princípio Inegociável: Gestão por Exceção
Abrir 119 clientes um a um para conferir dados em modais **não elimina trabalho manual** — apenas muda o trabalho de lugar. A operação real segue duas faixas:

| Faixa | Proporção Alvo | Comportamento do Sistema | Ação Humana |
| :--- | :---: | :--- | :--- |
| **Verde — Pronto / Sem divergência** | ~70–80% | Auditado, validado contra o Domínio e regras vigentes. | **Não abre o cliente.** Confere totais e **aprova / gera / baixa em lote**. |
| **Amarelo/Vermelho — Exceção** | ~20–30% | Bloqueado ou com divergência explicada em `R$` e linguagem simples. | **1 clique** abre o **Cockpit do Cliente** já focado na aba e no problema. |

### Regra de Execução
- **Uma declaração ponta a ponta por vez:** não construir telas genéricas vazias. Fechar o ciclo completo (coletar → auditar → prévia validada → liberar `PRONTO` para transmissão no Domínio → acompanhar protocolo/entrega) para **PGDAS-D**, depois **EFD ICMS/IPI (DAPI Virtual)**, depois as demais. Transmissão direta via API governamental (ex.: SERPRO) fica como **opcional futuro**.
- **Separar Operação de Backoffice Técnico:**
  - **Dia a dia da equipe:** Nova **Mesa de Fechamento por Regime** + **Cockpit do Cliente**.
  - **Admin/Infraestrutura:** `/dominio-hub` permanece apenas como painel técnico exclusivo de `ADMIN` (saúde do agente `JP01`, lotes, CDC, erros).

---

## 2. Arquitetura da Nova Área de Trabalho

```mermaid
flowchart TD
    MESA["Mesa de Fechamento por Regime<br>(Simples | Presumido | Real | MEI)"]
    LOTE["Ação em Lote<br>(Prontos: Aprovar / Liberar p/ Domínio / Baixar)"]
    COCKPIT["Cockpit do Cliente (URL dedicada / Drawer Full-Screen)<br>Aberto sob demanda para Exceções ou Consulta"]

    MESA -->|"~70-80% Prontos"| LOTE
    MESA -->|"~20-30% Com Pendência / Bloqueio"| COCKPIT

    subgraph Abas["Abas do Cockpit do Cliente"]
        A1["1. Visão Geral 360°<br>(Cadastro, tarefas, protocolos lidos/não lidos, solicitações)"]
        A2["2. Declarações do Mês<br>(Dinâmica por regime + Prévia Validada: PGDAS, EFD ICMS/IPI, etc.)"]
        A3["3. Auditoria & Alertas<br>(Divergências em R$, causa, ação/silenciamento)"]
        A4["4. Inteligência & Saúde<br>(Fator R, sublimite, CFO Virtual, Reforma)"]
    end

    COCKPIT --> Abas
```

### 2.1 Mesa de Fechamento por Regime (Tela Principal da Equipe)
- **Filtro primário por regime tributário:** `Simples Nacional`, `Lucro Presumido`, `Lucro Real`, `MEI`.
- **Filtros de fluxo e urgência:** `Responsável` (meus clientes / departamento) e `Vencimento` (`Vence hoje` / `Próximos 3 dias`).
- **Sub-filtros de exceção:** `Prontos` | `Com Pendência` | `Bloqueados` | `Entregues` (ordenados por prazo/severidade).
- **Semáforo em cada linha/card:**
  1. Status da competência (`PRONTO`, `PENDÊNCIA`, `BLOQUEADO`, `ENTREGUE`).
  2. Quantidade e impacto em `R$` de divergências críticas.
  3. Indicador de solicitação aberta ou protocolo não lido.
- **Ações em lote** visíveis apenas para o grupo `Prontos`.

### 2.2 Cockpit do Cliente (`/clientes/{id}/cockpit` ou Drawer Full-Screen)
- URL própria para permitir abrir mais de uma empresa e compartilhar o link direto com a equipe.
- **Aba 1 — Visão Geral (360°):** dados de cadastro, regime, status no Domínio × SaaS, próximas tarefas abertas, últimos protocolos entregues (lidos/não lidos) e solicitações abertas na Central.
- **Aba 2 — Declarações do Mês (dinâmica por regime):** exibe somente as obrigações aplicáveis à empresa na competência, com **prévia validada** (ex.: **PGDAS-D**, **EFD ICMS/IPI (DAPI Virtual)**, **DCTFWeb / EFD-Reinf**, **EFD-Contribuições / SPED Contábil**), status de validação e explicação didática do que precisa ser ajustado.
  - *Clareza obrigatória entre **Transmitida** vs. **Prévia Validada**:* o SaaS **audita, calcula e gera a prévia validada** para conferência e liberação de entrega no próprio **Domínio** (custo zero de API). Transmissão automática (ex.: SERPRO) fica marcada como opcional futuro, evitando falsa sensação de entrega ao Fisco.
- **Aba 3 — Auditoria & Alertas:** achados do Domínio para aquele cliente, valor em risco/economia (`R$`), evidências e workflow de aprovar/corrigir/silenciar.
  - *Padrão didático obrigatório (nunca exibir apenas código técnico como `LP_LR_CFOP_CST_INCOERENTE`):* todo alerta deve trazer 3 campos curtos em português simples: **(1) O que aconteceu**, **(2) Impacto (`R$`)** e **(3) O que fazer** (ex.: corrigir no Domínio e aguardar nova coleta, ou silenciar se houver base legal).
- **Aba 4 — Inteligência & Saúde:** Fator R, sublimite/teto do Simples, comparativo de faturamento e atalhos para CFO Virtual (`BalanceteAnalise`) e Reforma Tributária (`ClienteDossieReforma`).

---

## 3. Fundação Técnica Já Construída (Em Produção / Shadow Mode)

Todo o investimento técnico dos **Marcos 0 a 5** está preservado e serve de base direta para a nova área de trabalho:

| Camada | Estado Real | Detalhes Confirmados |
| :--- | :---: | :--- |
| **Conexão Sybase (Marco 0)** | **Concluído** | `SAP SQL Anywhere 17.0.11.7312` (`192.168.0.3:2638`, `dmcontabil`/`contabil`), usuário `INTEGRA_SAAS` (`SELECT`-only, `ISOLATION LEVEL 0`), credenciais em Windows DPAPI. Contrato em [`dominio-schema-contrato.md`](dominio-schema-contrato.md) e protocolo em [`dominio-protocolo-agente.md`](dominio-protocolo-agente.md). |
| **Agente Contínuo (`JP01`)** | **Operando 24/7** | Tarefa `JP_Dominio_Sync_Agent` em `-Continuous` (`C:\Projetos\JanioPontesSaaS`, `--interval 60`), HMAC-SHA256 + Nonce, NDJSON+Gzip (`<= 2MB`), spooler SQLite WAL. *Ao alterar `agent_dominio/`, espelhar para `C:\Projetos\JanioPontesSaaS\agent_dominio`.* |
| **Cloud Scheduler & CDC** | **Ativo** | `southamerica-east1`: `job-dominio-health-check` (`*/15 8-17 * * 1-5`) e `job-dominio-sync-noturno` (`0 2 * * *`). Sensor CDC `bethadba.audados` (`Q01`) + reconciliação por hash (`Q08`). |
| **Modelos & RLS (Marco 1)** | **Concluído** | `dominio_agentes`, `dominio_sync_lotes`, `dominio_empresas_vinculo`, `dominio_fiscal_resumo_tributario`, `dominio_apuracoes_fiscais`, `dominio_folha_resumo`, `dominio_contabil_saldos`, `dominio_audit_achados`, `dominio_audit_silenciamentos` com RLS em `app/core/schema_migrations.py`. |
| **Calibração & Auditoria (Marcos 2–5)** | **Concluído (Shadow Mode)** | `DominioObrigacoesEngine`, `DominioAuditEngine`, queries `Q01`–`Q12`, matriz por declaração (`audit_rules_declaracoes.py`), alimentação de `BalanceteAnalise` / `ClienteDossieReforma` / `PlanejamentoTributarioService`, aprovação em lote de divergências cadastrais e `piloto_obrigacoes_ativo`. |
| **Resultados Base (`11/2026`)** | **Validado** | `119` empresas vinculadas, `18` divergências cadastrais reais, `176` lotes processados (`0` erros, `145–226 ms`), achado real `LP_LR_CFOP_CST_INCOERENTE` (`R$ 279,65`). |

### Premissas Inegociáveis de Engenharia & Segurança (P0)
- **Read-Only no Sybase:** proibido `INSERT`/`UPDATE`/`DELETE`/DDL no banco do Domínio; exportações futuras serão apenas via arquivo `.txt` no layout oficial.
- **Infraestrutura Cloud Run (`1Gi` / `300s` / `DB_POOL_SIZE=2`):** consultas do Cockpit devem ser paginadas/agregadas e carregadas por aba (*lazy load*) para evitar lentidão e esgotamento do pool.
- **Governança de Código:** novos arquivos Python em `app/` com teto rígido de **500 linhas** (ideal 150–300), validado via `python .agents/scripts/audit_module_sizes.py --check`. Zero diálogos nativos (`alert`/`confirm`/`prompt`) na UI.
- **Testes:** 100% síncronos (`def test_...()` + `asyncio.run(...)`), `< 0.50s` por teste, zero rede/Sybase reais, deploy via `.\deploy.ps1`.
- **Segurança & LGPD:** HMAC + Nonce, RLS em todas as tabelas com `tenant_id`, zero SQL dinâmico (allowlist de `query_id`), minimização de PII (agregados por empresa/competência).
- **Hardening Opcional Sybase:** quando houver janela com `DBA`, aplicar `docs/planejamento/sybase_hardening_integra_saas.sql`.

---

## 4. Roadmap Orientado a Resultado (Fases A → F)

### Fase A — Mesa de Fechamento por Regime + Cockpit do Cliente (Aba 1: 360°)
*Objetivo: entregar a nova área de trabalho usando dados que já existem no SaaS, sem depender de novas integrações externas.*
- [ ] **Homologação rápida do Shadow Mode (`11/2026`):** revisar com a equipe fiscal as `18` divergências cadastrais e o achado `LP_LR_CFOP_CST_INCOERENTE` (`R$ 279,65`) em `/dominio-hub`.
- [x] Criar a **Mesa de Fechamento por Regime** (filtros por regime, `Responsável`, `Vencimento` + semáforo `Prontos` / `Com Pendência` / `Bloqueados` / `Entregues` + seleção/ação em lote). *(Implementado em `mesa_routes.py`, `mesa_fechamento_service.py` e `mesa_fechamento.html`.)*
- [x] Criar o **Cockpit do Cliente** (URL dedicada / drawer full-screen com *lazy load* por aba). *(Implementado em `cliente_cockpit.html`.)*
- [x] Implementar **Aba 1 (Visão Geral 360°):** cadastro, regime, tarefas abertas, últimos protocolos entregues (lidos/não lidos) e solicitações abertas.
- [x] Implementar **Aba 3 (Auditoria & Alertas)** e **Aba 4 (Inteligência & Saúde)** consumindo os dados já persistidos do Domínio.
- [x] Rebaixar `/dominio-hub` a painel técnico exclusivo de `ADMIN` (infraestrutura e logs). *(Protegido por `ADMIN` em `app/routers/dominio/hub_routes.py`.)*

### Fase B — Fluxo Ponta a Ponta nº 1: **PGDAS-D (Simples Nacional)**
*Objetivo: eliminar a conferência manual do Simples Nacional. O SaaS audita, valida e libera como `PRONTO` para que o analista gere/transmita no próprio **Domínio** (custo `R$ 0,00` com API governamental).*

**Decisão Arquitetural Confirmada (`26/12/2026`):**
- **Fluxo Padrão (S1–S4):** coletar dados do Domínio → calcular e auditar no SaaS → exibir **prévia validada** na Aba 2 do Cockpit → liberar em lote como **`PRONTO` para transmissão no Domínio**.
- **Conector SERPRO Integra Contador (S5 — Opcional Futuro):** mantido desacoplado via interface `PGDASTransmitter` (`MockPGDASTransmitter` / `SerproIntegraContadorAdapter` com certificado A1 no Secret Manager em memória) apenas para eventual automação futura de transmissão direta, sem bloquear nem gerar custo agora.

**Etapas Técnicas (S1 → S5):**
- [x] **S1 — Banco & Contratos:** criar `app/models/simples_apuracao.py` (`apuracoes_simples_nacional` com RLS em `app/core/schema_migrations.py`) e `app/schemas/simples_apuracao.py`.
- [x] **S2 — Motor de Auditoria & Cálculo:** criar `app/services/dominio/simples/` (`simples_calculator.py` Anexos I–V + `simples_auditor.py` com as 5 travas: Movimento Zerado, Consistência `R$ 0,05`, Fator R `>= 0,28`, Desvio `> 50%` vs média 3m, Conferência Cruzada `R$ 0,02`) + testes síncronos.
- [x] **S3 — Endpoints & Orquestrador (`DRY_RUN` padrão):** criar `app/routers/dominio/simples_routes.py` e `simples_orchestrator.py` com `SKIP LOCKED`.
- [x] **S4 — Extrator Local (`Q14`–`Q17`, pois `Q13` já é `Q13_FISCAL_PRODUTOS_ST`):** *(Colunas reais `bethadba.*` validadas read-only, `Q14`–`Q17` adicionadas em `agent_dominio/queries_catalog.py` e acopladas ao `sync_runner.py` via `_sync_simples_queries`.)*
- [x] **Prévia Validada no Cockpit (Aba 2):** exibir memória de cálculo do **PGDAS-D**, divergências didáticas e botão **Aprovar / Liberar para Entrega no Domínio** em lote para empresas `Prontas`. *(Conectado em `cliente_cockpit.html` via `/api/dominio/simples/apuracoes/{cliente_id}` e `/api/dominio/simples/liberar-lote`.)*
- [ ] **S5 (Opcional Futuro) — Transmissão Direta SERPRO:** ativar `SerproIntegraContadorAdapter` apenas se houver decisão futura de substituir a transmissão manual no Domínio pela API paga do SERPRO.

### Fase C — Fluxo Ponta a Ponta nº 2: **EFD ICMS/IPI (DAPI Virtual)**
*Nota de Vigência (`01/07/2026`): a DAPI tradicional foi desobrigada e substituída pela **EFD ICMS/IPI (DAPI Virtual)**. O planejamento e as telas passam a tratar exclusivamente da obrigação vigente.*
*Objetivo: entregar a prévia validada da EFD ICMS/IPI (DAPI Virtual) no Cockpit usando os cruzamentos já coletados (`Q03`/`Q04`/`Q05`/`Q10`/`Q12`).*
- [x] Montar a **memória de prévia da EFD ICMS/IPI (DAPI Virtual)** (débitos, créditos, saldo credor anterior, ST/DIFAL e notas canceladas/denegadas). *(Implementado em `app/services/dominio/dapi_previa_service.py`.)*
- [x] Exibir a **Prévia Validada da EFD ICMS/IPI (DAPI Virtual)** na **Aba 2 (Declarações do Mês)** do Cockpit para empresas sujeitas à obrigação, com destaque visual apenas nos pontos divergentes. *(Conectado em `cliente_cockpit.html` via `/api/dominio/dapi/previa/{cliente_id}`.)*
- [x] Habilitar aprovação em lote dos clientes `Prontos` (zero divergência) e tarefa `AUDITAR` automática apenas para exceções. *(Endpoint `POST /api/dominio/dapi/aprovar-lote` em `app/routers/dominio/dapi_routes.py`.)*

### Fase D — Demais Declarações no Cockpit (Incremental)
- [x] **DCTFWeb / EFD-Reinf / Folha:** batimento `Q11` (serviços com retenção) × `FOVGUIAINSS` × eventos de DP, exibido como prévia na Aba 2. *(Implementado em `dctfweb_previa_service.py`, `dctfweb_routes.py` e `cliente_cockpit.html`.)*
- [x] **EFD-Contribuições / SPED Fiscal / Contábil:** cruzamento Receita Fiscal × Contábil, créditos vedados e saldos invertidos na Aba 2. *(Implementado em `sped_previa_service.py`, `sped_routes.py` e `cliente_cockpit.html`.)*

### Fase E — Saída Controlada do Shadow Mode & Exportação Contábil
- [ ] Liberar criação, atualização e auto-resolução de tarefas `AUDITAR` (`FISCAL`, `CONTABIL`, `PESSOAL`) na fila interna.
- [ ] Classificação contábil com IA e geração de `.txt` no **Layout Oficial de Importação do Domínio**.

### Fase F — Guias (Watcher + GCS Direto) & Portal do Cliente
- [ ] Watcher de PDFs de guias no agente local + **Signed PUT URL** direto ao GCS (`janio-pontes-saas-docs-us`) + entrega omnichannel via `registrar_protocolo()` e `DocumentDeliveryService`.
- [ ] Holerites, férias e informes de rendimentos no Portal do Cliente com segregação LGPD.

---

## 5. Gates Obrigatórios de Promoção (Segurança em Produção)

Nenhuma automação de transmissão, baixa ou disparo ao cliente é ativada sem superar os 5 gates (`DOMINIO_AUTONOMOUS_MUTATIONS=false` e `SIMPLES_AUTONOMO_MODO=DRY_RUN` por padrão):

```mermaid
flowchart LR
    G1["Gate 1: pytest<br>(100% Mockado, <0.50s)"]
    G2["Gate 2: Dry-Run<br>(Coleta + Auditoria, zero efeito)"]
    G3["Gate 3: Shadow Mode<br>(1 ciclo lado a lado = R$ 0,00)"]
    G4["Gate 4: Piloto<br>(1–3 empresas opt-in)"]
    G5["Gate 5: Produção<br>(Ação em lote liberada)"]

    G1 --> G2 --> G3 --> G4 --> G5
```

1. **Critério do Gate 3 (Shadow Mode):** divergência de centavos `= R$ 0,00` contra a apuração manual e zero falsos negativos nas travas de auditoria.
2. **Critério do Gate 4 (Piloto):** 1–3 empresas opt-in (`piloto_obrigacoes_ativo` / `simples_piloto_ativo` em `dominio_empresas_vinculo`) concluídas ponta a ponta com conferência humana antes de liberar o envio ao cliente.

## 6. Premissa Estratégica: Máxima Automação & Menor Intervenção Humana (Zero Clique)

> **Diretriz Permanente do Produto:** Toda evolução da integração SaaS ⇄ Domínio deve buscar **máxima automação e menor intervenção humana possível**. Fluxos que já possuam dados coletados do Domínio não devem exigir cliques manuais intermediários (ex: "Gerar Prévia", "Recalcular", "Carregar") para aparecerem prontos para conferência na tela.

- **Princípio Operacional:** A intervenção humana deve se concentrar **apenas** em exceções, bloqueios de auditoria, aprovações de liberação e decisões estratégicas — nunca em disparo manual de cálculos ou consolidações que o SaaS já consegue executar automaticamente a partir das tabelas `dominio_*`.
- **Padrão de Implementação:** Sempre que um endpoint de leitura de prévia/declaração (como `PGDAS-D` ou `EFD ICMS/IPI`) não encontrar registro pré-processado, mas já existirem dados coletados do Domínio para o `(tenant_id, cliente_id, competencia)`, o próprio SaaS deve consolidar e persistir a prévia automaticamente (mantendo o botão manual apenas como contingência/reprocessamento).
- **Evidência Técnica Registrada (28/12/2026 — Emp `5` · `11/2026`):**
  - Verificado diretamente em `bethadba.EFVIMPOSTOS_A_PAGAR` (Sybase, somente leitura) que a guia do Simples é gravada com a sigla **`SIMPLESN`** (ex: Emp `5`, `11/2026`, saldo `R$ 22.594,53`, vencimento `21/12/2026`).
  - Implementado `app/services/dominio/simples/simples_auto_builder.py` para consolidar automaticamente `DominioFiscalResumoTributario`, `DominioFolhaResumo` e `DominioApuracaoFiscal` (`SIMPLESN`).
  - Ativado disparo automático **zero clique** em `GET /api/dominio/simples/apuracoes/{cliente_id}?competencia=YYYY-MM` (`app/routers/dominio/simples_routes.py`), além do endpoint manual `POST /api/dominio/simples/calcular-auto/{cliente_id}` e botão de contingência em `cliente_cockpit.html`.
  - Melhorado diagnóstico do agente local (`agent_dominio/sync_runner.py`) e do Hub (`app/templates/dominio_hub.html`) para exibir explicitamente `circuit_open` quando um comando for adiado.

