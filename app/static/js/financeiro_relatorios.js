/* Fluxo 5: Consultas Unificadas, DRE (Período, Comparativa Jan-Dez & Drill-Down), Fluxo de Caixa e Aging */

let fcChartInstance = null;
let filtrosConsultasCarregados = false;

function selecionarSubAbaRel(sub) {
    document.querySelectorAll('.subtab-rel-btn').forEach(b => {
        b.classList.remove('bg-sky-600', 'text-white');
        b.classList.add('text-slate-600');
    });
    const ativo = document.getElementById(`subtab-rel-${sub}`);
    if (ativo) {
        ativo.classList.add('bg-sky-600', 'text-white');
        ativo.classList.remove('text-slate-600');
    }
    ['dre', 'fluxo', 'consultas', 'config'].forEach(k => {
        document.getElementById(`subpanel-rel-${k}`)?.classList.toggle('hidden', k !== sub);
    });

    if (sub === 'fluxo') { carregarSelectBancosFluxo(); consultarAging(); }
    if (sub === 'consultas') carregarFiltrosConsultaUnificada();
    if (sub === 'config') {
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
        if (typeof carregarPlanoContas === 'function') carregarPlanoContas();
        if (typeof carregarRegrasClassificacao === 'function') carregarRegrasClassificacao();
        if (typeof carregarDeParaOmie === 'function') carregarDeParaOmie();
        if (typeof carregarSelectsMovimentacoes === 'function') carregarSelectsMovimentacoes();
    }
}

function alternarModoDre() {
    const modo = document.getElementById('dre-visao')?.value || 'periodo';
    const isPeriodoOuContabil = modo === 'periodo' || modo === 'contabil';
    document.getElementById('form-dre-periodo')?.classList.toggle('hidden', !isPeriodoOuContabil);
    document.getElementById('form-dre-comparativa')?.classList.toggle('hidden', modo !== 'comparativa');
    document.getElementById('form-dre-comparativa')?.classList.toggle('flex', modo === 'comparativa');
}

async function carregarSelectBancosFluxo() {
    const sel = document.getElementById('fc-conta');
    if (!sel) return;
    const resp = await fetch('/api/financeiro/gerencial/contas-bancarias');
    const contas = resp.ok ? await resp.json() : [];
    sel.innerHTML = '<option value="">Todas as contas (Consolidado)</option>' + contas.map(c => `<option value="${c.id}">${escapeHtml(c.nome)}</option>`).join('');
}

