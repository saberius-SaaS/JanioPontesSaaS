# Planejamento Estratégico & Arquitetural: Integração Janio Pontes SaaS & Domínio Sistemas (Thomson Reuters)

> **Status:** Documento de Planejamento Arquitetural & Roadmap Executivo (Congelamento de Código Ativo - Fase de Planejamento)  
> **Data:** 14/11/2026 (Atualizado com Topologia Local e Módulo de Auditoria & Validação)  
> **Classificação:** Estratégia de Produto, Arquitetura de Sistemas, Auditoria Fiscal & Segurança (P0)  
> **Alvo:** Janio Pontes SaaS (FastAPI / PostgreSQL Cloud SQL / Cloud Run) ⇄ Servidor Local Domínio Sistemas (Windows Server / Sybase SQL Anywhere)  

---

## 1. Sumário Executivo & Premissas Confirmadas

O **Janio Pontes SaaS** é a plataforma nuclear de inteligência, CRM contábil, atendimento omnichannel (WhatsApp oficial com triagem IA) e portal do cliente da **Janio Pontes Contabilidade**. O **Domínio Sistemas (Thomson Reuters)** é o ERP contábil nuclear da operação, operando em **servidor local** com banco de dados relacional Sybase SQL Anywhere.

### Premissas e Diretrizes de Engenharia:
1. **Zero Desenvolvimento Antecipado:** Nenhum código ou migração de banco será desenvolvido antes da validação integral deste planejamento e da aprovação formal de cada etapa.
2. **Topologia Confirmada:** Instalação em **servidor local** (rede interna da contabilidade). A integração via ONVIO API permanece como canal complementar a ser confirmado e integrado oportunamente.
3. **Evolução Modular Sucessiva:** Cada entrega será executada sequencialmente via **Checklist Mestre**, garantindo estabilidade e zero impacto na operação ativa da Central de Atendimento e do SaaS.
4. **Foco Expandido em Auditoria e Validação:** Além da entrega operacional de guias e cadastros, a integração atuará fortemente como **motor de auditoria preventiva, coleta fiscal analítica e validação cruzada de declarações**, antecipando inconsistências antes da transmissão ao Fisco.

---

## 2. Pilares de Excelência (Elegância, Disponibilidade e Segurança)

| Pilar | Diretriz Técnica e Operacional |
| :--- | :--- |
| **Elegância (UI/UX)** | • Painel "Hub Domínio & Auditoria" perfeitamente harmonizado com o Tailwind moderno do SaaS.<br>• Telas intuitivas com dashboards de conformidade fiscal, alertas visuais graduados (*Crítico, Alerta, Informativo*) e filtros rápidos por cliente/período.<br>• Zero diálogos nativos do navegador: todas as confirmações e avisos utilizam modais assíncronos (`await showConfirm`) e notificações toast fluidas (`showToast`).<br>• Relatórios de auditoria e divergências exportáveis em PDF executivo para apresentação e orientação ao cliente. |
| **Disponibilidade & Resiliência** | • **Desacoplamento Assíncrono Total:** O SaaS em nuvem (GCP Cloud Run) opera 24/7 de forma independente da disponibilidade da rede física ou do servidor local do escritório.<br>• Comunicação baseada em mensageria, eventos e filas resilientes (*Cloud Tasks* e *Background Jobs*).<br>• Tolerância a quedas de link de internet no escritório com armazenamento local seguro em buffer (*Spooler*) e sincronização retroativa automática com *Exponential Backoff*. |
| **Segurança & LGPD (P0)** | • **Conexão Outbound-Only:** O agente de integração local comunica-se exclusivamente com a nuvem na direção de saída (porta 443 HTTPS/WSS). Zero portas abertas no firewall do escritório e zero necessidade de IP fixo/VPN.<br>• **Acesso Estritamente Read-Only no Domínio:** Usuário do banco local Sybase configurado unicamente com permissão `SELECT` em tabelas e visões autorizadas. Proibição absoluta de comandos `INSERT`, `UPDATE` ou `DELETE` diretamente no banco do ERP.<br>• **Criptografia e RLS:** Tráfego TLS 1.3 ponta a ponta, dados armazenados protegidos pelo *Row-Level Security* (RLS) no PostgreSQL e credenciais salvas no Google Secret Manager. |

