    document.addEventListener("DOMContentLoaded", function() {
        const fin = (window.ANALISE_FINANCEIRA_CONFIG && window.ANALISE_FINANCEIRA_CONFIG.fin) || {};
        const eco = (window.ANALISE_FINANCEIRA_CONFIG && window.ANALISE_FINANCEIRA_CONFIG.eco) || {};
        const ope = (window.ANALISE_FINANCEIRA_CONFIG && window.ANALISE_FINANCEIRA_CONFIG.ope) || {};

        const colors = {
            navy: '#0F172A', blue: '#1D4ED8', green: '#10b981', emerald: '#059669',
            red: '#ef4444', amber: '#f59e0b', teal: '#14b8a6', slate: '#64748b',
            cyan: '#06b6d4', rose: '#f43f5e'
        };

        const chartOpts = (showLegend = true) => ({
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { display: showLegend, position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } },
            scales: {
                y: { beginAtZero: true, ticks: { font: { size: 10 }, callback: v => 'R$ ' + v.toLocaleString('pt-BR') } },
                x: { ticks: { font: { size: 10 } } }
            }
        });

        const pctOpts = (showLegend = false) => ({
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: { legend: { display: showLegend, position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } },
            scales: {
                y: { beginAtZero: true, ticks: { font: { size: 10 }, callback: v => v + '%' } },
                x: { ticks: { font: { size: 10 } } }
            }
        });

        // FINANCEIRO
        new Chart(document.getElementById('chartCaixa'), {
            type: 'bar', data: { labels: fin.labels, datasets: [
                { label: 'Saldo em Caixa', data: fin.caixa, backgroundColor: colors.emerald + '99', borderColor: colors.emerald, borderWidth: 1, borderRadius: 4 }
            ]}, options: chartOpts(false)
        });

        new Chart(document.getElementById('chartAtivoPassivo'), {
            type: 'bar', data: { labels: fin.labels, datasets: [
                { label: 'Ativo Circulante', data: fin.ativo_circ, backgroundColor: colors.blue + '80', borderColor: colors.blue, borderWidth: 1, borderRadius: 4 },
                { label: 'Passivo Circulante', data: fin.passivo_circ, backgroundColor: colors.red + '80', borderColor: colors.red, borderWidth: 1, borderRadius: 4 }
            ]}, options: chartOpts(true)
        });

        new Chart(document.getElementById('chartLiquidez'), {
            type: 'line', data: { labels: fin.labels, datasets: [
                { label: 'Liquidez Corrente', data: fin.liquidez, borderColor: colors.cyan, backgroundColor: colors.cyan + '20', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 },
                { label: 'Referência (1.0)', data: fin.labels.map(() => 1), borderColor: '#94a3b8', borderDash: [5, 5], borderWidth: 1, pointRadius: 0, fill: false }
            ]}, options: { responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: true, position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } },
                scales: { y: { beginAtZero: true, ticks: { font: { size: 10 } } }, x: { ticks: { font: { size: 10 } } } }
            }
        });

        new Chart(document.getElementById('chartPatrimonio'), {
            type: 'line', data: { labels: fin.labels, datasets: [
                { label: 'Patrimônio Líquido', data: fin.patrimonio, borderColor: colors.navy, backgroundColor: colors.navy + '15', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 }
            ]}, options: chartOpts(false)
        });

        new Chart(document.getElementById('chartCcl'), {
            type: 'bar', data: { labels: fin.labels, datasets: [
                { label: 'Capital Circulante Líquido', data: fin.ccl, backgroundColor: fin.ccl.map(v => v >= 0 ? colors.blue + '80' : colors.red + '80'),
                  borderColor: fin.ccl.map(v => v >= 0 ? colors.blue : colors.red), borderWidth: 1, borderRadius: 4 }
            ]}, options: chartOpts(false)
        });

        new Chart(document.getElementById('chartEndividamento'), {
            type: 'line', data: { labels: fin.labels, datasets: [
                { label: 'Grau de Endividamento', data: fin.endividamento, borderColor: colors.red, backgroundColor: colors.red + '20', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 }
            ]}, options: pctOpts(false)
        });

        // ECONÔMICO
        new Chart(document.getElementById('chartEconomico'), {
            type: 'bar', data: { labels: eco.labels, datasets: [
                { label: 'Receita', data: eco.receita, backgroundColor: colors.blue + '70', borderColor: colors.blue, borderWidth: 1, borderRadius: 4 },
                { label: 'EBITDA', data: eco.ebitda, backgroundColor: colors.green + '70', borderColor: colors.green, borderWidth: 1, borderRadius: 4 },
                { label: 'Lucro', data: eco.lucro, backgroundColor: colors.navy + '70', borderColor: colors.navy, borderWidth: 1, borderRadius: 4 }
            ]}, options: chartOpts(true)
        });

        new Chart(document.getElementById('chartMargem'), {
            type: 'line', data: { labels: eco.labels, datasets: [
                { label: 'Margem EBITDA', data: eco.margem, borderColor: colors.amber, backgroundColor: colors.amber + '20', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 }
            ]}, options: pctOpts(false)
        });

        new Chart(document.getElementById('chartResultFin'), {
            type: 'bar', data: { labels: eco.labels, datasets: [
                { label: 'Resultado Financeiro', data: eco.resultado_fin, backgroundColor: eco.resultado_fin.map(v => v >= 0 ? colors.green + '80' : colors.red + '80'),
                  borderColor: eco.resultado_fin.map(v => v >= 0 ? colors.green : colors.red), borderWidth: 1, borderRadius: 4 }
            ]}, options: chartOpts(false)
        });

        new Chart(document.getElementById('chartMargemLiquida'), {
            type: 'line', data: { labels: eco.labels, datasets: [
                { label: 'Margem Líquida', data: eco.margem_liquida, borderColor: colors.emerald, backgroundColor: colors.emerald + '20', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 }
            ]}, options: pctOpts(false)
        });

        new Chart(document.getElementById('chartRentabilidade'), {
            type: 'bar', data: { labels: eco.labels, datasets: [
                { label: 'ROE (Patrimônio)', data: eco.roe, backgroundColor: colors.teal + '80', borderColor: colors.teal, borderWidth: 1, borderRadius: 4 },
                { label: 'ROA (Ativos)', data: eco.roa, backgroundColor: colors.cyan + '80', borderColor: colors.cyan, borderWidth: 1, borderRadius: 4 }
            ]}, options: pctOpts(true)
        });

        // OPERACIONAL
        const lastIdx = ope.labels.length - 1;
        new Chart(document.getElementById('chartDespPizza'), {
            type: 'doughnut', data: {
                labels: ['Impostos', 'CMV/CPV', 'Desp. Operacionais', 'Desp. Pessoal', 'Depreciação'],
                datasets: [{ data: [ope.impostos[lastIdx], ope.cmv[lastIdx], ope.desp_oper[lastIdx], ope.desp_pessoal[lastIdx], ope.deprec[lastIdx]],
                    backgroundColor: [colors.red + 'cc', colors.amber + 'cc', colors.blue + 'cc', colors.green + 'cc', colors.slate + 'cc'],
                    borderWidth: 0 }]
            }, options: { responsive: true, maintainAspectRatio: false,
                plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } } } }
        });

        new Chart(document.getElementById('chartDespEvolucao'), {
            type: 'line', data: { labels: ope.labels, datasets: [
                { label: 'Impostos', data: ope.impostos, borderColor: colors.red, borderWidth: 2, tension: 0.3, pointRadius: 3, fill: false },
                { label: 'CMV', data: ope.cmv, borderColor: colors.amber, borderWidth: 2, tension: 0.3, pointRadius: 3, fill: false },
                { label: 'Desp. Oper.', data: ope.desp_oper, borderColor: colors.blue, borderWidth: 2, tension: 0.3, pointRadius: 3, fill: false },
                { label: 'Pessoal', data: ope.desp_pessoal, borderColor: colors.green, borderWidth: 2, tension: 0.3, pointRadius: 3, fill: false },
            ]}, options: chartOpts(true)
        });

        new Chart(document.getElementById('chartMargemContrib'), {
            type: 'line', data: { labels: ope.labels, datasets: [
                { label: 'Margem Contribuição Bruta', data: ope.margem_contrib, borderColor: colors.amber, backgroundColor: colors.amber + '20', fill: true, tension: 0.3, borderWidth: 2, pointRadius: 4 }
            ]}, options: pctOpts(false)
        });

        new Chart(document.getElementById('chartPesoGastos'), {
            type: 'bar', data: { labels: ope.labels, datasets: [
                { label: 'Peso Tributário', data: ope.peso_trib, backgroundColor: colors.red + '70', borderColor: colors.red, borderWidth: 1, borderRadius: 4 },
                { label: 'Rep. Pessoal', data: ope.rep_pessoal, backgroundColor: colors.green + '70', borderColor: colors.green, borderWidth: 1, borderRadius: 4 }
            ]}, options: pctOpts(true)
        });

        // PROJEÇÃO INTERATIVA
        const recs = eco.receita;
        const lucs = eco.lucro;
        const exps = recs.map((r, idx) => r - lucs[idx]);
        const numPeriods = recs.length;

        // Calcular Média de Crescimento de Receita (MoM)
        let growthRates = [];
        for (let i = 1; i < numPeriods; i++) {
            if (recs[i - 1] > 0) {
                growthRates.push((recs[i] - recs[i - 1]) / recs[i - 1]);
            }
        }
        const avgGrowth = growthRates.length > 0 ? (growthRates.reduce((a, b) => a + b, 0) / growthRates.length) : 0;
        const avgGrowthPct = Math.round(avgGrowth * 1000) / 10;

        // Calcular Média de Comprometimento de Despesas
        let expRatios = [];
        for (let i = 0; i < numPeriods; i++) {
            if (recs[i] > 0) {
                expRatios.push(exps[i] / recs[i]);
            }
        }
        const avgExpRatio = expRatios.length > 0 ? (expRatios.reduce((a, b) => a + b, 0) / expRatios.length) : 0.7;
        const avgExpRatioPct = Math.round(avgExpRatio * 100);

        // Atualizar Labels das Médias Históricas
        document.getElementById('lblMediaCrescimento').innerText = avgGrowthPct.toFixed(1) + '%';
        document.getElementById('lblMediaDespesas').innerText = avgExpRatioPct.toFixed(1) + '%';

        // Configurar Sliders com Valores Iniciais
        const sliderCrescimento = document.getElementById('sliderCrescimento');
        const sliderDespesas = document.getElementById('sliderDespesas');
        sliderCrescimento.value = Math.max(-50, Math.min(50, Math.round(avgGrowthPct)));
        sliderDespesas.value = Math.max(10, Math.min(150, Math.round(avgExpRatioPct)));

        // Função para incrementar mês no formato MM/AAAA
        function getNextMonthLabel(lastLabel, offset) {
            const parts = lastLabel.split('/');
            let m = parseInt(parts[0]);
            let y = parseInt(parts[1]);
            m += offset;
            while (m > 12) {
                m -= 12;
                y += 1;
            }
            return String(m).padStart(2, '0') + '/' + y;
        }

        // Criar Gráfico de Projeção
        const projLabels = [
            ...eco.labels,
            getNextMonthLabel(eco.labels[numPeriods - 1], 1),
            getNextMonthLabel(eco.labels[numPeriods - 1], 2),
            getNextMonthLabel(eco.labels[numPeriods - 1], 3)
        ];

        // Preparar datasets do gráfico
        const histData = [...recs, null, null, null];
        const projData = eco.labels.map(() => null);
        projData[numPeriods - 1] = recs[numPeriods - 1]; // conectar a linha

        const chartProjecao = new Chart(document.getElementById('chartProjecao'), {
            type: 'line',
            data: {
                labels: projLabels,
                datasets: [
                    {
                        label: 'Receita Real',
                        data: histData,
                        borderColor: colors.navy,
                        backgroundColor: colors.navy + '10',
                        borderWidth: 2,
                        pointRadius: 4,
                        fill: false
                    },
                    {
                        label: 'Receita Projetada',
                        data: projData,
                        borderColor: colors.blue,
                        backgroundColor: colors.blue + '10',
                        borderWidth: 2,
                        borderDash: [5, 5],
                        pointRadius: 4,
                        fill: false
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: true, position: 'bottom', labels: { boxWidth: 10, font: { size: 10 } } }
                },
                scales: {
                    y: { beginAtZero: true, ticks: { font: { size: 10 }, callback: v => 'R$ ' + v.toLocaleString('pt-BR') } },
                    x: { ticks: { font: { size: 10 } } }
                }
            }
        });

        // Função principal de recálculo da projeção
        function updateProjection() {
            const growthRate = parseFloat(sliderCrescimento.value);
            const expRatio = parseFloat(sliderDespesas.value);

            // Atualizar spans dos valores atuais dos sliders
            document.getElementById('valCrescimento').innerText = (growthRate >= 0 ? '+' : '') + growthRate.toFixed(1) + '%';
            document.getElementById('valDespesas').innerText = expRatio.toFixed(1) + '%';

            // Simular próximos 3 períodos
            let lastRec = recs[numPeriods - 1];
            let simulated = [];

            for (let i = 1; i <= 3; i++) {
                const nextRec = lastRec * (1 + growthRate / 100);
                const nextExp = nextRec * (expRatio / 100);
                const nextLuc = nextRec - nextExp;
                const label = getNextMonthLabel(eco.labels[numPeriods - 1], i);

                simulated.push({
                    label: label,
                    receita: nextRec,
                    despesa: nextExp,
                    lucro: nextLuc,
                    margem: nextRec > 0 ? (nextLuc / nextRec * 100) : 0
                });

                lastRec = nextRec;
            }

            // Atualizar KPIs Dinâmicos (relativos ao primeiro mês projetado)
            const first = simulated[0];
            document.getElementById('kpiProjReceita').innerText = 'R$ ' + Math.round(first.receita).toLocaleString('pt-BR');
            document.getElementById('kpiProjDespesas').innerText = 'R$ ' + Math.round(first.despesa).toLocaleString('pt-BR');
            
            const kpiLucro = document.getElementById('kpiProjLucro');
            kpiLucro.innerText = 'R$ ' + Math.round(first.lucro).toLocaleString('pt-BR');
            if (first.lucro >= 0) {
                kpiLucro.className = 'text-base font-extrabold text-emerald-600';
            } else {
                kpiLucro.className = 'text-base font-extrabold text-red-600';
            }

            const kpiMargem = document.getElementById('kpiProjMargem');
            kpiMargem.innerText = first.margem.toFixed(1).replace('.', ',') + '%';
            if (first.margem >= 0) {
                kpiMargem.className = 'text-base font-extrabold text-emerald-600';
            } else {
                kpiMargem.className = 'text-base font-extrabold text-red-600';
            }

            // Atualizar Tabela
            const tbody = document.getElementById('tbodyProjecao');
            tbody.innerHTML = '';
            simulated.forEach(item => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td class="font-semibold text-slate-700">${item.label}</td>
                    <td class="num font-bold text-slate-800">R$ ${Math.round(item.receita).toLocaleString('pt-BR')}</td>
                    <td class="num text-slate-600">R$ ${Math.round(item.despesa).toLocaleString('pt-BR')}</td>
                    <td class="num font-semibold ${item.lucro >= 0 ? 'text-emerald-600' : 'text-red-600'}">R$ ${Math.round(item.lucro).toLocaleString('pt-BR')}</td>
                    <td class="num font-semibold ${item.margem >= 0 ? 'text-emerald-600' : 'text-red-600'}">${item.margem.toFixed(1).replace('.', ',')}%</td>
                `;
                tbody.appendChild(tr);
            });

            // Atualizar linha de projeção no gráfico
            chartProjecao.data.datasets[1].data = [
                ...eco.labels.slice(0, -1).map(() => null),
                recs[numPeriods - 1], // início de conexão
                simulated[0].receita,
                simulated[1].receita,
                simulated[2].receita
            ];
            chartProjecao.update();
        }

        // Event Listeners
        sliderCrescimento.addEventListener('input', updateProjection);
        sliderDespesas.addEventListener('input', updateProjection);

        document.getElementById('btnResetCrescimento').addEventListener('click', (e) => {
            e.preventDefault();
            sliderCrescimento.value = Math.round(avgGrowthPct);
            updateProjection();
        });

        document.getElementById('btnResetDespesas').addEventListener('click', (e) => {
            e.preventDefault();
            sliderDespesas.value = Math.round(avgExpRatioPct);
            updateProjection();
        });

        // Executar simulação inicial
        updateProjection();
    });

    function switchPillar(id, el) {
        document.querySelectorAll('.pillar-content').forEach(c => c.classList.remove('active'));
        document.querySelectorAll('.pillar-tab').forEach(t => t.classList.remove('active'));
        document.getElementById('pillar-' + id).classList.add('active');
        el.classList.add('active');
    }
