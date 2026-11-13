# Planejamento Técnico: Módulo de Gestão Financeira & Limites de Faturamento para MEIs

> **Status:** Documento de Planejamento e Especificação Arquitetural (Aprovado para Especificação Detalhada)  
> **Data:** 13/11/2026  
> **Autor/Especialista:** Project Planner & Software Architect  
> **Sistema Alvo:** SaaS Jânio Pontes Contabilidade (FastAPI + PostgreSQL + Jinja2 + Tailwind CSS v4)  
> **Público:** Carteira de Microempreendedores Individuais (MEIs) e Equipe Contábil/Fiscal  

---

## 1. Visão Geral & Contexto do Negócio

### 1.1 O Desafio
O Microempreendedor Individual (MEI) é uma das categorias mais volumosas da carteira de clientes, porém apresenta o maior índice de desorganização financeira:
1. **Mistura de Contas (PF vs. PJ):** O empreendedor mistura despesas pessoais com operacionais, dificultando a apuração do fluxo de caixa e da parcela isenta no IRPF.
2. **Risco Crítico de Desenquadramento Inadvertido:** O MEI ultrapassa o teto de faturamento (R$ 81.000,00 anual ou proporcional) sem perceber, sendo surpreendido com desenquadramento retroativo, multas e tributação retroativa pelo Simples Nacional.
3. **Sobrecarga do Escritório:** A equipe contábil despende horas no final do ano ou no encerramento da DASN-SIMEI cobrando extratos, somando notas manuais e preenchendo o *Relatório Mensal das Receitas Brutas* às pressas.
4. **Insegurança no IRPF do Titular:** Na época do IRPF, calcular o que é rendimento isento vs. rendimento tributável gera dúvidas, retrabalho e risco de malha fina.

### 1.2 A Solução Proposta
Criar um **Módulo Nativo de Gestão MEI (`/gestao-mei`)** integrado ao ecossistema do SaaS, permitindo à equipe do escritório:
- **Alimentação Ágil & Inteligente:** Importar extratos OFX (Nubank PJ, Inter, Cora, C6, Mercado Pago) ou processar extratos em PDF com tela de conciliação assistida e digitação rápida.
- **Termômetro de Faturamento em Tempo Real:** Monitorar a carteira inteira através de painel visual com projeção preditiva de encerramento do exercício e alertas graduados de risco (Verde, Amarelo, Laranja e Vermelho).
- **Relatório Mensal das Receitas Brutas (Resolução CGSN nº 140/2018):** Gerar automaticamente o relatório oficial em PDF pronto para assinatura e arquivamento legal.
- **Motor de Apuração do IRPF do Titular:** Calcular a parcela isenta (8%, 16%, 32%) e os lucros distribuídos, comparando com o lucro contábil apurado pelo Livro Caixa (isenção de até 100% com escrituração regular).
- **Consolidador DASN-SIMEI:** Dados anuais prontos para a declaração anual sem necessidade de reprocessamento manual.

---

## 2. Regras Tributárias e Legislação Vigente (CGSN & IRPF)

### 2.1 Limite Anual e Limite Proporcional
- **Teto Anual Base:** **R$ 81.000,00** para empresas ativas durante os 12 meses do ano-calendário.
- **Limite Proporcional no Ano de Abertura:**  
  $$\text{Limite Proporcional} = \text{Meses Ativos (incluindo mês de abertura)} \times R\$\;6.750,00$$
  *Exemplo:* MEI aberto em setembro possui 4 meses de atividade no ano (set, out, nov, dez). Limite = $4 \times 6.750 = R\$\;27.000,00$.

