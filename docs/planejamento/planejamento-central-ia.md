# Planejamento Técnico: Central de Atendimento com IA Nativa no SaaS & Roteamento Multi-Conta

> **Status:** Concluído & Em Produção Ativa (100% Nativo no SaaS & Validado em Tempo Real)  
> **Data:** 21/11/2026 (Cutover Concluído: IA Nativa em Produção, Typebot Desvinculado, Anti-Vácuo e Suporte Completo)  
> **Escopo:** Central de Atendimento WhatsApp Oficial (`+553433186219`)  
> **Compatibilidade:** Chatwoot v3+, FastAPI Backend Nativo, Meta Cloud API  

---

## 1. Visão Geral & Objetivos

Evoluir a triagem inicial da Central de Atendimento da **Jânio Pontes Contabilidade**, substituindo o menu mecânico e a dependência do Typebot por uma **solução de Inteligência Artificial 100% nativa e centralizada no backend SaaS (FastAPI)**:

1. **Reconhecimento Ativo do Cliente (CRM Nativo):** Identificação instantânea pelo número do WhatsApp consultando as tabelas `contatos` e `clientes`, permitindo recepção acolhedora e personalizada (*"Olá, Marcos! Que bom falar com você. Tudo bem por aí na Construtora Alfa?"*) sem pedir nome ou CNPJ.
2. **Centralização Total no SaaS:** Eliminar containers adicionais na VM (`chatwoot-server-us`) e dependências externas, concentrando toda a inteligência, prompts e regras de negócio no código-fonte do SaaS.
3. **Distribuição por Equipes Departamentais:** As conversas roteadas caem na fila geral da equipe da área (Contas 2 a 6), mantendo a flexibilidade e colaboração dos operadores sem amarrações individuais rígidas.
4. **Compreensão Multimodal de Áudio & Anexos:** A IA escuta e transcreve áudios enviados pelos clientes e confirma o recebimento de documentos (PDFs, fotos de guias/notas).
5. **Zero Disrupção Operacional (P0):** Garantir transição segura via piloto por whitelist exclusiva de Administradores, sem qualquer risco de instabilidade para clientes e atendentes ativos.
6. **Briefing Enriquecido ao Atendente (Passagem de Bastão VIP):** A equipe do departamento recebe a conversa acompanhada de uma Nota Privada contendo a ficha cadastral da empresa e o resumo executivo da demanda.

---

## 2. Arquitetura do Sistema: Cenário Atual vs. Cenário Nativo com IA

```mermaid
flowchart TD
    subgraph Atual["Fluxo Legado (Com Typebot)"]
        A1[Cliente envia WhatsApp] --> B1[Chatwoot Conta 1 - Principal]
        B1 --> C1[Typebot Bridge na VM]
        C1 --> D1["Menu Fixo de Botões (1 a 5)"]
        D1 --> E1["POST /api/chatwoot/rotear-area (HTTP Externo)"]
        E1 --> F1["Chatwoot Departamento (Contas 2 a 6)"]
        F1 --> G1[Equipe do Departamento assume]
    end

    subgraph Alvo["Fluxo 100% Nativo no SaaS (FastAPI + IA + CRM)"]
        A2[Cliente envia WhatsApp / Áudio] --> B2[Chatwoot Conta 1 - Principal]
        B2 -->|Webhook message_created incoming| C2["SaaS FastAPI: POST /chatwoot"]
        C2 --> D2{"Conversa em andamento em outro Depto?"}
        D2 -- Sim (Anti-Loop) --> E2[Relay Direto para o Atendimento Aberto]
        D2 -- Não --> F2{"Conversa Conta 1?"}
        F2 -- Sim --> G2["Consulta CRM (PostgreSQL contatos/clientes)"]
        G2 --> H2["AiTriageService (com contexto do cliente, áudio e horário)"]
        H2 --> I2["LLM (Gemini 1.5 Flash / OpenAI)"]
        I2 -->|Dúvida simples / Fora do expediente| J2["Envia resposta personalizada via Chatwoot API"]
        I2 -->|Cliente pediu menu / contingência| K2["Fallback: Envia menu de opções 1 a 5"]
        I2 -->|Área identificada| L2["Roteamento Interno Direto (chatwoot_service)"]
        L2 --> M2["Meta Webhook Injection (Contas 2 a 6) - Janela 24h aberta"]
        L2 --> N2["Injeta Nota Privada com Ficha do Cliente + Briefing"]
        L2 --> O2["Encerra conversa na Conta 1"]
        M2 --> P2[Equipe do Departamento assume com contexto completo]
    end
```

