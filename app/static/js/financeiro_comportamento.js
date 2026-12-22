/* Análise de Comportamento do Negócio (Contratos, Faturamento, Mapa Anual, Waterfall, Cohort, ABC, Saúde) */

let _compDadosCache = null;
let _compChartContratos = null;
let _compChartFaturamento = null;
let _compChartWaterfall = null;

const _COMP_SM_STORAGE_KEY = 'comp_sm_por_ano_custom';

function _obterSmOverridesLocal() {
    try {
        const raw = localStorage.getItem(_COMP_SM_STORAGE_KEY);
        const obj = raw ? JSON.parse(raw) : {};
        return obj && typeof obj === 'object' ? obj : {};
    } catch (_) {
        return {};
    }
}

function _salvarSmOverridesLocal(obj) {
    try {
        localStorage.setItem(_COMP_SM_STORAGE_KEY, JSON.stringify(obj || {}));
    } catch (_) { /* ignore storage errors */ }
}

async function carregarComportamentoNegocio() {
    const meses = document.getElementById('comp-filtro-meses')?.value || 24;
    const anos = document.getElementById('comp-filtro-anos')?.value || 3;
    const smVal = document.getElementById('comp-filtro-sm')?.value;
    const smParam = smVal && Number(smVal) > 0 ? `&salario_minimo=${encodeURIComponent(smVal)}` : '';
    const overrides = _obterSmOverridesLocal();
    const smAnoParam = Object.keys(overrides).length > 0 ? `&sm_por_ano=${encodeURIComponent(JSON.stringify(overrides))}` : '';
    try {
        const resp = await fetch(`/api/financeiro/gerencial/comportamento?meses=${meses}&anos_mapa=${anos}${smParam}${smAnoParam}`);
        const data = await lerJsonSeguro(resp);
        if (!resp.ok) {
            showToast('Erro', data.detail || 'Falha ao carregar análise de comportamento.', 'error');
            return;
        }
        _compDadosCache = data;
        renderizarKpisComportamento(data.kpis);
        renderizarGraficoContratos(data.evolucao_mensal);
        renderizarGraficoFaturamento(data.evolucao_mensal);
        renderizarMapaAnual('ativos');
        renderizarWaterfallMrr(data.waterfall_mrr);
        renderizarCohort(data.cohorts);
        renderizarQuadroSalariosMinimos(data.quadro_salarios_minimos);
        renderizarPorRegime(data.por_regime);
        renderizarAuditoriaNaoFaturados(data.auditoria_nao_faturados);
        renderizarCurvaAbc(data.curva_abc);
        renderizarSaudeContratos(data.saude_contratos);
    } catch (err) {
        showToast('Erro de Conexão', err.message, 'error');
    }
}

function _badgeVar(valor, sufixo = '%') {
    const num = Number(valor || 0);
    if (num > 0) return `<span class="text-emerald-600 font-semibold">+${num}${sufixo}</span>`;
    if (num < 0) return `<span class="text-rose-600 font-semibold">${num}${sufixo}</span>`;
    return `<span class="text-slate-400">0${sufixo}</span>`;
}

function renderizarKpisComportamento(k) {
    const el = document.getElementById('comp-kpis');
    if (!el || !k) return;
    const v = k.variacoes || {};
    el.innerHTML = `
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p class="text-[11px] font-semibold uppercase text-slate-400">MRR (Contratos Ativos)</p>
            <p class="text-xl font-bold text-slate-900 mt-1">${formatarMoeda(k.mrr)}</p>
            <p class="text-[11px] text-slate-500 mt-1">MoM: ${_badgeVar(v.mrr_mom_pct)} | YoY: ${_badgeVar(v.mrr_yoy_pct)}</p>
        </div>
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p class="text-[11px] font-semibold uppercase text-slate-400">Contratos Ativos</p>
            <p class="text-xl font-bold text-slate-900 mt-1">${k.ativos}</p>
            <p class="text-[11px] text-slate-500 mt-1">Ticket: <b>${formatarMoeda(k.ticket_medio)}</b> | MoM: ${_badgeVar(v.ativos_mom, '')}</p>
        </div>
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p class="text-[11px] font-semibold uppercase text-slate-400">Novos vs Encerrados</p>
            <p class="text-xl font-bold mt-1"><span class="text-emerald-600">+${k.novos}</span> <span class="text-slate-300">/</span> <span class="text-rose-600">-${k.encerrados}</span></p>
            <p class="text-[11px] text-slate-500 mt-1">Net MRR: <b class="${k.net_new_mrr >= 0 ? 'text-emerald-600' : 'text-rose-600'}">${formatarMoeda(k.net_new_mrr)}</b></p>
        </div>
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p class="text-[11px] font-semibold uppercase text-slate-400">Faturamento Realizado</p>
            <p class="text-xl font-bold text-emerald-700 mt-1">${formatarMoeda(k.faturamento_realizado)}</p>
            <p class="text-[11px] text-slate-500 mt-1">Previsto: ${formatarMoeda(k.faturamento_previsto)}</p>
        </div>
        <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p class="text-[11px] font-semibold uppercase text-slate-400">Churn & LTV Estimado</p>
            <p class="text-xl font-bold text-slate-900 mt-1">${k.churn_logo_pct}% <span class="text-xs font-normal text-slate-400">(12m: ${k.churn_medio_12m_pct}%)</span></p>
            <p class="text-[11px] text-slate-500 mt-1">LTV est.: <b>${k.ltv_estimado > 0 ? formatarMoeda(k.ltv_estimado) : 'N/A'}</b></p>
        </div>`;
}

