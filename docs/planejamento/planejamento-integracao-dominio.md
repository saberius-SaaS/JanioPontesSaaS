# Planejamento Estratégico & Arquitetural: Integração Janio Pontes SaaS ⇄ Domínio Sistemas (Thomson Reuters)

> **Status:** Marcos 1, 2 e 3 Concluídos & Validados (`11/12/2026` — Shadow Mode & Acesso Exclusivo ADMIN) — Pausado para Homologação antes do Marco 4  
> **Data:** 11/12/2026 (Revisão Arquitetural, Segurança Sybase, Motor de Auditoria & Geração Automática de Obrigações)  
> **Classificação:** Arquitetura de Sistemas, Engenharia de Dados Contábeis, Auditoria Fiscal & Segurança (P0)  
> **Alvo:** Janio Pontes SaaS (`FastAPI` / `PostgreSQL Cloud SQL` / `Cloud Run`) ⇄ Servidor Local Domínio Sistemas (`Windows Server` / `Sybase SQL Anywhere 17`)

---

## 1. Visão Geral, Propósito Central & Premissas

O **Janio Pontes SaaS** já opera em produção como plataforma central de gestão de obrigações (`tarefas`, `regras_obrigacoes`, `protocolos`), CRM e atendimento omnichannel (WhatsApp oficial via Chatwoot multi-conta com triagem IA), Portal do Cliente, CFO Virtual (`balancetes_analise`), Planejamento Tributário e Simulador da Reforma Tributária.

O **Domínio Sistemas (Thomson Reuters)** opera em **servidor local** sobre banco relacional **Sybase SQL Anywhere** como ERP contábil, fiscal e de folha de pagamento do escritório.

### Propósito Central do Novo Serviço
Conectar o SaaS diretamente ao banco de dados do Domínio em modo **estritamente leitura (`SELECT`-only)** inicialmente, habilitando dois motores de alto valor:
1. **Motor de Geração Automática e Calibração de Obrigações:** Eliminar falhas humanas na geração mensal de tarefas (`app/core/task_engine.py`), calibrando regimes e perfis automaticamente, gerando obrigações dinâmicas por fato gerador real (retenções, movimento fiscal, eventos de folha) e evitando tarefas "fantasmas" para empresas sem movimento.
2. **Motor de Auditoria Preventiva & Inteligência Tributária:** Auditar continuamente escrita fiscal, folha, apurações e saldos contábeis antes da transmissão das declarações ao Fisco, traduzindo inconsistências em tarefas `AUDITAR` acionáveis e alimentando automaticamente os módulos de Reforma Tributária, Planejamento Tributário e CFO Virtual sem digitação manual de balancetes em PDF.

### Premissas Inegociáveis (P0)
1. **Zero Desenvolvimento Antecipado:** Nenhum código ou alteração de schema entra em produção antes da aprovação deste plano e da execução do **Marco 0** (descoberta real de schema e homologação do acesso local).
2. **Acesso Inicial 100% Read-Only no Sybase:** Proibição absoluta de `INSERT`, `UPDATE`, `DELETE` ou DDL no banco do Domínio. Escritas futuras, quando autorizadas (Marco 6), ocorrerão apenas via arquivos no layout oficial de importação do Domínio.
3. **Resiliência à Infraestrutura Real do SaaS (`deploy.ps1`):** O backend roda no Cloud Run (`jp-saas-app`, `--memory=1Gi`, `--timeout=300`, `--max-instances=5`, `DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=2`). A arquitetura deve evitar conexões persistentes frágeis (WebSocket no Cloud Run), tráfego de binários pesados passando pelo FastAPI e locks no banco local.
4. **Governança do Repositório (P0):**
   - Novos arquivos Python em `app/` com teto rígido de **500 linhas** (meta ideal: **150–300 linhas**), padrão Facade e validação via `python .agents/scripts/audit_module_sizes.py --check`.
   - Todas as novas tabelas no PostgreSQL com `tenant_id`, políticas de **Row-Level Security (`tenant_isolation_policy`)** em `app/core/schema_migrations.py` e timestamps via `app.core.timezone` (`agora_br`, `hoje_br`).
   - UI alinhada ao Tailwind v4 do SaaS com **zero diálogos nativos** (`alert`/`confirm`/`prompt`), utilizando `await showConfirm()`, `await showAlert()` e `showToast()`.
   - Testes 100% síncronos (`def test_...()` + `asyncio.run(...)`), sem requisições HTTP ou conexões Sybase reais, execução `< 0.50s` por teste e importação resiliente (`pytest.importorskip`) para dependências opcionais.

---

## 2. Inventário Real do SaaS & Pontos de Integração

| Camada Existente | Arquivos / Tabelas Verificados no Código | Papel na Integração com o Domínio |
| :--- | :--- | :--- |
| **Cadastro & Roteamento** | `app/models/cliente.py` (`clientes`) | Receberá vínculo com `codi_emp` (em tabela dedicada de mapeamento), mantendo `regime`, `status`, `canal_entrega`, `perfis_ativos`, `excecoes` e `data_entrada`. |
| **Motor de Obrigações** | `app/models/obrigacao.py`, `app/models/regra.py`, `app/core/task_engine.py` | `run_task_engine` já gera/limpa tarefas por `tenant_id + mes_ano + cliente_id + obrigacao_id` com `pg_advisory_xact_lock`, cálculo de dias úteis (`5U`, `calcular_data_complexa`) e feriados. |
| **Fila, Protocolos & Baixa** | `app/models/tarefa.py`, `app/services/tarefa_notificacao_service.py` (`registrar_protocolo`), `app/services/tarefa/actions.py` | Recebe injeção idempotente de tarefas (`acao="AUDITAR"` ou obrigações dinâmicas por fato gerador) e execução padronizada de protocolos e histórico (`Protocolo`, `HistoricoTarefa`). |
| **Entrega Omnichannel & PDF** | `app/services/document_delivery_service.py`, `app/core/storage_service.py` | Consolida PDFs via `pypdf`, armazena no bucket `janio-pontes-saas-docs-us` com *Signed URL v4* (7 dias) e dispara templates Meta via Chatwoot multi-conta. |
| **Inteligência Contábil/Fiscal** | `app/models/balancete.py` (`BalanceteAnalise`), `app/models/reforma_tributaria.py`, `app/services/planejamento_tributario/` | Atualmente dependentes de upload/extração de PDF (`balancete_tax_extractor.py`). Passarão a ser alimentados por dados estruturados do Domínio com fidelidade de centavos. |
| **Certificados & Vencimentos** | `app/models/certificado.py` (`certificados_digitais`) | Cruzamento com alertas de validade de certificado A1/A3 frente às obrigações ativas da empresa no Domínio. |
| **Agendamentos & RLS** | `app/routers/scheduler.py`, `app/database.py`, `app/core/schema_migrations.py` | Jobs protegidos por `X-Scheduler-Key` e contexto RLS automático por sessão (`app.current_tenant` / `app.bypass_rls`). |

