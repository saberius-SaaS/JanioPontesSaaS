let visaoAtual = 'cliente';
let sortField = null;
let sortDir = 'asc';
let dadosAtuais = null;
let donutChart = null;
let todosExpandidos = false;

// === Tab Management ===
let mesProdSelecionado = null;

function mudarVisao(visao) {
    visaoAtual = visao;
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('bg-sky-50', 'text-sky-700', 'border', 'border-sky-100', 'active', 'bg-red-50', 'text-red-700', 'border-red-200', 'bg-emerald-50', 'text-emerald-700', 'border-emerald-200', 'bg-amber-50', 'text-amber-700', 'border-amber-200', 'bg-indigo-50', 'text-indigo-700', 'border-indigo-100');
        btn.classList.add('text-slate-500', 'hover:bg-slate-50');
    });
    const btn = event.currentTarget || document.querySelector(`button[onclick="mudarVisao('${visao}')"]`);
    if (btn) {
        btn.classList.remove('text-slate-500', 'hover:bg-slate-50');
        if (visao === 'atrasos') {
            btn.classList.add('bg-red-50', 'text-red-700', 'border', 'border-red-200', 'active');
        } else if (visao === 'diario') {
            btn.classList.add('bg-emerald-50', 'text-emerald-700', 'border', 'border-emerald-200', 'active');
        } else if (visao === 'vence_hoje') {
            btn.classList.add('bg-amber-50', 'text-amber-700', 'border', 'border-amber-200', 'active');
        } else if (visao === 'justificativas') {
            btn.classList.add('bg-indigo-50', 'text-indigo-700', 'border', 'border-indigo-100', 'active');
        } else {
            btn.classList.add('bg-sky-50', 'text-sky-700', 'border', 'border-sky-100', 'active');
        }
    }
    sortField = null;
    sortDir = 'asc';

    const isDiario = visao === 'diario';
    const isJustificativas = visao === 'justificativas';
    document.getElementById('header-controls').classList.toggle('hidden', isDiario || isJustificativas);
    document.getElementById('kpi-container').classList.toggle('hidden', isDiario || isJustificativas);
    document.getElementById('charts-container').classList.add('hidden');
    document.getElementById('produtividade-controls').classList.toggle('hidden', !isDiario);
    document.getElementById('search-controls').classList.toggle('hidden', isDiario || isJustificativas);

    if (isDiario) {
        gerarMesesProdutividade();
        carregarProdutividade();
    } else if (isJustificativas) {
        carregarJustificativas();
    } else {
        carregarDados();
    }
}

// === Data Loading ===
async function carregarDados() {
    const mesAno = document.getElementById('filtroMesAno').value;
    const tipoFiltro = document.getElementById('tipoFiltro').value;
    const loader = document.getElementById('loader');
    const container = document.getElementById('dados-container');
    container.innerHTML = '';
    loader.classList.remove('hidden');

    try {
        const res = await fetch(`/painel-gestao/dados?visao=${visaoAtual}&mes_ano=${mesAno}&tipo_filtro=${tipoFiltro}`);
        if (!res.ok) throw new Error("Falha ao carregar dados");
        const data = await res.json();
        dadosAtuais = data;
        renderizarKPIs(data.resumo);
        renderizarGraficos(data.resumo, data.top_atrasos);
        renderizarDados(data.dados);
    } catch (err) {
        console.error(err);
        showToast("Erro", "Não foi possível carregar os dados.", "error");
    } finally {
        loader.classList.add('hidden');
    }
}

// === KPI Cards ===
function renderizarKPIs(r) {
    const kpis = [
        { label: 'Total Obrigações', value: r.total, icon: 'fa-layer-group', color: 'slate', border: '' },
        { label: 'Entregues', value: r.entregues, icon: 'fa-circle-check', color: 'emerald', border: 'border-l-4 border-l-emerald-500', sub: `${r.percentual_conclusao}% concluído` },
        { label: 'No Prazo', value: r.no_prazo, icon: 'fa-clock', color: 'sky', border: 'border-l-4 border-l-sky-500', sub: 'pendentes dentro do prazo' },
        { label: 'Em Atraso', value: r.atraso_interno + r.atraso_legal, icon: 'fa-triangle-exclamation', color: 'red', border: 'border-l-4 border-l-red-500', sub: r.atraso_legal > 0 ? `${r.atraso_legal} atraso legal` : 'atraso interno' }
    ];
    const el = document.getElementById('kpi-container');
    el.innerHTML = kpis.map(k => `
        <div class="card-premium kpi-card p-5 ${k.border}">
            <div class="flex justify-between items-center mb-3">
                <h3 class="text-slate-500 font-semibold text-[10px] uppercase tracking-wider">${k.label}</h3>
                <div class="bg-${k.color}-50 text-${k.color}-500 p-2 rounded-xl"><i class="fa-solid ${k.icon}"></i></div>
            </div>
            <p class="text-3xl font-extrabold text-slate-800 kpi-value kpi-value-anim" data-target="${k.value}">0</p>
            ${k.sub ? `<p class="text-[10px] text-slate-400 mt-1 font-medium">${k.sub}</p>` : ''}
        </div>
    `).join('');
    el.querySelectorAll('[data-target]').forEach(el => animarContador(el, parseInt(el.dataset.target)));
}

