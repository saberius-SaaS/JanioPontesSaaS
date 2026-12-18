# Especificação Técnica: Protocolo do Agente & Catálogo `query_id` (`v1`)

> **Status:** Especificação de Marco 0 Validada contra `192.168.0.3:2638` (`11/12/2026`)  
> **Documento Pai:** [`planejamento-integracao-dominio.md`](planejamento-integracao-dominio.md)  
> **Dicionário Base:** [`dominio-schema-contrato.md`](dominio-schema-contrato.md)

---

## 1. Arquitetura de Segurança Zero Trust (Agente ⇄ Cloud Run)

O agente local atua exclusivamente em modo **Outbound-Only HTTPS (TLS 1.3)** para o endpoint `https://app.janiopontes.com.br/api/v1/dominio/*`. O SaaS **nunca** abre conexão para a rede do escritório e **nunca** envia strings SQL dinâmicas — apenas solicita `query_id` versionados da allowlist compilada no agente.

### 1.1 Assinatura HMAC-SHA256 + Proteção Anti-Replay
Toda requisição HTTP do agente deve incluir os headers:

| Header | Regra / Formato |
| :--- | :--- |
| `X-Dominio-Agent-Id` | UUID do agente cadastrado em `dominio_agentes` |
| `X-Dominio-Timestamp` | Epoch UTC em segundos (`abs(now - ts) <= 300s`) |
| `X-Dominio-Nonce` | UUID v4 único por requisição (bloqueado se reutilizado dentro de 300s) |
| `X-Dominio-Signature` | Hexadecimal de `HMAC-SHA256(secret, "{METHOD}\n{PATH}\n{TS}\n{NONCE}\n{SHA256_HEX(BODY)}")` |

* **Validação no FastAPI:** Comparação em tempo constante (`hmac.compare_digest`) antes de abrir sessão pesada no PostgreSQL.
* **Armazenamento de Chaves:**
  * **Nuvem (GCP):** `DOMINIO_AGENT_HMAC_SECRET` no **Google Secret Manager** (`--set-secrets` no `deploy.ps1`).
  * **Local (Windows):** Cifrada via **Windows DPAPI** + **Windows Credential Manager** (`JanioPontesSaaS:Dominio:AgentHMAC`), nunca em arquivos versionados no Git.

### 1.2 Transporte, Compressão e Idempotência
* **Formato:** `NDJSON` ou `JSON` comprimido com `gzip` (`Content-Encoding: gzip`).
* **Limites de Chunk (Proteção de Memória Cloud Run `1Gi`):** `<= 2 MB` comprimido e `<= 1.000` registros por POST.
* **Idempotência Estrita:** Todo lote carrega `batch_uuid` (UUID determinístico ou gerado no spooler SQLite WAL) + `particao_hash`. Duplicatas retornam `200 OK` (`idempotent_replay=true`) sem reprocessamento.

---

## 2. Contrato de Endpoints (`/api/v1/dominio/*`)

| Método & Rota | Responsabilidade | Resposta |
| :--- | :--- | :--- |
| `POST /api/v1/dominio/heartbeat` | Envia saúde do agente (`status_sybase`, `latencia_ms`, `ultimo_seq_audados`, `fila_spooler`) | `200 OK` com lista de comandos permitidos pendentes (`SYNC_CADASTRO`, `SYNC_COMPETENCIA`, `RECONCILIAR_PARTICAO`, `DIAGNOSTICO_SAUDE`) |
| `POST /api/v1/dominio/ingest` | Recebe lote tipado (`batch_uuid`, `query_id`, `competencia`, `particao_hash`, `records[]`) e grava na fila/staging PostgreSQL (`SKIP LOCKED`) | `202 Accepted` (`batch_uuid`, `accepted_count`) |
| `POST /api/v1/dominio/commands/{id}/ack` | Confirma conclusão ou erro controlado de comando recebido no heartbeat | `200 OK` |

---

## 3. Catálogo Oficial Allowlist `query_id` (`v1`) — Validado no SQL Anywhere 17

Todas as consultas rodam com `SET TEMPORARY OPTION ISOLATION_LEVEL = 0` (`READ UNCOMMITTED`), `QUERY_TIMEOUT = 15s` e seleção explícita de colunas (zero `SELECT *`, zero PII nominal de folha). Benchmarks reais medidos em `11/12/2026`:

| `query_id` | Origem (`bethadba`) | Escopo & Parâmetros | Latência Real Medida | Regra Crítica de Performance |
| :--- | :--- | :--- | :---: | :--- |
| **`Q01_CDC_AUDADOS_DELTAS`** | `audados` | `WHERE sequencial > :ultimo_seq AND table_id IN (1000,2175,2047,2049,2056,2058,2070,3021,2010,2003)` (`TOP 500`) | `157 ms` | Usa PK indexada `[sequencial]`; aplicar *Settle Window* (10–15 min) antes de auditoria crítica. |
| **`Q02_EMPRESAS_CADASTRO_REGIME`** | `geempre` + `EFPARAMETRO_VIGENCIA` + `FOVIGENCIA_REGIME` | `stat_emp IN ('A','M')` (264 empresas ativas/especiais) | `112 ms` | Sincroniza status, CNPJ, módulos ativos (`uefi`, `ucta`, `ufol`) e regime vigente. |
| **`Q03_SINAIS_COMPETENCIA`** | `efentradas`, `efsaidas`, `efservicos`, `fomovtoserv` | Contagens por `codi_emp` na `:competencia` | `495 ms` | Identifica rapidamente quais empresas tiveram movimento fiscal/folha no mês (ex.: 25 em Nov/2026) para direcionar `Q04`. |
| **`Q04_FISCAL_RESUMO_TRIBUTARIO`** | `efmvspro`+`efsaidas`+`efprodutos` (e espelhos `efmvepro`/`efservicos`) | Agregado por `(codi_emp, cfop, cst, cst_pis_cofins, ncm, aliq)` com `m.codi_emp = :codi_emp` e `:ini..:fim` | `17.633 ms` *(global sem filtro de empresa)* | **Obrigatório filtrar `codi_emp = :codi_emp`** para usar `IDX_EFMVSPRO_DATA_MSP[codi_emp, data_msp]`, mantendo execução sub-segundo por empresa. |
| **`Q05_APURACOES_GUIAS`** | `EFVIMPOSTOS_A_PAGAR`, `EFVDARF_IRRF`, `FOVGUIAINSS`, `efsdoimp_simples_nacional` | Saldos devedores, vencimentos e códigos de receita por `:competencia` | `3.716 ms` *(global)* | Filtrar `CODI_EMP = :codi_emp` quando acionado por delta CDC. |
| **`Q06_CONTABIL_SALDOS_MES`** | `ctcontas` + `ctlancto` | Soma de débitos/créditos por conta analítica ativa (`tipo_cta='A'`, `SITUACAO_CTA='A'`) | `846 ms` | Agrega 3,88M de lançamentos diretamente no Sybase em ~17–30 linhas úteis por empresa/mês. |
| **`Q07_FOLHA_AGREGADA_MES`** | `fomovtoserv` + `FOESOCIAL_CONTROLE_PERIODOS` | Indicadores agregados (`SIMULACAO=0`, sem CPF/nome/salário individual) | `437 ms` | Alimenta cálculo do **Fator R**, conferência de encargos e sinais de DP. |
| **`Q08_CHECK_PARTICAO_HASH`** | `efentradas`, `efsaidas`, `efservicos`, `ctlancto` | `COUNT(*)`, `SUM(valor)`, `MAX(pk)` por `codi_emp` + `:competencia` | `448 ms` | Reconciliação periódica para detectar exclusões/reimportações em lote. |
| **`Q13_FISCAL_PRODUTOS_ST`** | `efmvspro`+`efsaidas`+`efprodutos` e `efmvepro`+`efprodutos` | Movimentação agregada por produto (`codi_pdi`, `ncm`, `cfop`, `cst`) por `codi_emp` + `:competencia` | Sub-segundo por empresa | Base da auditoria Entrada × Saída de ICMS-ST; carga inicial de 6 meses via comando `CARGA_ENTRADA_ST_6M` (`Q13B_FISCAL_ENTRADAS_PRODUTOS_ST`). |

---

## 4. Topologia de Hospedagem do Windows Service (Decisão Confirmada)

* **Host Definitivo de Produção (Confirmado em 11/12/2026):** Servidor **`192.168.0.3` (`dmcontabil`)** — operação contínua como Windows Service na mesma máquina do banco `contabil`, garantindo disponibilidade contínua e latência mínima (com prioridade de processo `BELOW_NORMAL`, runtime isolado sem alterar dependências do ERP, cargas pesadas fora do pico e replicação da configuração DPAPI/Credential Manager no usuário do serviço em `192.168.0.3` no Marco 1).
* **Estação de Homologação (`JP01`, `192.168.0.51`, Windows 10 Pro):** Validada com drivers ODBC `SQL Anywhere 17` 32/64-bit e acesso TCP `192.168.0.3:2638` para testes e desenvolvimento local do Marco 1.