### Gaps Identificados para Resolver Antes da Codificação
1. **Inexistência de vínculo `codi_emp` ⇄ `cliente_id`:** `Cliente` não possui código do Domínio hoje (evitar alterar `clientes` com acoplamento rígido; usar tabela relacional `dominio_empresas_vinculo` suportando até filiais/múltiplos `codi_emp` por CNPJ ou histórico).
2. **Ausência de `google-cloud-tasks` e de suporte estável a WebSocket no Cloud Run:** O `requirements.txt` não inclui Cloud Tasks, e o Cloud Run com `--max-instances=5` recicla containers stateless; portanto, a comunicação do agente deve ser **HTTPS Outbound-Only em lotes** + **Command Polling**, e o processamento assíncrono interno deve usar **fila transacional no PostgreSQL (`SKIP LOCKED`)**.
3. **Dependência atual de PDF para Reforma/Planejamento/CFO Virtual:** O conector direto ao banco elimina a fragilidade de OCR/regex sobre PDFs de balancetes e apurações.

---

## 3. Arquitetura Híbrida Recomendada (Nuvem Cloud Run ⇄ Agente Local Sybase)

```mermaid
flowchart TD
    subgraph Local["Servidor Local do Escritório (Windows Server)"]
        SYBASE[("Sybase SQL Anywhere<br>(Schema bethadba — Views/SELECT Only)")]
        AGENT["JP Domínio Sync Agent<br>(Windows Service Python)"]
        WAL[("Spooler & Watermarks Locais<br>(SQLite em modo WAL)")]
        WATCHER["Watcher de Guias/Holerites<br>(Marco 7 — Fase Cliente)"]
    end

    subgraph GCS_Direct["Armazenamento Seguro"]
        GCS["Google Cloud Storage<br>(janio-pontes-saas-docs-us)"]
    end

    subgraph Cloud["Janio Pontes SaaS (GCP Cloud Run — us-east1)"]
        INGEST["API Ingestão & Polling<br>/api/v1/dominio/* (HMAC + Nonce)"]
        QUEUE[("Cloud SQL PostgreSQL (RLS)<br>Staging Canônico + Fila SKIP LOCKED")]
        ENG_OBRIG["Motor de Calibração &<br>Obrigações Dinâmicas"]
        ENG_AUDIT["Motor de Auditoria<br>Preventiva & Cruzamentos"]
        TAREFAS["Task Engine, Protocolos &<br>Módulos Tributários/CFO"]
    end

    AGENT -->|"ISOLATION LEVEL 0 + Keyset Pagination<br>Allowlist de query_id versionado"| SYBASE
    AGENT <-->|"Checkpoints, Hash por Competência<br>e Buffer Offline"| WAL
    WATCHER -.->|"Marco 7"| AGENT
    AGENT -->|"HTTPS TLS 1.3 Outbound-Only<br>NDJSON + Gzip em Chunks <= 2MB"| INGEST
    AGENT -.->|"Marco 7: Upload direto via<br>Signed PUT URL (sem passar pelo Cloud Run)"| GCS
    INGEST --> QUEUE
    QUEUE --> ENG_OBRIG
    QUEUE --> ENG_AUDIT
    ENG_OBRIG --> TAREFAS
    ENG_AUDIT --> TAREFAS
```

### Decisões Arquiteturais e Melhores Técnicas Aplicadas

1. **HTTPS Outbound-Only em Lote + Command Polling (Substituindo WebSocket/WSS):**
   - O agente nunca abre porta no firewall do escritório (zero VPN, zero IP fixo).
   - Em vez de WebSocket persistente (inadequado para Cloud Run stateless com reciclagem de instâncias e `DB_POOL_SIZE=2`), o agente opera por **Push em Lotes Comprimidos (NDJSON + Gzip, chunks <= 2 MB)** + **Heartbeat/Command Pull periódico** (ex.: a cada 60s no expediente) para receber comandos tipados da nuvem (`SYNC_EMPRESA`, `REPROCESSAR_COMPETENCIA`, `COLETE_SAUDE`).
2. **Signed PUT URL Direto ao GCS (Proteção de Memória do Cloud Run):**
   - Quando houver captura de PDFs (Marco 7), o agente solicita ao SaaS uma **Signed URL de escrita (`PUT`)** e envia o arquivo diretamente para `janio-pontes-saas-docs-us`, gravando apenas metadados e caminho do blob no Cloud Run (`--memory=1Gi`).
3. **Fila Transacional no PostgreSQL (`FOR UPDATE SKIP LOCKED`):**
   - A ingestão de dados grava rapidamente no staging transacional e retorna `202 Accepted` em milissegundos, liberando a conexão do Cloud SQL. Workers acionados em background ou via Cloud Scheduler (`app/routers/scheduler.py`) processam os lotes sem timeouts de 300s e sem dependência imediata de Cloud Tasks.

---

## 4. Engenharia de Extração Segura no Sybase SQL Anywhere (Read-Only)

Acessar um ERP em produção simultânea com dezenas de colaboradores exige técnicas específicas para evitar **locks**, **leituras sujas (dirty reads)** e **perda de exclusões/reimportações**:

### 4.1 Descoberta de Schema Antes de Qualquer Query (Marco 0)
- Versões e módulos contratados no Domínio Sistemas alteram colunas e tabelas disponíveis em `bethadba`.
- O Marco 0 executará um **Script de Introspecção Read-Only** sobre `SYSTABLE`, `SYSCOLUMN`, `SYSINDEX` e `SYSFOREIGNKEY` do Sybase real do escritório para:
  1. Confirmar nomes exatos das tabelas/colunas de Cadastro (`geempre`, parâmetros fiscais/tributários), Escrita Fiscal (`efentradas`, `efsaidas`, `efservicos`, itens/impostos, apurações), Folha (`foempregados`, lançamentos/bases/rescisões/férias) e Contabilidade (`ctlancto`, `ctcontas`, saldos).
  2. Verificar compatibilidade **32-bit vs 64-bit** do ambiente Windows Server, escolhendo entre o driver nativo **`sqlanydb`** (preferencial por estabilidade e performance) ou **`pyodbc` + SQL Anywhere ODBC Driver** na mesma arquitetura do runtime Python.
  3. Gerar um **Contrato de Consultas Versionado (`queries_catalog`)** onde cada consulta possui `query_id` fixo, colunas explícitas (nunca `SELECT *`) e validação de tipo.

### 4.2 Proteção Anti-Lock & Anti-Dirty-Read
- **Usuário Sybase Restrito + Views Read-Only:** Criar usuário dedicado exclusivamente com `SELECT` em **VIEWs `READ ONLY`** ou nas tabelas estritamente necessárias do schema `bethadba`, sem papéis administrativos (`DBA`/`RESOURCE`).
- **Isolamento Combinado (`ISOLATION LEVEL 0` + Janela de Estabilização):**
  - Toda sessão do agente inicia com `SET TEMPORARY OPTION ISOLATION_LEVEL = 0` (`READ UNCOMMITTED`) para **jamais gerar shared locks** que travem fechamentos fiscais ou folha no escritório.
  - **Mitigação de Dirty Read:** Como `READ UNCOMMITTED` pode enxergar transações abertas de um operador digitando no momento exato da coleta, aplica-se uma **Janela de Estabilização (*Settle Window*)** de 10–15 minutos para movimentos recentes e **dupla verificação por hash no ciclo seguinte** antes de disparar alertas definitivos ou baixas automáticas.
