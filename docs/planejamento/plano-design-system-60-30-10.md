# Plano de Implementação: Design System Unificado (Regra 60-30-10)

> **Projeto:** Janio Pontes SaaS  
> **Status:** Em Planejamento / Execução Faseada  
> **Objetivo:** Estabelecer identidade visual única, consistente e moderna em todas as áreas do sistema, utilizando a proporção 60-30-10 e tokens CSS desacoplados que permitam alternar e renovar temas periodicamente com mínimo esforço.

---

## 1. Diagnóstico do Cenário Atual

Atualmente, o Janio Pontes SaaS possui divergências visuais perceptíveis entre módulos:

1. **Uso de cores dispersas (Hardcoded):**
   - Classes utilitárias do Tailwind estão aplicadas diretamente nos templates com paletas conflitantes (`bg-blue-600`, `bg-indigo-600`, `bg-emerald-500`, `bg-sky-500`, etc.).
   - Qualquer atualização de marca ou cor exige a edição manual de dezenas de arquivos HTML.
2. **Templates Desacoplados:**
   - Módulos como `reforma_tributaria` utilizam layouts, topbars e estilos CSS inline próprios, rompendo a harmonia visual presente em `base.html` e `portal/base.html`.
3. **Falta de Semântica Visual:**
   - Botões, badges e cards têm raios de curvatura, sombras e estados de hover heterogêneos entre as telas.

---

## 2. A Regra 60-30-10 no SaaS

A proporção áurea de cores garante hierarquia clara, foco cognitivo para o usuário e sofisticação estética:

```
┌────────────────────────────────────────────────────────┐
│  60% — BRANCO GIZ (Canvas Dominante & Superfície)      │
│  Fundo geral da aplicação, áreas de respiro, leitura   │
├──────────────────────────────┬─────────────────────────┤
│  30% — GRAFITE PROFUNDO      │  10% — AZUL SAFIRA      │
│  Tipografia de alta nitidez, │  Botões de ação primária│
│  sidebar, cards e bordas     │  badges ativas, foco CTA│
└──────────────────────────────┴─────────────────────────┘
```

| Camada | Proporção | Papel no SaaS Contábil | Exemplo Semântico |
| :--- | :--- | :--- | :--- |
| **Dominante** | **60%** | **Branco Giz (Off-white):** Canvas geral e superfícies limpas (`#F8FAFC` / `#FFFFFF`). Evita o efeito "flashbang" na alternância com PDFs e portais da Receita Federal/Sefaz. | `bg-surface-dominant` (`#F8FAFC`)<br>`bg-surface-card` (`#FFFFFF`)<br>`bg-surface-subtle` (`#F1F5F9`) |
| **Secundária** | **30%** | **Grafite Profundo:** Sidebar executiva, tipografia de alto contraste para leitura rápida de números miúdos e bordas estruturais de separação. | `text-content-primary` (`#0F172A`)<br>`text-content-secondary` (`#475569`)<br>`border-surface-border` (`#E2E8F0`)<br>`surface-sidebar` (`#0F172A`) |
| **Acento (CTA)** | **10%** | **Azul Safira:** Botões de ação prioritária ("Salvar", "Transmitir", "Criar Tarefa"), badges de status ativo e anéis de foco. | `bg-brand-primary` (`#1D4ED8`)<br>`bg-brand-hover` (`#1E40AF`)<br>`text-brand-accent` (`#2563EB`) |

---

## 3. Arquitetura de Design Tokens (Zero Esforço para Mudanças Futuras)

Para viabilizar a troca periódica de temas em 1 único ponto, a solução técnica baseia-se em:

1. **Variáveis CSS Semânticas (`app/static/css/tokens.css`):**
   - Declaração de tokens `:root` definindo as 3 camadas (60, 30 e 10).
2. **Integração Nativa com o Tailwind (`tailwind.config.js`):**
   - Mapeamento das variáveis CSS dentro de `theme.extend.colors`.
   - Permite que qualquer classe Tailwind (`bg-brand-primary`, `bg-surface-dominant`, `text-content-primary`) reflita instantaneamente a variável ativa.
3. **Catálogo de Temas Prontos:**
   - Suporte a temas intercambiáveis via classe no elemento `<html>` ou `<body>` (ex: `theme-corporate-blue`, `theme-emerald-growth`, `theme-slate-modern`).

---

## 4. Fases de Execução

```mermaid
graph TD
    F1[Fase 1: Fundação & Tokens CSS] --> F2[Fase 2: Unificação de Layouts Base]
    F2 --> F3[Fase 3: Componentes Reutilizáveis]
    F3 --> F4[Fase 4: Migração das Telas e Módulos]
    F4 --> F5[Fase 5: Catálogo de Temas & Validação]
```

### Fase 1: Fundação & Design Tokens
- [ ] Criar o arquivo central `app/static/css/tokens.css` contendo os tokens das 3 camadas (60/30/10) e suporte claro/escuro.
- [ ] Atualizar `app/static/css/input.css` para importar `tokens.css`.
- [ ] Configurar `tailwind.config.js` para estender `theme.colors` com as variáveis CSS semânticas.
- [ ] Compilar e validar o CSS sem quebrar nenhuma classe existente.

### Fase 2: Unificação de Layouts Base
- [ ] Alinhar `app/templates/base.html` para usar os tokens de superfície (60%) e estrutura (30%).
- [ ] Adaptar `app/templates/portal/base.html` para os mesmos tokens.
- [ ] Refatorar o módulo `app/templates/reforma_tributaria/` para herdar ou compartilhar a mesma estrutura de layout e topbar unificada.

### Fase 3: Componentes Reutilizáveis de UI
- [ ] Padronizar Botões:
  - Primário (10% - Acento/CTA).
  - Secundário (30% - Superfície com borda).
  - Destrutivo / Alerta (Feedback isolado).
- [ ] Padronizar Cards e Containers (30% - borda sutil, raio padronizado `rounded-xl`, sombra suave).
- [ ] Padronizar Badges e Status de Atendimento/Clientes.
- [ ] Assegurar total respeito à governança de UI do SaaS (zero `alert()`/`confirm()` nativos, mantendo `showToast` e `showConfirm`).

### Fase 4: Migração Gradual dos Módulos
- [ ] **Módulo Atendimento / Central de Conversas:** Garantir preservação estrita de estado e tempo real.
- [ ] **Módulo Clientes & Tarefas:** Adequar listagens, filtros e formulários.
- [ ] **Módulo Reforma Tributária:** Substituição de CSS inline por classes semânticas.
- [ ] **Módulo Configurações & Usuários:** Atualização visual de tabelas e painéis.

### Fase 5: Catálogo de Temas & Governança
- [ ] Configurar 3 temas oficiais intercambiáveis no `tokens.css`:
  - **Corporate Blue:** Foco em produtividade contábil/financeira.
  - **Modern Emerald:** Foco em inovação e sobriedade.
  - **Slate Graphite:** Minimalismo monocromático de alta legibilidade.
- [ ] Auditoria de conformidade com `audit_module_sizes.py` e testes automatizados.

---

## 5. Diretrizes de Segurança Operacional

- **Zero Risco à Produção Ativa:** A Central de Atendimento e webhooks Meta/Chatwoot permanecem intactos. A aplicação de tokens de design ocorre em nível de apresentação visual, sem alterar lógica de negócio ou endpoints.
- **Transição Não-Destrutiva:** O Tailwind manterá suporte retroativo às classes utilitárias antigas enquanto os templates são migrados gradualmente.