### 2.2 Faixas de Risco e Consequências Tributárias
| Faixa | Percentual Atingido | Status Visual | Impacto & Ação Recomendada |
| :--- | :--- | :--- | :--- |
| **Normal** | 0% a 79,9% | 🟢 **Verde** | Operação regular. Nenhuma restrição. |
| **Atenção** | 80% a 99,9% | 🟡 **Amarelo** | Alerta preventivo. Monitoramento quinzenal de emissão de notas e avisos ao cliente. |
| **Excesso Leve (Até 20%)** | 100,01% a 120% (Até R$ 97,2k) | 🟠 **Laranja** | Desenquadramento a partir de **1º de janeiro do ano seguinte**. Gera DAS complementar pelo excesso de receita no PGDAS-D. |
| **Excesso Grave (> 20%)** | Acima de 120% (> R$ 97,2k) | 🔴 **Vermelho** | **Desenquadramento RETROATIVO** ao início do ano ou data de abertura. Tributação de todas as receitas pelo Simples Nacional com acréscimos legais. |

### 2.3 Cálculo da Parcela Isenta no IRPF do Titular (Art. 14 da LC 123/2006)
A legislação prevê dois caminhos para a distribuição de lucros ao titular pessoa física:
1. **Regra Padrão (Sem Contabilidade Formal - Lucro Presumido):**
   - Aplica-se percentual sobre a Receita Bruta Anual:
     - **8%** para Comércio, Indústria e Transporte de Cargas.
     - **16%** para Transporte de Passageiros.
     - **32%** para Prestação de Serviços em geral.
   - Memória de Cálculo:
     $$\text{Lucro Real da Operação} = \text{Receita Bruta} - \text{Despesas Operacionais Comprovadas}$$
     $$\text{Parcela Isenta do IRPF} = \text{Receita Bruta} \times \text{Percentual Presumido}$$
     $$\text{Rendimento Tributável no IRPF} = \max(0, \text{Lucro Real} - \text{Parcela Isenta})$$
2. **Regra de Ouro da Contabilidade (Com Livro Caixa Escriturado no SaaS):**
   - Se o escritório mantiver o Livro Caixa escriturado e conciliado no módulo, **100% do lucro contábil comprovado pode ser distribuído como rendimento ISENTO** ao titular na declaração de IRPF, sem incidência de imposto de renda pessoa física!
   - O módulo apresentará ambas as apurações, destacando a economia tributária gerada pelo escritório.

### 2.4 Segregação Oficial do Relatório Mensal de Receitas (CGSN nº 140/2018)
Toda receita bruta mensal deve ser classificada nos 6 quadrantes legais:
1. Revenda de mercadorias (Comércio) **sem** emissão de documento fiscal.
2. Revenda de mercadorias (Comércio) **com** emissão de documento fiscal.
3. Venda de produtos industrializados (Indústria) **sem** documento fiscal.
4. Venda de produtos industrializados (Indústria) **com** documento fiscal.
5. Prestação de serviços **sem** emissão de documento fiscal.
6. Prestação de serviços **com** emissão de documento fiscal.

---

## 3. Arquitetura Técnica & Integração no SaaS

```mermaid
flowchart TD
    subgraph Entrada["1. Ingestão de Dados Financeiros (Escritório)"]
        A1["Extratos OFX (Nubank, Inter, Cora, C6, MP)"] --> B1[OFX Parser Service]
        A2["Extratos em PDF / Imagens"] --> B2[PDF Table Extractor / Parser]
        A3["Digitação Rápida Assistida"] --> B3[Formulário Ágil com Atalhos]
    end

    subgraph Core["2. Camada de Negócio (app/services/mei/)"]
        B1 & B2 & B3 --> C1[MeiCaixaService]
        C1 --> D1[MeiFaturamentoService]
        C1 --> D2[MeiIrpfService]
        D1 -->|Cálculo Proporcional & Teto| E1[Termômetro & Análise Preditiva]
        C1 -->|Agrupamento CGSN| E2[Gerador Relatório Mensal CGSN]
        D2 -->|LC 123/06 Art 14| E3[Demonstrativo IRPF Titular]
        D1 -->|Gatilhos 80% / 100%| E4[Serviço de Alertas & Notificações]
    end

    subgraph Banco["3. Persistência PostgreSQL (Multi-Tenant & RLS)"]
        C1 & D1 & D2 --> F1[(mei_movimentacoes_caixa)]
        C1 & D1 & D2 --> F2[(mei_controles_anuais)]
        C1 & D1 & D2 --> F3[(mei_relatorios_mensais)]
        F1 & F2 & F3 -.->|Chave Estrangeira| F4[(clientes)]
    end

    subgraph Saida["4. Interfaces e Saídas (app/templates/gestao_mei/)"]
        E1 --> G1["Painel Geral da Carteira MEI (/gestao-mei)"]
        E1 --> G2["Ficha do MEI & Livro Caixa (/gestao-mei/cliente/{id})"]
        E2 --> G3["PDF Oficial do Relatório Mensal CGSN"]
        E3 --> G4["Espelho IRPF (Isento vs Tributável)"]
        E4 --> G5["Alertas WhatsApp / E-mail"]
```