- **Paginação por Keyset + Limites:** Proibido `OFFSET` em tabelas extensas. Usar paginação por cursor (`WHERE pk > :ultimo_id ORDER BY pk` com `TOP N`), `QUERY_TIMEOUT` rígido por consulta e agendamento de cargas pesadas (itens analíticos) fora do horário de pico (almoço `12:00–13:00` e noturno após `17:30`).

### 4.3 Extração Incremental Híbrida (CDC via `audados` + Reconciliação por Hash)
- A introspecção do schema `bethadba` confirmou que as tabelas operacionais (`efentradas`, `efsaidas`, `ctlancto`, etc.) não possuem coluna `updated_at`, mas o Domínio mantém em tempo real o log **`bethadba.audados`** (`sequencial` PK indexado, `table_id`, `codi_emp`, `data_hora`) com as **10 tabelas centrais ativas** em `aufiltrotabelas`.
- **Técnica de Duas Camadas:**
  1. **Sensor CDC Rápido (`audados`):** Lê `WHERE sequencial > :ultimo_seq` para identificar instantaneamente quais `(codi_emp, table_id)` sofreram inclusão, alteração ou exclusão (com *Settle Window* anti-*dirty read*).
  2. **Reconciliação por Assinatura de Partição (`codi_emp` + `mes_ano`):** Periodicamente, o agente calcula agregações leves indexadas (`COUNT(*)`, `SUM(valor)`, `MAX(pk)`) por empresa/competência e compara com o hash salvo no SQLite local (`WAL`). Se houver divergência, reenvia apenas aquela partição para **substituição idempotente (`Upsert/Replace`)** no SaaS.

---

## 5. Segurança, Zero Trust & Conformidade LGPD (P0)

| Vetor de Risco | Técnica de Blindagem Adotada |
| :--- | :--- |
| **Execução remota de SQL** | **Proibição total de SQL dinâmico:** o SaaS nunca envia strings SQL. Só envia `query_id` da allowlist pré-compilada no agente. |
| **Roubo de credencial ou replay** | **Assinatura HMAC-SHA256 + Timestamp + Nonce** (ou chave assimétrica **Ed25519** por agente) no cabeçalho das requisições HTTPS. Chaves no **Google Secret Manager** (GCP) e protegidas por **Windows DPAPI / Credential Manager** no servidor local. |
| **Colisão homônima / Tenant Leak** | Toda tabela staging/analítica no PostgreSQL usa `tenant_id` + **RLS (`tenant_isolation_policy`)**. Vínculo `codi_emp` exige validação cruzada por **CNPJ/CPF normalizado** antes de associar a `clientes.id`. |
| **Exposição de PII (Salários/CPFs)** | Princípio da **Minimização de Dados**: auditorias e geração de obrigações utilizam **apenas agregados por empresa/competência/rubrica**. Dados nominais de colaboradores só entram na Fase do Portal (Marco 8) com criptografia em repouso e controle estrito de acesso. Logs jamais registram dados pessoais ou valores individuais. |
| **Queda de agente ou link** | **Spooler SQLite (WAL)** local garante idempotência (`batch_uuid` + `checksum_payload`). Se o agente ficar > 15 min sem heartbeat no expediente (`08:00–17:00 BRT`), o SaaS dispara alerta interno aos administradores. |

---

## 6. Modelagem Canônica Compacta no SaaS (Camadas Silver/Gold)

Para preservar performance, custos no Cloud SQL e modularidade, o SaaS **não replica 1:1** todas as tabelas cruas do Sybase. Persiste apenas um **Modelo Canônico Orientado a Decisão**:

1. **Controle & Telemetria:**
   - `dominio_agentes`: registro do agente local, versão, chave pública/secret_id, último heartbeat, versão do schema Sybase detectado e status (`ONLINE`, `DEGRADADO`, `OFFLINE`).
   - `dominio_sync_lotes`: log idempotente (`batch_uuid`, `query_id`, `competencia`, `particao_hash`, `status`, `tempo_ms`, `erro`).
   - `dominio_empresas_vinculo`: mapeamento `tenant_id` + `cliente_id` ⇄ `codi_emp` + `cnpj` + `situacao_dominio` + `regime_dominio` + flag `bloquear_sobrescrita_manual` (impede que o sync desfaça exceções cadastradas pelo admin no SaaS).
2. **Camada Fiscal, Folha & Contábil Analítica (Compacta):**
   - `dominio_fiscal_resumo_tributario`: agregação analítica por `(tenant_id, cliente_id, competencia, tipo_op, modelo_doc, cfop, cst_csosn, ncm, aliquota)` contendo `qtd_docs`, `valor_contabil`, `base_calculo`, `valor_icms`, `valor_icms_st`, `valor_ipi`, `valor_pis`, `valor_cofins`, `valor_iss`, `retencoes`. *(Reduz em > 95% o volume de linhas no Cloud SQL sem perder precisão para auditoria tributária e Reforma Tributária!)*
   - `dominio_apuracoes_fiscais`: valores apurados por tributo/código de receita (`DAS`, `ICMS`, `ICMS-ST`, `PIS`, `COFINS`, `ISS`, `IRPJ`, `CSLL`, `IRRF/CSRF`), status de fechamento no ERP e hash da competência.
   - `dominio_folha_resumo`: indicadores mensais sem exposição nominal de salários (`qtd_ativos`, `qtd_admissoes`, `qtd_rescisoes`, `qtd_ferias`, `possui_prolabore`, `total_proventos`, `base_inss`, `valor_inss`, `base_fgts`, `valor_fgts`).
   - `dominio_contabil_saldos`: balancete estruturado por conta/grupo (`receita_bruta`, `deducoes`, `impostos_a_recolher`, `caixa_equivalentes`, `patrimonio`, etc.) para auditoria cruzada e alimentação automática de `balancetes_analise` (`BalanceteAnalise`), `clientes_dossies_reforma` e `PlanejamentoTributarioService`.
3. **Camada de Auditoria & Governança:**
   - `dominio_audit_achados`: divergências detectadas (`regra_codigo`, `severidade`, `competencia`, `impacto_financeiro_estimado`, `explicacao_tecnica_json`, `evidencia_docs_json`, `status`: `ABERTO | EM_TRATAMENTO | RESOLVIDO_AUTO | SILENCIADO`, `tarefa_id`).
   - `dominio_audit_silenciamentos`: whitelist auditável para evitar falsos positivos recorrentes (`cliente_id`, `regra_codigo`, `motivo`, `valido_ate`, `aprovado_por`).

---

## 7. Os Dois Motores Centrais do Serviço

### 7.1 Motor 1 — Geração Automática e Calibração Inteligente de Obrigações (`DominioObrigacoesEngine`)

Atua em **3 níveis complementares** sobre `app/core/task_engine.py` e `app/models/tarefa.py`:

1. **Nível 1 — Calibração Preventiva de Carteira & Eliminação de Tarefas Fantasmas:**
   - Sincroniza `status` real no Domínio (`ATIVA`, `SUSPENSA`, `INATIVA`, `BAIXADA`) e `regime` vigente na competência (`SIMPLES`, `PRESUMIDO`, `REAL`, `MEI`).
   - Deriva automaticamente sinais operacionais reais do banco para compor `perfis_ativos`:
     - *Tem empregados ativos ou pró-labore na Folha?* ➔ Ativa/desativa obrigações de DP (`eSocial`, `DCTFWeb`, `FGTS Digital`, `Folha`).
     - *Teve movimento fiscal (entradas/saídas/serviços)?* ➔ Diferencia empresa **Com Movimento** vs **Sem Movimento**, calibrando `SPED Fiscal`, `EFD-Contribuições`, `DAPI/GIA`, `PGDAS`.
   - **Segurança Operacional (Diff Preview):** Na Fase Inicial, alterações cadastrais sugeridas pelo Domínio ficam em uma fila **"Divergências Cadastrais Domínio × SaaS"** para aprovação em 1 clique pelo gestor antes de assumir modo automático, respeitando clientes marcados com trava manual (`bloquear_sobrescrita_manual`).

2. **Nível 2 — Geração Dinâmica por Fato Gerador (Event-Driven Obligations):**
   - Obrigações eventuais ou condicionais deixam de depender de memória humana ao longo do mês:
     - **Nota de serviço tomada/prestada com retenção (IRRF, CSRF, INSS)** detectada na escrita fiscal ➔ Gera automaticamente a tarefa de **EFD-Reinf / DCTFWeb** (ou alerta complementar) na competência correspondente caso o cliente não possua a tarefa ativa.
     - **Admissão, rescisão ou aviso de férias** registrado no módulo Folha ➔ Gera obrigação específica de DP com prazo calculado via `calcular_data_complexa` / regras trabalhistas.
     - **Apuração de ICMS-ST, DIFAL ou parcelamento novo** ➔ Injeta tarefa de conferência/guia avulsa com `id_controle` determinístico (impedindo duplicidade).

3. **Nível 3 — Conferência de Conclusão & Auto-Baixa Read-Only:**
   - Quando as tabelas do Domínio registrarem encerramento formal da apuração/competência ou geração de arquivo/guia oficial, o SaaS cruza pela **Tripla Chave Estrita**:
     $$\text{cliente\_id (via codi\_emp)} + \text{obrigacao\_id} + \text{mes\_ano}$$
   - Inicialmente marca apenas **Badge de Evidência ("Apurado no Domínio")** na fila do analista. Após homologação em **Shadow Mode**, pode acionar `registrar_protocolo()` e avançar o fluxo com segurança.

---

### 7.2 Motor 2 — Motor de Auditoria Preventiva & Explicabilidade (`DominioAuditEngine`)

Executa regras declarativas versionadas por competência, com **cálculo de impacto financeiro em R$** e **fechamento automático de loop**:

#### Catálogo Inicial de Regras de Alta Prioridade
1. **Simples Nacional (Otimização e Prevenção de Bitributação):**
   - **Monofásicos PIS/COFINS sem segregação:** Cruzamento de NCMs monofásicos (bebidas frias, autopeças, farmácia/perfumaria, autocar/pneus, combustíveis) × CSOSN/CST × valor segregado na apuração PGDAS.
   - **ICMS-ST sem segregação:** Vendas com CFOP `5405`/`5403`/`6404` ou CSOSN `500` apuradas como tributação integral de ICMS no DAS.
   - **Monitor de Fator R & Sublimite:** Cálculo contínuo de `Folha 12M / RBT12` (alerta preventivo quando próximo da faixa crítica de `28%`) e proximidade de sublimite (`R$ 3,6M`) ou teto (`R$ 4,8M`).
2. **Lucro Presumido & Lucro Real:**
   - **Incoerência CFOP × CST/Alíquota:** Ex.: CFOP de venda tributada com CST de isenção/imunidade sem parametrização esperada, ou apropriação de crédito de PIS/COFINS/ICMS em NCM/CFOP vedado.
   - **Notas Canceladas/Denegadas na Apuração:** Confronto de status da nota fiscal no Domínio (e XML/SEFAZ quando disponível) com os valores somados na apuração.
3. **Auditoria Cruzada Inter-Módulos (Diferencial Estratégico):**
   - **Escrita Fiscal ⇄ Contabilidade:** Confronto entre **Receita Bruta Fiscal** (`dominio_fiscal_resumo_tributario`) e **Receita Bruta Contábil** (`dominio_contabil_saldos` / `BalanceteAnalise`), além de confronto entre saldo de **"Impostos a Recolher"** no Passivo Contábil e as guias apuradas na Escrita Fiscal.
   - **Escrita Fiscal ⇄ Folha ⇄ DCTFWeb/EFD-Reinf:** Conferência entre bases de INSS/FGTS da Folha e retenções de serviços na Escrita Fiscal antes da confissão de débito.
   - **Domínio ⇄ SaaS (Cobertura de Obrigações):** Empresa com movimentação fiscal ou folha no Domínio sem tarefa correspondente na tabela `tarefas` do SaaS para a competência.

#### Matriz de Auditoria por Declaração Crítica (Escopo Marco 5)
| Declaração / Obrigação | Pontos Críticos Auditados Antes do Fechamento |
| :--- | :--- |
| **DAPI (ICMS-MG) & SPED Fiscal (EFD ICMS/IPI)** | Crédito indevido de ICMS/IPI (`1556`/`2556`, `1551`/`2551`, `CST 060`/`040`/`041`); incoerência `CFOP × CST × Alíquota` e destaque indevido em ST (`5403`/`5405`/`6404`); DIFAL/ST interestadual; notas canceladas/denegadas na apuração; devoluções divergentes e NCM/CEST inválidos; batimento débito/crédito das notas (`Q03`) × `EFVIMPOSTOS_A_PAGAR` (`Q04`) × ICMS a Recolher/Recuperar contábil (`Q06`). |
| **DCTFWeb, EFD-Reinf, eSocial & FGTS Digital** | Notas de serviços tomados/prestados com `IRRF`, `CSRF` ou `INSS` (`EFVDARF_IRRF`) sem tarefa/fechamento de EFD-Reinf/DCTFWeb; batimento Folha × `FOVGUIAINSS` (INSS Patronal, RAT/FAP, Terceiros, empregados/pró-labore); compensação de INSS retido (Lei 9.711) sem lastro fiscal; admissões, rescisões, férias e afastamentos sem tarefa correspondente no DP antes do prazo. |
| **EFD-Contribuições & MIT / DCTF (IRPJ/CSLL)** | Crédito de PIS/COFINS (`CST 50`–`56`) vedado no Lucro Presumido ou sobre monofásicos/alíquota zero/uso e consumo no Lucro Real; batimento Receita Bruta Fiscal × Contábil; divergência entre `EFVIMPOSTOS_A_PAGAR` e passivo tributário contábil. |
| **PGDAS-D / DEFIS (Simples Nacional)** | Monofásicos PIS/COFINS e `ICMS-ST` (`5403`/`5405`/`6404`, `CSOSN 500`) sem segregação; ISS retido na fonte não segregado; monitoramento mensal de Fator R (`28%`), Sublimite (`R$ 3,6M`) e Teto (`R$ 4,8M`). |
| **ECD / ECF (Contábil Contínuo)** | Saldos invertidos (caixa/bancos credores), contas transitórias não zeradas, *Impostos a Recolher* parados sem baixa e conciliação contínua Receita Contábil × Fiscal mês a mês. |

