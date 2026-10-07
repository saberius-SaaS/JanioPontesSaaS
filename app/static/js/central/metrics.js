/**
 * Módulo de Métricas e SLA da Central de Atendimento (Janio Pontes SaaS)
 * Responsável pelo carregamento sob demanda, renderização dos KPIs e alertas de SLA.
 */
(function() {
  'use strict';

  window.CentralMetrics = {
    isLoaded: false,
    isLoading: false,

    abrirModal: function() {
      const modal = document.getElementById('modal-central-metrics');
      if (!modal) return;
      modal.classList.remove('hidden');
      this.carregarMetricas(false);
    },

    fecharModal: function() {
      const modal = document.getElementById('modal-central-metrics');
      if (modal) modal.classList.add('hidden');
    },

    carregarMetricas: async function(forcar) {
      if (this.isLoading) return;
      
      const loadingState = document.getElementById('metrics-loading-state');
      const contentContainer = document.getElementById('metrics-content-container');
      const refreshBtn = document.getElementById('btn-metrics-refresh');

      if (refreshBtn) {
        const icon = refreshBtn.querySelector('i');
        if (icon) icon.classList.add('fa-spin');
      }

      this.isLoading = true;
      if (loadingState && !this.isLoaded) loadingState.classList.remove('hidden');

      try {
        const res = await fetch('/api/central/metricas/resumo?periodo=hoje', {
          headers: { 'Accept': 'application/json' }
        });
        if (!res.ok) throw new Error('Falha ao obter resumo de métricas');
        
        const data = await res.json();
        this.renderizarDados(data);
        this.isLoaded = true;

        if (loadingState) loadingState.classList.add('hidden');
        if (contentContainer) contentContainer.classList.remove('hidden');

        const now = new Date();
        const timeStr = now.toLocaleTimeString('pt-BR');
        const lastUp = document.getElementById('metrics-last-updated-text');
        if (lastUp) lastUp.textContent = `Última atualização: ${timeStr}`;

      } catch (err) {
        console.error('[METRICS ERROR]', err);
        if (window.CentralAtendimento && window.CentralAtendimento.showToast) {
          window.CentralAtendimento.showToast('Erro ao carregar métricas da Central.', 'error');
        }
      } finally {
        this.isLoading = false;
        if (refreshBtn) {
          const icon = refreshBtn.querySelector('i');
          if (icon) icon.classList.remove('fa-spin');
        }
      }
    },

    renderizarDados: function(data) {
      const kpis = data.kpis || {};
      
      // KPIs
      const elAbertas = document.getElementById('metric-kpi-abertas');
      const elResolvidas = document.getElementById('metric-kpi-resolvidas');
      const elCritico = document.getElementById('metric-kpi-critico');
      const elFrt = document.getElementById('metric-kpi-frt');

      if (elAbertas) elAbertas.textContent = kpis.total_abertas ?? 0;
      if (elResolvidas) elResolvidas.textContent = kpis.total_resolvidas ?? 0;
      if (elCritico) elCritico.textContent = kpis.sla_estourado_5min ?? 0;
      if (elFrt) elFrt.textContent = kpis.tempo_medio_primeira_resposta || '0s';

      // Alertas SLA
      this.renderizarAlertas(data.alertas_sla || []);

      // Departamentos
      this.renderizarDepartamentos(data.departamentos || []);
    },

    renderizarAlertas: function(alertas) {
      const container = document.getElementById('metrics-alertas-list');
      const badge = document.getElementById('metric-alertas-badge');
      if (!container) return;

      if (badge) {
        badge.textContent = `${alertas.length} atendimento(s)`;
        badge.className = alertas.length > 0 
          ? 'px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-100 text-rose-700'
          : 'px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-100 text-emerald-700';
      }

      if (alertas.length === 0) {
        container.innerHTML = `
          <div class="py-4 px-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center gap-3 text-emerald-800">
            <i class="fa-solid fa-circle-check text-emerald-500 text-lg"></i>
            <div>
              <p class="text-xs font-bold">Excelente! Todos os atendimentos estão dentro da meta de SLA.</p>
              <p class="text-[11px] text-emerald-600">Nenhuma conversa aberta aguardando há mais de 3 minutos.</p>
            </div>
          </div>
        `;
        return;
      }

      container.innerHTML = alertas.map(a => {
        const isCritico = a.gravidade === 'critico';
        const badgeBg = isCritico ? 'bg-rose-100 text-rose-800 border-rose-200' : 'bg-amber-100 text-amber-800 border-amber-200';
        const tagText = isCritico ? 'CRÍTICO (+5m)' : 'ATENÇÃO (+3m)';

        return `
          <div class="p-3 rounded-xl border ${isCritico ? 'border-rose-200 bg-rose-50/50' : 'border-amber-200 bg-amber-50/50'} flex items-center justify-between gap-3">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-xs font-bold text-slate-800 truncate">${a.cliente_nome}</span>
                <span class="px-1.5 py-0.2 text-[9px] font-bold rounded border ${badgeBg}">${tagText}</span>
                <span class="text-[11px] text-slate-500">• ${a.departamento}</span>
              </div>
              <p class="text-[11px] text-slate-600 mt-0.5 flex items-center gap-2">
                <span>👤 Atendente: <strong>${a.atendente_nome}</strong></span>
                <span>⏱️ Aguardando há: <strong class="${isCritico ? 'text-rose-600 font-black' : 'text-amber-700 font-bold'}">${a.tempo_espera_formatado}</strong></span>
              </p>
            </div>
            <button onclick="window.CentralMetrics.irParaConversa(${a.conversa_id}, '${a.area_key}')" class="px-2.5 py-1 bg-white hover:bg-slate-100 text-slate-700 text-xs font-bold rounded-lg border border-slate-300 shadow-2xs transition shrink-0 cursor-pointer">
              Atender ➔
            </button>
          </div>
        `;
      }).join('');
    },

    renderizarDepartamentos: function(departamentos) {
      const container = document.getElementById('metrics-departamentos-grid');
      if (!container) return;

      if (departamentos.length === 0) {
        container.innerHTML = `<div class="col-span-full py-3 text-center text-xs text-slate-400">Nenhum dado por departamento.</div>`;
        return;
      }

      container.innerHTML = departamentos.map(d => {
        return `
          <div class="p-3 bg-slate-50 border border-slate-200/80 rounded-xl flex flex-col justify-between">
            <div class="flex items-center justify-between border-b border-slate-200/60 pb-1.5 mb-2">
              <span class="text-xs font-bold text-slate-800">${d.departamento}</span>
              <span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-white text-slate-600 border border-slate-200">${d.abertas} abertas</span>
            </div>
            <div class="grid grid-cols-2 gap-2 text-[11px] text-slate-600">
              <div>
                <span class="text-slate-400 block text-[10px]">Resolvidas Hoje</span>
                <strong class="text-emerald-600">${d.resolvidas}</strong>
              </div>
              <div>
                <span class="text-slate-400 block text-[10px]">Tempo 1ª Resp.</span>
                <strong class="text-slate-700">${d.tempo_medio_resposta}</strong>
              </div>
            </div>
            ${d.sla_estourado > 0 ? `
              <div class="mt-2 pt-1.5 border-t border-rose-100 text-[10px] text-rose-600 font-bold flex items-center gap-1">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <span>${d.sla_estourado} com SLA estourado</span>
              </div>
            ` : ''}
          </div>
        `;
      }).join('');
    },

    irParaConversa: function(conversaId, areaKey) {
      this.fecharModal();
      if (window.CentralAtendimento && window.CentralAtendimento.selecionarConversaPorId) {
        window.CentralAtendimento.selecionarConversaPorId(conversaId, areaKey);
      } else if (window.location.pathname.startsWith('/atendimento')) {
        // Fallback: recarregar com parâmetro se necessário
        const url = new URL(window.location.href);
        url.searchParams.set('conversa_id', conversaId);
        window.location.href = url.toString();
      }
    }
  };

  // Inicialização no DOM
  document.addEventListener('DOMContentLoaded', function() {
    const btnOpen = document.getElementById('btn-open-metrics-modal');
    if (btnOpen) {
      btnOpen.addEventListener('click', function() {
        window.CentralMetrics.abrirModal();
      });
    }
  });

})();