---

## 3.5 Motor de Conciliação Inteligente & Classificação Hiper-Ágil (Zero Burocracia)

Classificar linha por linha de extratos é o maior gargalo operacional de qualquer escritório contábil. Para transformar essa tarefa em um fluxo de alta performance e baixíssimo esforço, o módulo implementa **5 Pilares de Automação Inteligente**:

```mermaid
flowchart LR
    A[Extrato OFX / PDF] --> B{1. Dicionário Bancário Padrão}
    B -- Não casou --> C{2. Regras de Aprendizado Histórico}
    C -- Não casou --> D{3. Match Cruzado com NF-e / NFS-e}
    D -- Não casou --> E[4. Agrupamento em Lote & Sugestão IA]
    
    B & C & D --> F[Linhas Pré-Classificadas em Verde 80%+]
    E --> G[5. Esteira Rápida - 1 Clique ou Teclado]
    G --> H[(Livro Caixa Conciliado)]
```

### Pilar 1: Dicionário Padrão de Padrões Bancários (Nativo Out-of-the-Box)
O sistema já nasce com uma base robusta de expressões comuns de extratos bancários nacionais:
- **Tributos:** `DAS`, `SIMPLES NACIONAL`, `PGTO TRIBUTO`, `RECEITA FEDERAL` $\rightarrow$ Classificado automaticamente como `TRIBUTO_DAS`.
- **Despesas Bancárias:** `TARIFA`, `MANUT CONTA`, `IOF`, `PACOTE SERVICOS`, `TAXA PIX` $\rightarrow$ `DESPESA_OPERACIONAL / Tarifas Bancárias`.
- **Adquirentes & Maquininhas:** `CIELO`, `REDE`, `STONE`, `PAGSEGURO`, `SUMUP`, `GETNET` $\rightarrow$ Classificado como `ENTRADA` da atividade principal do MEI.
- **Utilidades & Telecom:** `VIVO`, `CLARO`, `TIM`, `ENEL`, `CEMIG`, `SABESP`, `CPFL` $\rightarrow$ `DESPESA_OPERACIONAL / Utilidades`.
- **Retiradas do Titular:** Transferências com mesma titularidade para CPF do titular ou descrições contendo o nome do responsável $\rightarrow$ `RETIRADA_TITULAR`.

### Pilar 2: Auto-Aprendizado Contínuo (O Sistema Aprende com Cada Clique)
- Sempre que o operador classificar manualmente uma linha não reconhecida (ex: *"POSTO IPIRANGA 21"* $\rightarrow$ *"Combustível"*), o sistema armazena a regra na tabela `mei_regras_classificacao`.
- Nas próximas importações do mesmo cliente (ou de toda a base MEI), o sistema aplica a regra aprendida, elevando a taxa de automação para mais de **85% das linhas**.

### Pilar 3: Agrupamento em Lote com 1 Clique (Batch Actions)
- Ao importar um extrato de 100 linhas, em vez de exibir 100 linhas soltas, o sistema cria **agrupadores inteligentes**:
  - *“Encontramos 24 recebimentos via PIX de pessoas físicas (Total R$ 4.820,00). Sugestão: Prestação de Serviços sem NF.”*
  - O operador clica no botão **“Aprovar Todos (24)”** com apenas 1 clique.