#### Fluxo de Ação Inteligente (Zero Poluição de Fila)
- Cada divergência `CRITICO` cria ou atualiza (de forma idempotente) **1 tarefa consolidada** com `acao = "AUDITAR"`, `nivel = 5`, `departamento = "FISCAL" | "CONTABIL" | "PESSOAL"` e `notas_validacao` contendo: *Regra violada, valor em risco/economia estimado (R$), lista objetiva das notas/contas divergentes e instrução de correção*.
- **Auto-Resolução:** Se o analista corrigir o lançamento no Domínio, na sincronização seguinte o motor detecta que a inconsistência desapareceu e atualiza `dominio_audit_achados.status = "RESOLVIDO_AUTO"`, registrando evidência na tarefa.
- **Gestão de Exceções:** Falsos positivos homologados recebem registro em `dominio_audit_silenciamentos` com justificativa obrigatória e validade, preservando a confiança da equipe nos alertas.

---

## 8. Matriz de Riscos & Protocolo de Implantação Segura (*Shadow Mode*)

| # | Risco Real | Impacto | Blindagem Obrigatória (P0) |
| :---: | :--- | :--- | :--- |
| **R1** | **Locks no Sybase em horário comercial** | Lentidão ou travamento de operadores na folha/fiscal. | Usuário `SELECT`-only + `ISOLATION LEVEL 0` + `QUERY_TIMEOUT` + Keyset Pagination + cargas pesadas fora do horário de pico. |
| **R2** | **Falsos positivos por *Dirty Read*** | Alerta de auditoria ou geração de obrigação sobre lançamento inacabado. | *Settle Window* (10–15 min) + confirmação por checksum no ciclo seguinte antes de gerar tarefa crítica/auto-baixa. |
| **R3** | **Memória/Timeout no Cloud Run (`1Gi` / `300s`)** | Erro 503 ou OOM durante lotes grandes ou upload de PDFs. | Chunks NDJSON+Gzip `<= 2MB`, processamento assíncrono via fila PostgreSQL (`SKIP LOCKED`) e Signed PUT URL direto ao GCS para arquivos. |
| **R4** | **Disparo indevido em WhatsApp / Baixa errada** | Ruído com clientes reais ou tarefa marcada como `ENTREGUE` sem guia real. | Feature flags desligadas por padrão, Tripla Chave estrita e **4 Etapas de Shadow Mode** obrigatórias. |
| **R5** | **Sobrescrita de exceções cadastrais do SaaS** | Automação reativar obrigação que o admin desativou manualmente. | Flag `bloquear_sobrescrita_manual` por cliente e fila inicial de aprovação (*Diff Preview*). |

```mermaid
flowchart LR
    E1["Etapa 1: Modo Silencioso<br>(Coleta Read-Only + Auditoria Interna)"]
    E2["Etapa 2: Shadow Mode<br>(Conferência Lado a Lado 1 Ciclo)"]
    E3["Etapa 3: Piloto Controlado<br>(1 a 3 Empresas do Escritório)"]
    E4["Etapa 4: Produção Gradual<br>(Fiscal ➔ DP ➔ Contábil)"]

    E1 -->|"Schema e Checksums 100% Validados"| E2
    E2 -->|"Divergência = 0 centavos"| E3
    E3 -->|"Homologação da Liderança"| E4
```

---

## 9. Estrutura Modular Alvo & Estratégia de Qualidade (Regra P0)

Para respeitar o teto rígido de **500 linhas por arquivo** (`audit_module_sizes.py --check`):
- **SaaS Backend (`app/`):**
  - `app/models/dominio.py` (modelos SQLAlchemy com `TenantMixin` e JSONB/JSON compatível com SQLite de testes).
  - `app/schemas/dominio.py` (contratos Pydantic v2 estritos para ingestão em lote, comandos e achados).
  - `app/services/dominio/` (pacote modular com Facade em `__init__.py`):
    - `ingestion_service.py` (validação HMAC, idempotência por `batch_uuid`, persistência staging).
    - `sync_cadastro_service.py` (vínculo `codi_emp`, diff preview e calibração de perfis).
    - `obrigacoes_dinamicas_service.py` (gatilhos por fato gerador e ponte com `task_engine.py`).
    - `audit_engine.py` + `audit_rules_simples.py` + `audit_rules_lucro.py` + `audit_rules_cruzado.py`.
    - `integration_modules_service.py` (alimentação de `BalanceteAnalise`, `ClienteDossieReforma` e `PlanejamentoTributarioService`).
  - `app/routers/dominio/` (`agent_api.py`, `admin_routes.py`, `auditoria_routes.py`, `obrigacoes_routes.py`).
- **Agente Local (Diretório/Repositório separado para Windows Server — `agent_dominio/`):**
  - `sybase_discovery.py`, `sybase_reader.py`, `queries_catalog.py`, `local_spooler.py` (SQLite WAL), `cloud_client.py` (HTTPS + Gzip + HMAC), `windows_service.py`.
- **Testes Automatizados (`tests/`):**
  - 100% síncronos (`def test_...()` + `asyncio.run(...)`), `< 0.50s` por teste, zero chamadas reais de rede ou Sybase (mockando cliente/sessão Sybase e `httpx`), cobrindo idempotência, RLS cross-tenant, prevenção de dirty-read, regras tributárias (centavos) e geração dinâmica de tarefas.

---

## 10. Checklist Mestre de Execução Sucessiva

### Marco 0: Descoberta Real do Banco Sybase & Especificação de Segurança (Pré-Requisito)