---

## 3. Matriz Oficial de Mapeamento Departamental

A IA utilizará estas diretrizes semânticas para identificar a equipe correta de destino:

| Departamento | Chave no Backend | Conta Chatwoot | Inbox ID | Telefone Meta | Palavras-chave / Escopo Semântico da IA |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pessoal** | `PESSOAL` | Conta 4 | 15 | `+5534331862194` | Folha de pagamento, férias, rescisão, admissão, holerite, informe de rendimentos, FGTS, eSocial, ponto. |
| **Fiscal** | `FISCAL` | Conta 5 | 16 | `+5534331862195` | Apuração de impostos, DAS, emissão de NF, livros fiscais, ICMS, ISS, Simples Nacional, SPED Fiscal, retenções. |
| **Contábil** | `CONTABIL` | Conta 6 | 17 | `+5534331862196` | Balancete, DRE, conciliação bancária, fechamento de balanço, IRPJ, distribuição de lucros, contabilidade geral. |
| **Societário** | `SOCIETARIO` | Conta 3 | 14 | `+5534331862193` | Abertura de empresa, alteração contratual, encerramento/baixa, alvarás, certidões negativas (CND), Junta Comercial, CNPJ. |
| **Diretoria** | `DIRETORIA` | Conta 2 | 13 | `+5534331862192` | Parcerias, contratos de honorários, gerência geral, assuntos confidenciais, reclamações/elogios diretos. |

---

## 4. Regras de Negócio e Aprimoramentos Operacionais

### 4.1 Horário de Expediente Inteligente (After-Hours)
* **Expediente Normal (Segunda a Sexta, 08h às 18h):** A IA realiza a triagem completa e transfere imediatamente para a equipe do departamento.
* **Fora do Expediente e Fins de Semana:**
  * A IA faz a triagem da demanda e gera o briefing normalmente.
  * Informa o cliente com transparência:
    > *"Olá, Marcos! Nosso expediente presencial encerrou às 18h e retornará amanhã às 08h. Já registrei sua solicitação para a equipe do Fiscal com prioridade. Logo no início da manhã nossa equipe dará sequência ao seu atendimento!"*
  * A conversa é roteada e já amanhece aberta na fila da equipe para atendimento no início do dia.

### 4.2 Suporte Nativo a Mensagens de Áudio (Multimodalidade)
* O cliente pode enviar áudio no WhatsApp sem restrições.
* O backend baixa o arquivo de áudio recebido via Chatwoot e encaminha para o modelo multimodal (Gemini / OpenAI Whisper).
* A IA transcreve, interpreta a intenção e responde em texto cordial:
  > *"Entendi perfeitamente seu áudio, Marcos! Você precisa da rescisão do colaborador..."*

### 4.3 Desambiguação de Múltiplas Empresas (Mesmo Telefone)
* Caso o telefone esteja vinculado a mais de uma empresa cadastrada no banco:
* A IA identifica as opções e pergunta com elegância:
  > *"Olá, Marcos! Que bom falar com você. Vi aqui que você responde pela **Construtora Alfa** e pela **Alfa Participações**. Sobre qual delas gostaria de falar hoje?"*
* Garante que a equipe do departamento receba a conversa com a ficha da empresa correta.

### 4.4 Proteção Anti-Loop (Sem Re-triagem)
* Antes de acionar a IA na Conta 1, o sistema verifica se o telefone já possui uma conversa **ABERTA** com a equipe de algum departamento (Conta 2 a 6).
* Havendo conversa ativa, a mensagem é entregue diretamente ao diálogo existente (via Relay), impedindo que a IA aborde o cliente novamente no meio de um atendimento em andamento.

