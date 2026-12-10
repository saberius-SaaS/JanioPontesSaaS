/* Modal de Classificação, Alteração e Rateio (Múltiplas Contas) de Movimentações */

let clsEstadoAtual = {
    movId: null,
    valorTotal: 0,
    onSaved: null,
    planosAnaliticos: [],
};

async function garantirPlanosAnaliticosClassif() {
    if (typeof planoContasCache !== 'undefined' && Array.isArray(planoContasCache) && planoContasCache.length) {
        clsEstadoAtual.planosAnaliticos = planoContasCache.filter(p => p.aceita_lancamento && p.ativa);
        return clsEstadoAtual.planosAnaliticos;
    }
    const resp = await fetch('/api/financeiro/gerencial/plano-contas');
    const dados = await lerJsonSeguro(resp);
    if (resp.ok && Array.isArray(dados)) {
        if (typeof planoContasCache !== 'undefined') planoContasCache = dados;
        clsEstadoAtual.planosAnaliticos = dados.filter(p => p.aceita_lancamento && p.ativa);
    }
    return clsEstadoAtual.planosAnaliticos;
}

function montarOptionsPlanosHtml(selectedId = '') {
    const opts = clsEstadoAtual.planosAnaliticos.map(p => {
        const sel = String(p.id) === String(selectedId) ? 'selected' : '';
        return `<option value="${p.id}" ${sel}>${escapeHtml(p.codigo)} · ${escapeHtml(p.nome)}</option>`;
    }).join('');
    return `<option value="">Selecione a conta analítica...</option>${opts}`;
}

async function abrirModalClassificarMov(movId, onSaved = null) {
    clsEstadoAtual.movId = movId;
    clsEstadoAtual.onSaved = onSaved;

    const modal = document.getElementById('modal-classificar-mov');
    const container = document.getElementById('cls-linhas');
    if (!modal || !container) return;

    container.innerHTML = '<div class="py-4 text-center text-xs text-slate-400">Carregando lançamento...</div>';
    modal.classList.remove('hidden');

    try {
        const [, resp] = await Promise.all([
            garantirPlanosAnaliticosClassif(),
            fetch(`/api/financeiro/gerencial/movimentacoes/${movId}/classificacoes`),
        ]);
        const d = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(d.detail || 'Erro ao carregar classificação');

        clsEstadoAtual.valorTotal = Number(d.valor_total || 0);
        document.getElementById('cls-mov-resumo').textContent = d.descricao || '-';
        document.getElementById('cls-mov-data').textContent = formatarDataBR(d.data_competencia);
        document.getElementById('cls-mov-banco').textContent = d.conta_nome || '-';
        document.getElementById('cls-total-mov').textContent = formatarMoeda(clsEstadoAtual.valorTotal);
        document.getElementById('cls-resumo-total').textContent = formatarMoeda(clsEstadoAtual.valorTotal);

        container.innerHTML = '';
        if (Array.isArray(d.itens) && d.itens.length > 0) {
            d.itens.forEach(item => {
                adicionarLinhaClassificacao(item.plano_conta_id, item.valor, item.descricao || '');
            });
        } else {
            adicionarLinhaClassificacao('', clsEstadoAtual.valorTotal.toFixed(2), '');
        }
        recalcularResumoClassificacao();
    } catch (err) {
        container.innerHTML = `<div class="py-4 text-center text-xs text-rose-600">${escapeHtml(err.message)}</div>`;
    }
}

function fecharModalClassificarMov() {
    document.getElementById('modal-classificar-mov')?.classList.add('hidden');
    clsEstadoAtual.movId = null;
    clsEstadoAtual.onSaved = null;
}

function adicionarLinhaClassificacao(planoId = '', valor = null, descricao = '') {
    const container = document.getElementById('cls-linhas');
    if (!container) return;

    let valorInicial = valor;
    if (valorInicial === null) {
        const somaAtual = lerLinhasClassificacao().reduce((acc, it) => acc + (Number(it.valor) || 0), 0);
        const restante = Math.max(0, Number((clsEstadoAtual.valorTotal - somaAtual).toFixed(2)));
        valorInicial = restante > 0 ? restante.toFixed(2) : '';
    }

    const row = document.createElement('div');
    row.className = 'cls-linha grid grid-cols-12 gap-2 items-center bg-white border border-slate-200 rounded-lg p-2';
    row.innerHTML = `
        <div class="col-span-12 sm:col-span-5">
            <select class="cls-plano w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg">
                ${montarOptionsPlanosHtml(planoId)}
            </select>
        </div>
        <div class="col-span-5 sm:col-span-3">
            <input type="number" step="0.01" min="0.01" value="${valorInicial}" placeholder="Valor R$" oninput="recalcularResumoClassificacao()" class="cls-valor w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg text-right font-medium">
        </div>
        <div class="col-span-6 sm:col-span-3">
            <input type="text" maxlength="255" value="${escapeHtml(descricao)}" placeholder="Obs. item (opcional)" class="cls-desc w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg">
        </div>
        <div class="col-span-1 flex justify-end">
            <button type="button" onclick="removerLinhaClassificacao(this)" title="Remover linha" class="text-slate-400 hover:text-rose-600 text-base font-bold px-1.5 cursor-pointer">&times;</button>
        </div>
    `;
    container.appendChild(row);
    recalcularResumoClassificacao();
}