#### Dados de Conexão Local Confirmados & Validados (11/12/2026)
- **SGBD / Build Real:** `SAP SQL Anywhere 17.0.11.7312` (`db=contabil`, `server=dmcontabil`)
- **Rede & Drivers Locais Validados:** TCP `192.168.0.3:2638` acessível; driver ODBC **64-bit** `{SQL Anywhere 17}` (conexão DSN-less) e DSN de Sistema **32-bit** `Contabil` (`Desconexão Automática: Ativa`) ambos validados com sucesso.
- **Usuário Read-Only Configurado:** `INTEGRA_SAAS` (role `_somenteconsulta` + `ISOLATION LEVEL 0` validados).
- **Armazenamento Seguro das Credenciais (Fora do Git/Drive):** Salvas com criptografia **Windows DPAPI** em `%LOCALAPPDATA%\JanioPontesSaaS\dominio_sybase_cred.xml`, metadados em `%LOCALAPPDATA%\JanioPontesSaaS\dominio_config.json` e registro no **Windows Credential Manager** (`JanioPontesSaaS:Dominio:Sybase`).
- **Volumetria Base Observada:** `bethadba` possui 4.877 tabelas base (`geempre`: 316 | `efentradas`: 314.655 | `efsaidas`: 1.307.259 | `foempregados`: 9.530 | `ctlancto`: 3.886.775) — confirmando obrigatoriedade de *Keyset Pagination*, *Watermark + Hash* e cargas incrementais.
- **Achado de Segurança (Hardening Futuro):** A role padrão `_somenteconsulta` concede `SELECT` em 5.640 objetos e herda `INSERT/UPDATE/DELETE` em 38 tabelas específicas do ERP (ex.: `FO*`, `PO*`, `geconexoesativas`, `USR_FILTROS`, `DSDBA.SYSUSERPERM*`). O agente bloqueará qualquer escrita na camada de aplicação (allowlist `SELECT`), recomendando-se posterior `REVOKE` ou view dedicada para blindagem total no SGBD.

- **Contrato de Schema Verificado (Marco 0):** [`dominio-schema-contrato.md`](dominio-schema-contrato.md) (tabelas, PKs, índices, mapeamento de `RFED_PAR` validado com SPED ECF, views nativas `EFVIMPOSTOS_A_PAGAR`/`EFVDARF_IRRF`/`FOVGUIAINSS` e CDC via `audados`).
- **Protocolo do Agente & Catálogo `query_id` (Marco 0):** [`dominio-protocolo-agente.md`](dominio-protocolo-agente.md) (HMAC-SHA256 + anti-replay, chunks NDJSON+Gzip, endpoints `/api/v1/dominio/*` e queries `Q01`–`Q08` benchmarkadas no SQL Anywhere 17).

#### Checklist do Marco 0
- [x] Identificar versão exata do SGBD (`17.0.11.7312`), host/porta (`192.168.0.3:2638`), servidor (`dmcontabil`), banco (`contabil`) e DSN (`Contabil`).
- [x] Confirmar arquitetura **32-bit vs 64-bit** dos drivers ODBC `SQL Anywhere 17` (ambas disponíveis na máquina local; Python 64-bit usará conexão DSN-less `{SQL Anywhere 17}`).
- [x] Validar usuário `INTEGRA_SAAS`, aplicação de `ISOLATION LEVEL 0` e auditoria de permissões em `SYS.SYSTABLEPERM` / `SYS.SYSROLEGRANTS`.
- [x] Executar script read-only de introspecção (`SYSTABLE`, `SYSCOLUMN`, `SYSIDX`, `autabelas`, `EFPARAMETRO_VIGENCIA`, `CTSPED_ECF_OD`) e consolidar o contrato de dados em [`dominio-schema-contrato.md`](dominio-schema-contrato.md).
- [x] Definir e benchmarkar contrato de autenticação do agente (HMAC-SHA256 + timestamp/nonce) e catálogo inicial de `query_id` (`Q01`–`Q08`) em [`dominio-protocolo-agente.md`](dominio-protocolo-agente.md).
- [x] Confirmar host definitivo de execução em produção do Windows Service: servidor **`192.168.0.3` (`dmcontabil`)** (com `JP01` / `192.168.0.51` disponível para homologação).

### Marco 1: Fundação do Agente Local, Staging com RLS & Vínculo Cadastral
- [x] Criar tabelas `dominio_*` com RLS em `app/models/dominio.py` e `app/core/schema_migrations.py`.
- [x] Implementar endpoints `/api/v1/dominio/*` (ingestão em lote Gzip/NDJSON, heartbeat, fila de comandos permitidos, assinatura HMAC + anti-replay).
- [x] Desenvolver o **JP Domínio Sync Agent** (Windows Service com SQLite WAL, watermark + reconciliação por hash de partição e reconexão automática).
- [x] Implementar vínculo `codi_emp` ⇄ `cliente_id` com validação de CNPJ e tela **"Hub Domínio & Auditoria"** no SaaS (status do agente, latência, fila de logs, sem diálogos nativos).

### Marco 2: Calibração de Cadastro & Motor de Geração Automática de Obrigações
- [x] Implementar o painel **Divergências Cadastrais (Domínio × SaaS)** para validar regime, status e tags operacionais antes de ativar sincronização autônoma.
- [x] Integrar sinais operacionais reais (Folha ativa / Movimento fiscal / Retenções) com `app/core/task_engine.py`, eliminando tarefas fantasmas e respeitando `bloquear_sobrescrita_manual` (em Shadow Mode padrão).
- [x] Implementar gatilhos dinâmicos por **Fato Gerador** (ex.: nota tomada com retenção ➔ EFD-Reinf/DCTFWeb; eventos de Folha; ICMS-ST/DIFAL) com `id_controle` idempotente (Shadow Mode padrão).
- [x] Implementar **Nível de Evidência Read-Only** cruzando fechamentos no banco do Domínio com a fila de `tarefas` via Tripla Chave (somente indicador visual na etapa inicial).

### Marco 3: Motor de Auditoria Preventiva, Integração Tributária & Tarefas `AUDITAR`
- [x] Ativar pipeline de coleta analítica compacta (`dominio_fiscal_resumo_tributario`, `dominio_apuracoes_fiscais`, `dominio_folha_resumo`, `dominio_contabil_saldos`) com *Settle Window* anti-dirty-read.
- [x] Implementar regras declarativas de auditoria: Simples Nacional (monofásicos, ST, Fator R, sublimites), Lucro Presumido/Real (CFOP × CST, créditos, notas canceladas) e Cruzamentos (Fiscal × Contábil, Folha × Retenções, Domínio × SaaS).
- [x] Implementar abertura idempotente e auto-resolução de achados (em Shadow Mode, sem criar tarefas `AUDITAR` na fila ativa) com explicabilidade financeira e sistema de silenciamento homologado de falsos positivos.
- [x] Conectar os saldos e faturamentos validados do Domínio diretamente a `BalanceteAnalise` (CFO Virtual) e `ClienteDossieReforma` (Reforma Tributária) via opt-in `ADMIN`.
- [x] Dashboard de Auditoria Fiscal e exportação de Relatório Executivo em PDF (ReportLab) com identidade visual do escritório.

### Marco 4: Operação Contínua, CDC (`audados`) & Ativação Controlada de Obrigações (Backoffice)
- [ ] **4.1 Operação Contínua & Agendamento (`192.168.0.3` / `dmcontabil`):**
  - Implantar o **JP Domínio Sync Agent** em execução contínua (`--interval 60`, prioridade `BELOW_NORMAL`) via `scripts/dominio_service_setup.ps1` no servidor `192.168.0.3`, com monitoramento de latência, circuit breaker e alerta interno automático se ficar `> 15 min` sem heartbeat no expediente (`08:00–17:00 BRT`).
  - Configurar o ciclo noturno (`02:00 BRT` via Cloud Scheduler em `/api/v1/dominio/monitor/agendar-sync-noturno` ou janela pesada do agente) para cargas completas de conferência e reconciliação por hash (`Q08_CHECK_PARTICAO_HASH`) fora do horário comercial.
