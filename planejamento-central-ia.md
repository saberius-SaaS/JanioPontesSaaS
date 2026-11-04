# Planejamento Técnico: Central de Atendimento Interativa com IA & Roteamento Multi-Conta

> **Status:** Documento de Planejamento / Proposta Arquitetural  
> **Data:** 04/11/2026  
> **Escopo:** Central de Atendimento WhatsApp Oficial (`+553433186219`)  
> **Compatibilidade:** Chatwoot v3+, Typebot, FastAPI Backend, Meta Cloud API  

---

## 1. Visão Geral & Objetivos

Evoluir a triagem inicial da Central de Atendimento da **Jânio Pontes Contabilidade**, substituindo o menu puramente mecânico de opções por um primeiro atendimento conversacional de Inteligência Artificial:
1. **Atendimento Humanizado & Profissional:** Recepção calorosa, coleta clara da demanda e esclarecimento de dúvidas frequentes do escritório.
2. **Preservação Integral da Arquitetura Multi-Conta:** Manutenção estrita do roteamento existente para as contas isoladas de cada departamento (Diretoria, Societário, Pessoal, Fiscal e Contábil).
3. **Zero Disrupção Operacional (P0):** Nenhuma interrupção nos atendimentos ativos de clientes ou na rotina dos operadores da Central.
4. **Briefing Contextualizado (Passagem de Bastão):** O atendente humano do departamento já recebe a conversa acompanhada de um resumo executivo do que o cliente precisa, evitando a necessidade de reiniciar a triagem do zero.

---

## 2. Arquitetura do Sistema: Cenário Atual vs. Cenário com IA

```mermaid
flowchart TD
    subgraph Atual["Fluxo Atual (Estático)"]
        A1[Cliente envia WhatsApp] --> B1[Chatwoot Conta 1 - Principal]
        B1 --> C1[Typebot Bridge]
        C1 --> D1["Menu Fixo de Botões (1 a 5)"]
        D1 --> E1["POST /api/chatwoot/rotear-area"]
        E1 --> F1["Chatwoot Departamento (Contas 2 a 6)"]
        F1 --> G1[Atendente Humano assume]
    end

    subgraph Alvo["Fluxo Evoluído (IA Interativa)"]
        A2[Cliente envia WhatsApp] --> B2[Chatwoot Conta 1 - Principal]
        B2 --> C2[Typebot Bridge]
        C2 --> D2["Agente IA (Prompt + FAQ + Extração de Intenção)"]
        D2 -->|Dúvida simples sanada| H2[Encerramento cordial / Agradecimento]
        D2 -->|Identificou departamento| E2["POST /api/chatwoot/rotear-area\n(com resumo da demanda)"]
        D2 -->|Cliente pediu botões / humano| E2
        E2 --> F2["Chatwoot Departamento (Meta Webhook Injection + Janela 24h)"]
        F2 --> I2["Nota Privada com Briefing da IA"]
        I2 --> G2[Atendente Humano atende com contexto completo]
    end
```

---

## 3. Matriz Oficial de Mapeamento Departamental

A IA utilizará estas diretrizes semânticas para identificar o setor correto de destino e acionar os identificadores já suportados pelo backend:

| Departamento | Chave no Backend | Conta Chatwoot | Inbox ID | Telefone Meta | Palavras-chave / Escopo Semântico da IA |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Pessoal** | `PESSOAL` | Conta 4 | 15 | `+5534331862194` | Folha de pagamento, férias, rescisão, admissão, holerite, informe de rendimentos, FGTS, eSocial, ponto. |
| **Fiscal** | `FISCAL` | Conta 5 | 16 | `+5534331862195` | Apuração de impostos, DAS, emissão de NF, livros fiscais, ICMS, ISS, Simples Nacional, SPED Fiscal, retenções. |
| **Contábil** | `CONTABIL` | Conta 6 | 17 | `+5534331862196` | Balancete, DRE, conciliação bancária, fechamento de balanço, IRPJ, distribuição de lucros, contabilidade geral. |
| **Societário** | `SOCIETARIO` | Conta 3 | 14 | `+5534331862193` | Abertura de empresa, alteração contratual, encerramento/baixa, alvarás, certidões negativas (CND), Junta Comercial, CNPJ. |
| **Diretoria** | `DIRETORIA` | Conta 2 | 13 | `+5534331862192` | Parcerias, contratos de honorários, gerência geral, assuntos confidenciais, reclamações/elogios diretos. |

---

## 4. Roteiro de Implementação Passo a Passo (Opção Recomendada: Typebot + LLM)

A abordagem recomendada utiliza os blocos nativos de IA do próprio **Typebot** conectado ao backend atual, pois elimina riscos para a VM em produção e permite ajustes visuais rápidos de prompt.

### Passo 1: Elaboração do System Prompt e Blindagem da IA
Definir o prompt estruturado da IA no Typebot.

* **Tom de Voz:** Cordial, corporativo, direto, ágil e focado em contabilidade.
* **Informações Básicas Institucionais:**
  * Endereço físico e canais oficiais;
  * Horário de expediente presencial e remoto (Segunda a Sexta, 08h às 18h);
  * Formas seguras de envio de documentos (Portal do Cliente / e-mails setoriais).
* **Guardrails Críticos (Blindagem contra alucinações):**
  * ⚠️ *A IA NUNCA deve inventar valores de guias, cálculos de rescisão ou emitir pareceres tributários conclusivos.*
  * ⚠️ *Sempre que o cliente solicitar cálculos, envio de documentos ou análises técnicas, a IA deve acolher a demanda, resumir o assunto e direcionar para o especialista do setor correspondente.*