function animarContador(el, target) {
    if (target === 0) { el.textContent = '0'; return; }
    let current = 0;
    const step = Math.max(1, Math.ceil(target / 40));
    const interval = setInterval(() => {
        current += step;
        if (current >= target) { el.textContent = target; clearInterval(interval); }
        else el.textContent = current;
    }, 20);
}

// === Charts ===
function renderizarGraficos(resumo, topAtrasos) {
    const container = document.getElementById('charts-container');
    if (resumo.total === 0) { container.classList.add('hidden'); return; }
    container.classList.remove('hidden');

    // Donut
    if (donutChart) donutChart.destroy();
    const ctx = document.getElementById('chartDonut');
    if (ctx) {
        donutChart = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['Entregues', 'No Prazo', 'Atraso Interno', 'Atraso Legal'],
                datasets: [{
                    data: [resumo.entregues, resumo.no_prazo, resumo.atraso_interno, resumo.atraso_legal],
                    backgroundColor: ['#10b981', '#0ea5e9', '#f59e0b', '#ef4444'],
                    borderColor: '#fff', borderWidth: 2.5, hoverOffset: 10
                }]
            },
            options: {
                responsive: true, maintainAspectRatio: false, cutout: '62%',
                animation: { animateRotate: true, duration: 1000, easing: 'easeOutQuart' },
                plugins: {
                    legend: { position: 'bottom', labels: { padding: 14, usePointStyle: true, pointStyle: 'circle', font: { family: 'Inter', size: 11, weight: '600' }, color: '#475569' } },
                    tooltip: { backgroundColor: '#1e293b', titleFont: { family: 'Inter', size: 12, weight: '700' }, bodyFont: { family: 'Inter', size: 11 }, padding: 10, cornerRadius: 8 }
                }
            }
        });
    }

    // Top Atrasos (barras HTML)
    const topEl = document.getElementById('topAtrasosContainer');
    if (!topAtrasos || topAtrasos.length === 0) {
        topEl.innerHTML = '<div class="text-center text-slate-400 py-6 text-[10px] uppercase font-bold tracking-widest"><i class="fa-solid fa-circle-check text-emerald-400 mr-1"></i> Nenhum atraso registrado</div>';
        return;
    }
    const maxQtd = topAtrasos[0].qtd;
    topEl.innerHTML = topAtrasos.map(a => {
        const pct = Math.round((a.qtd / maxQtd) * 100);
        return `<div>
            <div class="flex justify-between text-[10px] font-bold text-slate-600 mb-1 tracking-wider uppercase">
                <span class="truncate max-w-[200px]">${a.nome}</span>
                <span class="text-red-500 shrink-0 ml-2">${a.qtd} atraso${a.qtd > 1 ? 's' : ''}</span>
            </div>
            <div class="h-2.5 w-full bg-red-100 rounded-full overflow-hidden">
                <div class="h-full bg-red-500 rounded-full progress-bar-animated" style="width:0%" data-width="${pct}%"></div>
            </div>
        </div>`;
    }).join('');
    // Animate bars
    requestAnimationFrame(() => {
        topEl.querySelectorAll('[data-width]').forEach(bar => { bar.style.width = bar.dataset.width; });
    });
}