- [ ] **4.2 Pipeline Completo do Sensor Incremental CDC (`Q01_CDC_AUDADOS_DELTAS`):**
  - **Bootstrap Seguro de Watermark:** inicializar `ultimo_seq_audados` no `MAX(sequencial)` atual de `bethadba.audados` quando estiver em `0`, evitando varrer histórico antigo na primeira execução.
  - **Handler CDC + *Settle Window* no SaaS (`ingestion_service.py`):** processar os eventos recebidos de `Q01_CDC_AUDADOS_DELTAS` agrupando por `(codi_emp, table_id, competencia)` e, somente após **10–15 min** de estabilização (*anti-dirty read*), enfileirar comandos granulares e deduplicados (`SYNC_CADASTRO` para `1000`/`2175` ou `SYNC_COMPETENCIA` segmentada para tabelas fiscais/folha/contábeis).
  - **Reconciliação Periódica (`Q08_CHECK_PARTICAO_HASH`):** confrontar `COUNT(*)`, `SUM(valor)` e `MAX(pk)` por empresa/competência para capturar exclusões ou reimportações em massa.
- [ ] **4.3 Calibração Cadastral em Lote & Fim das Tarefas Fantasmas:**
  - Homologar com a equipe fiscal as `18` divergências cadastrais reais identificadas em `11/2026` no `/dominio-hub`.
  - Implantar aprovação em lote (com prévia de impacto) para atualizar `status`, `regime` e `perfis_ativos` (`Sem Movimento` vs `Com Movimento`, `Folha Ativa`) no `task_engine.py`, respeitando rigorosamente `bloquear_sobrescrita_manual`.
- [ ] **4.4 Piloto Interno Controlado (Obrigações Dinâmicas & Evidência Read-Only):**
  - Ativar em piloto controlado (1–3 empresas internas/selecionadas, **sem disparo ao cliente**) a geração dinâmica por fato gerador (retenções ➔ `EFD-Reinf`/`DCTFWeb`, admissões/rescisões/férias na Folha, `ICMS-ST`/`DIFAL`) com `id_controle` determinístico.
  - Habilitar o indicador visual **"Apurado no Domínio"** na fila de `tarefas` via Tripla Chave (`cliente_id + obrigacao_id + mes_ano`), validando 100% de acurácia antes de avançar para o **Marco 5**.

### Marco 5: Auditoria Preventiva Avançada, Tarefas `AUDITAR` & Inteligência Contínua
- [ ] Sair do *Shadow Mode* de auditoria para criar, atualizar e auto-resolver tarefas `AUDITAR` (`FISCAL`, `CONTABIL`, `PESSOAL`) na fila interna, com impacto financeiro estimado em `R$` e workflow de silenciamento homologado.
- [ ] Complementar `queries_catalog.py` (`SELECT`-only, validadas em `bethadba`) para cobrir status de notas canceladas/denegadas, detalhes de retenções em serviços e saldos credores anteriores de ICMS.
- [ ] Implementar a **Matriz de Auditoria por Declaração Crítica** (Pré-Validação **DAPI / SPED Fiscal**, **DCTFWeb / EFD-Reinf / FGTS Digital**, **EFD-Contribuições / MIT**, **PGDAS-D** e **ECD / ECF**), cruzando `Q03` × `EFVIMPOSTOS_A_PAGAR` / `EFVDARF_IRRF` × `FOVGUIAINSS` × Balancete Contábil (`Q06`).
- [ ] Automatizar a alimentação contínua (por competência validada) de `BalanceteAnalise` (CFO Virtual), `ClienteDossieReforma` (Reforma Tributária) e `PlanejamentoTributarioService`, gerando alertas internos de oportunidade tributária.

### Marco 6: Validação Contábil, Conciliação Bancária & Exportação Layout Oficial Domínio
- [ ] Classificação contábil com IA no SaaS a partir de extratos bancários e histórico de plano de contas lido do Domínio.
- [ ] Validação pré-importação contra contas ativas lidas do Sybase e geração de arquivo `.txt` no **Layout Oficial de Importação Contábil do Domínio** (mantendo o banco Sybase protegido de escrita direta).

### Marco 7: Captura de Guias (Watcher + GCS Direto) & Entrega Omnichannel (*Pós-Maturação Interna*)
- [ ] Implementar Watcher de PDFs de guias no agente local + parser de linha digitável, PIX Copia e Cola, vencimento e valor.
- [ ] Implementar fluxo de **Signed PUT URL** para upload direto do agente ao bucket `janio-pontes-saas-docs-us` (sem sobrecarregar o Cloud Run).
- [ ] Conectar à rotina `registrar_protocolo()` (`app/services/tarefa_notificacao_service.py`) e `DocumentDeliveryService` sob rigoroso **Shadow Mode** (Silencioso ➔ Lado a Lado ➔ Piloto 1–3 empresas ➔ Produção gradual).

### Marco 8: Folha de Pagamento & Autoatendimento Seguro no Portal do Cliente
- [ ] Ingestão segura de holerites, férias e informes de rendimentos com segregação física no GCS e controle estrito por empresa/CPF/LGPD.
- [ ] Disponibilização no Portal do Cliente e autoatendimento autenticado via Central de Atendimento IA.

---

## 11. Estado Atual & Guia de Homologação do Agente (Complemento Pós-Marco 3)

Os **Marcos 1, 2 e 3 estão concluídos, testados e publicados** em **Shadow Mode** (`DOMINIO_AUTONOMOUS_MUTATIONS=false`) e acesso **exclusivo `ADMIN`** em `/dominio-hub` — garantindo **zero impacto** no gestor de tarefas, cadastros ou atendimentos em produção.

### Passo a Passo Didático de Homologação (Antes do Marco 4)
1. **Menu no SaaS (`ADMIN`):** Acesse **Administração → Hub Domínio** (`/dominio-hub`), clique em **Cadastrar Agente** (ex.: `JP01 Homologacao`) e guarde o UUID gerado (`DOMINIO_AGENT_ID`).
2. **Segredo HMAC:** Garanta que `DOMINIO_AGENT_HMAC_SECRET` esteja configurado no **Google Secret Manager** do Cloud Run e com o mesmo valor na máquina local (via Windows Credential Manager / DPAPI).
3. **Teste Controlado na Estação `JP01` (`192.168.0.51`):**
   - Em ambiente Python 64-bit com `pyodbc` + `httpx`, configure `JP_SAAS_BASE_URL`, `DOMINIO_AGENT_ID`, `DOMINIO_AGENT_HMAC_SECRET`, `SYBASE_HOST=192.168.0.3`, `SYBASE_UID=INTEGRA_SAAS` e `SYBASE_PWD`.
   - Execute 1 ciclo isolado: `python -m agent_dominio.windows_service --once`.
   - No `/dominio-hub`, clique em **Sync Cadastro** (`SYNC_CADASTRO`) e execute `--once` novamente para baixar `Q02_EMPRESAS_CADASTRO_REGIME` e validar os vínculos por CNPJ, divergências cadastrais e lotes recebidos.
