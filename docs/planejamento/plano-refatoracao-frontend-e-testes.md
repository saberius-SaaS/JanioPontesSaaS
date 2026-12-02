# 📐 Plano de Refatoração Modular: Frontend, Templates & Suítes de Testes

> **Status:** Em Andamento (Fases R1, R2, F1, F2, 4.2 e `painel_gestao.html` Concluídas)  
> **Diretriz Máxima:** Zero disrupção na operação ativa em produção, preservação total de namespaces e contratos, isolamento de testes (< 500ms).  
> **Última Atualização:** 2026-12-01

---

## 📋 Painel Rápido: O Que Ainda Falta Refatorar

### 🔴 Templates HTML (> 500 linhas) — Pendentes
| Arquivo | Linhas Atuais | Prioridade | Próxima Ação |
| :--- | :---: | :---: | :--- |
| `app/templates/base.html` | **980** | 🟡 Alta | Extrair modais globais (`showConfirm`, `showAlert`, `showToast`) para `_modals.html` e JS para `_scripts_base.js`. |
| `app/templates/comunicacoes/index.html` | **525** | 🟢 Opcional | JS já extraído (`index.js`); opcionalmente extrair partial de tabela/modal para ficar < 500 lin. |

### ⚪ Suítes de Testes (> 500 linhas) — Sob Demanda
| Arquivo | Linhas | Estratégia |
| :--- | :---: | :--- |
| `tests/test_reforma_tributaria_relatorios.py` | **931** | Separar checklist, upload/ingestão e geração de PDF. |
| `tests/test_ai_triage_service.py` | **862** | Separar por regra de triagem (keywords, roteamento, prioridade). |
| `tests/test_mei_core.py` | **625** | Separar por domínio (cálculo DAS, obrigações, alertas). |
| `tests/test_reforma_tributaria_router.py` | **513** | Separar rotas de simulação, snapshot e parâmetros. |
| `tests/test_reforma_tributaria_engine.py` | **506** | Separar cálculos de créditos, progressividade e enquadramento. |

### ✅ Já Concluídos
- **Reforma Tributária (`reforma_tributaria/index.html`)**: 3.181 → 123 lin + 7 partials + 9 JS.
- **Central de Atendimento (`chat.js` e `conversations.js`)**: modularizados no padrão Facade.
- **Testes da Central (`test_central_atendimento.py`)**: 1.490 → 6 arquivos em `tests/central/`.
- **Grupo 4.2 (Prioridade Média — 6/6)**: `tarefas.html`, `portal/analise_financeira.html`, `clientes.html`, `comunicacoes/detalhe.html`, `comunicacoes/index.html`, `portal/dashboard.html`.
- **Grupo 4.1 (`painel_gestao.html`)**: 1.068 → 308 lin + `painel_gestao.js` (759 lin).

---

## 🎯 1. Diagnóstico e Justificativa

Após a eliminação de 100% dos monólitos de backend em `app/` (todos os módulos Python $\le 500$ linhas), os pontos de atenção remanescentes concentram-se em **templates HTML monolíticos**, **JavaScript inline/grandes** e **suítes de testes consolidadas**.

### 1.1 Inventário Completo dos Alvos (Auditoria 2026-11-26)

#### 🔴 Templates HTML (> 500 linhas)

| Arquivo | Linhas | Domínio | Classificação |
| :--- | :---: | :---: | :--- |
| `app/templates/reforma_tributaria/index.html` | **123** | Reforma Tributária | 🟢 **100% Modularizado ✅** (3.181 → 123 lin orquestrador + 7 partials ≤ 291 lin + 9 JS ≤ 486 lin) |
| `app/templates/base.html` | **980** | Template Base | 🟡 Alto — Fundação de todo o sistema |
| `app/templates/painel_gestao.html` | **979** | Painel de Gestão | 🟡 Alto |
| `app/templates/tarefas.html` | **794** | Tarefas | 🟡 Médio |
| `app/templates/portal/analise_financeira.html` | **745** | Portal do Cliente | 🟡 Médio |
| `app/templates/clientes.html` | **701** | Cadastro de Clientes | 🟡 Médio |
| `app/templates/comunicacoes/detalhe.html` | **533** | Comunicações | 🟢 Moderado |
| `app/templates/comunicacoes/index.html` | **525** | Comunicações | 🟢 Moderado |
| `app/templates/portal/dashboard.html` | **522** | Portal do Cliente | 🟢 Moderado |
| `app/templates/gestao_mei/ficha_cliente.html` | **492** | Gestão MEI | 🟢 Limítrofe |
| `app/templates/atendimento.html` | **468** | Central de Atendimento | 🟢 OK (< 500) |