function removerLinhaClassificacao(btn) {
    const row = btn.closest('.cls-linha');
    if (row) row.remove();
    recalcularResumoClassificacao();
}

function lerLinhasClassificacao() {
    return Array.from(document.querySelectorAll('#cls-linhas .cls-linha')).map(row => ({
        plano_conta_id: row.querySelector('.cls-plano')?.value || '',
        valor: parseFloat(row.querySelector('.cls-valor')?.value || '0') || 0,
        descricao: row.querySelector('.cls-desc')?.value?.trim() || '',
    }));
}

function recalcularResumoClassificacao() {
    const itens = lerLinhasClassificacao();
    const soma = Number(itens.reduce((acc, it) => acc + (Number(it.valor) || 0), 0).toFixed(2));
    const total = Number(clsEstadoAtual.valorTotal.toFixed(2));
    const diff = Number((total - soma).toFixed(2));

    const elAtrib = document.getElementById('cls-total-atribuido');
    const elPend = document.getElementById('cls-total-pendente');
    const btnSalvar = document.getElementById('cls-btn-salvar');

    if (elAtrib) elAtrib.textContent = formatarMoeda(soma);
    if (elPend) {
        if (diff < -0.01) {
            elPend.textContent = `Excedido em ${formatarMoeda(Math.abs(diff))}`;
            elPend.className = 'text-sm text-rose-600 font-semibold';
        } else if (diff <= 0.01) {
            elPend.textContent = 'R$ 0,00 (100% classificado)';
            elPend.className = 'text-sm text-emerald-700 font-semibold';
        } else {
            elPend.textContent = `${formatarMoeda(diff)} (Parcial)`;
            elPend.className = 'text-sm text-amber-700 font-semibold';
        }
    }
    if (btnSalvar) {
        btnSalvar.disabled = diff < -0.01;
    }
}

async function enviarClassificacaoMov(itens) {
    const movId = clsEstadoAtual.movId;
    if (!movId) return;

    const resp = await fetch(`/api/financeiro/gerencial/movimentacoes/${movId}/classificacoes`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ itens }),
    });
    const data = await lerJsonSeguro(resp);
    if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar classificação');

    const msg = data.classificacao_status === 'completa'
        ? 'Classificação salva com sucesso (100%).'
        : data.classificacao_status === 'parcial'
            ? `Classificação parcial salva. Falta classificar ${formatarMoeda(data.valor_pendente)}.`
            : 'Classificação removida.';
    showToast('Classificação Atualizada', msg, 'success');

    const cb = clsEstadoAtual.onSaved;
    fecharModalClassificarMov();
    if (typeof cb === 'function') {
        await cb(data);
    } else {
        if (typeof carregarMovimentacoes === 'function') carregarMovimentacoes();
        if (typeof carregarCardsBancosConciliacao === 'function') carregarCardsBancosConciliacao();
    }
}

async function salvarClassificacaoMov() {
    const linhas = lerLinhasClassificacao();
    for (let i = 0; i < linhas.length; i++) {
        if (!linhas[i].plano_conta_id) {
            showToast('Atenção', `Selecione a conta do Plano de Contas no item ${i + 1}.`, 'warning');
            return;
        }
        if (linhas[i].valor <= 0) {
            showToast('Atenção', `Informe um valor maior que zero no item ${i + 1}.`, 'warning');
            return;
        }
    }
    try {
        await enviarClassificacaoMov(linhas);
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function limparClassificacaoMov() {
    const ok = await showConfirm(
        'Deseja remover todas as classificações deste lançamento e deixá-lo pendente?',
        'Limpar Classificação'
    );
    if (!ok) return;
    try {
        await enviarClassificacaoMov([]);
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}