// === Data Rendering ===
function renderizarDados(agrupado) {
    if (visaoAtual === 'diario') return;

    const container = document.getElementById('dados-container');
    const keys = Object.keys(agrupado);
    if (keys.length === 0) {
        container.innerHTML = '<div class="text-center py-10 text-slate-400 font-bold uppercase tracking-widest bg-slate-50 rounded-xl border border-slate-100">Nenhum registro encontrado para este período.</div>';
        return;
    }

    const sortIcon = (field) => {
        if (sortField !== field) return '<i class="fa-solid fa-sort sort-icon"></i>';
        return sortDir === 'asc' ? '<i class="fa-solid fa-sort-up sort-icon"></i>' : '<i class="fa-solid fa-sort-down sort-icon"></i>';
    };
    const sortClass = (field) => sortField === field ? 'active' : '';

    let html = '';
    keys.forEach((chave, idx) => {
        const grp = agrupado[chave];
        let itens = [...grp.itens];

        // Sorting
        if (sortField) {
            itens.sort((a, b) => {
                let va = a[sortField] || '';
                let vb = b[sortField] || '';
                if (sortField === 'dias_atraso') { va = Number(va); vb = Number(vb); }
                else if (sortField.includes('vencimento') || sortField.includes('data_')) {
                    va = parseDateStr(va); vb = parseDateStr(vb);
                } else { va = String(va).toLowerCase(); vb = String(vb).toLowerCase(); }
                if (va < vb) return sortDir === 'asc' ? -1 : 1;
                if (va > vb) return sortDir === 'asc' ? 1 : -1;
                return 0;
            });
        }

        // Progress bar color
        let progColor = 'bg-emerald-500';
        if (grp.percentual < 50) progColor = 'bg-red-500';
        else if (grp.percentual < 80) progColor = 'bg-amber-500';

        const isExpanded = idx < 3;
        html += `
        <div class="grupo-container bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm">
            <div class="bg-slate-50 px-4 py-3 border-b border-slate-200 cursor-pointer hover:bg-slate-100 transition-colors" onclick="toggleGrupo(this)">
                <div class="flex justify-between items-center">
                    <h3 class="font-bold text-content-primary flex items-center gap-2 text-sm">
                        <i class="fa-solid fa-chevron-right text-[10px] text-slate-400 transition-transform duration-200 grupo-arrow ${isExpanded ? 'rotate-90' : ''}"></i>
                        ${chave}
                    </h3>
                    <div class="flex items-center gap-3">
                        ${grp.atrasos > 0 ? `<span class="text-[10px] font-bold text-red-500"><i class="fa-solid fa-triangle-exclamation mr-0.5"></i>${grp.atrasos}</span>` : ''}
                        <span class="bg-slate-200 text-slate-600 text-[10px] font-bold px-2 py-0.5 rounded-lg">${grp.entregues}/${grp.total}</span>
                    </div>
                </div>
                <div class="mt-2 flex items-center gap-3">
                    <div class="flex-1 h-1.5 bg-slate-200 rounded-full overflow-hidden">
                        <div class="h-full ${progColor} rounded-full progress-bar-animated" style="width:${grp.percentual}%"></div>
                    </div>
                    <span class="text-[10px] font-bold text-slate-500 shrink-0">${grp.percentual}%</span>
                </div>
            </div>
            <div class="overflow-x-auto grupo-body ${isExpanded ? '' : 'hidden'}">
                <table class="w-full text-left border-collapse">
                    <thead>
                        <tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-100 bg-white">
                            <th class="py-2.5 px-4 font-bold w-1/4">Obrigação / Tarefa</th>
                            <th class="py-2.5 px-2 font-bold text-center sort-header ${sortClass('mes_ano')}" onclick="ordenarPor('mes_ano')">Comp. ${sortIcon('mes_ano')}</th>
                            <th class="py-2.5 px-2 font-bold text-center sort-header ${sortClass('vencimento_interno')}" onclick="ordenarPor('vencimento_interno')">Vcto Interno ${sortIcon('vencimento_interno')}</th>
                            <th class="py-2.5 px-2 font-bold text-center sort-header ${sortClass('vencimento_legal')}" onclick="ordenarPor('vencimento_legal')">Vcto Legal ${sortIcon('vencimento_legal')}</th>
                            <th class="py-2.5 px-2 font-bold text-center sort-header ${sortClass('data_entrega')}" onclick="ordenarPor('data_entrega')">Entrega ${sortIcon('data_entrega')}</th>
                            <th class="py-2.5 px-2 font-bold text-center">Leitura</th>
                            <th class="py-2.5 px-2 font-bold text-center">Status</th>
                        </tr>
                    </thead>
                    <tbody class="text-xs">`;

        itens.forEach(item => {
            const badge = getBadge(item);
            const tooltip = getTooltip(item);
            const showCliente = visaoAtual !== 'cliente' ? `<div class="text-[10px] text-slate-400 truncate max-w-[200px] mt-0.5" title="${item.cliente}"><i class="fa-regular fa-building mr-0.5"></i>${item.cliente}</div>` : '';
            const showResp = (visaoAtual !== 'responsavel' && visaoAtual !== 'vence_hoje') ? `<div class="text-[10px] text-slate-400 truncate max-w-[200px] mt-0.5" title="${item.responsavel}"><i class="fa-solid fa-user-tie mr-0.5"></i>${item.responsavel}</div>` : '';
            const mainLabel = visaoAtual !== 'tarefa' ? item.obrigacao : item.cliente;

            html += `
                        <tr class="border-b border-slate-50 last:border-0 hover:bg-sky-50/40 transition-colors">
                            <td class="py-2.5 px-4">
                                <div class="font-bold text-slate-700">${mainLabel}</div>
                                ${showCliente}
                                ${showResp}
                            </td>
                            <td class="py-2.5 px-2 text-center text-slate-500 font-medium">${item.mes_ano}</td>
                            <td class="py-2.5 px-2 text-center text-slate-600 font-medium">${item.vencimento_interno}</td>
                            <td class="py-2.5 px-2 text-center text-slate-600 font-medium">${item.vencimento_legal}</td>
                            <td class="py-2.5 px-2 text-center text-slate-500">${item.data_entrega}</td>
                            <td class="py-2.5 px-2 text-center text-slate-500">${item.data_leitura}</td>
                            <td class="py-2.5 px-2 text-center">
                                <span class="tooltip-status px-2 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider border ${badge.cls}" data-tip="${tooltip}">
                                    ${badge.text}
                                </span>
                            </td>
                        </tr>`;
        });

        html += `</tbody></table></div></div>`;
    });

    container.innerHTML = html;
    // Animate progress bars
    requestAnimationFrame(() => {
        container.querySelectorAll('.progress-bar-animated').forEach(bar => {
            const w = bar.style.width; bar.style.width = '0%';
            requestAnimationFrame(() => { bar.style.width = w; });
        });
    });
}