---

## 3. Matriz de Riscos Operacionais, Mitigações Técnicas & Blindagem em Produção Ativa (P0)

Como a **Central de Atendimento e o gerenciador de tarefas já estão em plena operação com clientes e colaboradores reais**, esta integração é classificada como **operação de nível crítico (P0)**. A estabilidade, a integridade dos dados e o silêncio operacional dos canais ativos são prioridades absolutas.

### 3.1 Mapeamento de Riscos Reais e Mecanismos de Blindagem

| # | Risco Operacional Real | Impacto Potencial | Mecanismo Técnico de Blindagem (P0) |
| :---: | :--- | :--- | :--- |
| **R1** | **Concorrência e Locks no Sybase do Domínio** | Consultas pesadas na escrita fiscal concorrendo com os operadores locais durante o fechamento de folhas ou apuração de tributos, causando lentidão no ERP do escritório. | • Consultas locais executadas com isolamento estrito **`READ UNCOMMITTED` / Snapshot Isolation** (zero bloqueio de linhas/tabelas).<br>• Cargas analíticas pesadas (itens de notas) agendadas para janelas de baixo uso (almoço ou após 18h).<br>• Leitura estritamente incremental baseada em data de alteração/timestamp (lê apenas deltas novos). |
| **R2** | **Disparos Indesejados no WhatsApp de Clientes Reais** | O conector capturar guias históricas ou com falsos positivos e disparar mensagens automáticas pelo WhatsApp oficial (`+553433186219`), gerando ruído e risco de bloqueio da Meta. | • **Feature Flag de Silêncio:** O canal de envio WhatsApp nasce desativado por padrão.<br>• **Modo Shadow / Dry-Run Obrigatório:** O sistema processa, armazena e gera protocolos internos sem despachar nenhuma mensagem real.<br>• **Aprovação Manual Prévia:** O primeiro lote de guias reais exige acionamento assistido com `await showConfirm()`. |
| **R3** | **Baixa Indevida de Tarefas (Falso Concluído)** | Associação incorreta de uma guia a uma empresa homônima ou obrigação divergente, avançando a tarefa para `ENTREGUE` sem que o tributo real tenha sido recolhido. | • Validação por **Tripla Chave Estrita**: Código Empresa (`codi_emp`) + Código da Obrigação (`obrigacao_id`) + Competência exata (`mes_ano`).<br>• Em qualquer divergência de valor, código da receita ou competência, a tarefa **não é baixada** e é gerado um alerta de conferência humana. |
| **R4** | **Envio Cruzado ou Exposição de Dados Sensíveis (LGPD)** | Envio de holerite ou dados fiscais para o cliente/colaborador errado ou vazamento de dados em trânsito. | • Tráfego criptografado com TLS 1.3 ponta a ponta e token rotativo de serviço.<br>• Segregação física de pastas no Cloud Storage (`janio-pontes-saas-docs-us/tenants/{id}/clientes/{id}`).<br>• Validação cruzada obrigatória de CNPJ/CPF antes de disponibilizar qualquer documento no Portal ou WhatsApp. |
| **R5** | **Instabilidade por Queda de Internet no Servidor Local** | Queda do link de internet do escritório ou reinicialização do Windows Server durante a sincronização de lotes. | • **Controle Estrito de Idempotência:** Cada pacote recebe um UUID Hash único. Se o agente reenviar o pacote após reconectar, o SaaS descarta duplicidades.<br>• **Spooler Local:** O agente grava os eventos em arquivo local de contingência até a confirmação de entrega (*ACK*) pelo SaaS. |
| **R6** | **Poluição da Fila Diária dos Colaboradores** | Sincronização cadastral gerar centenas de tarefas desnecessárias para empresas inativas, suspensas ou baixadas. | • Filtro estrito: apenas empresas com status `ATIVO` no Domínio são sincronizadas.<br>• Geração de grade de tarefas baseada estritamente no regime tributário confirmado. |

---

### 3.2 O Protocolo de Implantação Segura: "Piloto Silencioso" (*Shadow Mode*)

