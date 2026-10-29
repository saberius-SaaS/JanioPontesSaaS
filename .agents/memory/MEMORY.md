# Memory Index

## ⚠️ LEITURA OBRIGATÓRIA (P0)
- [session] **LER ANTES DE QUALQUER AÇÃO** → SESSION_RULES.md
- [diretriz-mestra] **Princípio da Realidade, Transparência e Precisão (Fatos reais, zero fantasia/suposição)** → AGENTS.md

## Arquiteturas e Convenções Ativas (P0)

- [operacao-ativa] **Central de Atendimento em Operação Real**: Rigor máximo em qualquer mudança para garantir zero disrupção em produção → AGENTS.md
- [chatwoot] Arquitetura e Roteamento Multi-Conta Chatwoot, Meta Webhook Injection e Atalhos de Transferência → chatwoot-multiaccount.md
- [central] Arquitetura Modular dos Serviços e Routers da Central de Atendimento (app/services/central_atendimento & app/routers/central_atendimento) → chatwoot-multiaccount.md
- [central-metrics] Módulo de Analytics & Métricas da Central (SLA 5 min, Alertas, Modal Rápido na Central, Dashboard `/atendimento/metricas` e segregação RBAC ADMIN vs Times) → chatwoot-multiaccount.md
- [project] Always create a new dedicated branch for major code changes → project-conventions.md
- [deploy] O usuário sempre executa os deploys manualmente (nunca disparar scripts de deploy de forma autônoma).
- [testes-sync] **Proibição de Testes Assíncronos (`async def`)**: Todo teste DEVE ser função síncrona `def test_...()` chamando corrotinas com `asyncio.run()`, pois o runner do deploy (`deploy.ps1`) no `venv` roda pytest sem plugin assíncrono.


## Histórico de Conclusões (Arquivado)
- [2026-10-29] Reforma Tributária: Coluna de Impacto Anual (Ganho/Perda) no Parecer PDF (ADCT - EC 132/2023):
  - Solicitação: Adição de coluna no quadro de transição do Dossiê demonstrando o impacto financeiro anual (ganho/perda).
  - Implementação (`ReformaPdfGenerator.gerar_parecer_pdf` em `pdf_generator.py`):
    - Nova coluna `"Impacto Anual (Ganho/Perda)"` com 35mm na tabela ReportLab (largura total redistribuída em 182mm exatos da página A4).
    - Exibição combinada de valor nominal e percentual vs Carga Atual: Verde para economia/ganho (`- R$ XX (-X,X%)`) e Vermelho para aumento de custo (`+ R$ XX (+X,X%)`), com alinhamento vertical elegante e fallback para snapshots antigos.
  - Testes: Adicionado `test_pdf_generator_com_cronograma_transicao_e_impacto_anual` em `tests/test_reforma_tributaria_engine.py` (12 passed, 0 network calls, tempo 0.09s).
- [2026-10-29] Reforma Tributária: Regime Cumulativo Setorial no Lucro Real (Saúde, Educação e Imobiliário - Art. 10 da Lei 10.833/2003):
  - Fundamento Legal: Empresas de Serviços Médico-Hospitalares (Art. 10, XXX), Serviços de Educação (Art. 10, V) e Construção Civil/Imobiliário (Art. 10, XX) permanecem no regime cumulativo de PIS (0,65%) e COFINS (3,00%) sem créditos, mesmo no Lucro Real.
  - Implementação (`SectorRulesEngine` e `ReformaTributariaEngine`): Se a empresa for do Lucro Real e pertencer a esses setores, a apuração dos tributos atuais calcula PIS 0,65% e COFINS 3,00% (em vez de 1,65% e 7,60% com créditos de insumos).
  - Caso Hospital São Marcos: Carga atual ajustada com exatidão legal de 7,94% para **6,65%** (0,65% PIS + 3,00% COFINS + 3,00% ISSQN).
  - Testes: Novo teste unitário `test_lucro_real_setor_saude_pis_cofins_cumulativo_6_65` em `tests/test_reforma_tributaria_engine.py` (171 passed globalmente).
