/* Funções da aba Movimentações & Extratos (Bancos, OFX/CSV, Transferências e Classificação em Lote) */

async function carregarSelectsMovimentacoes() {
    const [respContas, respPlanos] = await Promise.all([
        fetch('/api/financeiro/gerencial/contas-bancarias'),
        fetch('/api/financeiro/gerencial/plano-contas'),
    ]);
    const contas = respContas.ok ? await respContas.json() : [];
    const planos = respPlanos.ok ? await respPlanos.json() : [];

    const optsContas = contas.map(c => `<option value="${c.id}">${c.nome}</option>`).join('');
    const emptyOpt = '<option value="">Cadastre uma conta primeiro</option>';

    const elMovConta = document.getElementById('mov-conta');
    const elOfxConta = document.getElementById('ofx-conta');
    const elTrfOrig = document.getElementById('trf-origem');
    const elTrfDest = document.getElementById('trf-destino');
    const elFiltroConta = document.getElementById('filtro-mov-conta');

    if (elMovConta) elMovConta.innerHTML = optsContas || emptyOpt;
    if (elOfxConta) elOfxConta.innerHTML = '<option value="">Selecione a conta bancária...</option>' + optsContas;
    if (elTrfOrig) elTrfOrig.innerHTML = optsContas || emptyOpt;
    if (elTrfDest) elTrfDest.innerHTML = optsContas || emptyOpt;
    if (elFiltroConta) elFiltroConta.innerHTML = '<option value="">Todas as contas</option>' + optsContas;

    const optsPlanos = planos.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
    const elMovPlano = document.getElementById('mov-plano');
    const elLotePlano = document.getElementById('lote-plano');
    if (elMovPlano) elMovPlano.innerHTML = '<option value="">Sem classificação</option>' + optsPlanos;
    if (elLotePlano) elLotePlano.innerHTML = '<option value="">Selecione a conta do plano...</option>' + optsPlanos;
}