// === Badge & Tooltip Helpers ===
function getBadge(item) {
    const map = {
        'NO_PRAZO': { cls: 'bg-emerald-100 text-emerald-700 border-emerald-200', text: 'No Prazo' },
        'ATRASADA_INTERNO': { cls: 'bg-amber-100 text-amber-700 border-amber-200', text: 'Atraso Interno' },
        'ATRASADA_LEGAL': { cls: 'bg-red-100 text-red-700 border-red-200', text: 'Atraso Legal' },
        'ENTREGUE': { cls: 'bg-slate-100 text-slate-600 border-slate-200', text: 'Entregue' }
    };
    return map[item.status_visual] || map['NO_PRAZO'];
}

function getTooltip(item) {
    if (item.status_visual === 'ENTREGUE') return 'Obrigação entregue ao cliente';
    if (item.status_visual === 'NO_PRAZO') return 'Dentro do prazo operacional';
    if (item.dias_atraso > 0) return `${item.dias_atraso} dia${item.dias_atraso > 1 ? 's' : ''} de atraso`;
    return '';
}

// === Date Parsing for Sort ===
function parseDateStr(s) {
    if (!s || s === '-') return '9999-99-99';
    const parts = s.split(/[/ ]/);
    if (parts.length >= 3) return `${parts[2]}-${parts[1]}-${parts[0]}`;
    return s;
}

// === Sorting ===
function ordenarPor(campo) {
    if (sortField === campo) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
    else { sortField = campo; sortDir = 'asc'; }
    if (dadosAtuais) renderizarDados(dadosAtuais.dados);
}

// === Group Toggle ===
function toggleGrupo(header) {
    const body = header.nextElementSibling;
    const arrow = header.querySelector('.grupo-arrow');
    body.classList.toggle('hidden');
    arrow.classList.toggle('rotate-90');
}

function toggleTodos() {
    todosExpandidos = !todosExpandidos;
    const btn = document.getElementById('btnToggle');
    document.querySelectorAll('.grupo-body').forEach(b => {
        todosExpandidos ? b.classList.remove('hidden') : b.classList.add('hidden');
    });
    document.querySelectorAll('.grupo-arrow').forEach(a => {
        todosExpandidos ? a.classList.add('rotate-90') : a.classList.remove('rotate-90');
    });
    btn.innerHTML = todosExpandidos
        ? '<i class="fa-solid fa-arrows-up-down mr-1"></i> Colapsar Todos'
        : '<i class="fa-solid fa-arrows-up-down mr-1"></i> Expandir Todos';
}

// === Search Filter ===
function filtrarGrupos(query) {
    const q = query.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    document.querySelectorAll('.grupo-container').forEach(g => {
        const text = g.textContent.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
        g.style.display = text.includes(q) ? '' : 'none';
    });
}

// === Produtividade Diária ===
function gerarMesesProdutividade() {
    const hoje = new Date();
    const nomes = ['Jan','Fev','Mar','Abr','Mai','Jun','Jul','Ago','Set','Out','Nov','Dez'];
    const container = document.getElementById('mesesProdutividade');
    let html = '';
    if (!mesProdSelecionado) {
        const m = String(hoje.getMonth() + 1).padStart(2, '0');
        mesProdSelecionado = `${m}/${hoje.getFullYear()}`;
    }
    for (let i = 3; i >= 0; i--) {
        const d = new Date(hoje.getFullYear(), hoje.getMonth() - i, 1);
        const m = String(d.getMonth() + 1).padStart(2, '0');
        const y = d.getFullYear();
        const mesAno = `${m}/${y}`;
        const label = `${nomes[d.getMonth()]}/${y}`;
        const isActive = mesAno === mesProdSelecionado;
        html += `<button onclick="selecionarMesProdutividade('${mesAno}', this)"
            class="mes-prod-btn px-4 py-2 rounded-lg text-sm font-bold transition-all ${isActive
                ? 'bg-emerald-500 text-white shadow-md shadow-emerald-200'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}">${label}</button>`;
    }
    container.innerHTML = html;
}

