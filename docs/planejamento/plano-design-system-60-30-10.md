# Plano de Implementação: Design System Unificado (Regra 60-30-10)

> **Projeto:** Janio Pontes SaaS  
> **Status:** Concluído com Sucesso (100% dos Módulos Operacionais & Administrativos Padronizados)  
> **Arquitetura:** Tokens CSS semânticos desacoplados (`app/static/css/tokens.css` + `tailwind.config.js`).

---

## 1. A Regra 60-30-10 Oficial (Ergonomia Contábil)

A proporção visual do sistema foi calibrada especificamente para o fluxo de trabalho de escritórios contábeis, prevenindo fadiga visual na alternância diária entre portais governamentais (Receita Federal, e-CAC, SEFAZ), leitura de DANFEs/PDFs e a esteira do SaaS:

```
┌────────────────────────────────────────────────────────┐
│  60% — BRANCO GIZ (Canvas Dominante & Superfície)      │
│  Fundo geral da aplicação (#F8FAFC) e cards (#FFFFFF)  │
├──────────────────────────────┬─────────────────────────┤
│  30% — GRAFITE PROFUNDO      │  10% — AZUL SAFIRA      │
│  Tipografia (#0F172A),       │  Botões de ação (CTA)   │
│  sidebar, tabelas e bordas   │  (#1D4ED8 / #2563EB)    │
└──────────────────────────────┴─────────────────────────┘
```

| Camada | Proporção | Papel no SaaS Contábil | Tokens Semânticos Ativos |
| :--- | :--- | :--- | :--- |
| **Dominante** | **60%** | **Branco Giz (Off-white):** Canvas geral e superfícies limpas. Evita o efeito "flashbang". | `--surface-dominant` (`#F8FAFC`)<br>`--surface-card` (`#FFFFFF`)<br>`--surface-subtle` (`#F1F5F9`) |
| **Secundária** | **30%** | **Grafite Profundo:** Sidebar executiva, tipografia de alto contraste para leitura de balancetes e bordas estruturais de separação. | `--content-primary` (`#0F172A`)<br>`--content-secondary` (`#475569`)<br>`--surface-border` (`#E2E8F0`)<br>`--surface-sidebar` (`#0F172A`) |
| **Acento (CTA)** | **10%** | **Azul Safira:** Botões de ação prioritária ("Salvar", "Transmitir", "Novo"), badges de status ativo e anéis de foco. | `--brand-primary` (`#1D4ED8`)<br>`--brand-hover` (`#1E40AF`)<br>`--brand-accent` (`#2563EB`)<br>`--brand-tint` (`#EFF6FF`) |

---

## 2. Como Mudar ou Renovar a Paleta no Futuro (Zero Esforço)

Com o desacoplamento completo implementado, **qualquer futura renovação visual ou troca de marca do escritório é realizada em 1 único arquivo**:

1. Abra `app/static/css/tokens.css`.
2. Altere os valores hexadecimais no bloco `:root`:
   - Para mudar o tom de fundo geral: ajuste `--surface-dominant`.
   - Para mudar a cor de destaque/marca (ex: verde esmeralda, azul royal, vinho): altere `--brand-primary` e `--brand-hover`.
3. Todas as 30+ páginas, botões `.btn-primary`, badges `.badge-brand`, tabelas e modais refletirão a nova cor imediatamente, sem necessidade de editar nenhum arquivo `.html`.

---

## 3. Status das Fases de Execução

- [x] **Fase 1: Fundação & Design Tokens:**
  - `app/static/css/tokens.css` criado com tokens 60-30-10, componentes reutilizáveis (`.btn-primary`, `.btn-secondary`, `.badge-brand`, `.card-theme`) e modo escuro sob demanda.
  - `tailwind.config.js` estendido com o mapeamento semântico.
  - `app/static/css/input.css` configurado com `@import "./tokens.css";`.
- [x] **Fase 2: Unificação de Layouts Globais:**
  - `app/templates/base.html` e `app/templates/portal/base.html` vinculados aos tokens CSS com cascata para `.card-premium` e `.glass-input`.
- [x] **Fase 3: Módulos Operacionais Fiscais & Tarefas:**
  - `clientes.html` + `partials/clientes_table.html`
  - `reforma_tributaria/` (unificação total de etapas 1, 2, 3 e snapshots)
  - `tarefas.html`
  - `regras.html` + `partials/regras_table.html`
  - `solicitacoes.html`
  - `revisoes.html`
- [x] **Fase 4: Módulos Administrativos & Gestão:**
  - `usuarios.html` + `partials/usuarios_table.html`
  - `equipes.html` + `partials/equipes_table.html`
  - `perfis.html`
  - `certificados.html`
  - `painel_gestao.html`
- [x] **Fase 5: Segurança Operacional & Anti-Monólito:**
  - Central de Atendimento (`atendimento.html`) preservada com zero risco a webhooks ou clientes ativos.
  - Auditoria `audit_module_sizes.py --check` validada com 100% de conformidade.