4. **Implantação Contínua no Servidor `192.168.0.3` (`dmcontabil`):**
   - Após validar em `JP01`, copie `agent_dominio/` para `192.168.0.3`, replique a credencial DPAPI na conta do serviço e execute continuamente (`python -m agent_dominio.windows_service --interval 60`) via Windows Service ou Tarefa Agendada (`BELOW_NORMAL`), mantendo `ReadOnly=YES;` e `ISOLATION_LEVEL=0`.
   - Somente após validar números reais de auditoria, calibração e estabilidade do agente em operação interna contínua (Marcos 4–6) avançar para a entrega ao cliente (**Marcos 7 e 8**).

---

## 12. Ponto de Retomada da Homologação (Checkpoints & Pendências)

### O que já foi concluído na homologação (`JP01`)
- **Ambiente `JP01` (`192.168.0.51`):** `pyodbc==5.5.0` e `httpx` configurados no Python 64-bit com driver `SQL Anywhere 17`; credencial DPAPI de `INTEGRA_SAAS` salva em `%LOCALAPPDATA%\JanioPontesSaaS\dominio_sybase_cred.xml` (`dominio_config.json` no mesmo diretório).
- **Segredo HMAC:** `DOMINIO_AGENT_HMAC_SECRET` configurado no Secret Manager (versão 2 limpa, sem `\r\n`), `deploy.ps1` atualizado com `DOMINIO_AUTONOMOUS_MUTATIONS=false`, e `.strip()` aplicado em `app/services/dominio/hmac_auth.py` e `agent_dominio/cloud_client.py`.
- **Conexão Sybase & `Q02`:** Corrigido `conn.timeout` (`HYC00`) em `agent_dominio/sybase_reader.py`; ajustados os campos de `Q02_EMPRESAS_CADASTRO_REGIME` e validado o ciclo `--once` em `JP01` (resultado inicial no `/dominio-hub`: `119` empresas vinculadas e `105` divergências cadastrais antes da normalização de regimes).
- **Decodificação de Regimes (`EFPARAMETRO_VIGENCIA` / `FOVIGENCIA_REGIME`):** Mapeamento confirmado no banco real (`1=LUCRO REAL`, `2 + SIMPLESN_MEI_PAR='S'=MEI`, `2=SIMPLES NACIONAL`, `5=LUCRO PRESUMIDO`, `8=PESSOA FISICA`, `9=ISENTO/IMUNE`), publicado no Cloud Run (`14/12/2026`) e **validado em `JP01` (`15/12/2026`)**: `--once` com `latencia_ms=288`, `1` comando executado, `3` lotes enviados — mantendo `119` empresas vinculadas e reduzindo as divergências cadastrais de `105` para **`18`** (divergências reais).
- **Auditoria de Segurança Sybase:** Confirmado que `INTEGRA_SAAS` possui `PUBLIC` e `_somenteconsulta` (38 tabelas com permissão de escrita no catálogo) e que o agente local já opera com `ReadOnly=YES;AutoStop=NO;`, `autocommit=True`, `ISOLATION_LEVEL = 0`, allowlist apenas `SELECT`, trava de horário comercial (`07:30–18:30`) e circuit breaker de latência.
- **Executor `SYNC_COMPETENCIA` (`Q03`–`Q07`) implementado & homologado (`15/12/2026`):**
  - Corrigidas as colunas reais de `bethadba` em `agent_dominio/queries_catalog.py` após introspecção direta em `SYS.SYSTABLE`/`SYS.SYSCOLUMN` (`DATA_ENTRADA`, `DATA_SAIDA`, `DATA_SERVICO`, `fomovtoserv.data`, `efmvspro.cfop_msp/cst_msp/VALOR_CONTABIL_MSP/bicms_msp`, `efprodutos.cncm_pdi`, `EFVIMPOSTOS_A_PAGAR.SALDO/PRINCIPAL/VENCTO`).
  - **Importante no ambiente local:** o `venv` do Google Drive não possui `pyodbc`; usar o Python global 64-bit (`C:\Users\jpontes\AppData\Local\Programs\Python\Python314\python.exe`, `pyodbc 5.5.0` + `httpx 0.28.1`).
  - **Execução real `11/2026` validada:** `176` lotes gerados e `100%` enviados (`ENVIADO`, `0` erros) com latência entre `145–226 ms`, `circuit_open: False` e `8` conexões ativas no Sybase.
  - **Auditoria Preventiva em *Shadow Mode* validada:** gerado achado real `LP_LR_CFOP_CST_INCOERENTE` (`CRITICO`, `R$ 279,65`) na competência `11/2026`.
- **Melhorias de Hub & Operação Contínua (`15/12/2026` — aguardando `deploy.ps1`):**
  - Adicionados `check_active_connections()` (`geconexoesativas`/`sa_conn_info()`), comando `PREVIA_SYNC_COMPETENCIA` (`Q03` sem gravação), painel **"Uso do Domínio (Sybase) & Prévias de Sync"**, seletor `?competencia=MM/AAAA`, endpoint `POST /api/v1/dominio/hub/auditoria/executar-lote` e identificação detalhada (`Empresa`, `codi_emp`, `CFOP`, `CST`, `NCM`, `qtd_docs`) nos achados do `/dominio-hub`.
  - Criado `scripts/dominio_service_setup.ps1` (`-Configure` com DPAPI + busca automática no Secret Manager, `-Run` e `-InstallTask`) e ampliado `flush_spooler(limit=100)` em `agent_dominio/sync_runner.py`.

### Próximos passos ao retomar
1. **Publicar últimas melhorias (`.\deploy.ps1`):** Executar `.\deploy.ps1` para publicar a identificação detalhada dos achados (`Empresa` + `CFOP/CST/NCM/qtd_docs`), `flush_spooler(limit=100)` e `scripts/dominio_service_setup.ps1`.
2. **Revisar achados de `11/2026` e as `18` divergências reais no `/dominio-hub?competencia=11/2026`:** Validar o achado `LP_LR_CFOP_CST_INCOERENTE` (`R$ 279,65`) e as divergências cadastrais com a equipe fiscal.
3. **Definir agendamento contínuo (Passo 2 / Marco 4):** Avaliar entre destravar o Agendador de Tarefas do Windows (`Schedule`) para rodar `dominio_service_setup.ps1 -InstallTask` ou criar endpoint `/api/v1/dominio/monitor/agendar-sync-noturno` acionado pelo **Google Cloud Scheduler** às `02:00` BRT com o agente em escuta contínua (`--interval 60`, prioridade `BELOW_NORMAL`), migrando em seguida para `192.168.0.3` (`dmcontabil`).
4. **Hardening final no Sybase (`sybase_hardening_integra_saas.sql`) — *Opcional / Não bloqueador*:** Caso haja acesso ao `DBA` interno do Sybase em manutenção futura, executar `docs/planejamento/sybase_hardening_integra_saas.sql` (`REVOKE ROLE _somenteconsulta FROM INTEGRA_SAAS` + 13 `GRANT SELECT`).