Nenhuma funcionalidade de entrega externa ou auto-baixa entra em produção de forma súbita. A engenharia segue obrigatoriamente as 4 etapas de transição segura:

```mermaid
flowchart LR
    E1["Etapa 1: Modo Silencioso<br>(Coleta & Auditoria Interna)"]
    E2["Etapa 2: Shadow Mode<br>(Conferência Lado a Lado)"]
    E3["Etapa 3: Piloto Restrito<br>(1 a 3 Empresas Controladas)"]
    E4["Etapa 4: Produção Geral<br>(Virada Gradual com Monitoramento)"]

    E1 -->|Validação 100% de Leitura| E2
    E2 -->|Taxa de Acerto = 100%| E3
    E3 -->|Homologação pela Liderança| E4
```

1. **Etapa 1 — Modo Silencioso (*Dry-Run*):** O agente coleta dados, o SaaS processa a auditoria fiscal e cataloga as guias no banco de dados, mas **nenhuma mensagem externa é disparada e nenhuma tarefa ativa é alterada**.
2. **Etapa 2 — Conferência Lado a Lado (*Shadow Mode*):** Durante 1 ciclo mensal completo, a liderança compara os relatórios do SaaS contra o fechamento manual realizado pelos analistas, validando precisão de centavos e integridade de datas.
3. **Etapa 3 — Piloto Restrito Homologado:** Ativação da auto-baixa e disparos apenas para 1 a 3 empresas selecionadas da própria contabilidade.
4. **Etapa 4 — Virada Gradual para Toda a Carteira:** Expansão progressiva por departamento (Fiscal ➔ DP ➔ Contábil), com monitoramento em tempo real no painel de SLAs.

---

## 4. Topologia Arquitetural Híbrida (Nuvem ⇄ Servidor Local)

```mermaid
flowchart TD
    subgraph Nuvem_GCP["Janio Pontes SaaS (Google Cloud Platform)"]
        API_GW["API Gateway / Endpoints /api/v1/dominio/*"]
        SRV_APP["Cloud Run: FastAPI Backend"]
        SRV_DB[("Cloud SQL: PostgreSQL (RLS Ativo)")]
        SRV_STORAGE["Cloud Storage: janio-pontes-saas-docs-us"]
        SRV_TASKS["Cloud Tasks / Worker Queue"]
        ENG_AUDIT["Motor de Auditoria & Validação Cruzada"]
    end

    subgraph Canal_Seguro["Camada de Transporte Criptografada"]
        TLS["Túnel Outbound HTTPS / WSS Seguro (TLS 1.3 / mTLS)"]
        AUTH["Autenticação por Chave de Serviço Rotativa + JWT"]
    end

    subgraph Servidor_Local["Servidor Local do Escritório (Windows Server)"]
        AGENT["Janio Pontes Sync Agent (Windows Service)"]
        DB_SYBASE[("Sybase SQL Anywhere 17 (Banco Domínio)")]
        LOCAL_SPOOL["Spooler / Buffer Local de Contingência"]
        WATCHER["Spooler Watcher (PDFs de Guias e Relatórios)"]
    end

    AGENT -->|Lê dados via ODBC / SQL Read-Only| DB_SYBASE
    AGENT -->|Monitora pastas de relatórios/guias| WATCHER
    AGENT -->|Armazena em fila local se sem internet| LOCAL_SPOOL
    LOCAL_SPOOL --> AGENT
    AGENT -->|Conexão Ativa Outbound 443| TLS
    TLS --> AUTH --> API_GW
    API_GW --> SRV_APP
    SRV_APP <--> SRV_DB
    SRV_APP --> SRV_STORAGE
    SRV_APP --> SRV_TASKS
    SRV_APP <--> ENG_AUDIT
```

---

## 5. Casos de Uso Estratégicos & Ganhos de Produção

### 🔍 Módulo A: Auditoria, Coleta Fiscal Analítica & Validação Cruzada (NOVO)

Este módulo posiciona o Janio Pontes SaaS como um verdadeiro **Auditor Fiscal e Tributário Inteligente**, prevenindo autuações e identificando oportunidades antes que qualquer obrigação seja enviada.

