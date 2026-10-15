/**
 * Dashboard Executivo de Métricas da Central de Atendimento (Janio Pontes SaaS)
 * Controla os gráficos Chart.js, carregamento sob demanda e renderização das tabelas.
 */
(function() {
  'use strict';

  let currentPeriodo = 'hoje';
  let chartInstance = null;

  window.MetricsDashboard = {
    setPeriodo: function(p) {
      currentPeriodo = p;
      
      ['hoje', '7d', '30d', 'mes'].forEach(item => {
        const btn = document.getElementById(`btn-periodo-${item}`);
        if (btn) {
          if (item === p) {
            btn.className = 'px-3 py-1.5 text-xs font-bold rounded-lg transition bg-white text-slate-800 shadow-xs cursor-pointer';
          } else {
            btn.className = 'px-3 py-1.5 text-xs font-semibold rounded-lg text-slate-600 hover:text-slate-800 transition cursor-pointer';
          }
        }
      });

      const tagPeriodo = document.getElementById('chart-periodo-tag');
      if (tagPeriodo) {
        const labels = { 'hoje': 'Hoje', '7d': 'Últimos 7 Dias', '30d': 'Últimos 30 Dias', 'mes': 'Mês Atual' };
        tagPeriodo.textContent = labels[p] || p;
      }

      this.carregarTudo();
    },

    carregarTudo: async function() {
      const loadingEl = document.getElementById('dashboard-loading');
      const contentEl = document.getElementById('dashboard-content');
      const refreshBtn = document.getElementById('btn-dashboard-refresh');

      if (refreshBtn) {
        const icon = refreshBtn.querySelector('i');
        if (icon) icon.classList.add('fa-spin');
      }

      if (loadingEl && contentEl && contentEl.classList.contains('hidden')) {
        loadingEl.classList.remove('hidden');
      }

      try {
        const [resResumo, resAtendentes] = await Promise.all([
          fetch(`/api/central/metricas/resumo?periodo=${currentPeriodo}`, { headers: { 'Accept': 'application/json' } }),
          fetch(`/api/central/metricas/atendentes?periodo=${currentPeriodo}`, { headers: { 'Accept': 'application/json' } })
        ]);

        if (!resResumo.ok || !resAtendentes.ok) {
          throw new Error('Erro na resposta das APIs de métricas');
        }

        const dataResumo = await resResumo.json();
        const dataAtendentes = await resAtendentes.json();

        this.renderizarKpis(dataResumo.kpis || {});
        this.renderizarGrafico(dataResumo.departamentos || []);
        this.renderizarAlertas(dataResumo.alertas_sla || []);
        this.renderizarTabelaDepartamentos(dataResumo.departamentos || []);
        this.renderizarTabelaAtendentes(dataAtendentes.atendentes || []);

        if (loadingEl) loadingEl.classList.add('hidden');
        if (contentEl) contentEl.classList.remove('hidden');

      } catch (err) {
        console.error('[DASHBOARD METRICS ERROR]', err);
        if (typeof showToast === 'function') {
          showToast('Erro no Dashboard', 'Ocorreu um erro ao carregar os dados do dashboard de atendimento.', 'error');
        } else if (window.Toastify) {
          Toastify({
            text: '❌ Erro ao carregar os dados do dashboard.',
            duration: 4000,
            style: { background: "#e11d48", borderRadius: "12px", fontSize: "13px" }
          }).showToast();
        }
      } finally {
        if (refreshBtn) {
          const icon = refreshBtn.querySelector('i');
          if (icon) icon.classList.remove('fa-spin');
        }
      }
    },

    renderizarKpis: function(kpis) {
      const elAbertas = document.getElementById('dash-kpi-abertas');
      const elResolvidas = document.getElementById('dash-kpi-resolvidas');
      const elCritico = document.getElementById('dash-kpi-critico');
      const elFrt = document.getElementById('dash-kpi-frt');

      if (elAbertas) elAbertas.textContent = kpis.total_abertas ?? 0;
      if (elResolvidas) elResolvidas.textContent = kpis.total_resolvidas ?? 0;
      if (elCritico) elCritico.textContent = kpis.sla_estourado_5min ?? 0;
      if (elFrt) elFrt.textContent = kpis.tempo_medio_primeira_resposta || '0s';
    },

    renderizarGrafico: function(deptList) {
      const canvas = document.getElementById('chart-departamentos');
      if (!canvas) return;

      const labels = deptList.map(d => d.departamento);
      const dataAbertas = deptList.map(d => d.abertas);
      const dataResolvidas = deptList.map(d => d.resolvidas);

      if (chartInstance) {
        chartInstance.destroy();
      }

      const ctx = canvas.getContext('2d');
      chartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [
            {
              label: 'Abertas Agora',
              data: dataAbertas,
              backgroundColor: 'rgba(14, 165, 233, 0.85)',
              borderRadius: 6
            },
            {
              label: 'Resolvidas',
              data: dataResolvidas,
              backgroundColor: 'rgba(16, 185, 129, 0.85)',
              borderRadius: 6
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              position: 'top',
              labels: { font: { size: 11, family: 'Inter, sans-serif' } }
            },
            tooltip: {
              padding: 10,
              cornerRadius: 8
            }
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { font: { size: 11, weight: 'bold' } }
            },
            y: {
              beginAtZero: true,
              ticks: { precision: 0 }
            }
          }
        }
      });
    },

    renderizarAlertas: function(alertasList) {
      const container = document.getElementById('dash-alertas-container');
      const badge = document.getElementById('dash-alertas-count-badge');
      if (!container) return;

      if (badge) {
        badge.textContent = `${alertasList.length}`;
        badge.className = alertasList.length > 0 
          ? 'text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-100 text-rose-700'
          : 'text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700';
      }

      if (alertasList.length === 0) {
        container.innerHTML = `
          <div class="h-full flex flex-col items-center justify-center p-6 text-center text-emerald-600 bg-emerald-50/50 rounded-xl border border-emerald-100">
            <i class="fa-solid fa-circle-check text-2xl mb-1.5 text-emerald-500"></i>
            <span class="text-xs font-bold">Fila em conformidade</span>
            <span class="text-[11px] text-emerald-700/80">Nenhum atendimento ultrapassou os 3 minutos de espera.</span>
          </div>
        `;
        return;
      }

      container.innerHTML = alertasList.map(a => {
        const isCritico = a.gravidade === 'critico';
        return `
          <div class="p-2.5 rounded-xl border ${isCritico ? 'border-rose-200 bg-rose-50/60' : 'border-amber-200 bg-amber-50/60'} flex flex-col gap-1">
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold text-slate-800 truncate">${a.cliente_nome}</span>
              <span class="text-[10px] font-black px-1.5 py-0.2 rounded ${isCritico ? 'bg-rose-500 text-white' : 'bg-amber-500 text-white'}">${a.tempo_espera_formatado}</span>
            </div>
            <div class="flex items-center justify-between text-[11px] text-slate-500">
              <span>Setor: <strong>${a.departamento}</strong></span>
              <span>👤 ${a.atendente_nome}</span>
            </div>
          </div>
        `;
      }).join('');
    },

    renderizarTabelaDepartamentos: function(deptList) {
      const tbody = document.getElementById('tbody-departamentos');
      if (!tbody) return;

      if (deptList.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" class="py-6 text-center text-slate-400">Nenhum departamento disponível para seu usuário.</td></tr>`;
        return;
      }

      tbody.innerHTML = deptList.map(d => {
        let statusBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-sla-ok">OK</span>`;
        if (d.sla_estourado > 0) {
          statusBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-sla-critical">${d.sla_estourado} Crítico</span>`;
        } else if (d.sla_alerta > 0) {
          statusBadge = `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold badge-sla-warning">${d.sla_alerta} Alerta</span>`;
        }

        return `
          <tr class="hover:bg-slate-50/80 transition">
            <td class="py-3 px-4 font-bold text-slate-800">${d.departamento}</td>
            <td class="py-3 px-4 text-center font-bold text-sky-600">${d.abertas}</td>
            <td class="py-3 px-4 text-center font-bold text-emerald-600">${d.resolvidas}</td>
            <td class="py-3 px-4 text-center font-semibold text-slate-700">${d.total_periodo}</td>
            <td class="py-3 px-4 text-center text-slate-600 font-medium">${d.tempo_medio_resposta}</td>
            <td class="py-3 px-4 text-center text-slate-600 font-medium">${d.tempo_medio_resolucao}</td>
            <td class="py-3 px-4 text-center">${statusBadge}</td>
          </tr>
        `;
      }).join('');
    },

    renderizarTabelaAtendentes: function(atendentesList) {
      const tbody = document.getElementById('tbody-atendentes');
      const countEl = document.getElementById('dash-atendentes-count');
      if (!tbody) return;

      if (countEl) countEl.textContent = `${atendentesList.length} atendente(s) listado(s)`;

      if (atendentesList.length === 0) {
        tbody.innerHTML = `<tr><td colspan="6" class="py-6 text-center text-slate-400">Nenhum atendente registrado ou com atividade no período.</td></tr>`;
        return;
      }

      tbody.innerHTML = atendentesList.map(a => {
        const total = a.conversas_atendidas || 0;
        const res = a.conversas_resolvidas || 0;
        const taxa = total > 0 ? Math.round((res / total) * 100) : (res > 0 ? 100 : 0);

        return `
          <tr class="hover:bg-slate-50/80 transition">
            <td class="py-3 px-4">
              <div class="flex items-center gap-2.5">
                <div class="w-7 h-7 rounded-full bg-slate-200 text-slate-600 flex items-center justify-center font-bold text-xs shrink-0">
                  ${a.nome.substring(0, 2).toUpperCase()}
                </div>
                <div class="min-w-0">
                  <span class="font-bold text-slate-800 block truncate">${a.nome}</span>
                  <span class="text-[10px] text-slate-400 block truncate">${a.email}</span>
                </div>
              </div>
            </td>
            <td class="py-3 px-4 text-slate-600 text-[11px] font-medium">${a.departamentos}</td>
            <td class="py-3 px-4 text-center font-bold text-slate-800">${a.conversas_atendidas}</td>
            <td class="py-3 px-4 text-center font-bold text-emerald-600">${a.conversas_resolvidas}</td>
            <td class="py-3 px-4 text-center">
              <div class="flex items-center justify-center gap-1.5">
                <span class="font-bold text-xs text-slate-700">${taxa}%</span>
                <div class="w-12 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                  <div class="h-full bg-emerald-500 rounded-full" style="width: ${taxa}%"></div>
                </div>
              </div>
            </td>
            <td class="py-3 px-4 text-center font-semibold text-slate-700">${a.tempo_medio_resposta}</td>
          </tr>
        `;
      }).join('');
    }
  };

  // Inicialização no DOM
  document.addEventListener('DOMContentLoaded', function() {
    window.MetricsDashboard.carregarTudo();
  });

})();
