/* Sub-aba Configurações: Contas Bancárias & Plano de Contas */

let contasBancariasCache = [];
let planoContasCache = [];

async function carregarContasBancarias() {
    const container = document.getElementById('lista-contas-bancarias');
    if (!container) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/contas-bancarias/resumo');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar contas');
        contasBancariasCache = dados;
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhuma conta bancária cadastrada.</div>';
            return;
        }
        container.innerHTML = dados.map(c => `
            <div class="px-5 py-3.5 flex items-center justify-between gap-3 text-sm">
                <div>
                    <p class="font-medium text-slate-800">
                        ${escapeHtml(c.nome)}
                        ${c.ativa ? '' : '<span class="text-[10px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded ml-1">Inativa</span>'}
                        ${c.pendentes_classificacao > 0 ? `<span class="text-[10px] bg-amber-50 text-amber-700 px-1.5 py-0.5 rounded ml-1">${c.pendentes_classificacao} pendentes</span>` : ''}
                    </p>
                    <p class="text-xs text-slate-400">Banco ${escapeHtml(c.banco_codigo || '-')} | Ag ${escapeHtml(c.agencia || '-')} | Cc ${escapeHtml(c.conta || '-')} (${escapeHtml(c.tipo)})${c.codigo_conta_omie ? ` · <span class="text-sky-700 font-medium">Omie #${escapeHtml(c.codigo_conta_omie)}</span>` : ''}</p>
                    <p class="text-[11px] text-slate-500 mt-0.5">Inicial: ${formatarMoeda(c.saldo_inicial)} · Entradas: <span class="text-emerald-600">+${formatarMoeda(c.total_entradas)}</span> · Saídas: <span class="text-rose-600">-${formatarMoeda(c.total_saidas)}</span></p>
                </div>
                <div class="flex items-center gap-3 shrink-0">
                    <div class="text-right">
                        <span class="block text-[10px] uppercase tracking-wider text-slate-400">Saldo Atual</span>
                        <span class="font-bold ${Number(c.saldo_atual) >= 0 ? 'text-slate-800' : 'text-rose-600'}">${formatarMoeda(c.saldo_atual)}</span>
                    </div>
                    <button onclick="editarContaBancaria('${c.id}')" class="text-xs px-2.5 py-1 rounded border border-slate-200 text-sky-700 hover:bg-sky-50 cursor-pointer">Editar</button>
                </div>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${escapeHtml(err.message)}</div>`;
    }
}

function abrirModalContaBancaria(c = null) {
    document.getElementById('cb-id').value = c?.id || '';
    document.getElementById('cb-nome').value = c?.nome || '';
    document.getElementById('cb-banco').value = c?.banco_codigo || '';
    document.getElementById('cb-agencia').value = c?.agencia || '';
    document.getElementById('cb-conta').value = c?.conta || '';
    document.getElementById('cb-codigo-omie').value = c?.codigo_conta_omie || '';
    document.getElementById('cb-tipo').value = c?.tipo || 'corrente';
    document.getElementById('cb-saldo').value = Number(c?.saldo_inicial || 0).toFixed(2);
    document.getElementById('cb-ativa').checked = c ? !!c.ativa : true;
    document.getElementById('cb-omie-sugestoes')?.classList.add('hidden');
    document.getElementById('cb-form-titulo').textContent = c ? 'Editar Conta Bancária' : 'Nova Conta Bancária';
    document.getElementById('cb-btn-submit').textContent = c ? 'Salvar Alterações' : 'Cadastrar Conta';
    document.getElementById('modal-conta-bancaria').classList.remove('hidden');
}

function editarContaBancaria(id) {
    const c = contasBancariasCache.find(item => item.id === id);
    if (c) abrirModalContaBancaria(c);
}

function fecharModalContaBancaria() {
    document.getElementById('modal-conta-bancaria')?.classList.add('hidden');
}

async function buscarContasOmie() {
    const box = document.getElementById('cb-omie-sugestoes');
    box.classList.remove('hidden');
    box.innerHTML = '<span class="text-slate-400">Consultando contas na Omie...</span>';
    try {
        const resp = await fetch('/api/financeiro/gerencial/omie/contas-correntes');
        const dados = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao consultar Omie');
        if (!dados.length) {
            box.innerHTML = '<span class="text-slate-500">Nenhuma conta corrente encontrada na Omie.</span>';
            return;
        }
        box.innerHTML = dados.map(c => `
            <div class="flex items-center justify-between gap-2 py-1 border-b border-slate-100 last:border-0">
                <div><strong>${escapeHtml(c.descricao)}</strong> <span class="text-slate-400">(nCodCC: ${escapeHtml(c.codigo_conta_omie)})</span></div>
                <button type="button" onclick="selecionarContaOmie('${escapeHtml(c.codigo_conta_omie)}', '${escapeHtml((c.descricao || '').replace(/'/g, ''))}', '${escapeHtml(c.banco || '')}', '${escapeHtml(c.agencia || '')}', '${escapeHtml(c.numero_conta || '')}')" class="px-2 py-0.5 bg-sky-600 text-white rounded cursor-pointer">Usar</button>
            </div>
        `).join('');
    } catch (err) {
        box.innerHTML = `<span class="text-rose-600">${escapeHtml(err.message)}</span>`;
    }
}

function selecionarContaOmie(cod, desc, banco, ag, num) {
    document.getElementById('cb-codigo-omie').value = cod;
    if (!document.getElementById('cb-nome').value) document.getElementById('cb-nome').value = desc;
    if (!document.getElementById('cb-banco').value && banco) document.getElementById('cb-banco').value = banco;
    if (!document.getElementById('cb-agencia').value && ag) document.getElementById('cb-agencia').value = ag;
    if (!document.getElementById('cb-conta').value && num) document.getElementById('cb-conta').value = num;
    document.getElementById('cb-omie-sugestoes')?.classList.add('hidden');
}

async function salvarContaBancaria(e) {
    e.preventDefault();
    const id = document.getElementById('cb-id').value;
    const payload = {
        nome: document.getElementById('cb-nome').value,
        banco_codigo: document.getElementById('cb-banco').value || null,
        agencia: document.getElementById('cb-agencia').value || null,
        conta: document.getElementById('cb-conta').value || null,
        codigo_conta_omie: document.getElementById('cb-codigo-omie').value || null,
        tipo: document.getElementById('cb-tipo').value,
        saldo_inicial: Number(document.getElementById('cb-saldo').value || 0),
        ativa: document.getElementById('cb-ativa').checked,
    };
    try {
        const url = id ? `/api/financeiro/gerencial/contas-bancarias/${id}` : '/api/financeiro/gerencial/contas-bancarias';
        const resp = await fetch(url, {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar');
        showToast('Sucesso', id ? `Conta "${data.nome}" atualizada.` : `Conta "${data.nome}" cadastrada.`, 'success');
        fecharModalContaBancaria();
        carregarContasBancarias();
        if (typeof carregarCardsBancosConciliacao === 'function') carregarCardsBancosConciliacao();
        if (typeof carregarVisaoConsolidada === 'function') carregarVisaoConsolidada();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function carregarPlanoContas() {
    const container = document.getElementById('lista-plano-contas');
    if (!container) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/plano-contas');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar plano de contas');
        planoContasCache = dados;
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhuma conta cadastrada no plano de contas.</div>';
            return;
        }
        container.innerHTML = dados.map(c => `
            <div class="px-5 py-2.5 flex items-center justify-between gap-3 text-sm">
                <div>
                    <span class="font-mono text-xs bg-slate-100 px-2 py-0.5 rounded text-slate-700 mr-1.5">${escapeHtml(c.codigo)}</span>
                    ${c.tradutor ? `<span class="font-mono text-[11px] bg-amber-50 text-amber-700 px-1.5 py-0.5 rounded mr-1.5">#${escapeHtml(c.tradutor)}</span>` : ''}
                    <span class="font-medium text-slate-800">${escapeHtml(c.nome)}</span>
                    ${c.ativa === false ? '<span class="text-[10px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded ml-1">Inativa</span>' : ''}
                    ${c.acumulador ? `<span class="text-[11px] text-slate-400 ml-2">Pai: ${escapeHtml(c.acumulador)}</span>` : ''}
                </div>
                <div class="flex items-center gap-1.5 shrink-0">
                    <span class="text-[11px] font-semibold px-2 py-0.5 rounded ${c.aceita_lancamento ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}">${c.aceita_lancamento ? 'Analítica' : 'Sintética'}</span>
                    <span class="text-[11px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-700">${c.natureza === 'credora' ? 'C' : 'D'}</span>
                    <span class="text-[11px] uppercase font-semibold px-2 py-0.5 rounded bg-sky-50 text-sky-700">${escapeHtml(c.tipo)}</span>
                    <button onclick="editarPlanoConta('${c.id}')" class="text-xs px-2.5 py-1 rounded border border-slate-200 text-sky-700 hover:bg-sky-50 cursor-pointer ml-1">Editar</button>
                </div>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${escapeHtml(err.message)}</div>`;
    }
}

function editarPlanoConta(id) {
    const c = planoContasCache.find(item => item.id === id);
    if (!c) return;
    document.getElementById('pc-id').value = c.id;
    document.getElementById('pc-codigo').value = c.codigo || '';
    document.getElementById('pc-tradutor').value = c.tradutor || '';
    document.getElementById('pc-nome').value = c.nome || '';
    document.getElementById('pc-tipo').value = c.tipo || 'despesa';
    document.getElementById('pc-natureza').value = c.natureza || 'devedora';
    document.getElementById('pc-acumulador').value = c.acumulador || '';
    document.getElementById('pc-lancamento').checked = !!c.aceita_lancamento;
    document.getElementById('pc-ativa').checked = c.ativa !== false;
    document.getElementById('pc-form-titulo').textContent = 'Editar Conta Gerencial';
    document.getElementById('pc-btn-submit').textContent = 'Salvar Alterações';
    document.getElementById('pc-btn-cancelar').classList.remove('hidden');
}

function cancelarEdicaoPlanoConta() {
    document.getElementById('pc-id').value = '';
    document.getElementById('pc-codigo').value = '';
    document.getElementById('pc-tradutor').value = '';
    document.getElementById('pc-nome').value = '';
    document.getElementById('pc-tipo').value = 'receita';
    document.getElementById('pc-natureza').value = 'credora';
    document.getElementById('pc-acumulador').value = '';
    document.getElementById('pc-lancamento').checked = true;
    document.getElementById('pc-ativa').checked = true;
    document.getElementById('pc-form-titulo').textContent = 'Nova Conta Gerencial';
    document.getElementById('pc-btn-submit').textContent = 'Cadastrar no Plano';
    document.getElementById('pc-btn-cancelar').classList.add('hidden');
}

async function salvarPlanoConta(e) {
    e.preventDefault();
    const id = document.getElementById('pc-id').value;
    const payload = {
        codigo: document.getElementById('pc-codigo').value,
        tradutor: document.getElementById('pc-tradutor').value || null,
        nome: document.getElementById('pc-nome').value,
        tipo: document.getElementById('pc-tipo').value,
        natureza: document.getElementById('pc-natureza').value,
        acumulador: document.getElementById('pc-acumulador').value || null,
        aceita_lancamento: document.getElementById('pc-lancamento').checked,
        ativa: document.getElementById('pc-ativa').checked,
    };
    try {
        const url = id ? `/api/financeiro/gerencial/plano-contas/${id}` : '/api/financeiro/gerencial/plano-contas';
        const resp = await fetch(url, {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar');
        showToast('Sucesso', id ? `Conta "${data.codigo} - ${data.nome}" atualizada.` : `Conta "${data.codigo} - ${data.nome}" cadastrada.`, 'success');
        cancelarEdicaoPlanoConta();
        carregarPlanoContas();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function importarPlanoContas(e) {
    e.preventDefault();
    const arquivo = document.getElementById('pc-arquivo').files[0];
    if (!arquivo) return;
    const formData = new FormData();
    formData.append('arquivo', arquivo);
    try {
        const resp = await fetch('/api/financeiro/gerencial/plano-contas/importar', {
            method: 'POST',
            body: formData,
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao importar plano');
        showToast('Plano Importado', `${data.criadas} criadas, ${data.atualizadas} atualizadas.`, 'success');
        e.target.reset();
        carregarPlanoContas();
    } catch (err) {
        showToast('Erro na Importação', err.message, 'error');
    }
}