- [2026-10-29] Reforma Tributária: Ingestão de Folha Multi-Competência (69 páginas / 12 meses) e Prevalência Soberana do Balancete Consolidado:
  - Causa Raiz: `_extrair_dados_folha` parava no primeiro mês encontrado (Out/2025: 848k) e não somava as demais páginas do relatório extenso. Além disso, havia trava de anualização (`< 100k`) inadequada para grandes folhas e a consolidação sobrescrevia cegamente o Balancete Consolidado.
  - Correção Multi-Mês: Parser segmenta por competências únicas e soma proventos + encargos patronais (INSS Empresa, FGTS, RAT, Terceiros) de todos os meses, ou aproveita o total consolidado final quando existente.
  - Prevalência Soberana do Balancete (P0): Na consolidação (`ReportIngestionService.consolidar_relatorios`), havendo Balancete Consolidado de 12 meses, a conta de Despesas com Pessoal (R$ 13.394.565,48 no caso Hospital São Marcos) prevalece soberanamente como fechamento contábil auditado, eliminando conflitos na Conferência Prévia.
  - Testes: Novos testes automatizados em `test_reforma_tributaria_relatorios.py` (17 passed, 100% isolamento de rede, tempo < 0.10s por teste).
- [2026-10-29] Central de Atendimento: Injeção Automática de Cabeçalho do Atendente e Setor nas Mensagens WhatsApp e Exibição Limpa no Painel:
  - Formato WhatsApp (Cliente): Mensagens públicas enviadas para o WhatsApp permanecem 100% formatadas com `*Nome Sobrenome - Setor:*\nMensagem...` (ex: `*Janio Pontes - Diretoria:*\nOlá, bom dia!`).
  - Painel SaaS (Atendente): Eliminação da redundância no painel (`remover_cabecalho_atendente`). Como a bolha da Central já exibe o avatar e nome do atendente (`👤 Alriane`), o texto é limpo no backend (`messages.py`, `conversations.py`) e no frontend (`media.js`, `chat.js`, `conversations.js`), impedindo que o prefixo apareça duplicado na timeline e no card lateral.
  - Setores Mapeados: Diretoria, Societário, Pessoal, Fiscal, Contábil (resolvidos dinamicamente por `account_id` ou parâmetro `area`).
  - Blindagens:
    - Notas Privadas (`is_private=True`): 100% preservadas sem prefixo interno.
    - Atalhos de Transferência: Mensagens iniciando com `#` (`#f`, `#fiscal`, `#s`, etc.) são mantidas puras para não romper o parser de comandos/webhooks.
    - Anti-duplicação: Validação regex que impede injeção repetida se o texto já contiver o cabeçalho.
    - Encerramento: Mensagem padrão de encerramento do atendimento também recebe a assinatura do atendente e setor.
  - Testes: Suite [`test_central_atendimento.py`](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_central_atendimento.py) com testes unitários e de integração mockados (31 passed, 0 network calls, chamadas < 0.15s).

