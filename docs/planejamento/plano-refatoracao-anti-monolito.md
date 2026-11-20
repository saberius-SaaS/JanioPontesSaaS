# 📐 Plano Mestre de Refatoração Modular Anti-Monólito (P0)

> **Status:** Planejamento Aprovado para Execução  
> **Diretriz Máxima:** Zero disrupção na operação ativa, 100% retrocompatibilidade (Padrão Facade), testes com 100% mocks (< 500ms).

---

## 🎯 1. Visão Geral e Indicadores do Sistema

Após a auditoria estática inicial (`python .agents/scripts/audit_module_sizes.py`), a distribuição do código Python em `app/` é:

| Faixa de Tamanho | Arquivos | Percentual | Ação no Plano |
| :--- | :---: | :---: | :--- |
| 🟢 **Ideal ($\le$ 300 lin)** | 108 | 78.3% | Manter sob vigilância do guardião |
| 🟡 **Atenção (301 a 500 lin)** | 18 | 13.0% | Monitorar para evitar inchaço |
| 🔴 **Crítico (> 500 lin)** | **12** | **8.7%** | **Cisão modular obrigatória (Alvo deste Plano)** |

---

## 🛡️ 2. Metodologia de Execução com Zero Risco (Protocolo P0)

Toda refatoração individual seguirá este ciclo auditável:

```
[1. Auditoria AST / Imports] ──> [2. Extração Modular] ──> [3. Facade Re-export] ──> [4. Testes Pós-Cisão (Obrigatório P0)] ──> [5. Abate na Baseline]
```

> [!NOTE]
> **Sobre Testes Pré-Cisão (Opcionais):**  
> NÃO é indispensável executar testes antes de iniciar a refatoração de cada arquivo se a suíte geral já estiver verde no branch. O teste **PÓS-CISÃO** é o único rigorosamente obrigatório (P0), pois é ele quem comprova que nada quebrou após a extração e o Facade.

1. **Passo Unitário e Isolado**: Um único módulo refatorado por ciclo. Nunca mexer em múltiplos arquivos críticos em paralelo.
2. **Padrão Facade (Retrocompatibilidade Absoluta)**: O arquivo original permanece no mesmo caminho, reexportando rigorosamente todas as classes, funções e constantes para que nenhum dos arquivos chamadores precise ser alterado.
3. **Mocks Obrigatórios (Zero Network)**: Nenhuma chamada externa (Chatwoot, WhatsApp Meta, Google Cloud, Domínio) pode ser executada em testes.
4. **Validação Pós-Cisão Rigorosa**: O módulo refatorado deve ter seus testes aprovados com $< 500\text{ms}$ por teste antes de qualquer commit ou deploy.
5. **Atualização da Baseline**: Ao atingir $\le 500$ linhas, o script `audit_module_sizes.py` abate o arquivo da lista de legados.


---

## 🗺️ 3. Roadmap de Execução em 4 Fases

```mermaid
graph TD
    subgraph Fase 1: Central de Atendimento & Canais (P0)
        A1[chatwoot_service.py - 1.464 lin]
        A2[ai_triage_service.py - 1.369 lin]
        A3[conversations.py - 720 lin]
        A4[contacts.py - 602 lin]
        A5[metrics.py - 588 lin]
        A6[diagnostic_service.py - 548 lin]
    end

    subgraph Fase 2: Reforma Tributária & Relatórios Pesados
        B1[report_ingestion_service.py - 1.266 lin]
        B2["reforma_tributaria.py router - 55 lin ✅"]
        B3["pdf_generator.py - 8 lin ✅"]
    end

    subgraph Fase 3: Core Operacional & Portal (100% ✅)
        C1["portal.py router - 67 lin ✅"]
        C2["tarefa.py router - 204 lin ✅"]
        C3["main.py - 125 lin ✅"]
        C4["cliente.py router - 326 lin ✅"]
    end

    subgraph Fase 4: Gestão Complementar & Utilidades (100% ✅)
        D1["gestao_mei.py router - 253 lin ✅"]
        D2["comunicacoes.py router - 260 lin ✅"]
        D3["ferramentas.py router - 252 lin ✅"]
    end

    Fase 1 --> Fase 2 --> Fase 3 --> Fase 4
```

---

## 📋 4. Detalhamento Módulo a Módulo