### 4.5 Acolhimento e Repasse Nativo de Anexos (PDFs, Imagens, Documentos)
* **Envio Sem Mensagem de Texto (Turno 1):**
  * Quando o cliente envia apenas o arquivo (sem legenda/texto), a IA acolhe cordialmente acusando a recepção do documento:
    > *"Recebi o seu documento! Para qual departamento você gostaria de encaminhá-lo ou do que você precisa a respeito dele?"*
* **Preservação de Estado na Sessão:**
  * O backend faz o download dos bytes do anexo (`AiTriageAttachmentService`) e mantém acumulado na sessão ativa (`_session_states`).
* **Repasse VIP para o Departamento de Destino:**
  * No momento em que o atendimento é roteado (ex: Conta 5 - Fiscal), o sistema injeta os arquivos reais na nova conversa como **Nota Privada** (`is_private=True`).
  * Os operadores do departamento têm acesso visual imediato ao documento, podendo abrir ou baixar com 1 clique diretamente na timeline do atendimento.
  * O Briefing VIP executivo registra os arquivos preservados e vinculados à conversa.

### 4.6 Fluidez Conversacional & Saudação Única (Zero Repetição de Saudação/Nome)
* **Primeira Mensagem da Interação:**
  * Realiza a recepção acolhedora e contextualizada com a saudação de período (`Boa tarde, Marcos! Seja muito bem-vindo...`).
* **Mensagens Subsequentes (Diálogo em Andamento):**
  * É **terminantemente proibido** repetir a saudação de horário (`Boa tarde`, `Bom dia`) ou o vocativo repetitivo do cliente (`JANIO!`) a cada turno de resposta.
  * O tom de voz deve ser fluido, dinâmico e natural, como uma pessoa real conversando no WhatsApp:
    > *Cliente:* "Consigo falar com alguém do escritório por aqui?"  
    > *IA:* "Com certeza! Do que você precisa neste momento para eu te direcionar?"  
    > *Cliente:* "Não. Obrigado. Vou cancelar o chamado."  
    > *IA:* "Sem problemas, chamado cancelado. Qualquer coisa, estamos à disposição!"
* **Controle de Estado de Conversa:**
  * O backend identifica se a conversa já possui mensagens prévias enviadas pela IA no atendimento corrente (`ja_saudou=True`). Caso já tenha ocorrido a saudação inicial, o prompt instrui o modelo a responder diretamente sem saudar novamente.

### 4.7 Acolhimento de Agradecimento e Despedida Cordial (Anti-Vácuo)
* **Objetivo:** Impedir que o cliente sinta que ficou "no vácuo" ao enviar confirmações ou agradecimentos informais pós-roteamento ou fora de expediente (*"Ok. Obrigado"*, *"Show de bola"*, *"Jóia"*, *"Valeu!"*, *"Top"*, *"Combinado"*, *"Tranquilo"*).
* **Comportamento Nativo:**
  * Quando a mensagem de relay recebida é puramente uma cortesia ou despedida, o backend dispara uma resposta calorosa e humana no WhatsApp em milissegundos:
    * *Fins de semana:* *"Por nada, Marcos! Se precisar de mais alguma coisa, estamos à disposição. Tenha um excelente fim de semana! 😊"*
    * *Horário comercial:* *"Por nada, Marcos! Nossa equipe já está com a sua solicitação e dará sequência em breve. Tenha um excelente dia! 😊"*
    * *Noite / Madrugada:* *"Por nada, Marcos! Se precisar de mais alguma coisa, estamos por aqui. Tenha uma ótima noite e um bom descanso! 😊"*
  * A cortesia do cliente e a resposta automática são registradas também na conversa do departamento com Nota Privada para total visibilidade dos operadores.
  * **Proteção de Intenção:** Mensagens contendo perguntas (`?`), novas demandas ou mais de 7 palavras não disparam a despedida e são entregues integralmente aos analistas.
  * **Anti-Flood:** Intervalo mínimo de 120 segundos para evitar disparos repetidos.

---

## 5. Roteiro de Implementação Passo a Passo

### Passo 1: Busca e Enriquecimento Cadastral (CRM Nativo)
* Consulta nas tabelas `contatos` e `clientes` pelo número normalizado (E.164).
* Identifica nome, cargo, empresa vinculada e status. Se houver mais de uma empresa, prepara a lista para desambiguação.

