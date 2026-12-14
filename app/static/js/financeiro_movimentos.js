/* Fluxo 2: Bancos & Conciliação (Cards dos Bancos, OFX Drag-and-Drop, Transferências e Classificação 1-Clique) */

async function carregarCardsBancosConciliacao() {
    const box = document.getElementById('bancos-cards-topo');
    if (!box) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/contas-bancarias/resumo');
        const contas = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(contas.detail || 'Erro ao carregar contas');
        if (typeof contasBancariasCache !== 'undefined') contasBancariasCache = contas;
        if (!contas.length) {
            box.innerHTML = '<div class="md:col-span-3 bg-white rounded-xl border border-slate-200 p-4 text-sm text-slate-400">Nenhuma conta bancária cadastrada. Acesse Configurações para cadastrar.</div>';
            return;
        }
        box.innerHTML = contas.map(c => `
            <div onclick="filtrarExtratoPorBanco('${c.id}')" class="bg-white rounded-xl border border-slate-200 hover:border-sky-400 p-4 shadow-sm cursor-pointer transition">
                <div class="flex items-start justify-between gap-2">
                    <div>
                        <p class="font-semibold text-slate-800 text-sm">${escapeHtml(c.nome)}</p>
                        <p class="text-[11px] text-slate-400 mt-0.5">${c.codigo_conta_omie ? `Omie #${escapeHtml(c.codigo_conta_omie)}` : `Banco ${escapeHtml(c.banco_codigo || '-')} · Cc ${escapeHtml(c.conta || '-')}`}</p>
                    </div>
                    <div class="flex items-center gap-1.5 shrink-0">
                        ${c.pendentes_classificacao > 0 ? `<span class="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 text-[10px] font-semibold">${c.pendentes_classificacao} pend.</span>` : '<span class="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-semibold">Em dia</span>'}
                        <button type="button" onclick="event.stopPropagation(); editarContaBancaria('${c.id}')" title="Editar conta e Saldo Inicial" class="text-[11px] px-2 py-0.5 rounded border border-slate-200 text-sky-700 hover:bg-sky-50 cursor-pointer">Editar</button>
                    </div>
                </div>
                <p class="text-xl font-bold mt-3 ${Number(c.saldo_atual) >= 0 ? 'text-slate-900' : 'text-rose-600'}">${formatarMoeda(c.saldo_atual)}</p>
                <p class="text-[11px] text-slate-500 mt-1">Efetivas: <span class="text-emerald-700 font-medium">+${formatarMoeda(c.entradas_efetivas ?? c.total_entradas)}</span> / <span class="text-rose-700 font-medium">-${formatarMoeda(c.saidas_efetivas ?? c.total_saidas)}</span></p>
                <p class="text-[10px] text-slate-400 mt-0.5">Inicial: ${formatarMoeda(c.saldo_inicial)}${Number(c.transferencias_total || 0) > 0 ? ` · Transf. neutras: ${formatarMoeda(c.transferencias_total)}` : ''}</p>
            </div>
        `).join('');
    } catch (err) {
        box.innerHTML = `<div class="md:col-span-3 bg-white rounded-xl border border-rose-200 p-4 text-sm text-rose-600">${escapeHtml(err.message)}</div>`;
    }
}

function filtrarExtratoPorBanco(contaId) {
    const sel = document.getElementById('filtro-mov-conta');
    if (sel) {
        sel.value = contaId;
        carregarMovimentacoes();
    }
}

function abrirModalLancamentoManual() {
    const dt = document.getElementById('mov-data');
    if (dt && !dt.value) dt.value = new Date().toISOString().slice(0, 10);
    document.getElementById('modal-lancamento-manual')?.classList.remove('hidden');
}

function fecharModalLancamentoManual() {
    document.getElementById('modal-lancamento-manual')?.classList.add('hidden');
}

async function salvarMovimentacao(e) {
    e.preventDefault();
    const plano = document.getElementById('mov-plano').value || null;
    const payload = {
        conta_bancaria_id: document.getElementById('mov-conta').value,
        plano_conta_id: plano,
        tipo: document.getElementById('mov-tipo').value,
        valor: Number(document.getElementById('mov-valor').value),
        data_competencia: document.getElementById('mov-data').value,
        descricao: document.getElementById('mov-desc').value,
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/movimentacoes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao registrar lançamento');
        showToast('Sucesso', 'Movimentação registrada.', 'success');
        e.target.reset();
        fecharModalLancamentoManual();
        carregarMovimentacoes();
        carregarCardsBancosConciliacao();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

function aoSelecionarArquivoOfx() {
    const arq = document.getElementById('ofx-arquivo')?.files?.[0];
    const lbl = document.getElementById('ofx-arquivo-nome');
    if (lbl) lbl.textContent = arq ? arq.name : 'Itaú, CEF e outros bancos';
    previsualizarExtratoOfx();
}

function inicializarDropzoneOfx() {
    const dz = document.getElementById('ofx-dropzone');
    const inp = document.getElementById('ofx-arquivo');
    if (!dz || !inp || dz.dataset.bound) return;
    dz.dataset.bound = '1';
    dz.addEventListener('dragover', e => {
        e.preventDefault();
        dz.classList.add('border-sky-500', 'bg-sky-50');
    });
    dz.addEventListener('dragleave', () => {
        dz.classList.remove('border-sky-500', 'bg-sky-50');
    });
    dz.addEventListener('drop', e => {
        e.preventDefault();
        dz.classList.remove('border-sky-500', 'bg-sky-50');
        if (e.dataTransfer?.files?.length) {
            inp.files = e.dataTransfer.files;
            aoSelecionarArquivoOfx();
        }
    });
}

document.addEventListener('DOMContentLoaded', inicializarDropzoneOfx);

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

    const analiticas = planos.filter(p => p.aceita_lancamento !== false && p.ativa !== false);
    const optsPlanos = analiticas.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
    const elMovPlano = document.getElementById('mov-plano');
    const elLotePlano = document.getElementById('lote-plano');
    const elLegMovConta = document.getElementById('legado-mov-conta');
    if (elMovPlano) elMovPlano.innerHTML = '<option value="">Sem classificação</option>' + optsPlanos;
    if (elLotePlano) elLotePlano.innerHTML = '<option value="">Selecione a conta analítica...</option>' + optsPlanos;
    if (elLegMovConta) elLegMovConta.innerHTML = optsContas || emptyOpt;
}

async function carregarMovimentacoes() {
    const container = document.getElementById('lista-movimentacoes');
    if (!container) return;

    const params = new URLSearchParams();
    const conta = document.getElementById('filtro-mov-conta')?.value;
    const inicio = document.getElementById('filtro-mov-inicio')?.value;
    const fim = document.getElementById('filtro-mov-fim')?.value;
    const tipo = document.getElementById('filtro-mov-tipo')?.value;
    const escopo = document.getElementById('filtro-mov-escopo')?.value;
    const pend = document.getElementById('filtro-mov-pendentes')?.checked;
    const busca = document.getElementById('filtro-mov-busca')?.value?.trim();

    if (conta) params.set('conta_bancaria_id', conta);
    if (inicio) params.set('data_inicio', inicio);
    if (fim) params.set('data_fim', fim);
    if (tipo) params.set('tipo', tipo);
    if (escopo) params.set('escopo', escopo);
    if (pend) params.set('apenas_pendentes', 'true');
    if (busca) params.set('busca', busca);

    try {
        const [resp, respSug] = await Promise.all([
            fetch(`/api/financeiro/gerencial/movimentacoes/extrato?${params.toString()}`),
            fetch('/api/financeiro/gerencial/regras-classificacao/sugestoes-pendentes'),
        ]);
        const dados = await lerJsonSeguro(resp);
        const sugestoes = respSug.ok ? await lerJsonSeguro(respSug) : {};
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar movimentações');
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhuma movimentação encontrada para os filtros selecionados.</div>';
            return;
        }
        container.innerHTML = dados.map(m => {
            const sug = sugestoes[m.id];
            const itensRat = Array.isArray(m.classificacoes) ? m.classificacoes : [];
            const badgeClassif = !m.afeta_resultado
                ? '<span class="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px] font-medium">Transferência · Neutra DRE</span>'
                : m.plano_nome
                    ? `<button type="button" onclick="abrirModalClassificarMov('${m.id}')" title="Alterar ou ratear classificação" class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-[10px] font-medium cursor-pointer">${escapeHtml(m.plano_codigo)} · ${escapeHtml(m.plano_nome)} ✎</button>`
                    : itensRat.length > 0 && m.classificacao_status === 'completa'
                        ? `<button type="button" onclick="abrirModalClassificarMov('${m.id}')" title="Alterar ou editar rateio" class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 hover:bg-emerald-100 text-[10px] font-medium cursor-pointer">Rateio (${itensRat.length} contas) ✎</button>`
                        : m.classificacao_status === 'parcial'
                            ? `<button type="button" onclick="abrirModalClassificarMov('${m.id}')" title="Continuar classificação/rateio" class="px-1.5 py-0.5 rounded bg-sky-50 border border-sky-200 text-sky-700 hover:bg-sky-100 text-[10px] font-medium cursor-pointer">Parcial: ${formatarMoeda(m.valor_classificado)} / ${formatarMoeda(m.valor)} (Falta ${formatarMoeda(m.valor_pendente)}) ✎</button>`
                            : sug
                                ? `<button type="button" onclick="aceitarSugestaoClassificacao('${m.id}', '${sug.plano_conta_id}', '${(sug.keyword_sugerida || '').replace(/'/g, '')}')" title="Aceitar sugestão do histórico e criar regra automática" class="px-1.5 py-0.5 rounded bg-sky-50 border border-sky-200 text-sky-700 hover:bg-sky-100 text-[10px] font-medium cursor-pointer">Sugestão: ${escapeHtml(sug.plano_label)} ✓</button> <button type="button" onclick="abrirModalClassificarMov('${m.id}')" title="Classificar manualmente ou ratear" class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 hover:bg-slate-200 text-[10px] font-medium cursor-pointer">Editar / Ratear</button>`
                                : `<button type="button" onclick="abrirModalClassificarMov('${m.id}')" title="Classificar ou ratear lançamento" class="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 hover:bg-amber-100 text-[10px] font-medium cursor-pointer">Sem classificação ✎</button>`;

            const detalheRateio = itensRat.length > 0
                ? `<div class="mt-1 text-[11px] text-slate-500 truncate">${itensRat.map(r => `${escapeHtml(r.plano_codigo)} ${escapeHtml(r.plano_nome)}: <strong>${formatarMoeda(r.valor)}</strong>${r.descricao ? ` (${escapeHtml(r.descricao)})` : ''}`).join(' · ')}</div>`
                : '';

            const btnRegra = (m.afeta_resultado && m.plano_conta_id)
                ? `<button type="button" onclick="criarRegraDeMovimento('${m.id}', '${m.plano_conta_id}')" title="Sempre classificar históricos parecidos nesta conta" class="text-[11px] px-2 py-0.5 rounded border border-emerald-200 text-emerald-700 hover:bg-emerald-50 cursor-pointer shrink-0">Sempre assim</button>`
                : '';

            const btnConciliar = (m.afeta_resultado && !m.conciliado)
                ? `<button onclick="abrirModalConciliar('${m.id}', '${m.tipo}')" class="text-[11px] px-2 py-0.5 rounded border border-sky-200 text-sky-700 hover:bg-sky-50 cursor-pointer shrink-0">Conciliar</button>`
                : '';

            return `
                <div class="px-4 py-3 flex items-center justify-between gap-3 text-sm hover:bg-slate-50">
                    <div class="flex items-start gap-3 min-w-0">
                        <input type="checkbox" value="${m.id}" class="mov-check mt-1 rounded border-slate-300" ${!m.afeta_resultado ? 'disabled' : ''}>
                        <div class="min-w-0">
                            <p class="font-medium text-slate-800 truncate">${escapeHtml(m.descricao)}</p>
                            <div class="flex flex-wrap items-center gap-1.5 mt-0.5 text-xs text-slate-400">
                                <span>${formatarDataBR(m.data_competencia)}</span>
                                <span>·</span>
                                <span class="text-slate-600 font-medium">${escapeHtml(m.conta_nome)}</span>
                                <span>·</span>
                                <span>${escapeHtml(m.origem.toUpperCase())}</span>
                                ${badgeClassif}
                            </div>
                            ${detalheRateio}
                        </div>
                    </div>
                    <div class="flex items-center gap-2 shrink-0">
                        ${btnRegra}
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
        if (data.saldo_extrato !== null && data.saldo_extrato !== undefined && Math.abs(Number(data.diferenca_saldo || 0)) >= 0.01) {
            showToast(
                'Atenção: Saldo Divergente do OFX',
                `Sistema: ${formatarMoeda(data.saldo_sistema)} · Extrato OFX: ${formatarMoeda(data.saldo_extrato)} (diferença de ${formatarMoeda(data.diferenca_saldo)}). Verifique saldo inicial ou lançamentos duplicados/anteriores.`,
                'warning'
            );
        }
        e.target.reset();
        const lbl = document.getElementById('ofx-arquivo-nome');
        if (lbl) lbl.textContent = 'Itaú, CEF e outros bancos';
        document.getElementById('ofx-preview-box')?.classList.add('hidden');
        carregarMovimentacoes();
        carregarCardsBancosConciliacao();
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

async function higienizarMovimentacoes() {
    const ok = await showConfirm(
        'Isso removerá linhas informativas de saldo (ex.: SALDO TOTAL DISPONÍVEL DIA) já importadas e marcará transferências identificadas como neutras na DRE. Deseja continuar?',
        'Higienizar Saldos e Transferências'
    );
    if (!ok) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/movimentacoes/higienizar', { method: 'POST' });
        const data = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(data.detail || 'Erro ao higienizar movimentações');
        showToast(
            'Higienização concluída',
            `${data.saldos_removidos || 0} linha(s) de saldo removida(s) e ${data.transferencias_marcadas || 0} transferência(s) marcada(s).`,
            'success'
        );
        carregarMovimentacoes();
        carregarCardsBancosConciliacao();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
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

async function criarRegraDeMovimento(movId, planoId, textoOpcional = null) {
    try {
        const resp = await fetch('/api/financeiro/gerencial/regras-classificacao/criar-de-movimento', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                movimentacao_id: movId,
                plano_conta_id: planoId,
                texto_contem: textoOpcional,
                aplicar_em_pendentes: true,
            }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao criar regra');
        showToast(
            'Regra Criada',
            `Palavra-chave "${data.texto_contem}" salva (+${data.pendentes_classificadas} pendentes classificadas).`,
            'success'
        );
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function aceitarSugestaoClassificacao(movId, planoId, keyword) {
    await criarRegraDeMovimento(movId, planoId, keyword || null);
}

async function carregarSugestoesConciliacao() {
    const box = document.getElementById('lista-sugestoes-conciliacao');
    if (!box) return;
    box.innerHTML = '<p class="text-slate-400">Cruzando movimentações com títulos em aberto...</p>';
    try {
        const resp = await fetch('/api/financeiro/gerencial/conciliacao/sugestoes');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao buscar conciliações');
        if (!dados.length) {
            box.innerHTML = '<p class="text-slate-400">Nenhuma conciliação pendente sugerida.</p>';
            return;
        }
        box.innerHTML = dados.slice(0, 8).map(s => `
            <div class="p-2 rounded-lg bg-sky-50/70 border border-sky-200 flex items-center justify-between gap-2">
                <div class="min-w-0">
                    <p class="font-semibold text-sky-900">R$ ${Number(s.mov_valor).toFixed(2)} · ${s.score}% confiança</p>
                    <p class="truncate text-[11px] text-slate-600">${s.mov_descricao} ↔ ${s.titulo_parte}</p>
                </div>
                <button type="button" onclick="conciliarSugestaoUnica('${s.mov_id}', '${s.titulo_id}')" class="px-2.5 py-1 bg-sky-600 hover:bg-sky-700 text-white rounded text-[11px] font-medium shrink-0 cursor-pointer">
                    Conciliar
                </button>
            </div>
        `).join('');
    } catch (err) {
        box.innerHTML = `<p class="text-rose-600">${err.message}</p>`;
    }
}

async function conciliarSugestaoUnica(movId, tituloId) {
    try {
        const resp = await fetch(`/api/financeiro/gerencial/movimentacoes/${movId}/conciliar`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ titulo_id: tituloId }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao conciliar');
        showToast('Conciliado', 'Título baixado e classificação herdada.', 'success');
        carregarSugestoesConciliacao();
        carregarMovimentacoes();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function executarConciliacaoAutomatica() {
    try {
        const resp = await fetch('/api/financeiro/gerencial/conciliacao/auto', { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro na conciliação automática');
        showToast('Conciliação Automática', `${data.conciliadas} movimento(s) conciliado(s) com títulos.`, 'success');
        carregarSugestoesConciliacao();
        carregarMovimentacoes();
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function enviarImportacaoLegado(tipo, dryRun) {
    const isTit = tipo === 'titulos';
    const arqInput = document.getElementById(isTit ? 'legado-tit-arquivo' : 'legado-mov-arquivo');
    const box = document.getElementById('legado-preview-box');
    const arquivo = arqInput?.files?.[0];
    if (!arquivo) {
        showToast('Atenção', 'Selecione um arquivo CSV ou JSON exportado do legado.', 'warning');
        return;
    }
    if (!dryRun) {
        const ok = await showConfirm('Confirma a gravação definitiva dos registros pré-visualizados no banco do SaaS?', 'Confirmar Importação Legado');
        if (!ok) return;
    }

    const formData = new FormData();
    formData.append('dry_run', dryRun ? 'true' : 'false');
    formData.append('data_corte', '2026-01-01');
    const empFiltro = document.getElementById('legado-empresa-filtro')?.value?.trim();
    if (empFiltro) formData.append('empresa_filtro', empFiltro);
    if (!isTit) {
        const contaId = document.getElementById('legado-mov-conta')?.value;
        if (!contaId) {
            showToast('Atenção', 'Selecione a conta bancária destino.', 'warning');
            return;
        }
        formData.append('conta_bancaria_id', contaId);
    }
    formData.append('arquivo', arquivo);
    if (isTit) {
        const fornArq = document.getElementById('legado-forn-arquivo')?.files?.[0];
        if (fornArq) formData.append('arquivo_fornecedores', fornArq);
    }

    const url = isTit ? '/api/financeiro/gerencial/legado/importar-titulos' : '/api/financeiro/gerencial/legado/importar-movimentacoes';
    try {
        const resp = await fetch(url, { method: 'POST', body: formData });
        const d = await resp.json();
        if (!resp.ok) throw new Error(d.detail || 'Falha na importação legado');
        if (box) {
            const emps = d.empresas_detectadas && Object.keys(d.empresas_detectadas).length
                ? `<div class="mt-1 text-[11px]">Entidades no arquivo: ${Object.entries(d.empresas_detectadas).map(([k, v]) => `<strong>${k}</strong> (${v})`).join(', ')}</div>`
                : '';
            const fornTxt = (d.fornecedores_novos || d.fornecedores_existentes)
                ? ` · Fornecedores: ${d.fornecedores_novos || 0} novos / ${d.fornecedores_existentes || 0} existentes`
                : '';
            box.classList.remove('hidden');
            box.className = `mt-3 p-3 rounded-lg border text-xs ${d.dry_run ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-emerald-50 border-emerald-200 text-emerald-900'}`;
            box.innerHTML = `<strong>${d.dry_run ? 'Prévia (Dry-Run — nada gravado ainda)' : 'Importação Concluída'}:</strong> ${d.novos} novos · ${d.duplicados} duplicados · ${d.ignorados_corte} antes de 2026 · ${d.ignorados_outra_empresa || 0} de outra empresa/PF · ${d.sem_plano_mapeado} sem plano mapeado${fornTxt}.${emps}`;
        }
        if (!d.dry_run) showToast('Legado Importado', `${d.novos} registro(s) importado(s) com segurança.`, 'success');
    } catch (err) {
        showToast('Erro Legado', err.message, 'error');
    }
}
