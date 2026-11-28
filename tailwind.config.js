/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/templates/**/*.html",
    "./app/**/*.py"
  ],
  theme: {
    extend: {
      colors: {
        // 60% - Dominante & Superfície (Branco Giz)
        'surface-dominant': 'var(--surface-dominant)',
        'surface-card': 'var(--surface-card)',
        'surface-subtle': 'var(--surface-subtle)',
        // 30% - Estrutura & Tipografia (Grafite Profundo)
        'content-primary': 'var(--content-primary)',
        'content-secondary': 'var(--content-secondary)',
        'content-muted': 'var(--content-muted)',
        'surface-border': 'var(--surface-border)',
        'surface-sidebar': 'var(--surface-sidebar)',
        'surface-sidebar-hover': 'var(--surface-sidebar-hover)',
        'surface-sidebar-active': 'var(--surface-sidebar-active)',
        // 10% - Acento & CTA (Azul Safira)
        'brand-primary': 'var(--brand-primary)',
        'brand-hover': 'var(--brand-hover)',
        'brand-active': 'var(--brand-active)',
        'brand-accent': 'var(--brand-accent)',
        'brand-surface': 'var(--brand-surface)',
        // Retrocompatibilidade
        'jp-navy': 'var(--jp-navy)',
        'jp-navy-deep': 'var(--jp-navy-deep)',
        'jp-light': 'var(--surface-dominant)',
        'jp-accent': 'var(--brand-primary)',
      },
    },
  },
  plugins: [],
}