#### A.1 Coleta Contínua de Dados da Escrita Fiscal
- **Como funciona:** O agente local extrai periodicamente os dados brutos e analíticos da escrita fiscal do Domínio:
  - Documentos de entrada e saída (NF-e, NFC-e, NFS-e, CT-e, Cupons).
  - Detalhamento de itens de notas fiscais: CFOPs, CSTs/CSOSNs, NCMs, bases de cálculo, alíquotas e valores de ICMS, ICMS-ST, IPI, PIS e COFINS.
  - Registro de apuração de ISS por tomador/prestador e retenções federais na fonte (IRRF, CSRF, PCC).
- **Ganhos:**
  - Base analítica centralizada no SaaS para gerar painéis executivos de faturamento e composição de receitas.
  - Alimentação automática dos simuladores da **Reforma Tributária** já existentes no SaaS com dados reais e atualizados sem necessidade de upload manual de balancetes em PDF.

#### A.2 Auditoria de Inconformidades Fiscais & Recuperação Tributária
- **Validação de Produtos Monofásicos e ST no Simples Nacional:** Identificação automática de itens tributados como monofásicos (PIS/COFINS) ou substituídos (ICMS) escriturados incorretamente como tributação normal, evitando que o cliente pague imposto em duplicidade no PGDAS.
- **Auditoria de NCMs e Alíquotas Inconsistentes:** Cruzamento de NCM x Alíquotas com as regras vigentes da legislação estadual e federal.
- **Detecção de Notas Inidôneas ou Canceladas:** Confronto de notas escrituradas no Domínio com o repositório da SEFAZ para evitar créditos indevidos de ICMS/IPI.

#### A.3 Validação Cruzada de Declarações Acessórias (Pré-Envio)
- **SPED Fiscal (EFD ICMS/IPI) ⇄ Apuração Interna:** Validação prévia de saldos devedores/credores, estornos de crédito, notas fiscais com divergência de escrituração e consistência com a DAPI/GIA estadual.
- **SPED Contribuições ⇄ EFD-Reinf ⇄ DCTFWeb:** Conferência automática da base de cálculo de PIS/COFINS e das retenções sobre notas de serviço tomadas/prestadas, eliminando diferenças que geram pendências na malha fina da Receita Federal.
- **eSocial / Folha ⇄ DCTFWeb Previdenciária ⇄ FGTS Digital:** Cruzamento analítico do total de proventos, INSS patronal, INSS segurados e bases de FGTS apuradas no módulo Folha contra os débitos confessados na DCTFWeb e guias emitidas.
- **PGDAS-D ⇄ Faturamento Real ⇄ Extratos Bancários:** Verificação da coerência entre o faturamento declarado no Simples Nacional, os documentos fiscais emitidos e o fluxo financeiro.

#### A.4 Auditoria Cruzada Fiscal ⇄ Contábil
- **Receita Bruta Fiscal vs. DRE Contábil:** Identificação de divergências de competência entre a escrituração fiscal e o reconhecimento de receitas na contabilidade.
- **Conferência de Provisões e Impostos a Recolher:** Validação de se os saldos do razão contábil das contas de "Impostos a Recolher" (IRPJ, CSLL, PIS, COFINS, Simples, ICMS, ISS) batem centavo a centavo com as guias apuradas na escrita fiscal.

---

### 📦 Módulo B: Sincronização Cadastral Unificada (Single Source of Truth)
- **Vínculo `cliente_id` ⇄ `codi_emp`:** Associação definitiva de cada empresa no SaaS ao seu código respectivo no Domínio.
- **Sincronização Contínua:** Ingestão de razão social, CNPJ, regime tributário (Simples, Presumido, Real, MEI), CNAEs, inscrições, quadro societário (QSA) e contatos fiscais/administrativos.
- **Impacto Direto na Central de Atendimento:** O atendente virtual de IA reconhece o cliente no WhatsApp de imediato pelo telefone e já sabe seu regime, faturamento e responsável legal.

---