function selecionarMesProdutividade(mesAno, btnEl) {
    mesProdSelecionado = mesAno;
    document.querySelectorAll('.mes-prod-btn').forEach(b => {
        b.classList.remove('bg-emerald-500', 'text-white', 'shadow-md', 'shadow-emerald-200');
        b.classList.add('bg-slate-100', 'text-slate-600', 'hover:bg-slate-200');
    });
    if (btnEl) {
        btnEl.classList.remove('bg-slate-100', 'text-slate-600', 'hover:bg-slate-200');
        btnEl.classList.add('bg-emerald-500', 'text-white', 'shadow-md', 'shadow-emerald-200');
    }
    carregarProdutividade();
}

async function carregarProdutividade() {
    const loader = document.getElementById('loader');
    const container = document.getElementById('dados-container');
    container.innerHTML = '';
    loader.classList.remove('hidden');

    try {
        const res = await fetch(`/painel-gestao/produtividade-diaria?mes_ano=${mesProdSelecionado}`);
        if (!res.ok) throw new Error('Falha ao carregar produtividade');
        const data = await res.json();
        renderizarMatrizDiaria(data);
    } catch (err) {
        console.error(err);
        showToast('Erro', 'Não foi possível carregar a produtividade.', 'error');
    } finally {
        loader.classList.add('hidden');
    }
}

function renderizarMatrizDiaria(data) {
    const container = document.getElementById('dados-container');
    const matrix = data.matrix;
    const equipes = Object.keys(matrix).sort();

    if (equipes.length === 0) {
        container.innerHTML = '<div class="text-center py-10 text-slate-400 font-bold uppercase tracking-widest bg-slate-50 rounded-xl border border-slate-100"><i class="fa-regular fa-calendar-xmark mr-2"></i>Nenhuma entrega registrada neste mês.</div>';
        return;
    }

    const datesSet = new Set();
    equipes.forEach(eq => Object.keys(matrix[eq]).forEach(d => datesSet.add(d)));
    const dates = Array.from(datesSet).sort((a, b) => {
        const [d1,m1,y1] = a.split('/'); const [d2,m2,y2] = b.split('/');
        return new Date(y1,m1-1,d1) - new Date(y2,m2-1,d2);
    });

    let html = `
    <div class="overflow-x-auto bg-white border border-slate-200 rounded-xl shadow-sm">
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="bg-slate-50 border-b border-slate-200 text-xs text-slate-500 uppercase tracking-wider">
                    <th class="p-3 font-bold border-r border-slate-200 sticky left-0 bg-slate-50 z-10 w-24 shadow-[1px_0_0_#e2e8f0]">Data</th>`;

    equipes.forEach(eq => {
        html += `<th class="p-2 font-bold text-center border-r border-slate-100 align-bottom">
                    <div class="[writing-mode:vertical-rl] rotate-180 max-h-40 inline-block truncate" title="${eq}">${eq}</div>
                 </th>`;
    });
    html += `<th class="p-3 font-bold text-center border-l border-slate-200 align-bottom"><div class="[writing-mode:vertical-rl] rotate-180 inline-block">Total</div></th>
            </tr></thead><tbody class="text-sm">`;

    const totais = {};
    equipes.forEach(eq => totais[eq] = 0);
    let totalGeral = 0;

    dates.forEach(d => {
        let totalDia = 0;
        const dStr = d.substring(0, 5);
        html += `<tr class="border-b border-slate-100 hover:bg-slate-50/50 transition-colors">
                    <td class="p-3 font-semibold text-slate-700 border-r border-slate-200 sticky left-0 bg-white z-10 shadow-[1px_0_0_#e2e8f0]">${dStr}</td>`;

        equipes.forEach(eq => {
            const arr = (matrix[eq] && matrix[eq][d]) || [];
            const count = arr.length;
            totalDia += count;
            totais[eq] += count;
            if (count > 0) {
                const arrStr = encodeURIComponent(JSON.stringify(arr));
                html += `<td class="p-2 text-center border-r border-slate-100">
                    <button onclick="abrirModalTarefas('${eq}', '${d}', '${arrStr}')" class="w-7 h-7 rounded-full bg-emerald-50 text-emerald-600 font-bold hover:bg-emerald-500 hover:text-white hover:shadow-md transition-all text-xs mx-auto flex items-center justify-center">${count}</button>
                </td>`;
            } else {
                html += `<td class="p-2 text-center border-r border-slate-100 text-slate-300">-</td>`;
            }
        });
        totalGeral += totalDia;
        html += `<td class="p-3 text-center font-bold text-slate-700 border-l border-slate-200 bg-slate-50/30">${totalDia}</td></tr>`;
    });

    html += `<tr class="bg-slate-50 text-slate-700 font-bold border-t border-slate-200">
                <td class="p-3 border-r border-slate-200 sticky left-0 bg-slate-50 z-10 shadow-[1px_0_0_#e2e8f0]">TOTAL</td>`;
    equipes.forEach(eq => { html += `<td class="p-3 text-center border-r border-slate-100">${totais[eq]}</td>`; });
    html += `<td class="p-3 text-center border-l border-slate-200 text-emerald-600 text-lg">${totalGeral}</td></tr>`;
    html += `</tbody></table></div>`;
    container.innerHTML = html;
}

