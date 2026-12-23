# Regras do Projeto (Janio Pontes SaaS)

## 🎯 Princípio da Realidade, Transparência e Precisão (P0)

1. **Atuação Baseada em Fatos Reais (Zero Fantasia, Falsas Verdades ou Suposições)**:
   - Toda e qualquer análise, diagnóstico, validação ou implementação DEVE ser 100% fundamentada em fatos técnicos comprovados, logs reais, inspeção direta do código e dados reais do sistema.
   - É terminantemente proibido presumir, fantasiar, inventar cenários ou assumir que um fluxo funciona sem comprovação técnica factual.
   - Se houver falha, instabilidade, dúvida ou limitação técnica, relate imediatamente com total transparência, realismo, objetividade e precisão.

2. **Ação Direta, Precisa e Focada em Resultados**:
   - Diagnósticos e soluções devem ir diretamente à causa raiz técnica, sem respostas evasivas, simulações artificiais ou floreios. A meta é sempre a robustez real e definitiva do SaaS.

## 🛡️ Central de Atendimento em Operação Ativa (Produção em Tempo Real - P0)

1. **Rigor e Cuidado Extremo com Ambientes em Operação**:
   - A Central de Atendimento e os canais WhatsApp/Meta **já estão em operação real com clientes e atendentes ativos**.
   - Qualquer nova implementação, ajuste ou correção deve ser tratada com nível máximo de cautela (zero quebra de fluxos existentes, zero instabilidade em tempo real, preservação estrita do estado da UI e integridade das mensagens).
   - Toda alteração deve ser meticulosamente testada em isolamento, garantindo que regras de negócio da Meta (janela 24h, templates HSM, injeção de webhooks, roteamento multi-conta) sejam 100% respeitadas tanto no backend quanto no frontend.

2. **Compatibilidade Obrigatória com Infraestrutura Real (Firebase Hosting + Cloud Run — P0)**:
   - O sistema em produção opera atrás do **Firebase Hosting** (`app.janiopontes.com.br` → Cloud Run), que **descarta todos os cookies exceto `__session`**.
   - É terminantemente proibido criar novos cookies customizados (ex: `oauth_state`, `csrf_token`, etc.) que não sejam `__session`. Para fluxos OAuth, CSRF ou estado temporário entre redirects, utilize obrigatoriamente **estado stateless assinado (JWT/HMAC com expiração)** via `settings.SECRET_KEY`.
   - Toda alteração envolvendo **cookies, headers, redirects OAuth, CORS ou webhooks** deve considerar explicitamente as diferenças entre `localhost`/`pytest` e o proxy Firebase Hosting + Cloud Run em produção.

## 🧪 Testes Automatizados (Performance & Isolation - P0)

1. **PROIBIÇÃO TOTAL DE REQUISIÇÕES HTTP REAIS (ZERO NETWORK CALLS)**:
   - É terminantemente proibida qualquer requisição HTTP real durante a execução de testes automatizados (`pytest`).
   - Todo e qualquer teste (unitário, rota ou integração) que interaja com serviços externos (`chatwoot_service`, `httpx`, Meta Cloud API WhatsApp, Google Cloud Platform, E-mails/SMTP) DEVE obrigatoriamente mockar 100% das chamadas e métodos assíncronos (`_request`, `send_message`, `assign_to_agent_id`, `resolve_other_conversations_for_phone`, etc.).
   - O arquivo `tests/conftest.py` possui o guardião `guardiao_bloqueio_requisicoes_http_reais` ativo como camada de defesa, mas cada teste deve declarar explicitamente seus mocks.

2. **Validação Obrigatória de Desempenho dos Testes**:
   - Cada teste novo ou modificado DEVE ser auditado rodando `pytest --durations=10`.
   - Nenhum teste individual pode demorar mais que **0.50s (500ms)**. Se a execução exceder esse limite, a causa (chamada síncrona não mockada ou I/O pesado de rede) DEVE ser tratada e corrigida imediatamente.

3. **PROIBIÇÃO DE TESTES ASSÍNCRONOS NATIVOS (`async def`) E OBRIGATORIEDADE DE `asyncio.run()` (ZERO ASYNC PLUGINS - P0)**:
   - É terminantemente proibido declarar funções de teste como `async def test_...()` ou utilizar decorators `@pytest.mark.asyncio`.
   - O ambiente de execução do deploy (`deploy.ps1` no `venv`) roda o `pytest` nativo sem garantia do plugin `pytest-asyncio`, gerando erro fatal: *"async def functions are not natively supported"*.
   - **Padrão Obrigatório:** Toda e qualquer função de teste DEVE ser declarada de forma síncrona (`def test_...()`). Para executar corrotinas ou serviços assíncronos, utilize obrigatoriamente `asyncio.run(servico.metodo_assincrono())` dentro do corpo do teste.