### Pilar 4: Cruzamento Automático com Notas Fiscais Emitidas (Match Inteligente)
- O motor consulta as notas fiscais (NFS-e e NF-e) emitidas pelo MEI na competência.
- Faz o cruzamento por proximidade de data ($\pm 3$ dias) e valor exato:
  - Pix de R$ 1.500,00 no dia 12 bate com a NFS-e nº 45 emitida no dia 11 $\rightarrow$ O sistema classifica como `SERVICO_COM_NF`, vincula o número da nota e marca como conciliado.
  - Entradas sem documento fiscal correspondente são direcionadas para a categoria legal `SERVICO_SEM_NF` ou `COMERCIO_SEM_NF`.

### Pilar 5: Modo "Esteira Rápida" (Zero Mouse, 100% Teclado)
- Para as linhas residuais que exigirem decisão manual humana, a interface conta com atalhos intuitivos de teclado:
  - Teclas `1` a `6`: Seleção direta dos 6 quadrantes legais CGSN.
  - Tecla `D`: Despesa Operacional | Tecla `T`: Retirada Titular | Tecla `G`: Guia DAS.
  - Tecla `Enter`: Confirma e salta para a próxima linha instantaneamente (< 200ms por item).
- Um extrato mensal inteiro pode ser conciliado em **menos de 2 minutos**.

---

## 3.6 Ciclo de Vida do Extrato Enviado pelo Cliente & Notificações Internas

### 3.6.1 Princípio da Auditoria Prévia (Zero Atualização Precipitada)
**O portal do cliente NUNCA é atualizado automaticamente antes da revisão da equipe contábil.**
- **Motivo de Segurança:** Extratos brutos contêm transferências entre contas do próprio titular (PF $\leftrightarrow$ PJ), estornos, devoluções de vendas ou aportes de capital que, se somados sem auditoria, inflariam falsamente a receita bruta e disparariam alertas incorretos de desenquadramento do MEI.
- **Transparência para o Cliente:**
  - Assim que o MEI faz o upload no Portal, o status é exibido como:  
    🟡 *“Extrato recebido com sucesso em DD/MM às HH:MM. Em conciliação pela equipe contábil.”*
  - Os gráficos de faturamento, saldo e limites **mantêm os números da última competência auditada**.
  - Somente após o clique do operador em **“Aprovar & Publicar no Portal”**, o status muda para 🟢 *“Conciliado & Disponível”*, liberando os novos números e o Relatório Mensal oficial em PDF.

### 3.6.2 Como a Equipe Interna é Notificada (Tríplice Aviso)
Para garantir que nenhum extrato fique esquecido na fila:

1. **Badge Pulsante no Menu Lateral (`base.html`):**
   - O item **"Gestão MEI & Limites"** ganha um badge numérico visual âmbar/vermelho com a contagem de extratos pendentes de conciliação (ex: `[ 3 ]`).
2. **Notificação no Sininho do Topo (`header`):**
   - Disparo de aviso interno: *“Novo extrato enviado por [Nome do MEI / Razão Social] (Competência MM/AAAA). Clique para conciliar.”*
3. **Geração Automática de Tarefa Operacional:**
   - O sistema cria automaticamente uma tarefa interna rápida atribuída ao responsável contábil do cliente (`contabil` cadastrado na ficha do cliente) com prazo padrão de 48h úteis para validação da esteira rápida.
4. **Filtro Rápido no Painel (`/gestao-mei`):**
   - Aba em destaque no topo do painel: **“Extratos Pendentes de Conciliação (N)”**, permitindo ao time abrir a esteira rápida e liquidar a fila com poucos cliques.

---

## 4. Modelagem de Dados Relacional (PostgreSQL)

Seguindo o padrão do sistema (`TenantMixin`, UUIDs nativos, índices otimizados e auditoria):