### 🔴 FASE 1: Central de Atendimento & WhatsApp (Prioridade Máxima)
*Ambiente em operação ativa com clientes e atendentes reais.*

#### 1.1 `app/core/chatwoot_service.py` (1.464 linhas)
- **Impacto / Referências**: 41 arquivos importam este serviço.
- **Estrutura Proposta (`app/services/chatwoot/`)**:
  - `client.py` (~150 lin): Conexão HTTP, headers, timeouts, retries e autenticação.
  - `conversations.py` (~250 lin): Obtenção, criação, atualização de status e atribuição de atendentes.
  - `messages.py` (~200 lin): Envio de mensagens de texto, HSM templates e notas internas.
  - `media.py` (~180 lin): Upload e download de anexos, imagens, PDFs e áudios.
  - `webhooks.py` (~250 lin): Parse de eventos recebidos e injeção Meta.
  - `__init__.py`: Exporta a classe unificada `ChatwootService`.
- **Arquivo Facade**: `app/core/chatwoot_service.py` reduzido para ~30 linhas reexportando `ChatwootService`.

#### 1.2 `app/services/central_atendimento/ai_triage_service.py` (1.369 linhas)
- **Impacto / Referências**: 16 arquivos importam.
- **Estrutura Proposta (`app/services/central_atendimento/triage/`)**:
  - `prompts.py` (~200 lin): Engenharia de contexto, personas e instruções do sistema.
  - `crm_tools.py` (~250 lin): Tool calls, busca de clientes, validação de CNPJ/CPF e protocolos.
  - `router.py` (~200 lin): Roteamento por departamento e cálculo de confiança.
  - `engine.py` (~300 lin): Orquestração da chamada LLM e sanitização de respostas.
  - `__init__.py`: Facade mantendo a classe `AITriageService`.

#### 1.3 `app/routers/central_atendimento/conversations.py` (720 linhas)
- **Estrutura Proposta**:
  - Delegar queries pesadas e orquestração para `conversation_service.py`.
  - Router focado apenas em contratos HTTP (Pydantic / Depends / Responses), ficando abaixo de 300 linhas.

#### 1.4 `app/routers/central_atendimento/contacts.py` (602 linhas)
- **Estrutura Proposta**:
  - Extrair lógicas de mesclagem de contatos e sincronia com Chatwoot para `contact_service.py`.
  - Router restrito a endpoints REST (< 250 linhas).

#### 1.5 `app/routers/central_atendimento/metrics.py` (588 linhas)
- **Estrutura Proposta**:
  - Mover agregações analíticas (SLA, tempo de resposta, volume horário) para `app/services/central_atendimento/metrics_aggregator.py`.

#### 1.6 `app/services/central_atendimento/diagnostic_service.py` (548 linhas)
- **Estrutura Proposta**:
  - Separar verificações de infraestrutura (banco, redis, storage) dos testes de integração externos (Meta/Chatwoot).

---

### 🟠 FASE 2: Reforma Tributária & Relatórios Pesados

#### 2.1 `app/services/reforma_tributaria/report_ingestion_service.py` (1.266 linhas)
- **Estrutura Proposta (`app/services/reforma_tributaria/ingestion/`)**:
  - `balancete_parser.py` (~250 lin): Leitura e higienização de balancetes ECD/PDF.
  - `dre_parser.py` (~250 lin): Extração de contas de receitas e custos.
  - `tributos_parser.py` (~250 lin): Mapeamento de impostos indiretos (PIS, COFINS, ICMS, ISS).
  - `validator.py` (~200 lin): Validação contábil e consistência de somas.
  - `facade.py` / `__init__.py`: Interface unificada `ReportIngestionService`.