function renderizarGraficoContratos(serie) {
    const ctx = document.getElementById('chart-comp-contratos');
    if (!ctx || typeof Chart === 'undefined') return;
    if (_compChartContratos) _compChartContratos.destroy();
    _compChartContratos = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: serie.map(i => i.label),
            datasets: [
                { label: 'Novos', data: serie.map(i => i.novos), backgroundColor: '#10b981', yAxisID: 'y1' },
                { label: 'Encerrados', data: serie.map(i => -i.encerrados), backgroundColor: '#f43f5e', yAxisID: 'y1' },
                { label: 'Ativos', data: serie.map(i => i.ativos), type: 'line', borderColor: '#0284c7', backgroundColor: '#0284c7', tension: 0.25, yAxisID: 'y' },
            ],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            scales: {
                y: { position: 'left', beginAtZero: true, title: { display: true, text: 'Ativos' } },
                y1: { position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Novos / Enc.' } },
            },
        },
    });
}

function renderizarGraficoFaturamento(serie) {
    const ctx = document.getElementById('chart-comp-faturamento');
    if (!ctx || typeof Chart === 'undefined') return;
    if (_compChartFaturamento) _compChartFaturamento.destroy();
    _compChartFaturamento = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: serie.map(i => i.label),
            datasets: [
                { label: 'Previsto', data: serie.map(i => i.faturamento_previsto), backgroundColor: '#cbd5e1' },
                { label: 'Realizado', data: serie.map(i => i.faturamento_realizado), backgroundColor: '#0ea5e9' },
                { label: 'Inadimplência', data: serie.map(i => i.inadimplencia), type: 'line', borderColor: '#e11d48', backgroundColor: '#e11d48', tension: 0.25 },
            ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true } } },
    });
}

function renderizarMapaAnual(metrica) {
    if (!_compDadosCache) return;
    document.querySelectorAll('.comp-mapa-btn').forEach(btn => {
        const ativo = btn.dataset.mapaMetrica === metrica;
        btn.className = `comp-mapa-btn text-xs px-2.5 py-1 rounded-md cursor-pointer ${ativo ? 'bg-sky-600 text-white font-semibold' : 'bg-slate-100 text-slate-700 font-medium'}`;
    });
    const tbody = document.getElementById('comp-mapa-body');
    if (!tbody) return;
    const anos = _compDadosCache.mapa_anual || [];
    const vals = [];
    anos.forEach(a => a.meses.forEach(m => { if (m) vals.push(Number(m[metrica] || 0)); }));
    const maxVal = Math.max(...vals, 1);

    const corCelula = (v) => {
        const ratio = Math.min(1, Math.max(0, v / maxVal));
        if (metrica === 'encerrados' || metrica === 'churn_logo_pct') {
            return ratio === 0 ? '' : `background-color: rgba(244,63,94,${(0.12 + ratio * 0.45).toFixed(2)});`;
        }
        if (metrica === 'novos') {
            return ratio === 0 ? '' : `background-color: rgba(16,185,129,${(0.12 + ratio * 0.45).toFixed(2)});`;
        }
        return ratio === 0 ? '' : `background-color: rgba(14,165,233,${(0.08 + ratio * 0.38).toFixed(2)});`;
    };

    const fmt = (v) => {
        if (metrica === 'faturamento_realizado') return (v / 1000).toFixed(1) + 'k';
        if (metrica === 'churn_logo_pct') return v.toFixed(1) + '%';
        return String(v);
    };

    tbody.innerHTML = anos.map(a => {
        const tds = a.meses.map(m => {
            if (!m) return `<td class="px-1.5 py-2 text-center text-slate-300">-</td>`;
            const val = Number(m[metrica] || 0);
            return `<td class="px-1.5 py-2 text-center font-medium text-slate-800" style="${corCelula(val)}" title="${m.label}: ${metrica === 'faturamento_realizado' ? formatarMoeda(val) : fmt(val)}">${fmt(val)}</td>`;
        }).join('');
        const tot = a.totais;
        const resumo = metrica === 'ativos' ? `${tot.ativos_fim} fim`
            : metrica === 'novos' ? `+${tot.novos}`
            : metrica === 'encerrados' ? `-${tot.encerrados}`
            : metrica === 'faturamento_realizado' ? formatarMoeda(tot.faturamento_realizado)
            : `${tot.churn_medio_pct}% méd.`;
        return `<tr class="hover:bg-slate-50"><td class="px-2 py-2 font-bold text-slate-900">${a.ano}</td>${tds}<td class="px-2 py-2 text-right font-semibold text-slate-800 whitespace-nowrap">${resumo}</td></tr>`;
    }).join('');
}