async function carregarMovimentacoes() {
    const container = document.getElementById('lista-movimentacoes');
    if (!container) return;

    const params = new URLSearchParams();
    const conta = document.getElementById('filtro-mov-conta')?.value;
    const inicio = document.getElementById('filtro-mov-inicio')?.value;
    const fim = document.getElementById('filtro-mov-fim')?.value;
    const tipo = document.getElementById('filtro-mov-tipo')?.value;
    const pend = document.getElementById('filtro-mov-pendentes')?.checked;
    const busca = document.getElementById('filtro-mov-busca')?.value?.trim();

    if (conta) params.set('conta_bancaria_id', conta);
    if (inicio) params.set('data_inicio', inicio);
    if (fim) params.set('data_fim', fim);
    if (tipo) params.set('tipo', tipo);
    if (pend) params.set('apenas_pendentes', 'true');
    if (busca) params.set('busca', busca);

    try {
        const resp = await fetch(`/api/financeiro/gerencial/movimentacoes/extrato?${params.toString()}`);
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar movimentações');
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhuma movimentação encontrada para os filtros selecionados.</div>';
            return;
        }
        container.innerHTML = dados.map(m => {
            const badgeClassif = !m.afeta_resultado
                ? '<span class="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px] font-medium">Transferência · Neutra DRE</span>'
                : m.plano_nome
                    ? `<span class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-medium">${m.plano_codigo} · ${m.plano_nome}</span>`
                    : '<span class="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px] font-medium">Sem classificação</span>';

            const btnConciliar = (m.afeta_resultado && !m.conciliado)
                ? `<button onclick="abrirModalConciliar('${m.id}', '${m.tipo}')" class="text-[11px] px-2 py-0.5 rounded border border-sky-200 text-sky-700 hover:bg-sky-50 cursor-pointer shrink-0">Conciliar</button>`
                : '';

            return `
                <div class="px-4 py-3 flex items-center justify-between gap-3 text-sm hover:bg-slate-50">
                    <div class="flex items-start gap-3 min-w-0">
                        <input type="checkbox" value="${m.id}" class="mov-check mt-1 rounded border-slate-300" ${!m.afeta_resultado ? 'disabled' : ''}>
                        <div class="min-w-0">
                            <p class="font-medium text-slate-800 truncate">${m.descricao}</p>
                            <div class="flex flex-wrap items-center gap-1.5 mt-0.5 text-xs text-slate-400">
                                <span>${formatarDataBR(m.data_competencia)}</span>
                                <span>·</span>
                                <span class="text-slate-600 font-medium">${m.conta_nome}</span>
                                <span>·</span>
                                <span>${m.origem.toUpperCase()}</span>
                                ${badgeClassif}
                            </div>
                        </div>
                    </div>
                    <div class="flex items-center gap-2.5 shrink-0">
                        ${btnConciliar}
                        <span class="font-semibold ${m.tipo === 'entrada' ? 'text-emerald-600' : 'text-rose-600'}">
                            ${m.tipo === 'entrada' ? '+' : '-'} R$ ${Number(m.valor).toFixed(2)}
                        </span>
                    </div>
                </div>
            `;
        }).join('');
    } catch (err) {
        container.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${err.message}</div>`;
    }
}

async function previsualizarExtratoOfx() {
    const box = document.getElementById('ofx-preview-box');
    const arquivo = document.getElementById('ofx-arquivo')?.files?.[0];
    const selConta = document.getElementById('ofx-conta');
    if (!box) return;
    if (!arquivo || !arquivo.name.toLowerCase().endsWith('.ofx')) {
        box.classList.add('hidden');
        return;
    }

    const formData = new FormData();
    if (selConta?.value) formData.append('conta_bancaria_id', selConta.value);
    formData.append('arquivo', arquivo);
    box.className = 'text-xs rounded-lg p-2.5 border bg-slate-50 border-slate-200 text-slate-600';
    box.classList.remove('hidden');
    box.textContent = 'Analisando arquivo OFX...';

    try {
        const resp = await fetch('/api/financeiro/gerencial/importar-extrato/preview', {
            method: 'POST',
            body: formData,
        });
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Erro ao analisar OFX');

        if (!selConta.value && d.conta_sugerida?.id) {
            selConta.value = d.conta_sugerida.id;
        }
        const m = d.metadados || {};
        const saldoTxt = m.ledger_bal !== null && m.ledger_bal !== undefined
            ? ` · Saldo extrato: <strong>R$ ${Number(m.ledger_bal).toFixed(2)}</strong>`
            : '';

        if (d.conflito_conta) {
            box.className = 'text-xs rounded-lg p-2.5 border bg-rose-50 border-rose-200 text-rose-700';
            box.innerHTML = `<strong>Atenção:</strong> ${d.conflito_conta}`;
            return;
        }
        box.className = 'text-xs rounded-lg p-2.5 border bg-emerald-50 border-emerald-200 text-emerald-800';
        box.innerHTML = `Banco <strong>${m.bank_id || '-'}</strong> · Conta <strong>${m.acct_id || '-'}</strong>${d.conta_sugerida ? ` (Detectada: ${d.conta_sugerida.nome})` : ''}<br>${d.novas} novas, ${d.duplicadas} já importadas${saldoTxt}`;
    } catch (err) {
        box.className = 'text-xs rounded-lg p-2.5 border bg-amber-50 border-amber-200 text-amber-800';
        box.textContent = err.message;
    }
}

async function importarExtrato(e) {
    e.preventDefault();
    const arquivo = document.getElementById('ofx-arquivo').files[0];
    if (!arquivo) return;
    const formData = new FormData();
    formData.append('conta_bancaria_id', document.getElementById('ofx-conta').value);
    formData.append('arquivo', arquivo);
    try {
        const resp = await fetch('/api/financeiro/gerencial/importar-extrato', {
            method: 'POST',
            body: formData,
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao importar extrato');
        showToast(
            'Extrato Importado',
            `${data.importadas} movimentações importadas (${data.duplicadas || 0} duplicadas ignoradas).`,
            'success'
        );
        e.target.reset();
        document.getElementById('ofx-preview-box')?.classList.add('hidden');
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro na Importação', err.message, 'error');
    }
}

async function carregarSugestoesPareamento() {
    const box = document.getElementById('lista-sugestoes-pareamento');
    if (!box) return;
    box.innerHTML = '<p class="text-slate-400">Buscando pares de repasse entre bancos...</p>';
    try {
        const resp = await fetch('/api/financeiro/gerencial/transferencias/sugestoes');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao buscar sugestões');
        if (!dados.length) {
            box.innerHTML = '<p class="text-slate-400">Nenhum par de transferência pendente encontrado.</p>';
            return;
        }
        box.innerHTML = dados.map(s => `
            <div class="p-2 rounded-lg bg-indigo-50/70 border border-indigo-200 flex items-center justify-between gap-2">
                <div class="min-w-0">
                    <p class="font-semibold text-indigo-900">R$ ${Number(s.valor).toFixed(2)}</p>
                    <p class="truncate text-[11px] text-slate-600">${s.saida_conta} (${formatarDataBR(s.saida_data)}) → ${s.entrada_conta} (${formatarDataBR(s.entrada_data)})</p>
                </div>
                <button type="button" onclick="parearTransferenciaMovs('${s.mov_saida_id}', '${s.mov_entrada_id}')" class="px-2.5 py-1 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-[11px] font-medium shrink-0 cursor-pointer">
                    Parear
                </button>
            </div>
        `).join('');
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${err.message}</p>`;
    }
}

async function parearTransferenciaMovs(movSaidaId, movEntradaId) {
    try {
        const resp = await fetch('/api/financeiro/gerencial/transferencias/parear', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mov_saida_id: movSaidaId, mov_entrada_id: movEntradaId }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao parear transferência');
        showToast('Transferência Pareada', `R$ ${Number(data.valor).toFixed(2)} neutralizado na DRE.`, 'success');
        carregarSugestoesPareamento();
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro no Pareamento', err.message, 'error');
    }
}