### 🚀 Módulo C: Hub de Distribuição Proativa de Guias e Tributos
- **Captura e Catalogação de Guias:** O watcher do agente intercepta guias geradas no Domínio (DAS, DCTFWeb, FGTS Digital, ICMS, ISS, Parcelamentos).
- **Extração Inteligente de Metadados:** Competência, Vencimento, Código da Receita, Linha Digitável, Código PIX Copia e Cola e Valor.
- **Distribuição Omnichannel Elegante:**
  - Envio automático no WhatsApp do cliente com texto acolhedor, PDF em anexo e botão facilitado de PIX.
  - Publicação automática na área financeira do Portal do Cliente.
  - Baixa automática da obrigação no checklist de tarefas do escritório.

---

### 👥 Módulo D: Folha de Pagamento & Autoatendimento
- Ingestão organizada de recibos de pagamento (holerites), avisos de férias, recibos de 13º e informes de rendimentos.
- Disponibilização no Portal do Cliente com divisão por empresa e funcionário (CPF/Matrícula).
- Possibilidade de envio seguro de holerites para os colaboradores autorizados via canal oficial da contabilidade.

---

### 📊 Módulo E: Conciliação Bancária & Lançamentos Contábeis
- Pré-classificação contábil com IA no SaaS (com base em extratos OFX e histórico do cliente).
- Geração de lotes prontos no **Layout Oficial de Importação Contábil do Domínio** (data, conta débito, conta crédito, valor, histórico padrão e documento).
- O profissional contábil apenas valida e importa o lote no Domínio, economizando dias de digitação.

---

### ⏱️ Módulo F: Integração Nuclear com o Gerenciador de Tarefas do SaaS

O gerenciador de tarefas do SaaS (**`DB_TAREFAS`**, **`DB_PROTOCOLOS`**, **`DB_HISTORICO`**) já se encontra em plena operação diária no escritório, controlando a esteira operacional por competência (`mes_ano`), departamento (*CONTABIL, FISCAL, PESSOAL, SOCIETARIO*) e ações (*ENVIAR, ARQUIVAR, AUDITAR, COMUNICAR*).

A integração com o Domínio conecta-se diretamente a essa esteira em **4 Pontes Estratégicas**, sem alterar a rotina já assimilada pela equipe:

```mermaid
flowchart TD
    subgraph Dominio_Local["ERP Domínio Sistemas (Local)"]
        D_ROT["Conclusão de Rotina (DAS, DCTFWeb, Folha Fechada)"]
        D_CAD["Alteração Cadastral / Mudança de Regime Tributário"]
    end

    subgraph SaaS_Engine["Janio Pontes SaaS: Motor de Tarefas"]
        P1["Ponte 1: Calibração da Grade de Obrigações"]
        P2["Ponte 2: Auto-Baixa da Tarefa (status: ENTREGUE)"]
        P3["Ponte 3: Despacho Omnichannel (Protocolo + WPP + Portal)"]
        P4["Ponte 4: Injeção de Tarefas de Auditoria (acao: AUDITAR)"]
    end

    subgraph SaaS_Fila["Fila Operacional & Protocolos"]
        T_FILA["DB_TAREFAS: Fila do Analista Responsável"]
        T_PROT["DB_PROTOCOLOS: Protocolo Oficial Gerado"]
        T_HIST["DB_HISTORICO: Arquivo Permanente"]
    end

    D_CAD --> P1 --> T_FILA
    D_ROT --> P2 --> T_FILA
    P2 --> T_PROT --> T_HIST
    T_PROT --> P3
    D_ROT -.->|Inconsistência Detectada| P4 --> T_FILA
```

#### F.1 Ponte 1 — Calibração Automática da Fila de Trabalho (Geração Sem Falhas)
- O motor de tarefas do SaaS consulta o regime tributário ativo da empresa no Domínio (Simples Nacional, Presumido, Real, MEI).
- Se uma empresa migra de regime no Domínio, o SaaS recalibra automaticamente o catálogo de obrigações daquele cliente para as próximas competências (adicionando ou suspendendo tarefas como EFD-Contribuições, DCTF e SPED Fiscal), eliminando esquecimentos humanos na geração da grade mensal.

#### F.2 Ponte 2 — Baixa e Conclusão Automática da Tarefa (Auto-Resolve)
- O analista apura o imposto ou encerra a folha dentro do Domínio.
- O conector local detecta o evento de fechamento e localiza a tarefa correspondente no SaaS cruzando:
  $$\text{Código Empresa (codi\_emp)} + \text{Competência (mes\_ano)} + \text{Código Obrigação (obrigacao\_id)}$$