function renderizarWaterfallMrr(w) {
    const ctx = document.getElementById('chart-comp-waterfall');
    if (!ctx || !w || typeof Chart === 'undefined') return;
    document.getElementById('comp-waterfall-periodo').textContent = w.periodo || '';
    if (_compChartWaterfall) _compChartWaterfall.destroy();
    const aposNovos = w.base_inicial + w.novos_mrr;
    _compChartWaterfall = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: ['Base Inicial', '+ Novos MRR', '- Encerrados', 'Base Final'],
            datasets: [{
                label: 'MRR (R$)',
                data: [[0, w.base_inicial], [w.base_inicial, aposNovos], [w.base_final, aposNovos], [0, w.base_final]],
                backgroundColor: ['#64748b', '#10b981', '#f43f5e', '#0284c7'],
            }],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    });
    const res = document.getElementById('comp-waterfall-resumo');
    if (res) {
        res.innerHTML = `
            <div class="bg-slate-50 rounded-lg p-2"><p class="text-[10px] text-slate-400">Inicial</p><p class="font-bold text-slate-700">${formatarMoeda(w.base_inicial)}</p></div>
            <div class="bg-emerald-50 rounded-lg p-2"><p class="text-[10px] text-emerald-600">Novos</p><p class="font-bold text-emerald-700">+${formatarMoeda(w.novos_mrr)}</p></div>
            <div class="bg-rose-50 rounded-lg p-2"><p class="text-[10px] text-rose-600">Perdas</p><p class="font-bold text-rose-700">-${formatarMoeda(w.encerrados_mrr)}</p></div>
            <div class="bg-sky-50 rounded-lg p-2"><p class="text-[10px] text-sky-600">Final</p><p class="font-bold text-sky-700">${formatarMoeda(w.base_final)}</p></div>`;
    }
}

function renderizarCohort(cohorts) {
    const tbody = document.getElementById('comp-cohort-body');
    if (!tbody) return;
    if (!cohorts || !cohorts.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-3 py-6 text-center text-slate-400">Sem safras suficientes para análise.</td></tr>`;
        return;
    }
    const cell = (v) => {
        if (v === null || v === undefined) return `<td class="px-2 py-2 text-center text-slate-300">-</td>`;
        const alpha = (0.1 + (v / 100) * 0.45).toFixed(2);
        return `<td class="px-2 py-2 text-center font-semibold text-slate-800" style="background-color:rgba(16,185,129,${alpha});">${v}%</td>`;
    };
    tbody.innerHTML = cohorts.map(c => `
        <tr>
            <td class="px-2 py-2 font-bold text-slate-900">${escapeHtml(c.safra)}</td>
            <td class="px-2 py-2 text-center text-slate-600">${c.contratos_iniciais}</td>
            ${cell(c.retencao.m3)}${cell(c.retencao.m6)}${cell(c.retencao.m12)}${cell(c.retencao.m24)}${cell(c.retencao.m36)}
        </tr>`).join('');
}