- [2026-10-26] Central de Atendimento: Resolução e Identificação Automática de Clientes (Eliminação de "Cliente WhatsApp"):
  - Causa Raiz: Central listava conversas lendo exclusivamente `meta.sender.name` da API do Chatwoot sem lookup cruzado com o SaaS. Além disso, o cadastro de contatos no SaaS não propagava atualizações para o Chatwoot.
  - Camada 1 (Backend Central): Em [`conversations.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/conversations.py), adicionado cache em memória de alta performance `_obter_mapa_telefones_saas` indexado pelos últimos 8 dígitos. Atendimentos marcados com "Cliente WhatsApp" ou nomes genéricos passam a ser automaticamente identificados no formato `"Nome do Contato (Nome da Empresa)"` ou `"Nome do Contato"`.
  - Camada 2 (Sincronização Chatwoot): Em [`contacts.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/routers/central_atendimento/contacts.py) e [`chatwoot_service.py`](file:///g:/Meu%20Drive/JanioPontesSaas/app/core/chatwoot_service.py), operações de cadastro/edição de contato disparam via `BackgroundTasks` o método `atualizar_contato_em_todas_as_contas`, mantendo paridade em todas as contas do Chatwoot e invalidando os caches de conversa.
  - Camada 3 (UI Reativa): Em [`raiox.js`](file:///g:/Meu%20Drive/JanioPontesSaas/app/static/js/central/raiox.js), ao carregar a ficha do cliente, a UI sincroniza imediatamente o cabeçalho ativo (`#active-client-name`), o avatar e o card da lista lateral, eliminando qualquer delay perceptível.
  - Testes: Suite [`test_contatos_central.py`](file:///g:/Meu%20Drive/JanioPontesSaas/tests/test_contatos_central.py) com novos testes unitários e de integração mockados (0 network calls, execução em 0.16s).
- [2026-10-23] Reforma Tributária: Consulta Automática de CNAE via CNPJ e Enquadramento Setorial Inteligente:
  - Serviço CNPJService (`app/services/cnpj_service.py`): Consulta assíncrona da base pública (BrasilAPI), formatação de CNAE (`0000-0/00`) e mapeamento automático de CNAE principal e secundários.
  - Enquadramento Setorial Automático: Vínculo com `SectorRulesEngine` para atribuir instantaneamente o setor (Saúde -60%, Educação -60%, Profissões Regulamentadas -30%, Imobiliário redutor 20% ou Geral) com persistência no dossiê contínuo (`ClienteDossieReforma.cnae_principal`).
  - Interface Interativa: Cabeçalho da Reforma Tributária (`index.html`) com badge visual colorido da redução legal, tooltip de amparo constitucional e dropdown para alternância entre CNAEs secundários se necessário.
  - Testes: Suite `tests/test_cnpj_service.py` com 100% de isolamento de rede externa e execução estritamente auditada (< 0.40s).
- [2026-10-23] Central de Atendimento: Ativação Automática da Janela 24h Meta no Outbound via Mensagem Direta:
  - Causa Raiz: Ao iniciar nova conversa ativa via mensagem direta com janela aberta na Meta, o Chatwoot gerava conversa vazia na sub-conta (sem mensagens incoming), avaliando `can_reply: False` e bloqueando o envio de texto livre com erro "Message not sent because the WhatsApp 24-hour customer service window is closed".
  - Correção Definitiva (`outbound_service.py`): Adicionada a injeção do webhook incoming (`inject_incoming_whatsapp_message`) para a caixa do departamento de destino antes da abertura e despacho do texto, ativando `can_reply: True` no Chatwoot e permitindo a entrega imediata pela Meta Cloud API.
  - Testes: Testes automatizados em `tests/test_outbound_service.py` 100% isolados e validados (< 0.35s).
- [2026-10-22] Central de Atendimento: Inteligência de Janela 24h Meta no Modal "Nova Conversa", Mensagens Diretas Livres e Prevenção de Triagem Indevida:
  - Detecção em Tempo Real: Endpoint `/api/central/janela-status` analisa em paralelo se o cliente possui janela Meta ativa (<24h e can_reply=true) e informa o setor anterior e as horas restantes.
  - UI Dinâmica no Modal Nova Conversa: Ao escolher o contato ou digitar o telefone, exibe card com status da janela. Se aberta (🟢), remove a obrigatoriedade de template oficial e libera textarea para envio de mensagem de texto direta (ou botão de reabertura rápida do atendimento anterior). Se fechada (⚠️), mantém a exigência de template oficial aprovado.
  - Vínculo Anti-Bot: Ao iniciar nova conversa ou reabrir conversa existente, o backend registra o departamento ativo (`registrar_ativo_departamento`) e ativa a trava anti-bot na Conta 1, impedindo que respostas do cliente acionem o Typebot pedindo para escolher setor.
  - Destaque Visual em "Resolvidos": Cards de atendimentos encerrados com janela de 24h ainda válida exibem badge `🟢 Janela Ativa` e botão `🔄 Reabrir (Janela Ativa)`.
- [2026-10-21] Central de Atendimento: Funcionalidade "Disparo Múltiplo" (Envio em Lote via Templates Oficiais Meta):
  - Interface dedicada acessível via botão `📢 Disparo Múltiplo` no header executivo da Central (`atendimento.html`).
  - Modal interativo (`modal_disparo_multiplo.html` e `modals_disparo_multiplo.js`) com busca instantânea de contatos, seleção em lote ("Selecionar Todos" / "Limpar Seleção"), visualizador de templates aprovados por departamento e interpolação dinâmica de parâmetros (ex: `{nome}`).
  - Backend com `broadcast_service.py` aplicando throttling anti-rajada (0.4s entre envios) e relatório em tempo real com barra de progresso e log de sucessos/falhas.
  - Testes automatizados 100% isolados em `tests/test_central_atendimento.py` (0 requisições HTTP reais, execução < 50ms).
- [2026-10-21] Central de Atendimento: Envio Sequencial de Múltiplos Arquivos (WhatsApp Meta API), Nomes Reais de Documentos e Card Estruturado de Contatos Compartilhados:
  - Múltiplos Arquivos: messaging_service despacha anexos individualmente com espaçamento sequencial, contornando a restrição da Meta Cloud API (1 anexo por requisição) e garantindo a entrega de todos os arquivos.
  - Nome Real: Extração de filename no backend (`messages.py`) e renderização do nome e extensão reais na UI (`media.js`), eliminando o texto estático "Documento / Arquivo".
  - Contatos Compartilhados: Patch persistente no Chatwoot (`incoming_message_service.rb` via volume mount) para extrair telefones, e-mails e empresa de vCards Meta, integrado com card visual interativo com atalhos de discagem e WhatsApp direto no SaaS.
- [2026-10-21] Eliminação de Falsos Positivos de Sincronização & Blindagem de Triagem: adicionado corte temporal estrito (mensagens da Conta 1 anteriores à criação da conversa setorial são descartadas pois já constam na nota de transferência) e normalização com exclusão exaustiva de botões e opções de triagem (`_is_opcao_triagem`), impedindo injeções indevidas de botões ("Depto Societário", etc.) e alertas irrelevantes de desincronização.
- [2026-10-20] Correção Definitiva da Trava Anti-Bot no Typebot Bridge (`/opt/typebot_bridge.py`) e Webhook SaaS: distinção estrita entre Typebot/AgentBot e atendente humano real, liberando a triagem de novos clientes e disparando o menu de departamentos para todos os 8 atendimentos pendentes.
- [2026-10-15] Fluidez de Atendimento & Sincronização Contextual: auto-reabertura de conversas recentes (<24h), alerta inline discreto no topo do chat e sincronização com preservação da data/hora original.
- [2026-10-15] Otimização de Pools Cloud SQL (Opção A): Chatwoot Rails/Sidekiq redimensionados para 5 threads/concurrency, estabilizando consumo no PostgreSQL (db-f1-micro) sem PgBouncer.
- [2026-10-15] Correção da Trava Anti-Bot no Typebot Bridge (`/opt/typebot_bridge.py`): eliminação definitiva de mensagens indevidas do Typebot em templates outbound e atendimentos humanos ativos.
- [2026-10-07] Módulo de Analytics & SLA da Central de Atendimento (Modal Rápido + Dashboard Executivo `/atendimento/metricas`)
- [2026-09-23] Liberação da Janela de 24h & Templates Meta nas 5 contas secundárias do Chatwoot (100% Operacional)