async function consultarDreDetalhada(e) {
    if (e) e.preventDefault();
    const modo = document.getElementById('dre-visao')?.value || 'periodo';
    if (modo === 'contabil') {
        return consultarDreContabil();
    }
    const inicio = document.getElementById('dre-inicio').value;
    const fim = document.getElementById('dre-fim').value;
    const regime = document.getElementById('dre-regime').value;
    const box = document.getElementById('resultado-dre');
    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/dre-detalhada?data_inicio=${inicio}&data_fim=${fim}&regime=${regime}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar DRE');

        const r = d.resumo || {};
        const alertaPend = (d.nao_classificadas || 0) > 0
            ? `<div onclick="abrirDreDrilldown('', 'Lançamentos Sem Classificação', '${inicio}', '${fim}', '${regime}', true)" class="mb-4 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 cursor-pointer hover:bg-amber-100">Atenção: existem <strong>${d.nao_classificadas}</strong> movimentações sem classificação no período (clique para inspecionar).</div>`
            : '';

        const linhasHtml = (d.linhas || []).map(ln => `
            <tr onclick="abrirDreDrilldown('${ln.plano_conta_id || ''}', '${escapeHtml(ln.codigo + ' · ' + ln.nome)}', '${inicio}', '${fim}', '${regime}', false)" class="border-b border-slate-100 text-xs hover:bg-sky-50/70 cursor-pointer">
                <td class="py-2 pr-3 font-mono text-slate-500">${escapeHtml(ln.codigo)}</td>
                <td class="py-2 pr-3 text-slate-800 font-medium">${escapeHtml(ln.nome)} <span class="text-[10px] text-sky-600 ml-1">ver itens →</span></td>
                <td class="py-2 pr-3 uppercase text-slate-400">${escapeHtml(ln.tipo)}</td>
                <td class="py-2 pr-3 text-right font-semibold">${formatarMoeda(ln.valor)}</td>
                <td class="py-2 text-right text-slate-500">${Number(ln.av_percent).toFixed(1)}%</td>
            </tr>
        `).join('');

        box.innerHTML = `
            ${alertaPend}
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Bruta</p><p class="font-bold text-emerald-700">${formatarMoeda(r.receita_bruta)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Líquida</p><p class="font-bold text-slate-800">${formatarMoeda(r.receita_liquida)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Custos + Desp. + Imp.</p><p class="font-bold text-rose-600">${formatarMoeda(Number(r.custos || 0) + Number(r.despesas || 0) + Number(r.impostos || 0))}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Resultado Líquido</p><p class="font-bold ${r.resultado_liquido >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${formatarMoeda(r.resultado_liquido)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Código</th><th class="py-2 pr-3">Conta (Clique p/ Drill-Down)</th><th class="py-2 pr-3">Grupo</th><th class="py-2 pr-3 text-right">Valor</th><th class="py-2 text-right">AV %</th></tr></thead>
                    <tbody>${linhasHtml || '<tr><td colspan="5" class="py-6 text-center text-slate-400">Sem lançamentos classificados no período.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

async function consultarDreComparativa(e) {
    if (e) e.preventDefault();
    const ano = document.getElementById('dre-comp-ano').value;
    const regime = document.getElementById('dre-comp-regime').value;
    const box = document.getElementById('resultado-dre');
    const inicioAno = `${ano}-01-01`;
    const fimAno = `${ano}-12-31`;
    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/dre-comparativa?ano=${ano}&regime=${regime}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar DRE Comparativa');
        const mesesNomes = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
        const thMeses = mesesNomes.map(m => `<th class="py-2 px-2 text-right">${m}</th>`).join('');
        const linhasHtml = (d.linhas || []).map(ln => {
            const cols = (ln.valores_mensais || []).map(v => `<td class="py-2 px-2 text-right whitespace-nowrap">${v ? Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) : '-'}</td>`).join('');
            return `
                <tr onclick="abrirDreDrilldown('${ln.plano_conta_id}', '${escapeHtml(ln.codigo + ' · ' + ln.nome)}', '${inicioAno}', '${fimAno}', '${regime}', false)" class="border-b border-slate-100 text-xs hover:bg-sky-50/70 cursor-pointer">
                    <td class="py-2 pr-3 font-medium text-slate-800 whitespace-nowrap">${escapeHtml(ln.codigo)} · ${escapeHtml(ln.nome)}</td>
                    ${cols}
                    <td class="py-2 pl-3 text-right font-bold whitespace-nowrap">${formatarMoeda(ln.total_ano)}</td>
                    <td class="py-2 pl-2 text-right text-slate-500">${Number(ln.av_percent).toFixed(1)}%</td>
                </tr>
            `;
        }).join('');
        const rm = d.resumo_mensal?.resultado_liquido || [];
        const resCols = rm.map(v => `<td class="py-2 px-2 text-right font-bold ${v >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}</td>`).join('');

        box.innerHTML = `
            <div class="overflow-x-auto">
                <table class="min-w-full text-xs">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Conta (${ano})</th>${thMeses}<th class="py-2 pl-3 text-right">Total</th><th class="py-2 pl-2 text-right">AV%</th></tr></thead>
                    <tbody>
                        ${linhasHtml || '<tr><td colspan="15" class="py-6 text-center text-slate-400">Sem lançamentos no ano.</td></tr>'}
                        <tr class="bg-slate-50 border-t-2 border-slate-300">
                            <td class="py-2 pr-3 font-bold text-slate-800">Resultado Líquido</td>
                            ${resCols}
                            <td class="py-2 pl-3 text-right font-bold ${(d.resumo_anual?.resultado_liquido || 0) >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${formatarMoeda(d.resumo_anual?.resultado_liquido)}</td>
                            <td></td>
                        </tr>
                    </tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

async function abrirDreDrilldown(planoId, nomeConta, inicio, fim, regime, semClassif) {
    document.getElementById('drill-titulo').textContent = nomeConta;
    document.getElementById('drill-subtitulo').textContent = `Período: ${formatarDataBR(inicio)} a ${formatarDataBR(fim)} · Regime: ${regime}`;
    const box = document.getElementById('drill-conteudo');
    box.innerHTML = '<div class="py-8 text-center text-slate-400">Carregando lançamentos...</div>';
    document.getElementById('modal-dre-drilldown').classList.remove('hidden');

    const params = new URLSearchParams({ data_inicio: inicio, data_fim: fim, regime, sem_classificacao: semClassif ? 'true' : 'false' });
    if (planoId && !semClassif) params.set('plano_conta_id', planoId);
    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/dre-drilldown?${params.toString()}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao carregar drill-down');
        if (!d.itens?.length) {
            box.innerHTML = '<div class="py-8 text-center text-slate-400">Nenhum lançamento encontrado.</div>';
            return;
        }
        box.innerHTML = `
            <p class="text-xs text-slate-600 mb-3"><strong>${d.quantidade}</strong> lançamento(s) · Total: <strong>${formatarMoeda(d.total)}</strong></p>
            <table class="min-w-full text-xs">
                <thead class="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                    <tr><th class="py-2 px-2 text-left">Data</th><th class="py-2 px-2 text-left">Banco</th><th class="py-2 px-2 text-left">Descrição</th><th class="py-2 px-2 text-right">Valor</th><th class="py-2 px-2 text-right">Ação</th></tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                    ${d.itens.map(i => `
                        <tr class="hover:bg-slate-50">
                            <td class="py-2 px-2 whitespace-nowrap">${formatarDataBR(i.data)}</td>
                            <td class="py-2 px-2">${escapeHtml(i.conta_nome)}</td>
                            <td class="py-2 px-2">
                                ${escapeHtml(i.descricao)}
                                ${i.parcial ? `<span class="ml-1 px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 text-[10px]">Parcial de ${formatarMoeda(i.valor_total)}</span>` : ''}
                            </td>
                            <td class="py-2 px-2 text-right font-semibold ${i.tipo === 'entrada' ? 'text-emerald-700' : 'text-rose-600'}">${formatarMoeda(i.valor)}</td>
                            <td class="py-2 px-2 text-right whitespace-nowrap">
                                <button type="button" onclick="editarClassificacaoDoDrilldown('${i.id}', '${String(planoId || '').replace(/'/g, '')}', '${escapeHtml(nomeConta).replace(/'/g, '')}', '${inicio}', '${fim}', '${regime}', ${semClassif ? 'true' : 'false'})" class="px-2 py-0.5 text-[11px] font-medium rounded border border-slate-300 text-slate-700 hover:bg-slate-100 cursor-pointer">
                                    Editar / Ratear
                                </button>
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