### 4.1 Tabela `mei_parametros_fiscais` (Tabela de Vigência e Limites Legais)
Garante **zero código fixo (zero hardcode)** e suporte a mudanças na legislação (como PLP 108/2021 ou novas resoluções do CGSN):
- `id`: UUID (PK)
- `tenant_id`: UUID (Multi-tenant)
- `ano_calendario`: Integer (indexed, ex: 2025, 2026, 2027)
- `teto_anual`: Numeric(12, 2) (padrão atual: R$ 81.000,00)
- `teto_mensal_proporcional`: Numeric(12, 2) (padrão atual: R$ 6.750,00)
- `tolerancia_excesso_percentual`: Numeric(5, 2) (padrão: 20.00% — teto até R$ 97.200,00)
- `aliquota_presuncao_comercio`: Numeric(5, 2) (padrão: 8.00%)
- `aliquota_presuncao_transporte`: Numeric(5, 2) (padrão: 16.00%)
- `aliquota_presuncao_servicos`: Numeric(5, 2) (padrão: 32.00%)
- `descricao_legislacao`: String(255) (Ex: *"Resolução CGSN nº 140/2018 - Limite R$ 81k"*)
- `ativo`: Boolean (default True)
- `created_at`, `updated_at`: Timestamps

### 4.2 Tabela `mei_controles_anuais`
Armazena os parâmetros e indicadores do exercício de cada MEI:
- `id`: UUID (PK)
- `tenant_id`: UUID (Multi-tenant)
- `cliente_id`: UUID (FK `clientes.id`, indexed)
- `parametro_fiscal_id`: UUID (FK `mei_parametros_fiscais.id`)
- `ano_calendario`: Integer (ex: 2026)
- `data_inicio_atividade`: Date (para cálculo de proporcionalidade)
- `meses_ativos`: Integer (1 a 12)
- `limite_faturamento_anual`: Numeric(12, 2) (apurado com base nos parâmetros vigentes)
- `faturamento_acumulado`: Numeric(12, 2)
- `despesas_acumuladas`: Numeric(12, 2)
- `lucro_contabil_acumulado`: Numeric(12, 2)
- `percentual_atingido`: Numeric(5, 2)
- `status_limite`: String(20) (`REGULAR`, `ATENCAO`, `EXCESSO_LEVE`, `EXCESSO_GRAVE`)
- `created_at`, `updated_at`: Timestamps

### 4.3 Tabela `mei_movimentacoes_caixa`
Registro detalhado do Livro Caixa:
- `id`: UUID (PK)
- `tenant_id`: UUID
- `cliente_id`: UUID (FK `clientes.id`, indexed)
- `data_movimento`: Date (indexed)
- `tipo`: String(10) (`ENTRADA` ou `SAIDA`)
- `valor`: Numeric(12, 2)
- `origem_receita`: String(30) (Obrigatório se ENTRADA: `COMERCIO_SEM_NF`, `COMERCIO_COM_NF`, `INDUSTRIA_SEM_NF`, `INDUSTRIA_COM_NF`, `SERVICO_SEM_NF`, `SERVICO_COM_NF`)
- `natureza_saida`: String(30) (Se SAIDA: `DESPESA_OPERACIONAL`, `COMPRA_MERCADORIA`, `RETIRADA_TITULAR`, `TRIBUTO_DAS`, `OUTROS`)
- `descricao`: String(255)
- `categoria`: String(50) (Ex: `Aluguel`, `Material de Consumo`, `Combustível`, `Telefonia`)
- `numero_documento`: String(100) (Nº da NF, recibo ou autenticação)
- `origem_registro`: String(20) (`MANUAL_ESCRITORIO`, `IMPORTACAO_OFX`, `IMPORTACAO_PDF`)
- `conciliado`: Boolean (default True)
- `created_at`, `updated_at`: Timestamps