function abrirModalTarefas(equipe, dataStr, jsonEncoded) {
    const arr = JSON.parse(decodeURIComponent(jsonEncoded));
    document.getElementById('modalTarefasTitle').innerHTML = `<i class="fa-solid fa-list-check mr-2 text-sky-500"></i> ${equipe} <span class="text-slate-400 text-sm ml-2 font-medium">${dataStr}</span>`;
    let html = `<table class="w-full text-left border-collapse">
        <thead>
            <tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-100 bg-white">
                <th class="py-2.5 px-4 font-bold">Cliente</th>
                <th class="py-2.5 px-2 font-bold">Obrigação</th>
                <th class="py-2.5 px-2 font-bold text-center">Hora</th>
                <th class="py-2.5 px-2 font-bold text-center">Responsável</th>
            </tr>
        </thead>
        <tbody class="text-xs">`;
    arr.forEach(t => {
        html += `<tr class="border-b border-slate-50 hover:bg-sky-50/40 transition-colors">
            <td class="py-2.5 px-4 font-bold text-slate-700">${t.cliente}</td>
            <td class="py-2.5 px-2 text-slate-600">${t.obrigacao}</td>
            <td class="py-2.5 px-2 text-center text-slate-500 font-medium">${t.hora || '-'}</td>
            <td class="py-2.5 px-2 text-center text-slate-400 text-[10px] truncate max-w-[150px]" title="${t.responsavel}">${t.responsavel}</td>
        </tr>`;
    });
    html += `</tbody></table>`;
    document.getElementById('modalTarefasContent').innerHTML = html;
    document.getElementById('modalTarefas').classList.remove('hidden');
}

function fecharModalTarefas() {
    document.getElementById('modalTarefas').classList.add('hidden');
}


async function carregarJustificativas() {
    const mesAno = document.getElementById('filtroMesAno').value;
    const loader = document.getElementById('loader');
    const container = document.getElementById('dados-container');
    container.innerHTML = '';
    loader.classList.remove('hidden');

    try {
        const res = await fetch(`/justificativas/mensal?mes_ano=${mesAno}`);
        if (!res.ok) throw new Error("Falha ao carregar justificativas");
        const data = await res.json();
        renderizarJustificativas(data.data);
    } catch (err) {
        console.error(err);
        showToast('Erro', 'Não foi possível carregar as justificativas.', 'error');
    } finally {
        loader.classList.add('hidden');
    }
}