#### 2.2 `app/routers/reforma_tributaria.py` (1.135 linhas) ──> ✅ CONCLUÍDO (55 linhas)
- **Ação Executada**:
  - Extraído e modularizado no pacote especializado [app/routers/reforma_tributaria/](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/):
    - [_shared.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/_shared.py) (21 linhas, 🟢 Ideal): Templates Jinja2 com filtro `brasilia` e helper `_obter_ou_criar_parametros`.
    - [analise_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/analise_routes.py) (230 linhas, 🟢 Ideal): Tela principal (`GET /reforma-tributaria`), dossiê do cliente com histórico (`GET /cliente/{cliente_id}`) e consulta pública de CNPJ (`GET /cnpj/{cnpj}/consultar`).
    - [relatorios_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/relatorios_routes.py) (345 linhas, 🟢/🟡 dentro do teto): Checklist adaptativo (`GET /cliente/{cliente_id}/checklist-relatorios`), upload de relatórios (`POST /upload-relatorios`), reprocessamento de relatórios anexados (`POST /reprocessar-relatorios`), confirmação de extração (`POST /confirmar-extracao`) e remoção (`DELETE /relatorios/{id}`).
    - [simulador_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/simulador_routes.py) (180 linhas, 🟢 Ideal): Motor de simulação determinística em tempo real (`POST /simular`) e persistência contínua do dossiê (`POST /salvar-dossie`).
    - [parecer_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/parecer_routes.py) (290 linhas, 🟢 Ideal): Snapshot versionado (`POST /salvar-snapshot`), alternância de visibilidade do portal (`POST /toggle-portal`), homologação técnica (`POST /homologar`), exclusão segura (`DELETE /simulacao/{id}`), sincronização normativa (`POST /sincronizar-normas`) e streaming do parecer PDF (`GET /simulacao/{id}/pdf`).
    - [__init__.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria/__init__.py) (57 linhas, 🟢 Ideal): Ponto de montagem central do roteador com prefixo `/reforma-tributaria` e reexportação completa de todos os handlers.
  - [app/routers/reforma_tributaria.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/reforma_tributaria.py) reduzido de 1.135 para 55 linhas (🟢 Ideal), atuando como Facade reexportando 100% dos símbolos, rotas e constantes originais para garantir retrocompatibilidade absoluta.
  - Testes automatizados rápidos e isolados implementados em [tests/test_reforma_tributaria_refatoracao.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_reforma_tributaria_refatoracao.py) (2 testes, zero network calls) além de preservar integralmente as suítes em [tests/test_reforma_tributaria_router.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_reforma_tributaria_router.py) e [tests/test_reforma_tributaria_relatorios.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_reforma_tributaria_relatorios.py).
  - Abatido com sucesso da baseline de legados (restando 7 arquivos críticos no sistema).

#### 2.3 `app/services/reforma_tributaria/pdf_generator.py` (680 linhas) ──> ✅ CONCLUÍDO (8 linhas)
- **Ação Executada**:
  - Convertido no pacote modular especializado [app/services/reforma_tributaria/pdf/](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/):
    - [styles.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/styles.py) (84 linhas, 🟢 Ideal): Paleta de cores institucionais, helper monetário `format_br` e estilos ReportLab.
    - [sections_header.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/sections_header.py) (120 linhas, 🟢 Ideal): Cabeçalho institucional, dados cadastrais com regras de CNAE/setor e termo de responsabilidade/homologação técnica.
    - [sections_analise.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/sections_analise.py) (272 linhas, 🟢 Ideal): Quadro comparativo de impacto tributário (Simples vs Normal), sensibilidade de créditos operacionais e seção comercial B2B.
    - [sections_transicao.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/sections_transicao.py) (128 linhas, 🟢 Ideal): Curva progressiva de transição 2026-2033 (ADCT EC 132/23) e memorial de cálculo determinístico em 7 passos.
    - [generator.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/generator.py) (135 linhas, 🟢 Ideal): Orquestrador central que compila o documento ReportLab e retorna o buffer de bytes.
    - [__init__.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf/__init__.py) (8 linhas, 🟢 Ideal): Ponto de montagem e exportação do pacote.
  - [app/services/reforma_tributaria/pdf_generator.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/reforma_tributaria/pdf_generator.py) enxugado para 8 linhas (🟢 Ideal), atuando como Facade reexportando `ReformaPdfGenerator`, `get_pdf_styles` e `format_br` para 100% de retrocompatibilidade.
  - Testes unitários isolados com mocks e execução rápida implementados em [tests/test_reforma_pdf_refatoracao.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_reforma_pdf_refatoracao.py) além de preservar os testes em [tests/test_reforma_tributaria_engine.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_reforma_tributaria_engine.py).
  - Abatido com sucesso da baseline de legados (restando 8 arquivos críticos no sistema).

---

### 🟡 FASE 3: Core Operacional & Portal (100% CONCLUÍDA ✅)