### Passo 2: Criação do Serviço `AiTriageService`
Criar `app/services/central_atendimento/ai_triage_service.py`:
* Carrega chaves de API com segurança (Secret Manager / `.env`).
* Lida com texto, áudio e anexos.
* Injeta no prompt os dados do cliente, horário de expediente, histórico/turno da conversa (`ja_saudou`) e guardrails contra repetição de saudações e alucinações.
* Retorna estrutura determinística (área identificada, resposta ao cliente, resumo executivo, necessidade de fallback).

### Passo 3: Integração no Webhook do Chatwoot
Em `app/routers/webhook.py`:
* Checa proteção anti-loop (se já tem conversa aberta em departamento, ignora Conta 1).
* Se a conversa for da Conta 1 e cliente elegível: invoca `ai_triage_service`.
* Envia resposta no WhatsApp via `chatwoot_service.send_message(account_id=1, ...)`.

### Passo 4: Roteamento Interno Direto e Nota Privada à Equipe
Assim que a IA define `area_destino`:
1. Sincroniza contato na conta da equipe de destino;
2. Abre conversa com status `open` na fila geral do setor;
3. Injeta mensagem no Meta Webhook para abrir a janela de 24h;
4. Insere **Nota Privada com Ficha Completa** visível para os operadores:
   ```markdown
   📌 RESUMO DA TRIAGEM (IA):
   • Contato: Marcos da Silva (Gerente Financeiro)
   • Empresa: Construtora Alfa Ltda (CNPJ: 12.345.678/0001-90)
   • Setor Solicitado: Departamento Fiscal
   • Demanda: Solicitação de recálculo da guia do DAS
   • Horário da Triagem: 05/11/2026 às 14:10
   ```
5. Encerra a conversa de triagem na Conta 1.

### Passo 5: Mecanismo de Fallback Seguro
* Se o cliente digitar *"menu"*, *"atendente"* ou se a IA não identificar a intenção após 2 tentativas:
  * O sistema envia a lista formatada de departamentos (1 a 5);
  * Resposta numérica (1 a 5) roteia imediatamente para a respectiva equipe.

### Passo 6: Validação por Testes Automatizados (P0)
* Criação de `tests/test_ai_triage_service.py` com **100% de mocks** (zero requisições de rede externas):
  * Teste de detecção semântica e multi-empresa;
  * Teste de áudio mockado;
  * Teste de horário comercial vs. after-hours;
  * Teste de roteamento e injeção de nota privada;
  * Auditoria de tempo com `pytest --durations=10` (< 500ms por teste).

---

## 6. Estratégia de Desenvolvimento Seguro, Whitelist de Admins & Virada (P0)

### 6.1 Tratamento Especial para Números de Administradores (`ADMIN_PHONES`)
```python
ADMIN_PHONES = [
    "+5534999721001",  # Jânio Pontes (Admin Exclusivo de Testes)
]
```
1. **Fase Piloto / Canary (Homologação Exclusiva com ADMINs - Operação Ativa Protegida):**
   - Com `AI_TRIAGE_WHITELIST_ONLY=True`, **apenas os administradores** interagem com a IA no WhatsApp oficial (`+553433186219`).
   - 🛡️ **Preservação Total da Produção Atual (P0):** O Typebot permanece 100% ativo e intocado na Inbox da Conta 1 no Chatwoot para atender todos os clientes normalmente no formato atual. Nenhuma alteração de infraestrutura é feita durante a fase de testes.
   - ℹ️ **Comportamento Concorrente Conhecido no Piloto:** Devido ao acionamento nativo do Typebot na criação de novas conversas no Chatwoot, o número de teste do Administrador receberá o menu do Typebot simultaneamente à mensagem da IA na 1ª interação. Esse comportamento é exclusivo dos testes de ADMIN e cessa imediatamente na virada definitiva.
   - **Desvinculação Definitiva do Typebot:** Será executada **exclusivamente no momento da Virada de Chave (Cutover)**, quando a IA assumir 100% do tráfego.
2. **Fase Definitiva em Produção (Auditoria Contínua):**
   - Os administradores passam **pela mesma experiência normal da IA** vivida pelos clientes, permitindo auditar o tom de voz e assertividade no dia a dia.
   - **Comando `#reset`:** Se um Admin enviar `#reset`, o backend reinicia a sessão de triagem instantaneamente para novas simulações.