function renderizarJustificativas(tickets) {
    const container = document.getElementById('dados-container');
    if (!tickets || tickets.length === 0) {
        container.innerHTML = '<div class="text-center py-10 text-slate-400 font-bold uppercase tracking-widest bg-slate-50 rounded-xl border border-slate-100">Nenhum ticket de justificativa pendente para este período.</div>';
        return;
    }

    let html = `
    <div class="overflow-x-auto bg-white border border-slate-200 rounded-xl shadow-sm">
        <table class="w-full text-left border-collapse">
            <thead>
                <tr class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-200 bg-slate-50/50">
                    <th class="py-3 px-4 font-bold">Tarefa / Cliente</th>
                    <th class="py-3 px-2 font-bold text-center">Data Envio</th>
                    <th class="py-3 px-2 font-bold">Solicitante</th>
                    <th class="py-3 px-4 font-bold">Justificativa</th>
                    <th class="py-3 px-2 font-bold text-center">Evidências</th>
                    <th class="py-3 px-2 font-bold text-center">Status</th>
                    <th class="py-3 px-4 font-bold text-center">Ações</th>
                </tr>
            </thead>
            <tbody class="text-xs">`;

    tickets.forEach(t => {
        let badgeCls = 'bg-amber-50 text-amber-700 border-amber-200';
        if (t.status === 'APROVADO') badgeCls = 'bg-emerald-50 text-emerald-700 border-emerald-200';
        else if (t.status === 'REJEITADO') badgeCls = 'bg-red-50 text-red-700 border-red-200';

        let evidenciapts = '';
        if (t.arquivos_evidencia) {
            const urls = t.arquivos_evidencia.split(' | ');
            evidenciapts = urls.map((url, i) => `<a href="${url}" target="_blank" class="inline-block bg-sky-50 text-sky-700 px-2 py-0.5 rounded border border-sky-200 font-bold text-[10px] hover:bg-sky-100 mr-1"><i class="fa-solid fa-file mr-0.5"></i>Doc ${i+1}</a>`).join('');
        } else {
            evidenciapts = '<span class="text-slate-400">Nenhum anexo</span>';
        }

        const botoes = t.status === 'PENDENTE' ? `
            <div class="flex gap-2 justify-center">
                <button onclick="avaliarTicket('${t.id}', 'APROVADO')" class="px-2.5 py-1 bg-emerald-500 hover:bg-emerald-600 text-white font-bold rounded shadow-sm text-[10px] uppercase"><i class="fa-solid fa-check mr-0.5"></i>Aprovar</button>
                <button onclick="recusarTicketPrompt('${t.id}')" class="px-2.5 py-1 bg-red-500 hover:bg-red-600 text-white font-bold rounded shadow-sm text-[10px] uppercase"><i class="fa-solid fa-xmark mr-0.5"></i>Recusar</button>
            </div>
        ` : `<span class="text-slate-400 font-medium">—</span>`;

        html += `
                <tr class="border-b border-slate-100 last:border-0 hover:bg-slate-50/50 transition-colors">
                    <td class="py-3 px-4">
                        <div class="font-bold text-slate-700">${t.obrigacao}</div>
                        <div class="text-[10px] text-slate-400 mt-0.5"><i class="fa-regular fa-building mr-0.5"></i>${t.cliente}</div>
                        <div class="text-[9px] text-slate-400">Ref: ${t.id_controle_tarefa} | Venc: ${t.vencimento}</div>
                    </td>
                    <td class="py-3 px-2 text-center text-slate-500 font-medium">${t.criado_em}</td>
                    <td class="py-3 px-2 text-slate-600 font-medium">${t.solicitante_nome}</td>
                    <td class="py-3 px-4 text-slate-600 leading-relaxed italic max-w-xs break-words">${t.justificativa_texto}</td>
                    <td class="py-3 px-2 text-center">${evidenciapts}</td>
                    <td class="py-3 px-2 text-center">
                        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold border ${badgeCls}">
                            ${t.status}
                        </span>
                    </td>
                    <td class="py-3 px-4 text-center">${botoes}</td>
                </tr>`;
    });

    html += `</tbody></table></div>`;
    container.innerHTML = html;
}

let idTicketRecusa = null;

function recusarTicketPrompt(id) {
    idTicketRecusa = id;
    document.getElementById('txtMotivoRecusa').value = '';
    document.getElementById('modalRecusa').classList.remove('hidden');
}

function fecharModalRecusa() {
    idTicketRecusa = null;
    document.getElementById('modalRecusa').classList.add('hidden');
}

function confirmarRecusa() {
    if (!idTicketRecusa) return;
    const motivo = document.getElementById('txtMotivoRecusa').value.trim();
    if (!motivo) {
        showToast('Aviso', 'Por favor, informe o motivo da recusa.', 'warning');
        return;
    }
    avaliarTicket(idTicketRecusa, 'REJEITADO', motivo);
    fecharModalRecusa();
}