- O SaaS aciona a rotina nativa `registrar_protocolo()`, vincula o arquivo capturado, preenche o número de protocolo oficial e avança o status da tarefa para **`ENTREGUE`**, arquivando em `historico_tarefas`.
- **Resultado:** Eliminação de 100% da digitação dupla e do checklist manual de conclusão de tarefas.

#### F.3 Ponte 3 — Despacho Omnichannel Automático para Ação `ENVIAR`
- Para tarefas com ação **`ENVIAR`** (guias de tributos, holerites e relatórios externos):
  - A geração do protocolo dispara o upload seguro para o Cloud Storage (`janio-pontes-saas-docs-us`).
  - O sistema envia a notificação no WhatsApp do cliente através da Central de Atendimento (com PDF, linha digitável e PIX Copia e Cola).
  - O documento é disponibilizado na aba financeira do Portal do Cliente.
  - O registro em `protocolos` recebe data/hora de entrega e confirmação de envio (`status_envio = "ENVIADO"`).

#### F.4 Ponte 4 — Injeção Proativa de Tarefas de Auditoria (`acao = "AUDITAR"`)
- Quando o motor de auditoria fiscal identificar qualquer inconformidade grave nos dados do Domínio (ex: produtos monofásicos escriturados incorretamente no PGDAS, NCM com alíquota divergente ou retenção não confessada na DCTFWeb):
  - O SaaS injeta automaticamente uma **nova Tarefa** na fila de trabalho:
    - **Departamento:** `FISCAL` ou `CONTABIL`
    - **Ação:** `AUDITAR`
    - **Nível de Prioridade:** `5` (Crítico)
    - **Notas de Validação:** Detalhamento exato da divergência encontrada pelo motor para correção antes do envio ao Fisco.
    - **Responsável:** O analista responsável pela carteira daquele cliente.

---

## 6. Checklist Mestre de Desenvolvimento Sucessivo

Este checklist norteia todo o ciclo de engenharia do projeto. Cada marco só é iniciado após a conclusão, homologação e aprovação formal do marco anterior, respeitando estritamente o **Protocolo de Shadow Mode**.

### Marco 0: Especificação Técnica do Agente Local & Banco Sybase
- [ ] Mapeamento das versões do Windows Server e do Sybase SQL Anywhere no servidor do escritório.
- [ ] Levantamento do dicionário de dados do Domínio (tabelas `bethadba.geempre`, `bethadba.efentradas`, `bethadba.efsaidas`, `bethadba.foempregados`, etc.).
- [ ] Criação do usuário de banco com privilégio estrito `SELECT` (Read-Only com isolamento Snapshot / `READ UNCOMMITTED`) e homologação de conexão ODBC local.
- [ ] Definição do protocolo de comunicação segura outbound do agente (HTTPS/WebSocket com mTLS ou token JWT rotativo).
- [ ] Especificação do formato de mensagens JSON/Protobuf entre o agente e o SaaS com controle de idempotência.

### Marco 1: Infraestrutura no SaaS & Mapeamento Cadastral e de Tarefas
- [ ] Criação das tabelas de integração no PostgreSQL do SaaS (`dominio_config`, `dominio_mapeamento_empresas`, `dominio_sync_log`).
- [ ] Mapeamento bidirecional entre o catálogo de `obrigacoes` do SaaS e os códigos de apuração do Domínio.
- [ ] Implementação do serviço de ingestão e autenticação do agente no backend FastAPI (`/api/v1/dominio/*`).
- [ ] Desenvolvimento do **Janio Pontes Sync Agent** (Windows Service) com inicialização automática, reconexão e health check.
- [ ] Validação do fluxo de sincronização cadastral (Domínio ➔ SaaS) e calibração automática da grade de tarefas por regime tributário (apenas empresas `ATIVAS`).
- [ ] Desenvolvimento da tela de configuração e status no SaaS: "Hub de Integração Domínio" (status do agente, latência e estatísticas).