async function registrarTransferencia(e) {
    e.preventDefault();
    const payload = {
        conta_origem_id: document.getElementById('trf-origem').value,
        conta_destino_id: document.getElementById('trf-destino').value,
        valor: Number(document.getElementById('trf-valor').value),
        data_movimentacao: document.getElementById('trf-data').value,
        descricao: document.getElementById('trf-desc').value,
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/transferencias', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao registrar transferência');
        showToast('Transferência Registrada', `${data.origem} → ${data.destino} (R$ ${Number(data.valor).toFixed(2)})`, 'success');
        e.target.reset();
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro na Transferência', err.message, 'error');
    }
}

async function classificarSelecionadas() {
    const planoId = document.getElementById('lote-plano')?.value;
    if (!planoId) {
        showToast('Atenção', 'Selecione uma conta do Plano de Contas para classificar.', 'warning');
        return;
    }
    const ids = Array.from(document.querySelectorAll('.mov-check:checked')).map(el => el.value);
    if (!ids.length) {
        showToast('Atenção', 'Marque ao menos uma movimentação no extrato.', 'warning');
        return;
    }
    try {
        const resp = await fetch('/api/financeiro/gerencial/movimentacoes/classificar-lote', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ movimentacao_ids: ids, plano_conta_id: planoId }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao classificar movimentações');
        showToast('Classificação Concluída', `${data.atualizadas} movimentações classificadas.`, 'success');
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function excluirSelecionadas() {
    const ids = Array.from(document.querySelectorAll('.mov-check:checked')).map(el => el.value);
    if (!ids.length) {
        showToast('Atenção', 'Marque ao menos uma movimentação para excluir.', 'warning');
        return;
    }
    const ok = await showConfirm(
        `Deseja excluir permanentemente ${ids.length} movimentação(ões) selecionada(s)?`,
        'Excluir Movimentações'
    );
    if (!ok) return;

    try {
        const resp = await fetch('/api/financeiro/gerencial/movimentacoes/excluir-lote', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ movimentacao_ids: ids }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao excluir movimentações');
        showToast('Excluídas', `${data.excluidas} movimentação(ões) removida(s).`, 'success');
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

function alternarSelecaoMovs(masterCheckbox) {
    document.querySelectorAll('.mov-check:not(:disabled)').forEach(cb => {
        cb.checked = masterCheckbox.checked;
    });
}

async function limparMovimentacoesDuplicadas() {
    const ok = await showConfirm(
        'Deseja remover movimentações duplicadas (mesma conta, data, tipo, valor e descrição), mantendo apenas 1 registro de cada?',
        'Limpar Duplicadas'
    );
    if (!ok) return;

    const conta = document.getElementById('filtro-mov-conta')?.value || '';
    const qs = conta ? `?conta_bancaria_id=${conta}` : '';
    try {
        const resp = await fetch(`/api/financeiro/gerencial/movimentacoes/limpar-duplicadas${qs}`, { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao limpar duplicadas');
        showToast('Limpeza Concluída', `${data.removidas} movimentações duplicadas removidas.`, 'success');
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function excluirTodasFiltradas() {
    const contaEl = document.getElementById('filtro-mov-conta');
    const conta = contaEl?.value || null;
    const inicio = document.getElementById('filtro-mov-inicio')?.value || null;
    const fim = document.getElementById('filtro-mov-fim')?.value || null;
    const tipo = document.getElementById('filtro-mov-tipo')?.value || null;
    const pend = Boolean(document.getElementById('filtro-mov-pendentes')?.checked);
    const busca = document.getElementById('filtro-mov-busca')?.value?.trim() || null;

    if (!conta && !inicio && !fim && !tipo && !pend && !busca) {
        showToast('Atenção', 'Selecione ao menos um filtro (ex.: Conta Bancária ou Data) antes de excluir em massa.', 'warning');
        return;
    }

    const contaNome = conta && contaEl?.selectedOptions?.[0]?.text ? contaEl.selectedOptions[0].text : 'Todas as contas';
    const ok = await showConfirm(
        `Deseja excluir PERMANENTEMENTE todas as movimentações que correspondem aos filtros atuais (${contaNome})? Esta ação ignora o limite de 100 itens da tela e não pode ser desfeita.`,
        'Excluir Todas (Filtro)'
    );
    if (!ok) return;

    try {
        const resp = await fetch('/api/financeiro/gerencial/movimentacoes/excluir-filtradas', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                conta_bancaria_id: conta,
                data_inicio: inicio,
                data_fim: fim,
                tipo: tipo,
                apenas_pendentes: pend,
                busca: busca,
            }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao excluir movimentações');
        showToast('Limpeza Concluída', `${data.excluidas} movimentação(ões) excluída(s).`, 'success');
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}