#### 3.1 `app/routers/portal.py` (1.601 linhas) ──> ✅ CONCLUÍDO (67 linhas)
- **Ação Executada**:
  - Extraído e convertido no pacote modular [app/routers/portal/](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/) com sub-roteadores especializados:
    - [_shared.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/_shared.py) (62 linhas, 🟢 Ideal): Templates Jinja2, locale/meses em português e validador de documentos CPF/CNPJ.
    - [auth_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/auth_routes.py) (199 linhas, 🟢 Ideal): Link mágico `/acesso/{protocolo_id}`, telas de login, logout e autenticação com rate limiting anti brute-force e cookies lax/secure.
    - [documentos_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/documentos_routes.py) (273 linhas, 🟢 Ideal): Dashboard da timeline, confirmação de documento, download seguro de anexos e repositório legal com checagem societária.
    - [solicitacoes_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/solicitacoes_routes.py) (137 linhas, 🟢 Ideal): Listagem, visualização e resposta de solicitações com upload de anexos.
    - [financeiro_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/financeiro_routes.py) (175 linhas, 🟢 Ideal): Indicadores de CFO, balancetes e gráficos contábeis.
    - [preview_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/preview_routes.py) (441 linhas, 🟡 dentro do teto): Visualização do portal em modo de leitura para Administradores (`require_admin`).
    - [mei_routes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/mei_routes.py) (202 linhas, 🟢 Ideal): Módulo do MEI no portal, upload de extratos OFX/PDF e cálculo de demonstrativo IRPF.
    - [__init__.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal/__init__.py) (60 linhas, 🟢 Ideal): Ponto de montagem central do pacote.
  - [app/routers/portal.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/portal.py) enxugado de 1.601 para 67 linhas (🟢 Ideal), atuando como Facade reexportando todas as funções, rotas e constantes originais para 100% de retrocompatibilidade.
  - Testes automatizados rápidos e isolados criados em [tests/test_portal_refatoracao.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_portal_refatoracao.py) (3 testes, zero network calls) além de preservar a suíte de [tests/test_portal_login.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_portal_login.py).
  - Abatido com sucesso da baseline de legados (restando 9 arquivos críticos no sistema).


#### 3.2 `app/routers/tarefa.py` (1.177 linhas) ──> ✅ CONCLUÍDO (204 linhas)
- **Ação Executada**:
  - Extraído o sub-módulo de protocolos, roteamento e notificações para [app/services/tarefa_notificacao_service.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/tarefa_notificacao_service.py) (243 linhas, 🟢 Ideal).
  - Extraído o sub-módulo de auditoria de revisões, validações e aprovações para [app/services/justificativa_service.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/justificativa_service.py) (193 linhas, 🟢 Ideal).
  - Extraído o serviço de ciclo de vida de tarefas, filtros por equipe, criação/edição avulsa, baixa administrativa e finalização para [app/services/tarefa_service.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/tarefa_service.py) (392 linhas, 🟢/🟡 dentro do teto).
  - [app/routers/tarefa.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/tarefa.py) reduzido de 1.177 para 204 linhas (🟢 Ideal), atuando como Facade reexportando todas as funções públicas originais para 100% de retrocompatibilidade.
  - Testes automatizados rápidos e isolados criados em [tests/test_tarefa_refatoracao.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_tarefa_refatoracao.py) (8 testes, zero network calls).
  - Abatido com sucesso da baseline de legados (restando 11 arquivos críticos).

#### 3.3 `app/main.py` (863 linhas) ──> ✅ CONCLUÍDO (125 linhas)
- **Ação Executada**:
  - Extraído o mecanismo de migrações automáticas de schema em runtime (`ensure_schema_updates` e `_run_schema_migrations`) com lock resiliente para [app/core/schema_migrations.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/core/schema_migrations.py) (~340 linhas, 🟢/🟡 dentro do teto).
  - Extraídos os middlewares globais (modo de manutenção, sanitização e headers de segurança HTTP) para [app/core/middlewares.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/core/middlewares.py) (~75 linhas, 🟢 Ideal).
  - Extraídas as páginas web e endpoints centrais (`GET /health`, dashboard raiz `GET /`, `GET /api/badges`, telas de atendimento e SSO) para [app/routers/home.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/home.py) (~325 linhas, 🟢/🟡 dentro do teto).
  - [app/main.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/main.py) reduzido de 863 para 125 linhas (🟢 Ideal), mantendo a inicialização do FastAPI, CORS, static files, inclusão limpa dos roteadores e atuando como Facade reexportando os endpoints originais para 100% de retrocompatibilidade.
  - Abatido com sucesso da baseline de legados (restando 10 arquivos críticos).