### 4.4 Tabela `mei_relatorios_mensais`
Consolidação do Relatório Mensal de Receitas Brutas (fechamento oficial):
- `id`: UUID (PK)
- `tenant_id`: UUID
- `cliente_id`: UUID (FK `clientes.id`)
- `competencia`: String(7) (Formato `AAAA-MM`, ex: `2026-10`)
- `comercio_sem_nf`, `comercio_com_nf`: Numeric(12, 2)
- `industria_sem_nf`, `industria_com_nf`: Numeric(12, 2)
- `servico_sem_nf`, `servico_com_nf`: Numeric(12, 2)
- `total_receita_bruta`: Numeric(12, 2)
- `total_despesas`: Numeric(12, 2)
- `lucro_apurado`: Numeric(12, 2)
- `status`: String(20) (`RASCUNHO`, `FECHADO`, `ASSINADO`)
- `data_fechamento`: Date
- `gerado_por`: UUID (FK `usuarios.id`)

### 4.5 Tabela `mei_regras_classificacao`
Memória de auto-aprendizado de padrões para conciliação automática:
- `id`: UUID (PK)
- `tenant_id`: UUID
- `cliente_id`: UUID (FK `clientes.id`, nullable — se NULL aplica a toda a carteira; se preenchido é específica daquele MEI)
- `padrao_texto`: String(100) (termo-chave indexado, ex: `POSTO IPIRANGA`, `TARIFA PIX`, `MERCADO PAGO`)
- `tipo`: String(10) (`ENTRADA` ou `SAIDA`)
- `origem_receita`: String(30) (se ENTRADA: `COMERCIO_...`, `SERVICO_...`)
- `natureza_saida`: String(30) (se SAIDA: `DESPESA_OPERACIONAL`, `RETIRADA_TITULAR`, `TRIBUTO_DAS`, etc.)
- `categoria`: String(50) (ex: `Combustível`, `Despesas Bancárias`, `Pró-Labore`)
- `prioridade`: Integer (default 10)
- `ativo`: Boolean (default True)
- `created_at`, `updated_at`: Timestamps

---

## 5. Rotas do Router FastAPI (`app/routers/gestao_mei.py`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/gestao-mei` | Painel Geral da Carteira MEI (termômetros, filtros e cards de resumo) |
| `GET` | `/gestao-mei/cliente/{id}` | Ficha do MEI: Livro Caixa, gráficos e abas de relatórios |
| `POST` | `/gestao-mei/cliente/{id}/movimentacoes` | Lançamento manual de entrada ou saída |
| `DELETE`| `/gestao-mei/movimentacoes/{mov_id}` | Exclusão de movimentação do caixa |
| `POST` | `/gestao-mei/cliente/{id}/importar-ofx` | Processamento de arquivo OFX com tela de conciliação |
| `POST` | `/gestao-mei/cliente/{id}/importar-pdf` | Processamento de extrato em PDF |
| `POST` | `/gestao-mei/cliente/{id}/fechar-mes` | Consolidação do Relatório Mensal da competência |
| `GET` | `/gestao-mei/cliente/{id}/relatorio-mensal-pdf` | Geração do PDF oficial do Relatório Mensal CGSN |
| `GET` | `/gestao-mei/cliente/{id}/demonstrativo-irpf` | Memória de cálculo da Parcela Isenta vs Tributável |

---

---

## 6. Navegação & Layout no SaaS (`base.html`)

O módulo terá entrada de destaque no menu lateral principal da aplicação:
```html
<a href="/gestao-mei" class="nav-btn flex items-center w-full px-4 py-2.5 rounded-lg text-[13px] font-medium transition-all hover:bg-white/10 no-underline text-slate-200 hover:text-white group">
  <i class="fa-solid fa-store w-5 text-center text-amber-300/80 group-hover:text-amber-300 transition-colors"></i>
  <span class="ml-2.5">Gestão MEI & Limites</span>
  <span id="badge-mei-atencao" class="hidden bg-amber-500 text-white text-[9px] font-bold px-1.5 py-0.5 rounded-full shadow-sm ml-auto"></span>
</a>
```

---

## 7. Design System, Arquitetura Visual & Experiência do Usuário (UI/UX Premium)

Para atender ao rigor estético e à exigência de **alta modernidade e intuitividade**, o módulo segue padrões de excelência visual aplicados em fintechs de ponta:

### 7.1 Diretrizes e Tokens Visuais
- **Paleta Cromática Funcional (Zero Roxo Genérico):**
  - **JP Navy & Slate:** `bg-slate-900`, `text-slate-800` (sobriedade corporativa e contraste).
  - **Emerald:** `emerald-500/600` para status regular, receitas e limites confortáveis.
  - **Amber:** `amber-500` para zona de alerta (80% a 100%) e extratos pendentes.
  - **Rose:** `rose-500/600` para excesso de faturamento e despesas.
  - **Sky/Indigo:** `sky-500` para ações de conciliação e botões primários.
- **Micro-interações:** Hover suave em cards (`card-premium`), shimmer loaders durante o processamento de extratos e transições de 200ms em modais assíncronos.
- **Tipografia:** Fonte *Inter*, com números contábeis formatados em mono-espaçamento alinhado (`font-mono`) para leitura limpa de valores em reais.

---

### 7.2 Painel Interno do Escritório (`/gestao-mei`): Visão Completa da Carteira
Desenvolvido para máxima produtividade da equipe fiscal/contábil:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  GESTAO MEI & LIMITES DE FATURAMENTO                                   [+ Novo MEI]   │
│  Acompanhe o faturamento anual, concilie extratos e previna desenquadramentos da carteira  │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  [ CARDS DE KPI TOPO ]                                                                 │
│  ┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐ │
│  │ 48 MEIs Ativos   │ │ 37 Limite Seguro │ │ 9 Alerta (>80%)  │ │ 3 Pendentes Conc.│ │
│  │ Carteira 2026    │ │ 🟢 < 80% do teto │ │ 🟡 Ação preventiva│ │ ⏳ Extratos novos│ │
│  └──────────────────┘ └──────────────────┘ └──────────────────┘ └──────────────────┘ │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  FILTROS: [ Todos (48) ] [ Seguros (37) ] [ Em Alerta (9) ] [ Extratos Pendentes (3) ]   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  TABELA DINÂMICA DA CARTEIRA:                                                         │
│  Razão / Fantasia    │ CNPJ          │ Faturado Ano  │ Barra Termômetro │ Projeção │ Ações│
│  ───────────────────────────────────────────────────────────────────────────────────────│
│  Oficina Auto Peças  │ 12.345.../01  │ R$ 68.400,00  │ [████████░░] 84% │ R$ 82k ⚠️│ [Abrir]│
│  Studio Beleza VIP   │ 98.765.../01  │ R$ 34.200,00  │ [████░░░░░░] 42% │ R$ 51k 🟢│ [Abrir]│
│  Construções Alfa    │ 45.678.../01  │ R$ 12.000,00  │ [Extrato Novo ⏳] │   --     │[Conciliar]│
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Sparklines & Termômetros:** Cada linha da tabela exibe a barra proporcional de consumo do teto com cores dinâmicas que mudam de verde para amarelo e vermelho conforme a proximidade do teto.
- **Projeção Preditiva:** Cálculo em tempo real da média mensal multiplicada pelos meses restantes, alertando antes que o cliente ultrapasse o limite.
- **Esteira de Conciliação Rápida:** Modal sem distração, com exibição lado a lado (linhas do extrato vs. sugestões inteligentes) e suporte total a atalhos numéricos de teclado.

---