4. **IMPORTAÇÃO RESILIENTE DE DEPENDÊNCIAS NO AMBIENTE LOCAL GOOGLE DRIVE (ZERO BREAK NO DEPLOY.PS1 - P0)**:
   - O workspace local roda sobre o Google Drive (`G:\Meu Drive\JanioPontesSaas`), que sofre com bloqueios de I/O e streaming, impedindo ou corrompendo instalações de novos pacotes no `venv` local.
   - Pacotes utilitários de arquivos/PDF (ex: `pypdf`, `openpyxl`, etc.) presentes no `requirements.txt` de produção (Cloud Run) DEVEM obrigatoriamente ser importados na aplicação de forma resiliente com fallback gracioso:
     ```python
     try:
         import pypdf
     except ImportError:
         pypdf = None
     ```
   - Nos testes automatizados (`tests/`), é TERMINANTEMENTE PROIBIDO importar diretamente no escopo global pacotes que possam não estar presentes no `venv` local. DEVE-SE usar obrigatoriamente:
     ```python
     pypdf = pytest.importorskip("pypdf", reason="pypdf não instalado no ambiente local (Drive)")
     ```
   - Isso garante que o `deploy.ps1` local nunca seja interrompido por falha de coleta de módulos ausentes. A raiz ativa de desenvolvimento e `venv` fica em `C:\Projetos\JanioPontesSaaS`, mantendo `G:\Meu Drive\JanioPontesSaas` apenas como espelho de backup via `scripts/sync_to_drive.ps1`.

5. **ATUAÇÃO DIRETA NA SOLUÇÃO DE PROBLEMAS & FLUXO DE TESTES/DEPLOY PELO USUÁRIO (P0)**:
   - A IA possui autorização expressa para atuar diretamente com ferramentas e comandos de terminal (`run_command`) para diagnósticos, inspeções, investigações e correções necessárias à resolução dos problemas.
   - **Exceção Estrita (Testes Automatizados e Deploy)**: A execução da bateria de testes automatizados (`pytest`) e o deploy para produção (`deploy.ps1`) permanecem sob responsabilidade do usuário no terminal local para proteção de produção e preservação de ambiente.
   - **Protocolo de Conclusão Obrigatório**: Ao preparar o código, validação estática de sintaxe ou refatoração, a IA DEVE pausar o turno com o marcador:
     `⏸️ [CHECKPOINT: AGUARDANDO EXECUÇÃO LOCAL]`
   - **Fluxo Operacional Oficial do Usuário (`.\deploy.ps1`)**:
     - O usuário simplesmente executa `.\deploy.ps1` no terminal local.
     - O próprio script já realiza a validação de segurança: executa os testes (`pytest tests/`), e se algum teste falhar, aborta imediatamente (`exit 1`) protegendo a produção.
     - Se os testes passarem, o script executa automaticamente `git add .`, `git commit`, `git push` e publica no Cloud Run.
     - Não é necessário que o usuário execute testes isolados ou comandos manuais de Git antes do deploy (salvo se desejar depuração específica).
   - A IA DEVE aguardar a confirmação de sucesso do deploy (ou o log de erro caso algum teste falhe) para prosseguir.



## 🎨 Interface e Padrões de UI (Zero Diálogos Nativos - P0)

1. **PROIBIÇÃO TOTAL DE ALERT(), CONFIRM() E PROMPT() NATIVOS DO NAVEGADOR**:
   - É terminantemente proibido o uso de `window.alert()`, `window.confirm()` ou `window.prompt()` nativos do navegador em qualquer template ou script do sistema.
   - **Diálogos de Confirmação**: Usar obrigatoriamente `await showConfirm(mensagem, titulo)` (modal customizado assíncrono padrão do SaaS definido em `base.html`).
   - **Avisos, Notificações e Erros**: Usar obrigatoriamente `showToast(titulo, mensagem, tipo)` (tipos: 'success', 'error', 'warning', 'info') ou `await showAlert(mensagem, titulo)`.

## 📐 Limites de Arquitetura e Modularização (Anti-Monólito em Produção Ativa - P0)

1. **TETO RÍGIDO DE 500 LINHAS POR ARQUIVO**:
   - Todo e qualquer novo arquivo de código Python (`app/`) DEVE ter no máximo **500 linhas**.
   - A faixa entre **150 e 300 linhas** é a meta ideal de arquitetura (Responsabilidade Única / SRP).
   - A faixa entre **301 e 500 linhas** entra em status de **Atenção (Modularizar)** e requer planejamento de cisão antes de receber novas regras de negócio.

2. **PROTEÇÃO DE LEGADOS (BASELINE CONGELADA & ANTI-INCHAÇO)**:
   - Os 16 arquivos legados que atualmente excedem 500 linhas estão catalogados com seus tamanhos exatos na baseline do projeto (`.agents/config/module_size_baseline.json`).
   - É terminantemente proibido adicionar novas regras de negócio ou linhas a esses arquivos que façam seu tamanho ultrapassar a baseline registrada.
   - A verificação automatizada `python .agents/scripts/audit_module_sizes.py --check` valida e bloqueia qualquer inchaço ou criação de arquivos volumosos.

3. **METODOLOGIA DE REFATORAÇÃO SEGURA (ZERO RISCO EM PRODUÇÃO ATIVA)**:
   - **Passo Unitário e Isolado**: Refatorar um único módulo por vez. Nunca refatorar múltiplos módulos críticos simultaneamente.
   - **Padrão Facade e Compatibilidade Retroativa Total**: Ao converter um arquivo em pacote modular, o ponto de entrada original DEVE obrigatoriamente reexportar todas as classes, funções e constantes originais (`from .submodulo import ...`). Zero alteração obrigatória de imports em arquivos chamadores existentes.
   - **Validação de Testes Rigorosa (Pré e Pós)**: Cada módulo alvo deve ter sua suíte de testes executada antes e depois da quebra, mantendo 100% de mocks (zero network calls) e execução < 500ms por teste.
   - **Auditoria de AST e Rastreamento de Referências**: Toda função, método e rota pública extraída deve ter suas referências cruzadas validadas no projeto antes de qualquer deploy.