function renderizarQuadroSalariosMinimos(q) {
    const tbody = document.getElementById('comp-sm-body');
    const badge = document.getElementById('comp-sm-badge');
    const inputSm = document.getElementById('comp-filtro-sm');
    if (!tbody || !q) return;
    if (badge) badge.textContent = `SM Atual Ref.: ${formatarMoeda(q.salario_minimo_atual)}`;
    if (inputSm && !inputSm.value) inputSm.placeholder = String(q.salario_minimo_atual);
    const linhas = q.linhas || [];
    if (!linhas.length) {
        tbody.innerHTML = `<tr><td colspan="8" class="px-3 py-6 text-center text-slate-400">Sem dados para o período.</td></tr>`;
        return;
    }
    tbody.innerHTML = linhas.map(l => {
        const saldoCls = l.saldo_sm > 0 ? 'text-emerald-700 font-bold' : (l.saldo_sm < 0 ? 'text-rose-700 font-bold' : 'text-slate-400');
        const sinal = l.saldo_sm > 0 ? '+' : '';
        return `
            <tr class="hover:bg-slate-50">
                <td class="px-2 py-2 font-semibold text-slate-800">${escapeHtml(l.label)}</td>
                <td class="px-2 py-2 text-right text-slate-500">${formatarMoeda(l.sm_referencia)}</td>
                <td class="px-2 py-2 text-center text-slate-700">${l.ativos}</td>
                <td class="px-2 py-2 text-right text-slate-700">${formatarMoeda(l.mrr)}</td>
                <td class="px-2 py-2 text-right font-bold text-sky-700">${Number(l.mrr_sm).toFixed(2)} SM</td>
                <td class="px-2 py-2 text-right text-emerald-700">+${l.novos} / +${Number(l.entradas_sm).toFixed(2)} SM</td>
                <td class="px-2 py-2 text-right text-rose-700">-${l.encerrados} / -${Number(l.perdas_sm).toFixed(2)} SM</td>
                <td class="px-2 py-2 text-right ${saldoCls}">${sinal}${Number(l.saldo_sm).toFixed(2)} SM</td>
            </tr>`;
    }).join('');
}

let _smModalTemp = {};

function _renderizarListaSmModal() {
    const lista = document.getElementById('comp-sm-anos-lista');
    if (!lista) return;
    const anos = Object.keys(_smModalTemp).sort((a, b) => Number(b) - Number(a));
    lista.innerHTML = anos.map(ano => `
        <div class="flex items-center justify-between gap-2 text-xs">
            <span class="font-semibold text-slate-700 w-16">${escapeHtml(ano)}</span>
            <input type="number" step="0.01" min="1" value="${_smModalTemp[ano]}" data-sm-ano="${escapeHtml(ano)}"
                class="flex-1 border border-slate-300 rounded-lg px-2 py-1 text-right font-medium text-slate-800">
        </div>`).join('');
}

function abrirModalSmPorAno() {
    const modal = document.getElementById('comp-modal-sm-anos');
    if (!modal) return;
    const base = _compDadosCache?.quadro_salarios_minimos?.tabela_sm || {};
    _smModalTemp = { ...base, ..._obterSmOverridesLocal() };
    _renderizarListaSmModal();
    modal.classList.remove('hidden');
}

function fecharModalSmPorAno() {
    document.getElementById('comp-modal-sm-anos')?.classList.add('hidden');
}

function adicionarAnoSm() {
    const anoEl = document.getElementById('comp-sm-novo-ano');
    const valEl = document.getElementById('comp-sm-novo-valor');
    const ano = parseInt(anoEl?.value || '', 10);
    const val = parseFloat(valEl?.value || '');
    if (!ano || ano < 2000 || ano > 2100 || !val || val <= 0) {
        showToast('Atenção', 'Informe um ano válido (2000–2100) e um valor maior que zero.', 'warning');
        return;
    }
    _smModalTemp[String(ano)] = val;
    if (anoEl) anoEl.value = '';
    if (valEl) valEl.value = '';
    _renderizarListaSmModal();
}

function salvarSmPorAno() {
    const inputs = document.querySelectorAll('#comp-sm-anos-lista input[data-sm-ano]');
    const overrides = {};
    inputs.forEach(inp => {
        const ano = inp.getAttribute('data-sm-ano');
        const val = parseFloat(inp.value);
        if (ano && val > 0) overrides[ano] = val;
    });
    _salvarSmOverridesLocal(overrides);
    fecharModalSmPorAno();
    carregarComportamentoNegocio();
}

function limparOverridesSm() {
    _salvarSmOverridesLocal({});
    fecharModalSmPorAno();
    carregarComportamentoNegocio();
}