function editarClassificacaoDoDrilldown(movId, planoId, nomeConta, inicio, fim, regime, semClassif) {
    if (typeof abrirModalClassificarMov !== 'function') return;
    abrirModalClassificarMov(movId, async () => {
        await abrirDreDrilldown(planoId, nomeConta, inicio, fim, regime, semClassif);
        if (typeof consultarDreGerencial === 'function') await consultarDreGerencial();
    });
}

function fecharModalDrilldown() {
    document.getElementById('modal-dre-drilldown')?.classList.add('hidden');
}

function exportarDreContabilPdf() {
    const inicio = document.getElementById('dre-inicio')?.value;
    const fim = document.getElementById('dre-fim')?.value;
    const regime = document.getElementById('dre-regime')?.value || 'competencia';
    if (!inicio || !fim) {
        showToast('Atenção', 'Informe Data Início e Data Fim para exportar o PDF.', 'warning');
        return;
    }
    window.open(`/api/financeiro/gerencial/relatorios/dre-contabil/pdf?data_inicio=${inicio}&data_fim=${fim}&regime=${regime}`, '_blank');
}

async function consultarDreContabil() {
    const inicio = document.getElementById('dre-inicio').value;
    const fim = document.getElementById('dre-fim').value;
    const regime = document.getElementById('dre-regime').value;
    const box = document.getElementById('resultado-dre');
    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/dre-contabil?data_inicio=${inicio}&data_fim=${fim}&regime=${regime}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar DRE Contábil');

        const r = d.resumo || {};
        const tot = d.totais || {};
        const fmtSaldo = (v, dc) => `${formatarMoeda(Math.abs(Number(v || 0)))}${dc ? ' <span class="text-[10px] font-bold text-slate-500">' + dc + '</span>' : ''}`;

        const linhasHtml = (d.linhas || []).map(ln => {
            const pad = Math.min(ln.nivel || 0, 5) * 16;
            const trClass = ln.is_sintetica
                ? (ln.nivel === 0 ? 'bg-slate-100 font-bold text-slate-900 border-b border-slate-300' : 'bg-slate-50 font-semibold text-slate-800 border-b border-slate-200')
                : 'border-b border-slate-100 text-slate-700 hover:bg-sky-50/70 cursor-pointer';
            const onclickAttr = ln.is_sintetica
                ? ''
                : `onclick="abrirDreDrilldown('${ln.plano_conta_id || ''}', '${escapeHtml(ln.codigo + ' · ' + ln.nome)}', '${inicio}', '${fim}', '${regime}', false)"`;
            return `
                <tr ${onclickAttr} class="text-xs ${trClass}">
                    <td class="py-2 pr-3 font-mono whitespace-nowrap">${escapeHtml(ln.codigo)}</td>
                    <td class="py-2 pr-3" style="padding-left:${pad}px">${escapeHtml(ln.nome)}</td>
                    <td class="py-2 pr-3 uppercase text-[10px] text-slate-400">${escapeHtml(ln.tipo)}</td>
                    <td class="py-2 pr-3 text-right whitespace-nowrap">${fmtSaldo(ln.saldo_anterior, ln.dc_anterior)}</td>
                    <td class="py-2 pr-3 text-right whitespace-nowrap text-rose-700">${ln.debito ? formatarMoeda(ln.debito) : '-'}</td>
                    <td class="py-2 pr-3 text-right whitespace-nowrap text-emerald-700">${ln.credito ? formatarMoeda(ln.credito) : '-'}</td>
                    <td class="py-2 text-right whitespace-nowrap">${fmtSaldo(ln.saldo_atual, ln.dc_atual)}</td>
                </tr>
            `;
        }).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Bruta</p><p class="font-bold text-emerald-700">${formatarMoeda(r.receita_bruta)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Líquida</p><p class="font-bold text-slate-800">${formatarMoeda(r.receita_liquida)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Custos + Desp. + Imp.</p><p class="font-bold text-rose-600">${formatarMoeda(Number(r.custos || 0) + Number(r.despesas || 0) + Number(r.impostos || 0))}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Resultado Líquido</p><p class="font-bold ${r.resultado_liquido >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${formatarMoeda(r.resultado_liquido)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead>
                        <tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200">
                            <th class="py-2 pr-3">Código</th>
                            <th class="py-2 pr-3">Conta Contábil</th>
                            <th class="py-2 pr-3">Tipo</th>
                            <th class="py-2 pr-3 text-right">Saldo Anterior</th>
                            <th class="py-2 pr-3 text-right">Débito</th>
                            <th class="py-2 pr-3 text-right">Crédito</th>
                            <th class="py-2 text-right">Saldo Atual</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${linhasHtml || '<tr><td colspan="7" class="py-6 text-center text-slate-400">Sem lançamentos classificados no período.</td></tr>'}
                        <tr class="bg-slate-800 text-white text-xs font-bold">
                            <td class="py-2 px-2" colspan="3">TOTAIS DO PERÍODO (DÉBITO / CRÉDITO)</td>
                            <td class="py-2 pr-3 text-right">-</td>
                            <td class="py-2 pr-3 text-right">${formatarMoeda(tot.debito || 0)}</td>
                            <td class="py-2 pr-3 text-right">${formatarMoeda(tot.credito || 0)}</td>
                            <td class="py-2 pr-2 text-right">-</td>
                        </tr>
                    </tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

function exportarDreCsv() {
    const inicio = document.getElementById('dre-inicio')?.value;
    const fim = document.getElementById('dre-fim')?.value;
    const regime = document.getElementById('dre-regime')?.value || 'competencia';
    if (!inicio || !fim) {
        showToast('Atenção', 'Informe Data Início e Data Fim para exportar.', 'warning');
        return;
    }
    window.open(`/api/financeiro/gerencial/relatorios/dre-csv?data_inicio=${inicio}&data_fim=${fim}&regime=${regime}`, '_blank');
}

async function consultarFluxoCaixa(e) {
    if (e) e.preventDefault();
    const inicio = document.getElementById('fc-inicio').value;
    const fim = document.getElementById('fc-fim').value;
    const conta = document.getElementById('fc-conta').value;
    const agrupamento = document.getElementById('fc-agrupamento')?.value || 'diario';
    const box = document.getElementById('resultado-fluxo');
    const params = new URLSearchParams({ data_inicio: inicio, data_fim: fim, agrupamento });
    if (conta) params.set('conta_bancaria_id', conta);

    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/fluxo-caixa?${params.toString()}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar Fluxo de Caixa');
        const t = d.totais || {};
        const dias = d.dias || [];
        renderizarGraficoFluxo(dias);

        const rowsHtml = dias.map(dia => `
            <tr class="border-b border-slate-100 text-xs">
                <td class="py-2 pr-3 font-medium text-slate-700">${agrupamento === 'mensal' ? escapeHtml(dia.data) : formatarDataBR(dia.data)}</td>
                <td class="py-2 pr-3 text-right text-emerald-600">+${Number(dia.realizado_entradas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-rose-600">-${Number(dia.realizado_saidas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-sky-700">+${Number(dia.previsto_entradas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-amber-700">-${Number(dia.previsto_saidas).toFixed(2)}</td>
                <td class="py-2 text-right font-bold ${dia.saldo_projetado >= 0 ? 'text-slate-800' : 'text-rose-600'}">${formatarMoeda(dia.saldo_projetado)}</td>
            </tr>
        `).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saldo Atual Base</p><p class="font-bold text-slate-800">${formatarMoeda(d.saldo_atual_base)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Previsto a Entrar</p><p class="font-bold text-sky-700">${formatarMoeda(t.previsto_entradas)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Previsto a Sair</p><p class="font-bold text-amber-700">${formatarMoeda(t.previsto_saidas)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saldo Final Projetado</p><p class="font-bold ${t.saldo_final_projetado >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${formatarMoeda(t.saldo_final_projetado)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Período</th><th class="py-2 pr-3 text-right">Real. Entradas</th><th class="py-2 pr-3 text-right">Real. Saídas</th><th class="py-2 pr-3 text-right">Prev. Entradas</th><th class="py-2 pr-3 text-right">Prev. Saídas</th><th class="py-2 text-right">Saldo Proj.</th></tr></thead>
                    <tbody>${rowsHtml || '<tr><td colspan="6" class="py-6 text-center text-slate-400">Sem movimentações ou previsões no período.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

function renderizarGraficoFluxo(dias) {
    const wrap = document.getElementById('fc-chart-wrap');
    const canvas = document.getElementById('fc-chart');
    if (!wrap || !canvas || typeof Chart === 'undefined') return;
    if (!dias.length) { wrap.classList.add('hidden'); return; }
    wrap.classList.remove('hidden');
    if (fcChartInstance) fcChartInstance.destroy();
    fcChartInstance = new Chart(canvas, {
        type: 'bar',
        data: {
            labels: dias.map(d => d.data),
            datasets: [
                { label: 'Entradas (Real + Prev)', data: dias.map(d => d.realizado_entradas + d.previsto_entradas), backgroundColor: '#10b981' },
                { label: 'Saídas (Real + Prev)', data: dias.map(d => d.realizado_saidas + d.previsto_saidas), backgroundColor: '#f43f5e' },
            ],
        },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'top' } } },
    });
}

async function consultarAging() {
    const box = document.getElementById('resultado-aging');
    if (!box) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/relatorios/aging');
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar Aging');
        const f = d.faixas || {};
        const itensHtml = (d.itens || []).map(i => `
            <tr class="border-b border-slate-100 text-xs">
                <td class="py-2 pr-3 font-medium text-slate-800">${escapeHtml(i.parte_nome)}</td>
                <td class="py-2 pr-3 text-slate-500">${escapeHtml(i.numero_documento)}</td>
                <td class="py-2 pr-3 text-slate-600">${formatarDataBR(i.data_vencimento)}</td>
                <td class="py-2 pr-3 text-rose-600 font-semibold">${i.dias_atraso}d</td>
                <td class="py-2 text-right font-bold text-slate-800">${formatarMoeda(i.valor)}</td>
            </tr>
        `).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-4">
                <div class="p-3 rounded-lg bg-rose-50"><p class="text-[11px] text-rose-700">Total Vencido</p><p class="font-bold text-rose-700">${formatarMoeda(d.total_vencido)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">1 a 15 dias</p><p class="font-bold text-slate-800">${formatarMoeda(f['1_15'])}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">16 a 30 dias</p><p class="font-bold text-slate-800">${formatarMoeda(f['16_30'])}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">31 a 60 dias</p><p class="font-bold text-slate-800">${formatarMoeda(f['31_60'])}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">+60 dias</p><p class="font-bold text-rose-700">${formatarMoeda(f.mais_60)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Cliente</th><th class="py-2 pr-3">Doc</th><th class="py-2 pr-3">Vencimento</th><th class="py-2 pr-3">Atraso</th><th class="py-2 text-right">Valor</th></tr></thead>
                    <tbody>${itensHtml || '<tr><td colspan="5" class="py-6 text-center text-slate-400">Nenhum título em atraso.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

async function carregarFiltrosConsultaUnificada() {
    if (filtrosConsultasCarregados) return;
    const [rCli, rForn, rPlan, rBco] = await Promise.all([
        fetch('/api/financeiro/gerencial/clientes-opcoes'),
        fetch('/api/financeiro/gerencial/fornecedores'),
        fetch('/api/financeiro/gerencial/plano-contas'),
        fetch('/api/financeiro/gerencial/contas-bancarias'),
    ]);
    const clis = rCli.ok ? await rCli.json() : [];
    const forns = rForn.ok ? await rForn.json() : [];
    const plans = rPlan.ok ? await rPlan.json() : [];
    const bcos = rBco.ok ? await rBco.json() : [];

    document.getElementById('cons-cliente').innerHTML = '<option value="">Todos os clientes</option>' + clis.map(c => `<option value="${c.cliente_id}">${escapeHtml(c.cliente_nome)}</option>`).join('');
    document.getElementById('cons-fornecedor').innerHTML = '<option value="">Todos os fornecedores</option>' + forns.map(f => `<option value="${f.id}">${escapeHtml(f.nome)}</option>`).join('');
    document.getElementById('cons-plano').innerHTML = '<option value="">Todos os planos de contas</option>' + plans.filter(p => p.aceita_lancamento !== false).map(p => `<option value="${p.id}">${escapeHtml(p.codigo)} - ${escapeHtml(p.nome)}</option>`).join('');
    document.getElementById('cons-banco').innerHTML = '<option value="">Todas as contas bancárias</option>' + bcos.map(b => `<option value="${b.id}">${escapeHtml(b.nome)}</option>`).join('');
    filtrosConsultasCarregados = true;
}

function montarParamsConsultaUnificada() {
    const p = new URLSearchParams({ escopo: document.getElementById('cons-escopo')?.value || 'ambos' });
    [['cliente_id', 'cons-cliente'], ['fornecedor_id', 'cons-fornecedor'], ['plano_conta_id', 'cons-plano'],
     ['conta_bancaria_id', 'cons-banco'], ['status', 'cons-status'], ['data_inicio', 'cons-inicio'],
     ['data_fim', 'cons-fim'], ['busca', 'cons-busca']].forEach(([param, id]) => {
        const v = document.getElementById(id)?.value?.trim();
        if (v) p.set(param, v);
    });
    return p;
}

async function executarConsultaUnificada(e) {
    if (e) e.preventDefault();
    const box = document.getElementById('resultado-consulta-unificada');
    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/consultas-unificadas?${montarParamsConsultaUnificada().toString()}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro na consulta');
        const r = d.resumo || {};
        const rowsHtml = (d.itens || []).map(i => `
            <tr class="border-b border-slate-100 text-xs hover:bg-slate-50">
                <td class="py-2 pr-2 whitespace-nowrap">${formatarDataBR(i.data)}</td>
                <td class="py-2 pr-2 uppercase text-[10px] font-semibold text-slate-500">${escapeHtml(i.registro_tipo)}</td>
                <td class="py-2 pr-2 font-medium text-slate-800">${escapeHtml(i.parte_nome)}</td>
                <td class="py-2 pr-2 text-slate-600">${escapeHtml(i.plano_label)}</td>
                <td class="py-2 pr-2 text-slate-500">${escapeHtml(i.conta_nome)}</td>
                <td class="py-2 pr-2 text-slate-700">${escapeHtml(i.descricao)}</td>
                <td class="py-2 pr-2 text-center"><span class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px]">${escapeHtml(i.status)}</span></td>
                <td class="py-2 text-right font-bold whitespace-nowrap ${i.natureza_tipo === 'entrada' ? 'text-emerald-700' : 'text-rose-600'}">${i.natureza_tipo === 'entrada' ? '+' : '-'}${formatarMoeda(i.valor)}</td>
            </tr>
        `).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Registros</p><p class="font-bold text-slate-800">${r.quantidade || 0}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Entradas</p><p class="font-bold text-emerald-700">${formatarMoeda(r.total_entradas)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saídas</p><p class="font-bold text-rose-600">${formatarMoeda(r.total_saidas)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saldo Líquido</p><p class="font-bold ${(r.saldo_liquido || 0) >= 0 ? 'text-emerald-700' : 'text-rose-700'}">${formatarMoeda(r.saldo_liquido)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-2">Data</th><th class="py-2 pr-2">Origem</th><th class="py-2 pr-2">Cliente/Forn.</th><th class="py-2 pr-2">Plano</th><th class="py-2 pr-2">Banco</th><th class="py-2 pr-2">Descrição</th><th class="py-2 pr-2 text-center">Status</th><th class="py-2 text-right">Valor</th></tr></thead>
                    <tbody>${rowsHtml || '<tr><td colspan="8" class="py-6 text-center text-slate-400">Nenhum registro encontrado.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${escapeHtml(err.message)}</p>`;
    }
}

function exportarConsultaUnificada(formato) {
    const p = montarParamsConsultaUnificada();
    p.set('formato', formato);
    window.open(`/api/financeiro/gerencial/relatorios/consultas-unificadas/exportar?${p.toString()}`, '_blank');
}

document.addEventListener('DOMContentLoaded', () => {
    const hoje = new Date();
    const inicioMes = new Date(hoje.getFullYear(), hoje.getMonth(), 1).toISOString().slice(0, 10);
    const hojeIso = hoje.toISOString().slice(0, 10);
    const fimMes = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0).toISOString().slice(0, 10);

    [['dre-inicio', inicioMes], ['dre-fim', fimMes], ['fc-inicio', inicioMes], ['fc-fim', fimMes], ['cons-inicio', inicioMes], ['cons-fim', fimMes]].forEach(([id, v]) => {
        const el = document.getElementById(id);
        if (el && !el.value) el.value = v;
    });
    const anoEl = document.getElementById('dre-comp-ano');
    if (anoEl && !anoEl.value) anoEl.value = hoje.getFullYear();

    carregarVisaoConsolidada();
});