### Marco 2: Motor de Auditoria e Coleta Fiscal Analítica + Tarefas "AUDITAR"
- [ ] Criação do pipeline de extração de documentos fiscais e itens de notas da escrita fiscal do Domínio.
- [ ] Implementação dos motores de auditoria no SaaS:
  - [ ] Regra 1: Monofásicos e ST no Simples Nacional (detecção de créditos e segregação incorreta).
  - [ ] Regra 2: Cruzamento de NCM x CST x Alíquotas aplicadas.
  - [ ] Regra 3: Validação de consistência do SPED Fiscal (EFD ICMS/IPI).
  - [ ] Regra 4: Validação cruzada EFD-Reinf ⇄ SPED Contribuições ⇄ DCTFWeb.
- [ ] **Gatilho de Abertura Automática de Tarefas:** Criação automática de tarefas com ação `AUDITAR` (nível 5) na fila do analista fiscal sempre que o motor detectar inconformidades pré-envio.
- [ ] Dashboard de Auditoria Fiscal no SaaS: exibição de apontamentos, inconsistências e valor potencial de economia/risco.
- [ ] Exportação do Relatório Executivo de Auditoria em PDF com a identidade visual da Janio Pontes Contabilidade.

### Marco 3: Pipeline de Guias & Tributos + Auto-Baixa com Protocolo de Shadow Mode
- [ ] Criação do watcher de arquivos no agente para captura de guias emitidas no Domínio.
- [ ] Parser inteligente de tributos (extração de valor, vencimento, código de barras e chave PIX).
- [ ] Upload seguro dos PDFs para o Google Cloud Storage (`janio-pontes-saas-docs-us`) com segregação estrita por tenant e cliente.
- [ ] **Integração com `app/routers/tarefa.py`:** Chamada do serviço `registrar_protocolo()` com validação por Tripla Chave (`codi_emp` + `obrigacao_id` + `mes_ano`).
- [ ] **Gate de Segurança (Dry-Run Obrigatório):** Teste de 1 ciclo completo em modo silencioso (conferência lado a lado sem disparos reais e sem alteração na fila ativa).
- [ ] Ativação do piloto restrito (1 a 3 empresas da própria contabilidade) para validação da entrega WhatsApp com PIX Copia e Cola e publicação no Portal do Cliente.
- [ ] Liberação gradual para a carteira de clientes após aprovação formal da liderança.

### Marco 4: Módulo de Folha de Pagamento & Autoatendimento + Tarefas DP
- [ ] Extração de holerites, recibos de férias e informes de rendimentos do módulo Folha.
- [ ] Auto-baixa das tarefas do Departamento Pessoal com anexo dos recibos e geração de protocolos.
- [ ] Indexação por empresa, competência e CPF/matrícula no Portal do Cliente com controle de visibilidade.
- [ ] Habilitação de autoatendimento na Central de Atendimento com IA para solicitações de holerites com autenticação cadastral segura.

### Marco 5: Exportador Contábil & Conciliação Inteligente + Tarefas Contábeis
- [ ] Implementação das regras de classificação prévia de extratos bancários (OFX) com IA no SaaS.
- [ ] Geração de arquivos no layout oficial de importação do Domínio Contábil.
- [ ] Módulo de validação pré-importação (conferência de contas de débito/crédito ativas no plano de contas do Domínio).
- [ ] Auditoria contábil cruzada: conciliação de faturamento fiscal vs. receita DRE contábil.
- [ ] Baixa automática de tarefas de conciliação e balancete contábil.

### Marco 6: Monitor de Prazos Globais, SLAs & Sincronização de Honorários
- [ ] Leitura periódica do status de rotinas concluídas no Domínio para atualização em tempo real do painel de SLAs da liderança.
- [ ] Sincronização com o módulo de Honorários (quando aplicável): sincronização de faturamentos e status financeiro no Portal do Cliente.
- [ ] Auditoria final de desempenho, testes automatizados e homologação global do sistema integrado.

---

## 7. Próxima Etapa Operacional

Como o código está congelado até sua autorização, a próxima ação recomendada é realizar o alinhamento técnico do **Marco 0** (verificação da infraestrutura do servidor local do escritório, versão do banco Sybase e permissões de rede).
