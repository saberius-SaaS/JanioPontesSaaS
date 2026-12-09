/* Fluxo 1: Visão Geral e Fila "O que precisa da sua atenção hoje" */

async function carregarVisaoConsolidada() {
    try {
        const resp = await fetch('/api/financeiro/gerencial/relatorios/visao-consolidada');
        const d = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(d.detail || 'Erro ao carregar visão consolidada');

        const elSaldo = document.getElementById('visao-saldo-total');
        const elReceberMes = document.getElementById('visao-receber-mes');
        const elPagarMes = document.getElementById('visao-pagar-mes');
        const elReceberAb = document.getElementById('visao-receber-aberto');
        const elPagarAb = document.getElementById('visao-pagar-aberto');
        const elResultado = document.getElementById('visao-resultado-mes');
        const elReceitaMes = document.getElementById('visao-receita-mes');
        const elBancos = document.getElementById('visao-lista-bancos');

        const resMes = d.resumo_mes || {};
        if (elSaldo) elSaldo.textContent = formatarMoeda(d.saldo_consolidado);
        if (elReceberMes) elReceberMes.textContent = formatarMoeda(resMes.receber_mes ?? d.receber_em_aberto);
        if (elPagarMes) elPagarMes.textContent = formatarMoeda(resMes.pagar_mes ?? d.pagar_em_aberto);
        if (elReceberAb) elReceberAb.textContent = formatarMoeda(d.receber_em_aberto);
        if (elPagarAb) elPagarAb.textContent = formatarMoeda(d.pagar_em_aberto);
        if (elReceitaMes) elReceitaMes.textContent = formatarMoeda(d.receita_mes);

        if (elResultado) {
            const val = Number(d.resultado_mes || 0);
            elResultado.textContent = formatarMoeda(val);
            elResultado.className = `text-2xl font-bold mt-2 ${val >= 0 ? 'text-emerald-600' : 'text-rose-600'}`;
        }

        renderizarAtencaoHoje(d);

        if (elBancos) {
            if (!d.bancos?.length) {
                elBancos.innerHTML = '<div class="px-5 py-6 text-center text-sm text-slate-400">Nenhuma conta bancária cadastrada ainda.</div>';
            } else {
                elBancos.innerHTML = d.bancos.map(b => `
                    <div onclick="abrirAba('bancos', { contaId: '${b.id}' })" class="px-5 py-3.5 flex items-center justify-between text-sm hover:bg-slate-50 cursor-pointer transition">
                        <div>
                            <p class="font-semibold text-slate-800">${escapeHtml(b.nome)}</p>
                            <p class="text-xs text-slate-400">Banco ${escapeHtml(b.banco_codigo || '-')} · ${b.pendentes_classificacao} movs pendentes</p>
                        </div>
                        <div class="text-right">
                            <span class="font-bold text-base ${b.saldo_atual >= 0 ? 'text-slate-900' : 'text-rose-600'}">${formatarMoeda(b.saldo_atual)}</span>
                            <span class="block text-[11px] text-sky-600">Abrir extrato →</span>
                        </div>
                    </div>
                `).join('');
            }
        }
    } catch (err) {
        console.error(err);
    }
}

function renderizarAtencaoHoje(d) {
    const box = document.getElementById('visao-atencao-hoje');
    if (!box) return;
    const at = d.atencao_hoje || {};
    const itens = [];

    if (d.pendentes_classificacao > 0) {
        itens.push(`
            <div class="px-5 py-3 flex items-center justify-between gap-2 bg-amber-50/50">
                <div>
                    <p class="font-semibold text-amber-900">${d.pendentes_classificacao} mov. sem classificação</p>
                    <p class="text-xs text-amber-700">Extratos aguardando Plano de Contas.</p>
                </div>
                <button onclick="abrirAba('bancos', { pendentes: true })" class="px-2.5 py-1 bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium rounded-lg shrink-0 cursor-pointer">Revisar</button>
            </div>
        `);
    }
    if ((at.receber_vencidos?.qtd || 0) > 0) {
        itens.push(`
            <div class="px-5 py-3 flex items-center justify-between gap-2">
                <div>
                    <p class="font-semibold text-rose-700">${at.receber_vencidos.qtd} recebíveis vencidos</p>
                    <p class="text-xs text-slate-500">Total em atraso: ${formatarMoeda(at.receber_vencidos.valor)}</p>
                </div>
                <button onclick="abrirAba('titulos', { subAba: 'receber', status: 'vencido' })" class="px-2.5 py-1 border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-medium rounded-lg shrink-0 cursor-pointer">Cobrar</button>
            </div>
        `);
    }
    if ((at.pagar_vencidos?.qtd || 0) > 0) {
        itens.push(`
            <div class="px-5 py-3 flex items-center justify-between gap-2">
                <div>
                    <p class="font-semibold text-rose-700">${at.pagar_vencidos.qtd} contas a pagar vencidas</p>
                    <p class="text-xs text-slate-500">Total vencido: ${formatarMoeda(at.pagar_vencidos.valor)}</p>
                </div>
                <button onclick="abrirAba('titulos', { subAba: 'pagar', status: 'vencido' })" class="px-2.5 py-1 border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-medium rounded-lg shrink-0 cursor-pointer">Pagar</button>
            </div>
        `);
    }
    if ((at.receber_proximos_3d?.qtd || 0) > 0 || (at.pagar_proximos_3d?.qtd || 0) > 0) {
        itens.push(`
            <div class="px-5 py-3 flex items-center justify-between gap-2">
                <div>
                    <p class="font-semibold text-slate-800">Vencendo nos próximos 3 dias</p>
                    <p class="text-xs text-slate-500">Receber: ${at.receber_proximos_3d?.qtd || 0} (${formatarMoeda(at.receber_proximos_3d?.valor)}) · Pagar: ${at.pagar_proximos_3d?.qtd || 0} (${formatarMoeda(at.pagar_proximos_3d?.valor)})</p>
                </div>
                <button onclick="abrirAba('titulos', { subAba: 'todos', status: 'em_aberto' })" class="px-2.5 py-1 border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-medium rounded-lg shrink-0 cursor-pointer">Ver</button>
            </div>
        `);
    }
    if (at.ultimo_sync) {
        const okSync = at.ultimo_sync.status === 'sucesso';
        itens.push(`
            <div class="px-5 py-3 flex items-center justify-between gap-2">
                <div>
                    <p class="font-medium text-slate-700">Integração Omie: <span class="${okSync ? 'text-emerald-700' : 'text-rose-700'} font-semibold">${escapeHtml(at.ultimo_sync.status)}</span></p>
                    <p class="text-xs text-slate-400">Último: ${escapeHtml(at.ultimo_sync.tipo)} · ${at.webhooks_pendentes || 0} webhooks pendentes</p>
                </div>
                <button onclick="abrirAba('relatorios', { subAba: 'config' })" class="text-xs text-sky-600 hover:underline shrink-0 cursor-pointer">Detalhes</button>
            </div>
        `);
    }

    box.innerHTML = itens.length
        ? itens.join('')
        : '<div class="px-5 py-6 text-center text-sm text-emerald-700">Tudo em dia! Nenhuma pendência urgente hoje.</div>';
}