async function avaliarTicket(id, status, motivo = '') {
    const formData = new FormData();
    formData.append('status', status);
    if (motivo) formData.append('motivo_decisao', motivo);

    try {
        const res = await fetch(`/justificativas/${id}/avaliar`, {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        if (data.success) {
            showToast('Sucesso', `Justificativa ${status.toLowerCase()} com sucesso.`, 'success');
            carregarJustificativas();
        } else {
            showToast('Erro', data.message || "Erro ao processar.", 'error');
        }
    } catch (err) {
        console.error(err);
        showToast('Erro', 'Erro ao conectar ao servidor.', 'error');
    }
}

// === Telemetria & Recursos Estruturais ===
async function carregarTelemetria() {
    const icon = document.getElementById('icon-refresh-telemetria');
    if (icon) icon.classList.add('fa-spin');
    try {
        const res = await fetch('/painel-gestao/telemetria');
        if (!res.ok) throw new Error('Falha ao carregar telemetria');
        const data = await res.json();
        
        // Timestamp
        const tsEl = document.getElementById('telemetria-timestamp');
        if (tsEl && data.timestamp) tsEl.textContent = `Atualizado: ${data.timestamp}`;

        // WhatsApp Meta API
        if (data.whatsapp) {
            const wppDisp = document.getElementById('wpp-disparos-hoje');
            if (wppDisp) wppDisp.textContent = data.whatsapp.disparos_hoje;
            const wppMax = document.getElementById('wpp-cota-max');
            if (wppMax) wppMax.textContent = Number(data.whatsapp.cota_diaria).toLocaleString();
            const wppPerc = document.getElementById('wpp-perc-uso');
            if (wppPerc) wppPerc.textContent = `${data.whatsapp.percentual_uso}%`;
            
            const wppBar = document.getElementById('wpp-progress-bar');
            if (wppBar) {
                wppBar.style.width = `${Math.min(100, Math.max(3, data.whatsapp.percentual_uso))}%`;
                if (data.whatsapp.status === 'CRITICO') {
                    wppBar.className = 'bg-red-500 h-2 rounded-full transition-all duration-500';
                } else if (data.whatsapp.status === 'ATENCAO') {
                    wppBar.className = 'bg-amber-500 h-2 rounded-full transition-all duration-500';
                } else {
                    wppBar.className = 'bg-emerald-500 h-2 rounded-full transition-all duration-500';
                }
            }
            
            const wppBadge = document.getElementById('wpp-badge');
            if (wppBadge) {
                wppBadge.textContent = data.whatsapp.status;
                if (data.whatsapp.status === 'CRITICO') {
                    wppBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-red-50 text-red-700 border border-red-200';
                } else if (data.whatsapp.status === 'ATENCAO') {
                    wppBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200';
                } else {
                    wppBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-100';
                }
            }
        }

        // Central de Atendimento & SLA
        if (data.central) {
            const cAbertas = document.getElementById('central-abertas');
            if (cAbertas) cAbertas.textContent = data.central.abertas;
            const cResolvidas = document.getElementById('central-resolvidas');
            if (cResolvidas) cResolvidas.textContent = data.central.resolvidas_hoje;
            const cFrt = document.getElementById('central-frt');
            if (cFrt) cFrt.textContent = data.central.frt_medio || '0s';
            
            const slaBar = document.getElementById('sla-progress-bar');
            if (slaBar) {
                slaBar.style.width = `${Math.min(100, Math.max(5, data.central.taxa_cumprimento_sla))}%`;
            }
            
            const slaBadge = document.getElementById('sla-badge');
            if (slaBadge) {
                if (data.central.status_conexao === 'STANDBY') {
                    slaBadge.textContent = 'Indisponível';
                    slaBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-500 border border-slate-200';
                } else {
                    slaBadge.textContent = `${data.central.taxa_cumprimento_sla}% SLA`;
                    if (data.central.taxa_cumprimento_sla < 90) {
                        slaBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200';
                    } else {
                        slaBadge.className = 'px-2 py-0.5 rounded text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-100';
                    }
                }
            }
        }

        // IA Gemini
        if (data.ia) {
            const iaMes = document.getElementById('ia-cfo-mes');
            if (iaMes) iaMes.textContent = data.ia.msgs_cfo_mes;
            const iaHoje = document.getElementById('ia-cfo-hoje');
            if (iaHoje) iaHoje.textContent = data.ia.msgs_cfo_hoje;
            const modelEl = document.getElementById('ia-modelo-triage');
            if (modelEl && data.ia.modelo_triage) modelEl.textContent = data.ia.modelo_triage;
        }

        // Banco de Dados & Certificados
        if (data.banco_capacidade) {
            const bCli = document.getElementById('banco-clientes-ativos');
            if (bCli) bCli.textContent = data.banco_capacidade.clientes_ativos;
            const bTar = document.getElementById('banco-tarefas-ativas');
            if (bTar) bTar.textContent = data.banco_capacidade.tarefas_ativas_esteira;
            const bProt = document.getElementById('banco-protocolos');
            if (bProt) bProt.textContent = data.banco_capacidade.protocolos_emitidos;
            
            const certCountEl = document.getElementById('cert-alerta-count');
            if (certCountEl) {
                const vencendo = data.banco_capacidade.certificados_alerta_30d;
                const vencidos = data.banco_capacidade.certificados_vencidos;
                if (vencidos > 0) {
                    certCountEl.innerHTML = `<span class="text-red-600 font-bold">${vencidos} vencido(s)</span>`;
                } else if (vencendo > 0) {
                    certCountEl.innerHTML = `<span class="text-amber-600 font-bold">${vencendo} a vencer</span>`;
                } else {
                    certCountEl.innerHTML = `<span class="text-emerald-600 font-bold">100% em dia</span>`;
                }
            }
        }
    } catch (err) {
        console.error('[Telemetria] Erro ao carregar dados:', err);
    } finally {
        if (icon) icon.classList.remove('fa-spin');
    }
}

// === Init ===
document.addEventListener("DOMContentLoaded", () => {
    carregarDados();
    carregarTelemetria();
});