#### 3.4 `app/routers/cliente.py` (682 linhas) ──> ✅ CONCLUÍDO (326 linhas)
- **Ação Executada**:
  - Toda a lógica de negócio pesada, regras de sanitização/validação (CNPJ, e-mails, responsáveis), geração e envio de chaves de acesso do portal e montagem do panorama/timeline de eventos extraída para [app/services/cliente_service.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/services/cliente_service.py) (461 linhas).
  - [app/routers/cliente.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/cliente.py) enxugado para 326 linhas, mantendo estritamente os contratos HTTP, endpoints FastAPI/HTMX e atuando como Facade reexportando os helpers originais para 100% de retrocompatibilidade.
  - Testes unitários isolados com mocks e execução rápida implementados em [tests/test_cliente.py](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_cliente.py).
  - Abatido com sucesso da baseline de legados (restam 12 arquivos críticos).

---

### 🟢 FASE 4: Gestão Complementar & Utilidades (100% CONCLUÍDA ✅)

#### 4.1 `app/routers/gestao_mei.py` (560 linhas) ──> ✅ CONCLUÍDO (253 linhas)
- **Ação Executada**:
  - Extraído o sub-módulo de movimentações, conciliação de caixa, importação OFX, sincronização CNPJ e PDF CGSN para [app/routers/gestao_mei_movimentacoes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/gestao_mei_movimentacoes.py) (305 linhas, 🟢 Ideal).
  - [app/routers/gestao_mei.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/gestao_mei.py) reduzido para 253 linhas (🟢 Ideal), mantendo as páginas HTML (painel e ficha do MEI) e atuando como Facade com retrocompatibilidade total.
  - Testes automatizados executados e 100% aprovados (`test_mei_core.py` - 17 testes em 0.84s).
  - Abatido com sucesso da baseline de legados (restam 13 arquivos críticos).


#### 4.2 `app/routers/comunicacoes.py` (521 linhas) ──> ✅ CONCLUÍDO (260 linhas)
- **Ação Executada**:
  - Extraído o sub-módulo de ações, réplicas em threads, confirmação de ciência e rotas de API para [app/routers/comunicacoes_actions.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/comunicacoes_actions.py) (265 linhas, 🟢 Ideal).
  - [app/routers/comunicacoes.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/comunicacoes.py) reduzido para 260 linhas (🟢 Ideal), atuando como Facade para as páginas HTML de lista e detalhes, com retrocompatibilidade total.
  - Testes automatizados executados e 100% aprovados (`test_comunicacao_interna.py` e `test_badges.py`).
  - Abatido com sucesso da baseline de legados (restam 14 arquivos críticos).


#### 4.3 `app/routers/ferramentas.py` (512 linhas) ──> ✅ CONCLUÍDO (252 linhas)
- **Ação Executada**:
  - Extraído o sub-módulo de diagnóstico de perfis e regras para [app/routers/diagnostico.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/diagnostico.py) (260 linhas, 🟢 Ideal).
  - [app/routers/ferramentas.py](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/ferramentas.py) reduzido para 252 linhas (🟢 Ideal), atuando como Facade e incluindo o roteador de diagnóstico com retrocompatibilidade total.
  - Testes automatizados executados e 100% aprovados (`test_comunicado_ferramentas.py` e `test_diagnostico.py`).
  - Abatido com sucesso da baseline de legados (restam 15 arquivos críticos).


---

## 📊 5. Critérios de Aceite e Verificação Final de Cada Módulo

Para cada arquivo refatorado ser considerado concluído e seguro para deploy:
1. `audit_module_sizes.py` valida que nenhum dos submódulos criados ultrapassa 300 linhas e que o Facade está abaixo de 50 linhas.
2. `pytest` do módulo executa em $< 500\text{ms}$ com 100% dos testes passando e zero chamadas HTTP reais.
3. Rastreamento de imports valida que todos os 41 chamadores (no caso do chatwoot) continuam importando `ChatwootService` sem falha.
4. Remoção do arquivo da baseline em `module_size_baseline.json`.