function renderizarPorRegime(lista) {
    const tbody = document.getElementById('comp-regime-body');
    if (!tbody) return;
    if (!lista || !lista.length) {
        tbody.innerHTML = `<tr><td colspan="6" class="px-3 py-6 text-center text-slate-400">Nenhum contrato ativo encontrado.</td></tr>`;
        return;
    }
    tbody.innerHTML = lista.map(r => `
        <tr class="hover:bg-slate-50">
            <td class="px-2 py-2 font-semibold text-slate-800">${escapeHtml(r.regime)}</td>
            <td class="px-2 py-2 text-center text-slate-700">${r.qtd_contratos}</td>
            <td class="px-2 py-2 text-right font-medium text-slate-800">${formatarMoeda(r.valor_mensal)}</td>
            <td class="px-2 py-2 text-right font-bold text-sky-700">${Number(r.valor_sm).toFixed(2)} SM</td>
            <td class="px-2 py-2 text-right text-slate-600">${formatarMoeda(r.ticket_medio)}</td>
            <td class="px-2 py-2 text-right font-semibold text-emerald-700">${r.participacao_pct}%</td>
        </tr>`).join('');
}

function renderizarAuditoriaNaoFaturados(aud) {
    const tbody = document.getElementById('comp-naofat-body');
    const badge = document.getElementById('comp-naofat-badge');
    if (!tbody || !aud) return;
    if (badge) {
        badge.textContent = `${aud.total_ocorrencias} ocorrência(s) | ${formatarMoeda(aud.valor_total_nao_faturado)}`;
    }
    const itens = aud.itens || [];
    if (!itens.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="px-3 py-6 text-center text-emerald-600 font-medium">Todos os contratos ativos possuem faturamento nos últimos 6 meses.</td></tr>`;
        return;
    }
    tbody.innerHTML = itens.map(item => `
        <tr class="hover:bg-slate-50">
            <td class="px-2 py-2 font-semibold text-slate-800">${escapeHtml(item.label)}</td>
            <td class="px-2 py-2 text-slate-600">${escapeHtml(item.numero_contrato)}</td>
            <td class="px-2 py-2 font-medium text-slate-800 truncate max-w-[220px]">${escapeHtml(item.cliente_nome)}</td>
            <td class="px-2 py-2 text-center text-slate-600">${escapeHtml(String(item.dia_vencimento))}</td>
            <td class="px-2 py-2 text-right font-semibold text-amber-700">${formatarMoeda(item.valor_mensal)}</td>
        </tr>`).join('');
}

function renderizarCurvaAbc(abc) {
    const tbody = document.getElementById('comp-abc-body');
    const badge = document.getElementById('comp-abc-badge');
    if (!tbody || !abc) return;
    if (badge) {
        const cls = abc.nivel_risco === 'alto' ? 'bg-rose-100 text-rose-700' : (abc.nivel_risco === 'medio' ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700');
        badge.className = `text-[11px] font-semibold px-2 py-0.5 rounded-full ${cls}`;
        badge.textContent = `Top 5: ${abc.top5_pct}% | Top 10: ${abc.top10_pct}%`;
    }
    const rows = abc.top10 || [];
    if (!rows.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="px-3 py-6 text-center text-slate-400">Nenhum contrato ativo encontrado.</td></tr>`;
        return;
    }
    tbody.innerHTML = rows.map((r, i) => `
        <tr class="hover:bg-slate-50">
            <td class="px-2 py-2 text-slate-400 font-semibold">${i + 1}</td>
            <td class="px-2 py-2 font-medium text-slate-800 truncate max-w-[180px]">${escapeHtml(r.cliente_nome)}</td>
            <td class="px-2 py-2 text-right font-semibold text-slate-800">${formatarMoeda(r.valor_mensal)}</td>
            <td class="px-2 py-2 text-right text-slate-600">${r.participacao_pct}%</td>
            <td class="px-2 py-2 text-right font-semibold text-sky-700">${r.acumulado_pct}%</td>
        </tr>`).join('');
}

function renderizarSaudeContratos(lista) {
    const tbody = document.getElementById('comp-saude-body');
    if (!tbody) return;
    if (!lista || !lista.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="px-3 py-6 text-center text-emerald-600 font-medium">Nenhum contrato ativo com títulos em atraso.</td></tr>`;
        return;
    }
    tbody.innerHTML = lista.map(s => {
        const cls = s.risco === 'alto' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-700';
        return `
            <tr class="hover:bg-slate-50">
                <td class="px-2 py-2 font-medium text-slate-800 truncate max-w-[180px]">${escapeHtml(s.cliente_nome)}</td>
                <td class="px-2 py-2 text-center text-slate-700">${s.qtd_atrasados}</td>
                <td class="px-2 py-2 text-center text-slate-700">${s.maior_atraso_dias}d</td>
                <td class="px-2 py-2 text-right font-semibold text-rose-700">${formatarMoeda(s.valor_atrasado)}</td>
                <td class="px-2 py-2 text-center"><span class="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${cls}">${s.risco}</span></td>
            </tr>`;
    }).join('');
}
