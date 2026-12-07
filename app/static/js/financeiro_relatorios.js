/* Funções da Visão Geral Consolidada e Relatórios Gerenciais (DRE Detalhada, Fluxo de Caixa, Aging) */

async function carregarVisaoConsolidada() {
    try {
        const resp = await fetch('/api/financeiro/gerencial/relatorios/visao-consolidada');
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao carregar visão consolidada');

        const elSaldo = document.getElementById('visao-saldo-total');
        const elReceber = document.getElementById('visao-receber-aberto');
        const elPagar = document.getElementById('visao-pagar-aberto');
        const elResultado = document.getElementById('visao-resultado-mes');
        const elPend = document.getElementById('visao-pendencias-banner');
        const elBancos = document.getElementById('visao-lista-bancos');

        if (elSaldo) elSaldo.textContent = `R$ ${Number(d.saldo_consolidado || 0).toFixed(2)}`;
        if (elReceber) elReceber.textContent = `R$ ${Number(d.receber_em_aberto || 0).toFixed(2)}`;
        if (elPagar) elPagar.textContent = `R$ ${Number(d.pagar_em_aberto || 0).toFixed(2)}`;
        if (elResultado) {
            const val = Number(d.resultado_mes || 0);
            elResultado.textContent = `R$ ${val.toFixed(2)}`;
            elResultado.className = `text-2xl font-bold mt-2 ${val >= 0 ? 'text-emerald-600' : 'text-rose-600'}`;
        }
        if (elPend) {
            if (d.pendentes_classificacao > 0) {
                elPend.classList.remove('hidden');
                elPend.innerHTML = `Atenção: existem <strong>${d.pendentes_classificacao}</strong> movimentações bancárias sem classificação no Plano de Contas. <button onclick="abrirAba('movimentacoes')" class="underline font-semibold ml-1 cursor-pointer">Classificar agora</button>`;
            } else {
                elPend.classList.add('hidden');
            }
        }
        if (elBancos) {
            if (!d.bancos?.length) {
                elBancos.innerHTML = '<div class="px-5 py-6 text-center text-sm text-slate-400">Nenhuma conta bancária cadastrada ainda.</div>';
            } else {
                elBancos.innerHTML = d.bancos.map(b => `
                    <div class="px-5 py-3 flex items-center justify-between text-sm">
                        <div>
                            <p class="font-medium text-slate-800">${b.nome}</p>
                            <p class="text-xs text-slate-400">Banco ${b.banco_codigo || '-'} · ${b.pendentes_classificacao} pendentes</p>
                        </div>
                        <span class="font-bold ${b.saldo_atual >= 0 ? 'text-slate-800' : 'text-rose-600'}">R$ ${Number(b.saldo_atual).toFixed(2)}</span>
                    </div>
                `).join('');
            }
        }
    } catch (err) {
        console.error(err);
    }
}

async function carregarSelectBancosFluxo() {
    const sel = document.getElementById('fc-conta');
    if (!sel) return;
    const resp = await fetch('/api/financeiro/gerencial/contas-bancarias');
    const contas = resp.ok ? await resp.json() : [];
    sel.innerHTML = '<option value="">Todas as contas (Consolidado)</option>' + contas.map(c => `<option value="${c.id}">${c.nome}</option>`).join('');
}