#### 🟡 JavaScript (> 300 linhas)

| `app/static/js/central/chat.js` | **44** | Central (Chat) | 🟢 **100% Modularizado ✅** (1.092 → 44 lin Facade + 4 sub-módulos ≤ 367 lin) |
| `app/static/js/central/conversations.js` | **803** | Central (Lista lateral) | 🟢 Moderado |
| `app/static/js/central/main.js` | **570** | Central (Init) | 🟢 Baixo |
| `app/static/js/central/media.js` | **455** | Central (Mídia) | 🟢 Moderado |
| `app/static/js/central/modals_start_chat.js` | **379** | Central (Modal novo chat) | 🟢 Baixo |
| `app/static/js/central/modals_disparo_multiplo.js` | **355** | Central (Disparo em massa) | 🟢 Baixo |
| `app/static/js/central/modals_diagnostico.js` | **322** | Central (Diagnóstico) | 🟢 Baixo |

#### ⚪ Suítes de Testes (> 500 linhas)

| Arquivo | Linhas | Foco |
| :--- | :---: | :--- |
| `tests/test_central_atendimento.py` | **0 (Modularizado ✅)** | Central de Atendimento → `tests/central/` (6 arquivos ≤ 355 lin) |
| `tests/test_reforma_tributaria_relatorios.py` | **931** | Relatórios da Reforma |
| `tests/test_ai_triage_service.py` | **862** | IA de Triagem |
| `tests/test_mei_core.py` | **625** | Motor MEI |
| `tests/test_reforma_tributaria_router.py` | **513** | Router da Reforma |
| `tests/test_reforma_tributaria_engine.py` | **506** | Engine da Reforma |

#### ✅ Legado já eliminado

| Arquivo | Status |
| :--- | :--- |
| `app/static/js/central_atendimento.js` (1.783 linhas) | **Eliminado ✅** (Código morto, removido) |

---

## 🔴 2. PRIORIDADE MÁXIMA: Modularização de `reforma_tributaria/index.html` (3.113 linhas)

Este é o **maior monólito do projeto** — maior que qualquer arquivo Python jamais foi. Contém ~1.160 linhas de HTML e ~1.950 linhas de JavaScript inline com **37 funções de lógica de negócio** (simulação tributária, composição de créditos, ingestão de relatórios, governança de pareceres).

### 2.1 Estratégia: Extração de JS → Arquivos Externos

Extrair o bloco `<script>` (linhas 1162–3111) em arquivos `.js` modulares na pasta `app/static/js/reforma_tributaria/`, mantendo as funções acessíveis globalmente (padrão Vanilla JS sem bundler).

```mermaid
graph TD
    HTML["index.html (~1.160 lin HTML puro)"] --> S1
    HTML --> S2
    HTML --> S3
    HTML --> S4
    HTML --> S5
    HTML --> S6

    S1["reforma_ui.js (~200 lin)<br/>• alternarModoOperacao()<br/>• configurarCamposPorRegime()<br/>• atualizarExibicaoCnaeESetor()<br/>• alternarPerfilAtividade()<br/>• normalizarRegimeTexto()<br/>• formatarBRL() / formatarPercentual()"]

    S2["reforma_cliente.js (~200 lin)<br/>• aoSelecionarCliente()<br/>• aoMudarRegimeManual()<br/>• preencherFormularioComDossie()<br/>• aoTrocarCnaeAtividade()"]

    S3["reforma_checklist.js (~400 lin)<br/>• carregarChecklistRelatorios()<br/>• renderizarChecklistDinamico()<br/>• atualizarCardsSistemas()<br/>• renderizarArquivosAnexados()<br/>• toggleRelatoriosOpcionais()<br/>• copiarSolicitacaoCliente() / fallbackCopiarTexto()"]

    S4["reforma_upload.js (~200 lin)<br/>• fazerUploadPorSistema()<br/>• fazerUploadDireto()<br/>• aoSelecionarArquivosMulti()<br/>• reprocessarRelatoriosCliente()<br/>• removerRelatorioAnexado()"]

    S5["reforma_simulacao.js (~600 lin)<br/>• executarSimulacao()<br/>• recalcularComposicaoCreditos()<br/>• renderizarResultados()<br/>• selecionarAnoTransicao()<br/>• sincronizarMiniResumoSimplificado()<br/>• gerarParecerModoSimplificado()"]

    S6["reforma_governanca.js (~200 lin)<br/>• salvarDossieContinuo()<br/>• congelarSnapshotParecer()<br/>• sincronizarNormasOficiais()<br/>• togglePortalCliente()<br/>• homologarParecer()<br/>• excluirParecer()<br/>• carregarSnapshotNaTela()<br/>• abrirModalConferencia()<br/>• confirmarExtracaoModal()<br/>• fecharModalConferencia()"]
```