### Passo 2: Configuração dos Nós de IA no Typebot
No painel do Typebot Builder (`bot.janiopontes.com.br`):
1. **Bloco de Inicialização:** Acolhimento cordial com identificação de retorno ou novo contato.
2. **Bloco OpenAI / Gemini (Chat Completion / Tool Calling):**
   * Modelo recomendado: **Gemini 1.5 Flash** ou **GPT-4o-mini** (latência < 2 segundos, custo desprezível).
   * Temperatura: `0.2` a `0.3` (respostas precisas e determinísticas, sem devaneios).
   * Parâmetros de extração em variáveis do fluxo:
     * `var_area_destino`: Nome do setor padronizado (`PESSOAL`, `FISCAL`, `CONTABIL`, `SOCIETARIO`, `DIRETORIA`).
     * `var_resumo_demanda`: Breve síntese da necessidade do cliente (1 a 2 frases).
     * `var_nome_cliente`: Nome capturado durante o diálogo.
3. **Opção de Contingência (Escape de Botões):**
   * Se o cliente digitar "menu", "atendente" ou se a IA não identificar a intenção em até 2 iterações, o fluxo apresenta os botões tradicionais imediatamente como fallback.

### Passo 3: Disparo do Webhook Existente de Roteamento
Após a IA definir a área ou o cliente solicitar transferência, o Typebot dispara o bloco HTTP existente:
* **Método:** `POST`
* **URL:** `https://saas.janiopontes.com.br/api/chatwoot/rotear-area`
* **Headers:** `Content-Type: application/json`
* **Body:**
```json
{
  "area": "{{var_area_destino}}",
  "telefone": "{{var_telefone}}",
  "nome": "{{var_nome_cliente}}",
  "conversation_id": {{var_conversation_id}},
  "mensagem_inicial": "🤖 [Triagem IA]: {{var_resumo_demanda}}"
}
```

*Nota Técnica:* O backend FastAPI já aceita `mensagem_inicial` no schema `RouteAreaRequest` e a injeta via Meta Webhook diretamente na caixa do departamento de destino, abrindo a janela de 24h automaticamente.

### Passo 4: Enriquecimento com Nota Privada (Briefing do Atendente)
Para que o atendente humano tenha uma visão ainda mais limpa sem poluir o histórico de mensagens públicas do cliente:
* O backend (em `chatwoot_router.py`) pode registrar automaticamente uma Nota Privada na conversa recém-aberta no departamento com o resumo da triagem:
```markdown
📌 RESUMO DA TRIAGEM DA IA:
• Cliente: {nome} ({telefone})
• Demanda: {resumo_demanda}
• Setor Solicitado: {area_destino}
• Horário da Triagem: {data_hora}
```

### Passo 5: Testes em Ambiente Controlado (Sem Disrupção da Produção)
1. **Teste em Sandbox no Typebot:** Executar o fluxo pelo botão "Preview" do Typebot Builder, simulando diferentes frases de clientes:
   * *"Preciso emitir a folha de pagamento do mês passado"* ➔ Deve mapear para `PESSOAL`.
   * *"Quero abrir uma filial em Uberlândia"* ➔ Deve mapear para `SOCIETARIO`.
   * *"Minha guia do Simples venceu, como faço?"* ➔ Deve mapear para `FISCAL`.
   * *"Quero falar com a diretoria"* ➔ Deve mapear para `DIRETORIA`.
2. **Teste com Número de WhatsApp de Teste:** Executar 2 a 3 chamadas pontuais em um número de celular da equipe para validar:
   * O encerramento da atuação do bot na Conta 1;
   * A injeção correta da mensagem na conta setorial;
   * O status `can_reply: True` e a liberação de digitação para o operador.

---

## 5. Estimativa de Custos e Performance

| Métrica | Estimativa | Comentário |
| :--- | :--- | :--- |
| **Latência Média por Resposta** | 1.2 a 2.5 segundos | Perfeita para WhatsApp (não gera sensação de atraso). |
| **Consumo de Tokens** | ~600 a 1.200 tokens/atendimento | Entrada + saída combinadas por sessão de triagem. |
| **Custo por Atendimento** | R$ 0,005 a R$ 0,01 | Menos de 1 centavo por triagem com GPT-4o-mini ou Gemini Flash. |
| **Custo Mensal (ex: 2.000 atendimentos)** | ~R$ 15,00 a R$ 25,00 / mês | Irrisório frente ao ganho operacional de triagem. |

---

## 6. Checklist de Ativação Futura

- [ ] **Configuração de Chave de API:** Gerar API Key na OpenAI ou Google AI Studio e cadastrar no Typebot.
- [ ] **Validação de Prompts e Regras:** Revisar o texto de boas-vindas e limites técnicos com a equipe do escritório.
- [ ] **Criação de Versão Duplicada do Typebot:** Criar cópia do bot atual (`atendimento-v2-ia`) para nunca editar diretamente a versão em produção.
- [ ] **Testes de Roteamento:** Testar o disparo do webhook de homologação para todos os 5 setores.
- [ ] **Virada de Chave:** Alterar o `TYPEBOT_ID` na VM ou chavear a versão publicada no Typebot em horário programado.
- [ ] **Acompanhamento Pós-Deploy:** Monitorar os primeiros 15 minutos de chamados no Dashboard da Central (`/atendimento`).