async function consultarDreDetalhada(e) {
    if (e) e.preventDefault();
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
            ? `<div class="mb-4 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">Atenção: existem <strong>${d.nao_classificadas}</strong> movimentações sem classificação no período que não compõem este resultado.</div>`
            : '';

        const linhasHtml = (d.linhas || []).map(ln => `
            <tr class="border-b border-slate-100 text-xs">
                <td class="py-2 pr-3 font-mono text-slate-500">${ln.codigo}</td>
                <td class="py-2 pr-3 text-slate-800">${ln.nome}</td>
                <td class="py-2 pr-3 uppercase text-slate-400">${ln.tipo}</td>
                <td class="py-2 pr-3 text-right font-semibold">R$ ${Number(ln.valor).toFixed(2)}</td>
                <td class="py-2 text-right text-slate-500">${Number(ln.av_percent).toFixed(1)}%</td>
            </tr>
        `).join('');

        box.innerHTML = `
            ${alertaPend}
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Bruta</p><p class="font-bold text-emerald-700">R$ ${Number(r.receita_bruta || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Receita Líquida</p><p class="font-bold text-slate-800">R$ ${Number(r.receita_liquida || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Custos + Desp. + Imp.</p><p class="font-bold text-rose-600">R$ ${(Number(r.custos || 0) + Number(r.despesas || 0) + Number(r.impostos || 0)).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Resultado Líquido</p><p class="font-bold ${r.resultado_liquido >= 0 ? 'text-emerald-700' : 'text-rose-700'}">R$ ${Number(r.resultado_liquido || 0).toFixed(2)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Código</th><th class="py-2 pr-3">Conta</th><th class="py-2 pr-3">Grupo</th><th class="py-2 pr-3 text-right">Valor</th><th class="py-2 text-right">AV %</th></tr></thead>
                    <tbody>${linhasHtml || '<tr><td colspan="5" class="py-6 text-center text-slate-400">Sem lançamentos classificados no período.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${err.message}</p>`;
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
    const box = document.getElementById('resultado-fluxo');
    const params = new URLSearchParams({ data_inicio: inicio, data_fim: fim });
    if (conta) params.set('conta_bancaria_id', conta);

    try {
        const resp = await fetch(`/api/financeiro/gerencial/relatorios/fluxo-caixa?${params.toString()}`);
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar Fluxo de Caixa');
        const t = d.totais || {};
        const rowsHtml = (d.dias || []).map(dia => `
            <tr class="border-b border-slate-100 text-xs">
                <td class="py-2 pr-3 font-medium text-slate-700">${formatarDataBR(dia.data)}</td>
                <td class="py-2 pr-3 text-right text-emerald-600">+${Number(dia.realizado_entradas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-rose-600">-${Number(dia.realizado_saidas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-sky-700">+${Number(dia.previsto_entradas).toFixed(2)}</td>
                <td class="py-2 pr-3 text-right text-amber-700">-${Number(dia.previsto_saidas).toFixed(2)}</td>
                <td class="py-2 text-right font-bold ${dia.saldo_projetado >= 0 ? 'text-slate-800' : 'text-rose-600'}">R$ ${Number(dia.saldo_projetado).toFixed(2)}</td>
            </tr>
        `).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saldo Atual Base</p><p class="font-bold text-slate-800">R$ ${Number(d.saldo_atual_base || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Previsto a Entrar</p><p class="font-bold text-sky-700">R$ ${Number(t.previsto_entradas || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Previsto a Sair</p><p class="font-bold text-amber-700">R$ ${Number(t.previsto_saidas || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">Saldo Final Projetado</p><p class="font-bold ${t.saldo_final_projetado >= 0 ? 'text-emerald-700' : 'text-rose-700'}">R$ ${Number(t.saldo_final_projetado || 0).toFixed(2)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Data</th><th class="py-2 pr-3 text-right">Real. Entradas</th><th class="py-2 pr-3 text-right">Real. Saídas</th><th class="py-2 pr-3 text-right">Prev. Entradas</th><th class="py-2 pr-3 text-right">Prev. Saídas</th><th class="py-2 text-right">Saldo Proj.</th></tr></thead>
                    <tbody>${rowsHtml || '<tr><td colspan="6" class="py-6 text-center text-slate-400">Sem movimentações ou previsões no período.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${err.message}</p>`;
    }
}

async function consultarAging() {
    const box = document.getElementById('resultado-aging');
    try {
        const resp = await fetch('/api/financeiro/gerencial/relatorios/aging');
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao gerar Aging');
        const f = d.faixas || {};
        const itensHtml = (d.itens || []).map(i => `
            <tr class="border-b border-slate-100 text-xs">
                <td class="py-2 pr-3 font-medium text-slate-800">${i.parte_nome}</td>
                <td class="py-2 pr-3 text-slate-500">${i.numero_documento}</td>
                <td class="py-2 pr-3 text-slate-600">${formatarDataBR(i.data_vencimento)}</td>
                <td class="py-2 pr-3 text-rose-600 font-semibold">${i.dias_atraso}d</td>
                <td class="py-2 text-right font-bold text-slate-800">R$ ${Number(i.valor).toFixed(2)}</td>
            </tr>
        `).join('');

        box.innerHTML = `
            <div class="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-4">
                <div class="p-3 rounded-lg bg-rose-50"><p class="text-[11px] text-rose-700">Total Vencido</p><p class="font-bold text-rose-700">R$ ${Number(d.total_vencido || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">1 a 15 dias</p><p class="font-bold text-slate-800">R$ ${Number(f['1_15'] || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">16 a 30 dias</p><p class="font-bold text-slate-800">R$ ${Number(f['16_30'] || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">31 a 60 dias</p><p class="font-bold text-slate-800">R$ ${Number(f['31_60'] || 0).toFixed(2)}</p></div>
                <div class="p-3 rounded-lg bg-slate-50"><p class="text-[11px] text-slate-500">+60 dias</p><p class="font-bold text-rose-700">R$ ${Number(f.mais_60 || 0).toFixed(2)}</p></div>
            </div>
            <div class="overflow-x-auto">
                <table class="min-w-full text-sm">
                    <thead><tr class="text-left text-[11px] uppercase text-slate-400 border-b border-slate-200"><th class="py-2 pr-3">Cliente</th><th class="py-2 pr-3">Doc</th><th class="py-2 pr-3">Vencimento</th><th class="py-2 pr-3">Atraso</th><th class="py-2 text-right">Valor</th></tr></thead>
                    <tbody>${itensHtml || '<tr><td colspan="5" class="py-6 text-center text-slate-400">Nenhum título em atraso.</td></tr>'}</tbody>
                </table>
            </div>
        `;
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${err.message}</p>`;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    carregarVisaoConsolidada();
});