#### Fase R1: Extração de JS (Concluída ✅ — 3.181 → 1.190 lin HTML + 9 arquivos JS ≤ 486 lin cada)

**Regras de Execução:**
1. **Zero reescrita de lógica**: Recortar-e-colar as funções exatamente como estão. Nenhuma alteração de comportamento.
2. **Ordem de carregamento**: Incluir `<script src="/static/js/reforma_tributaria/reforma_ui.js?v=...">` etc. no `{% block scripts %}` do template, antes de qualquer função que dependa de outra.
3. **Variáveis de estado compartilhado**: Variáveis do escopo do `<script>` (ex: `let clienteSelecionado`, `let dossieAtual`) devem ser isoladas em um objeto namespace `window.ReformaTributaria = {}` ou permanecer no `index.html` como inicializador mínimo (~50 lin).
4. **Validação funcional**: Testar fluxo completo (seleção de cliente → upload de relatórios → simulação → snapshot → parecer) em ambiente controlado.

#### Fase R2: Partials HTML com `{% include %}` (Concluída ✅ — 1.190 → 123 lin orquestrador + 7 partials)

Extrair seções HTML maiores para partials Jinja2 em `app/templates/reforma_tributaria/partials/`:

| Partial | Seção do Template | Linhas estimadas |
| :--- | :--- | :---: |
| `_etapa1_selecao_empresa.html` | Seleção da empresa e dados cadastrais | ~80 lin |
| `_etapa2_central_relatorios.html` | Central de ingestão, checklist e uploads | ~200 lin |
| `_modal_conferencia.html` | Modal de conferência prévia | ~200 lin |
| `_etapa3_formulario_avancado.html` | Formulário guiado (modo avançado) | ~200 lin |
| `_etapa3_painel_resultados.html` | Resultados, cronograma, memorial de cálculo | ~300 lin |
| `_tabela_snapshots.html` | Tabela de diagnósticos históricos | ~100 lin |

O `index.html` ficaria como orquestrador (~400 lin) com `{% include %}` para cada seção.

---

## 🎨 3. Roadmap: Frontend da Central de Atendimento

A Central de Atendimento opera com clientes e atendentes reais em tempo real. A refatoração do frontend **não** deve reescrever a arquitetura nem introduzir bundlers pesados, mantendo o padrão Vanilla JS estruturado sob o namespace `window.CentralAtendimento` (CA).

### Fase F1: Modularização de `app/static/js/central/chat.js` (Concluída ✅ — 1.092 → 44 lin Facade + 4 sub-módulos ≤ 367 lin)

O módulo `chat.js` foi fatiado com sucesso no padrão Facade coordenador mantendo 100% de compatibilidade retroativa sob `window.CentralAtendimento.chat`:

```mermaid
graph TD
    CA["window.CentralAtendimento"] --> ChatFacade["chat.js (Facade Coordenador 44 lin)"]
    ChatFacade --> M1["chat_cards.js (284 lin)<br/>• _renderPrivateNoteCard()<br/>• _renderTransferCard()"]
    ChatFacade --> M2["chat_messages.js (367 lin)<br/>• loadMessages()<br/>• renderMessages()<br/>• _isSystemNoise()<br/>• formatMessageText()"]
    ChatFacade --> M3["chat_composer.js (273 lin)<br/>• handleSendMessage()<br/>• addFiles() / stagedFiles<br/>• applyWindowExpiredState()<br/>• expandQuickRepliesInInput()"]
    ChatFacade --> M4["chat_agents.js (241 lin)<br/>• loadAccountAgents()<br/>• handleAssignAgent()<br/>• handleTransfer()<br/>• handleToggleResolve()<br/>• verificarSincronizacao()<br/>• executarSincronizacaoDireta()"]
```