### 7.3 Portal do Cliente MEI (`/portal/meu-mei`): Elegância & Valor Percebido
Desenvolvido com foco **mobile-first**, oferecendo uma experiência premium ao empreendedor:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  PORTAL DO CLIENTE — PAINEL MEI & CAIXA                                                │
│  Olá, Marcos! Acompanhe o limite e a saúde financeira da sua empresa.                  │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────────────────────────────────┐  │
│  │  🎯 TERMÔMETRO DO SEU MEI (ANO 2026)                                             │  │
│  │                                                                                  │  │
│  │     Faturado até agora: R$ 52.300,00                                             │  │
│  │     [████████████████████░░░░░░░░░░░░] 64,5%                                     │  │
│  │     Limite Anual Permitido: R$ 81.000,00                                         │  │
│  │                                                                                  │  │
│  │  🟢 Situação Regular: Você ainda pode faturar R$ 28.700,00 até 31 de Dezembro.    │  │
│  └──────────────────────────────────────────────────────────────────────────────────┘  │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  ┌────────────────────────────────────────┐  ┌─────────────────────────────────────┐  │
│  │  📤 ENVIAR EXTRATO BANCÁRIO            │  │  💎 SEU LUCRO ISENTO DE IRPF        │  │
│  │  Envie seu arquivo OFX ou PDF          │  │  Graças à escrituração da contabilidade,│  │
│  │  [ Arraste ou clique para enviar ]     │  │  você tem R$ 38.400,00 ISENTOS      │  │
│  │  Status: Outubro/2026 Conciliado 🟢    │  │  de imposto na sua Pessoa Física!   │  │
│  └────────────────────────────────────────┘  └─────────────────────────────────────┘  │
├────────────────────────────────────────────────────────────────────────────────────────┤
│  RELATÓRIOS OFICIAIS DISPONÍVEIS:                                                      │
│  📄 Relatório Mensal Out/2026 (PDF) [Baixar]  │  📄 Declaração DASN-SIMEI 2025 [Baixar] │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Linguagem Acolhedora e Sem Burocracia:** Textos claros e encorajadores que substituem termos contábeis densos por orientações práticas de gestão.
- **Card de Valor da Contabilidade (Isenção IRPF):** Destaca o benefício real que o escritório entrega, fortalecendo a fidelização do cliente e justificando os honorários mensais.
- **Download Instantâneo:** Relatórios oficiais da Receita Federal formatados e prontos para download no celular a qualquer momento.

---

## 8. Roadmap de Implementação em 4 Fases

```mermaid
gantt
    title Roadmap de Execução: Módulo Financeiro MEI
    dateFormat  YYYY-MM-DD
    section Fase 1 - Dados & Core
    Modelos de Banco & Migração Segura          :f1_1, 2026-11-17, 3d
    MeiCaixaService & Limites Proporcionais     :f1_2, after f1_1, 4d
    Motor de Cálculo IRPF Titular               :f1_3, after f1_2, 3d
    Testes Unitários Síncronos & Mocks          :f1_4, after f1_3, 3d

    section Fase 2 - UI Escritório
    Painel Geral da Carteira MEI (/gestao-mei)  :f2_1, after f1_4, 4d
    Ficha do MEI & Livro Caixa Interativo       :f2_2, after f2_1, 4d
    Importador Duplo (OFX & Parser PDF)         :f2_3, after f2_2, 4d

    section Fase 3 - Compliance & PDFs
    Gerador do Relatório Mensal CGSN Oficial    :f3_1, after f2_3, 3d
    PDF do Relatório Mensal com Assinatura      :f3_2, after f3_1, 3d
    Demonstrativo do IRPF do Titular em PDF     :f3_3, after f3_2, 2d

    section Fase 4 - Alertas & Expansão
    Motor de Alertas (80%/100% WhatsApp/Mail)   :f4_1, after f3_3, 3d
    Acesso Simplificado no Portal do Cliente    :f4_2, after f4_1, 4d
    Piloto com Carteira Real de MEIs            :f4_3, after f4_2, 4d
```

---

## 9. Diretrizes de Qualidade e Governança (P0)

1. **Rigor e Precisão Tributária:** Fórmulas de limite proporcional testadas com 100% de cobertura contra todas as competências de abertura.
2. **Performance Sem Gargalos:** Índices compostos `(tenant_id, cliente_id, data_movimento)`, respostas do painel < 200ms.
3. **Padrão de Interface do SaaS:** Modais assíncronos (`await showConfirm`), avisos via `showToast()`, layout responsivo em Tailwind CSS v4 sem dependências pesadas.
4. **Isolamento de Testes (Zero Network Calls):** 100% dos testes síncronos executando corrotinas com `asyncio.run()`, execução pontual < 500ms.