### 6.2 Roteiro da Virada de Chave (Cutover Seguro)
1. **Homologação Interna:** Testes validados pelos administradores via WhatsApp real.
2. **Desativação do Typebot no Chatwoot:** Na Caixa de Entrada principal (Conta 1), definir o Agente Bot como "Nenhum" (eliminando o disparo do menu legado).
3. **Janela de Baixo Movimento:** Virada executada fora do horário de expediente (07h45 ou após as 18h).
4. **Habilitação Global no SaaS:** No Cloud Run (`jp-saas-producao`), definir `AI_TRIAGE_ENABLED=True` e `AI_TRIAGE_WHITELIST_ONLY=False`.
5. **Monitoramento:** Acompanhamento ativo das primeiras interações na Central (`/atendimento`).

### 6.3 Plano de Rollback Imediato (< 30 segundos)
Se qualquer anomalia for detectada nos primeiros minutos:
1. Reativar o Agent Bot do Typebot na Inbox da Conta 1 no Chatwoot (ação de 2 cliques).
2. Setar `AI_TRIAGE_ENABLED=False` no backend.
*Operação restaura o fluxo legado imediatamente, com zero perda de mensagens.*

---

## 7. Estimativa de Custos, Performance & Infraestrutura

| Métrica | Estimativa | Comentário |
| :--- | :--- | :--- |
| **Latência Média por Resposta** | 0.8 a 1.8 segundos | Menor latência (elimina saltos de rede entre containers). |
| **Consulta ao Banco CRM** | < 5 milissegundos | Consulta indexada rápida por número de telefone. |
| **Consumo de Tokens** | ~600 a 1.100 tokens/atendimento | Entrada + contexto CRM + saída por sessão de triagem. |
| **Custo por Atendimento** | R$ 0,005 a R$ 0,009 | Menos de 1 centavo por triagem com Gemini Flash ou GPT-4o-mini. |
| **Custo Mensal (ex: 2.000 atendimentos)** | ~R$ 10,00 a R$ 20,00 / mês | Custo irrisório e previsível via Cloud Run / API Key. |
| **Impacto na VM de Produção** | **Carga Reduzida** | Container do Typebot desativado, liberando recursos da máquina. |

---

## 8. Checklist de Efetivação (100% Concluído)

- [x] **Mapeamento de Telefones:** Cadastrar os números em `ADMIN_PHONES` no backend (`+5534999721001` - Jânio Pontes).
- [x] **Implementação do Serviço:** Desenvolver consulta ao CRM e `ai_triage_service.py` com testes mockados e fuso horário BRT.
- [x] **Suporte Multimodal & Anexos:** Transcrição de áudio via Gemini e acolhimento estruturado de documentos/PDFs e fotos.
- [x] **Integração no Webhook:** Conectar `ai_triage_service` ao `POST /chatwoot` com proteção anti-loop e whitelist de admins (Passos 3 e 4).
- [x] **Configuração de Chave de API:** Configurada `GEMINI_API_KEY` e flags de ativação no ambiente (`.env`).
- [x] **Testes de Piloto (Canary):** Validados com sucesso pelos administradores (`AI_TRIAGE_WHITELIST_ONLY=True` e `AI_TRIAGE_ENABLED=True`).
- [x] **Desativação do Typebot na Conta 1:** Desvinculado o Agent Bot do Typebot da caixa de entrada principal no Chatwoot.
- [x] **Habilitação Global no SaaS:** Ativado `AI_TRIAGE_ENABLED=True` e `AI_TRIAGE_WHITELIST_ONLY=False` para todos os clientes.
- [x] **Regra Anti-Vácuo (Fechamento Cordial):** Implementada resposta acolhedora automática para confirmações coloquiais (*"Ok. Obrigado"*, *"Beleza"*, *"Jóia"*, *"Show"*, *"Top"*, *"Tranquilo"*).
- [x] **Acompanhamento Pós-Deploy e Homologação:** Validado em produção real com atendimento encaminhado ao departamento, injeção de Briefing VIP e encerramento cordial sem vácuo.