#### Métricas Finais da Fase F1:
- `chat.js`: **44 linhas** (Facade orquestrador)
- `chat_cards.js`: **284 linhas** (Renderizadores de cards especiais)
- `chat_messages.js`: **367 linhas** (Timeline e histórico de mensagens)
- `chat_composer.js`: **273 linhas** (Composer, anexos, limites Meta e envio)
- `chat_agents.js`: **241 linhas** (Atribuição, transferência, encerramento e sync)
- `atendimento.html`: Tags `<script>` atualizadas em ordem estrita de dependências com cache-busting.

---

### Fase F2: Modularização de `app/static/js/central/conversations.js` (Concluída ✅ — 908 → 318 lin Facade + 2 sub-módulos ≤ 352 lin)

O módulo `conversations.js` foi fatiado com sucesso no padrão Facade coordenador mantendo 100% de compatibilidade retroativa sob `window.CentralAtendimento.conversations`:

```mermaid
graph TD
    CA["window.CentralAtendimento"] --> ConvFacade["conversations.js (Facade Coordenador 318 lin)<br/>• loadConversations()<br/>• showDashboardView() / showChatView()<br/>• selectConversation()<br/>• checkSoundAlerts()<br/>• buildConversationsSignature()"]
    ConvFacade --> CF["conversations_filter.js (197 lin)<br/>• calculateSlaStatus()<br/>• tickLiveSla()<br/>• renderDepartmentTabs()<br/>• setStatusFilter()"]
    ConvFacade --> CR["conversations_render.js (352 lin)<br/>• renderConversationsList()<br/>• renderDashboardGrid()<br/>• renderConversationsError()"]
```

#### Métricas Finais da Fase F2:
- `conversations.js`: **318 linhas** (Facade orquestrador, polling SWR, seleção e alternância de views)
- `conversations_render.js`: **352 linhas** (Renderização da lista lateral, grid do dashboard e estados vazios/erro)
- `conversations_filter.js`: **197 linhas** (Cálculo e pulso de SLA em tempo real, abas por departamento e filtros)
- `atendimento.html`: Tags `<script>` atualizadas em ordem estrita de dependências com cache-busting.

---

## 🏗️ 4. Roadmap: Templates HTML Monolíticos (> 500 linhas)

Estes templates não possuem a mesma urgência do `index.html` da Reforma, mas devem ser endereçados progressivamente. A estratégia é a mesma: **partials Jinja2 com `{% include %}`** e **extração de JS inline para arquivos `.js` externos**.

### 4.1 Prioridade Alta (> 900 linhas)

| Template | Linhas | Estratégia |
| :--- | :---: | :--- |
| `base.html` (980 lin) | **980** | Extrair modais globais (`showConfirm`, `showAlert`, `showToast`) e blocos JS de inicialização para partials `_modals.html` e `_scripts_base.js`. |
| `painel_gestao.html` (1.068 → **308** lin) | ✅ **Concluído** | JS inline extraído para `app/static/js/painel_gestao.js` (759 lin). |

### 4.2 Prioridade Média (500–800 linhas) — Concluída ✅

| Template | Linhas (Antes → Depois) | Status / Estratégia Aplicada |
| :--- | :---: | :--- |
| `tarefas.html` | 836 → **358** | ✅ JS inline extraído para `app/static/js/tarefas.js` (480 lin). |
| `portal/analise_financeira.html` | 803 → **464** | ✅ JS de gráficos extraído para `app/static/js/portal/analise_financeira.js` (347 lin). |
| `clientes.html` | 740 → **358** | ✅ JS inline extraído para `app/static/js/clientes.js` (380 lin). |
| `comunicacoes/detalhe.html` | 579 → **419** | ✅ JS inline extraído para `app/static/js/comunicacoes/detalhe.js` (165 lin). |
| `comunicacoes/index.html` | 573 → **525** | ✅ JS inline extraído para `app/static/js/comunicacoes/index.js` (49 lin). |
| `portal/dashboard.html` | 578 → **327** | ✅ JS inline extraído para `app/static/js/portal/dashboard.js` (251 lin). |

### 4.3 Monitorar (< 500 linhas, limítrofe)

| Template | Linhas | Ação |
| :--- | :---: | :--- |
| `gestao_mei/ficha_cliente.html` | **492** | Monitorar. Fatiar se crescer acima de 500. |
| `atendimento.html` | **468** | OK. Já modular (JS em arquivos externos da Central). |

---

## 🧪 5. Roadmap: Fatiamento de Suítes de Testes

Os testes automatizados não impactam o runtime de produção e já estão em conformidade com o P0 (100% isolados, sem chamadas HTTP externas e $\le 500$ms por teste). A divisão deve ocorrer **organicamente** sob demanda de desenvolvimento:

### 5.1 Fatiamento de `tests/test_central_atendimento.py` (Concluída ✅ — 1.490 → 6 arquivos em `tests/central/` ≤ 355 lin)

| Arquivo de Teste | Foco de Cobertura | Linhas | Testes |
| :--- | :--- | :---: | :---: |
| `tests/central/conftest.py` | Fixture autouse `setup_dummy_user` | **39** | - |
| `tests/central/test_central_conversations.py` | Listagem, deduplicação, permissões de pasta e limpeza | **355** | 7 |
| `tests/central/test_central_messages_and_attachments.py` | Envio/anexos, áudio, cache, paginação e timeout | **342** | 9 |
| `tests/central/test_central_meta_window_and_templates.py` | Janela 24h Meta, fallback credenciais e templates HSM | **321** | 9 |
| `tests/central/test_central_status_and_formatting.py` | Encerramento/status Chatwoot, cabeçalho atendente e relay | **309** | 8 |
| `tests/central/test_central_quick_replies_and_broadcast.py` | Respostas rápidas e disparo múltiplo | **112** | 4 |

### 5.2 Demais Testes (> 500 linhas) — Fatiamento Sob Demanda

| Arquivo | Linhas | Estratégia |
| :--- | :---: | :--- |
| `test_reforma_tributaria_relatorios.py` | **931** | Separar testes de checklist, upload/ingestão e geração de PDF. |
| `test_ai_triage_service.py` | **862** | Separar por regra de triagem (keywords, roteamento, prioridade). |
| `test_mei_core.py` | **625** | Separar por domínio (cálculo DAS, obrigações, alertas). |
| `test_reforma_tributaria_router.py` | **513** | Separar rotas de simulação, snapshot e parâmetros. |
| `test_reforma_tributaria_engine.py` | **506** | Separar cálculos de créditos, progressividade e enquadramento. |

---

## 📊 6. Ordem de Execução Recomendada

```mermaid
gantt
    title Roadmap de Refatoração Frontend & Templates
    dateFormat  YYYY-MM-DD
    axisFormat  %b

    section 🔴 Prioridade Máxima
    R1 - Extrair JS do index.html da Reforma (Concluído)  :done, r1, 2026-11-26, 1d
    R2 - Partials HTML do index.html (Concluído)          :done, r2, 2026-11-26, 1d

    section 🟡 Frontend Central
    F1 - Modularizar chat.js (Concluído)                  :done, f1, 2026-11-28, 1d
    F2 - Modularizar conversations.js (Concluído)         :done, f2, 2026-11-28, 1d

    section 🟡 Templates HTML
    H1 - base.html (modais + JS)                    :h1, after f2, 1d
    H2 - painel_gestao.html                         :h2, after h1, 1d
    H3 - Demais templates (sob demanda)             :h3, after h2, 5d

    section ⚪ Testes (orgânico)
    T1 - test_central_atendimento.py (Concluído)         :done, t1, after f1, 1d
    T2 - Demais testes (sob demanda)                :t2, after t1, 3d
```

---

## 🛡️ 7. Protocolo de Segurança e Ativação

- Cada etapa de fatiamento frontend só deve ser iniciada **fora do horário de pico de atendimento** ou em janela técnica.
- Todo commit deve passar obrigatoriamente pela validação local via `.\deploy.ps1`.
- **Regra de ouro**: Recortar-e-colar → testar → commitar. Nunca reescrever lógica durante o fatiamento.
- Templates HTML com `{% include %}` devem manter os mesmos IDs e classes CSS para zero impacto visual.
- Arquivos JS extraídos devem manter todas as funções no escopo global (ou namespace explícito) para compatibilidade retroativa total.
