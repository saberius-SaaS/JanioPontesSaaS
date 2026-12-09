/* Fluxo 3: Receber & Pagar (Sub-abas, Modais Criar/Editar Título & Fornecedor, Baixa, Estorno, Conciliação) */

let fornecedoresCache = [];
let titulosCache = [];
let subAbaTitulosAtual = 'receber';

async function carregarSelectsTitulosContratos() {
    const [respCli, respPlanos, respContas, respForn] = await Promise.all([
        fetch('/api/financeiro/gerencial/clientes-opcoes'),
        fetch('/api/financeiro/gerencial/plano-contas'),
        fetch('/api/financeiro/gerencial/contas-bancarias'),
        fetch('/api/financeiro/gerencial/fornecedores'),
    ]);
    const clientes = respCli.ok ? await respCli.json() : [];
    const planos = respPlanos.ok ? await respPlanos.json() : [];
    const contas = respContas.ok ? await respContas.json() : [];
    fornecedoresCache = respForn.ok ? await respForn.json() : [];

    const analiticas = planos.filter(p => p.aceita_lancamento !== false && p.ativa !== false);
    const optsCli = clientes.map(c => `<option value="${c.cliente_id}">${escapeHtml(c.cliente_nome)}${c.vinculado_omie ? '' : ' (SaaS)'}</option>`).join('');
    const optsPlanos = '<option value="">Sem classificação</option>' + analiticas.map(p => `<option value="${p.id}">${escapeHtml(p.codigo)} - ${escapeHtml(p.nome)}</option>`).join('');
    const optsContas = contas.map(c => `<option value="${c.id}">${escapeHtml(c.nome)}</option>`).join('');
    const optsForn = '<option value="">Selecione fornecedor cadastrado...</option>' + fornecedoresCache.filter(f => f.ativo).map(f => `<option value="${f.id}">${escapeHtml(f.nome)}</option>`).join('');

    const elTitCli = document.getElementById('tit-cliente');
    const elCtrCli = document.getElementById('ctr-cliente');
    const elTitPlano = document.getElementById('tit-plano');
    const elFornPlano = document.getElementById('forn-plano');
    const elCtrPlano = document.getElementById('ctr-plano');
    const elBaixaConta = document.getElementById('baixa-conta');
    const elForn = document.getElementById('tit-fornecedor-id');
    const elFatMes = document.getElementById('ctr-fat-mes');

    if (elTitCli) elTitCli.innerHTML = '<option value="">Selecione o cliente...</option>' + optsCli;
    if (elCtrCli) elCtrCli.innerHTML = optsCli || '<option value="">Nenhum cliente</option>';
    if (elTitPlano) elTitPlano.innerHTML = optsPlanos;
    if (elFornPlano) elFornPlano.innerHTML = optsPlanos;
    if (elCtrPlano) elCtrPlano.innerHTML = optsPlanos;
    if (elBaixaConta) elBaixaConta.innerHTML = optsContas || '<option value="">Cadastre um banco</option>';
    if (elForn) elForn.innerHTML = optsForn;
    if (elFatMes && !elFatMes.value) elFatMes.value = new Date().toISOString().slice(0, 7);
}

function selecionarSubAbaTitulos(aba, statusFiltro = null) {
    subAbaTitulosAtual = aba;
    document.querySelectorAll('.subtab-tit-btn').forEach(b => {
        b.classList.remove('bg-sky-600', 'text-white');
        b.classList.add('text-slate-600');
    });
    const ativo = document.getElementById(`subtab-tit-${aba}`);
    if (ativo) {
        ativo.classList.add('bg-sky-600', 'text-white');
        ativo.classList.remove('text-slate-600');
    }

    const panelLista = document.getElementById('subpanel-titulos-lista');
    const panelForn = document.getElementById('subpanel-fornecedores');
    if (aba === 'fornecedores') {
        panelLista?.classList.add('hidden');
        panelForn?.classList.remove('hidden');
        carregarFornecedoresLista();
        return;
    }

    panelForn?.classList.add('hidden');
    panelLista?.classList.remove('hidden');
    const natEl = document.getElementById('flt-tit-natureza');
    if (natEl) natEl.value = aba === 'todos' ? '' : aba;
    if (statusFiltro && document.getElementById('flt-tit-status')) {
        document.getElementById('flt-tit-status').value = statusFiltro;
    }
    carregarTitulosGerenciais();
}

function alternarCamposModalTitulo() {
    const nat = document.getElementById('tit-natureza')?.value || 'receber';
    document.getElementById('tit-wrap-cliente')?.classList.toggle('hidden', nat === 'pagar');
    document.getElementById('tit-wrap-fornecedor')?.classList.toggle('hidden', nat === 'receber');
}

function abrirModalTitulo(t = null) {
    const natPadrao = subAbaTitulosAtual === 'pagar' ? 'pagar' : 'receber';
    document.getElementById('tit-id').value = t?.id || '';
    document.getElementById('tit-modal-titulo').textContent = t ? 'Editar Título' : 'Novo Título (Receber / Pagar)';
    document.getElementById('tit-btn-submit').textContent = t ? 'Salvar Alterações' : 'Cadastrar Título';
    document.getElementById('tit-natureza').value = t?.natureza || natPadrao;
    document.getElementById('tit-natureza').disabled = Boolean(t);
    document.getElementById('tit-origem').value = t?.origem || 'manual';
    document.getElementById('tit-origem').disabled = Boolean(t);
    document.getElementById('tit-cliente').value = t?.cliente_id || '';
    document.getElementById('tit-fornecedor-id').value = t?.fornecedor_id || '';
    document.getElementById('tit-fornecedor').value = (!t?.cliente_id && t?.parte_nome && t.parte_nome !== '-') ? t.parte_nome : '';
    document.getElementById('tit-plano').value = t?.plano_conta_id || '';
    document.getElementById('tit-valor').value = t ? Number(t.valor).toFixed(2) : '';
    document.getElementById('tit-venc').value = t?.data_vencimento ? String(t.data_vencimento).slice(0, 10) : '';
    document.getElementById('tit-doc').value = (t?.numero_documento && t.numero_documento !== '-') ? t.numero_documento : '';
    document.getElementById('tit-parcelas').value = 1;
    document.getElementById('tit-parcelas-wrap')?.classList.toggle('hidden', Boolean(t));
    document.getElementById('tit-desc').value = t?.descricao || '';
    alternarCamposModalTitulo();
    document.getElementById('modal-titulo').classList.remove('hidden');
}

function editarTituloPorId(id) {
    const t = titulosCache.find(item => item.id === id);
    if (t) abrirModalTitulo(t);
}

function fecharModalTitulo() {
    document.getElementById('modal-titulo')?.classList.add('hidden');
}

function aoSelecionarFornecedor(sel) {
    const f = fornecedoresCache.find(item => item.id === sel.value);
    if (!f) return;
    const inpForn = document.getElementById('tit-fornecedor');
    const selPlano = document.getElementById('tit-plano');
    if (inpForn) inpForn.value = f.nome;
    if (selPlano && f.plano_conta_id) selPlano.value = f.plano_conta_id;
}

async function carregarTitulosGerenciais() {
    const tbody = document.getElementById('tbody-titulos');
    if (!tbody) return;
    const nat = document.getElementById('flt-tit-natureza')?.value || '';
    const status = document.getElementById('flt-tit-status')?.value || 'todos';
    const origem = document.getElementById('flt-tit-origem')?.value || '';
    const inicio = document.getElementById('flt-tit-inicio')?.value || '';
    const fim = document.getElementById('flt-tit-fim')?.value || '';
    const busca = document.getElementById('flt-tit-q')?.value || '';

    const params = new URLSearchParams();
    if (nat) params.set('natureza', nat);
    if (status) params.set('status', status);
    if (origem) params.set('origem', origem);
    if (inicio) params.set('data_inicio', inicio);
    if (fim) params.set('data_fim', fim);
    if (busca) params.set('busca', busca);

    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos?${params.toString()}`);
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao carregar títulos');
        titulosCache = data.itens || [];

        const r = data.resumo || {};
        document.getElementById('res-tit-aberto').textContent = formatarMoeda(r.total_receber_aberto || 0);
        document.getElementById('res-tit-pago').textContent = formatarMoeda(r.total_pagar_aberto || 0);
        document.getElementById('res-tit-qtd').textContent = r.quantidade || 0;

        if (!titulosCache.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="px-4 py-8 text-center text-slate-400">Nenhum título encontrado.</td></tr>';
            return;
        }
        tbody.innerHTML = titulosCache.map(t => {
            const natBadge = t.natureza === 'pagar'
                ? '<span class="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 text-[10px] font-semibold">PAGAR</span>'
                : '<span class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-semibold">RECEBER</span>';
            const stClass = t.status === 'pago' ? 'bg-emerald-50 text-emerald-700'
                : t.status === 'vencido' ? 'bg-rose-50 text-rose-700'
                : t.status === 'cancelado' ? 'bg-slate-100 text-slate-500'
                : 'bg-amber-50 text-amber-700';

            const acoes = [];
            if (t.status !== 'pago' && t.status !== 'cancelado') {
                acoes.push(`<button onclick="editarTituloPorId('${t.id}')" class="text-[11px] px-2 py-1 rounded border border-slate-200 text-slate-700 hover:bg-slate-50 cursor-pointer">Editar</button>`);
                acoes.push(`<button onclick="abrirModalBaixa('${t.id}', '${Number(t.valor).toFixed(2)}')" class="text-[11px] px-2 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Baixar</button>`);
                acoes.push(`<button onclick="cancelarTitulo('${t.id}')" class="text-[11px] px-2 py-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer">Cancelar</button>`);
            } else if (t.status === 'pago') {
                acoes.push(`<button onclick="estornarTitulo('${t.id}')" class="text-[11px] px-2 py-1 rounded border border-amber-200 text-amber-700 hover:bg-amber-50 cursor-pointer">Estornar</button>`);
            }
            if (t.codigo_lancamento_omie && t.status !== 'cancelado') {
                acoes.push(`<button onclick="obterBoletoOmie('${t.id}')" title="Obter Boleto/Pix Omie" class="text-[11px] px-2 py-1 rounded border border-sky-200 text-sky-700 hover:bg-sky-50 cursor-pointer">Boleto</button>`);
            }

            return `
                <tr class="hover:bg-slate-50">
                    <td class="px-4 py-2.5">${natBadge} <span class="font-medium text-slate-800 ml-1">${escapeHtml(t.parte_nome)}</span><div class="text-[11px] text-slate-400">${escapeHtml(t.descricao || t.origem.toUpperCase())}</div></td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${escapeHtml(t.numero_documento)}${t.plano_label ? `<div class="text-[10px] text-emerald-700">${escapeHtml(t.plano_label)}</div>` : ''}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_vencimento)}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_pagamento)}</td>
                    <td class="px-4 py-2.5 text-right font-semibold ${t.natureza === 'pagar' ? 'text-rose-600' : 'text-emerald-700'}">${formatarMoeda(t.valor)}</td>
                    <td class="px-4 py-2.5 text-center"><span class="px-2 py-0.5 rounded-full text-xs font-medium ${stClass}">${escapeHtml(t.status)}</span></td>
                    <td class="px-4 py-2.5 text-center"><div class="flex flex-wrap items-center justify-center gap-1">${acoes.join('') || '<span class="text-xs text-slate-400">-</span>'}</div></td>
                </tr>
            `;
        }).join('');
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-4 py-6 text-center text-rose-600">${escapeHtml(err.message)}</td></tr>`;
    }
}

async function salvarTituloGerencial(e) {
    e.preventDefault();
    const id = document.getElementById('tit-id').value;
    const fornId = document.getElementById('tit-fornecedor-id')?.value || null;
    const fornNome = document.getElementById('tit-fornecedor').value || null;
    const payload = {
        cliente_id: document.getElementById('tit-cliente').value || null,
        fornecedor_id: fornId,
        fornecedor_nome: fornNome,
        plano_conta_id: document.getElementById('tit-plano').value || null,
        numero_documento: document.getElementById('tit-doc').value || null,
        valor: Number(document.getElementById('tit-valor').value),
        data_vencimento: document.getElementById('tit-venc').value,
        descricao: document.getElementById('tit-desc').value,
    };
    if (!id) {
        payload.natureza = document.getElementById('tit-natureza').value;
        payload.origem = document.getElementById('tit-origem').value;
        payload.quantidade_parcelas = Number(document.getElementById('tit-parcelas')?.value || 1);
    }

    try {
        const url = id ? `/api/financeiro/gerencial/titulos/${id}` : '/api/financeiro/gerencial/titulos';
        const resp = await fetch(url, {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar título');
        showToast(id ? 'Título Atualizado' : 'Título Criado', 'Título salvo com sucesso.', 'success');
        fecharModalTitulo();
        carregarTitulosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

function abrirModalFornecedor(f = null) {
    document.getElementById('forn-id').value = f?.id || '';
    document.getElementById('forn-modal-titulo').textContent = f ? 'Editar Fornecedor' : 'Novo Fornecedor';
    document.getElementById('forn-nome').value = f?.nome || '';
    document.getElementById('forn-cnpj').value = f?.cnpj_cpf || '';
    document.getElementById('forn-tel').value = f?.telefone || '';
    document.getElementById('forn-email').value = f?.email || '';
    document.getElementById('forn-plano').value = f?.plano_conta_id || '';
    document.getElementById('forn-ativo').checked = f ? Boolean(f.ativo) : true;
    document.getElementById('modal-fornecedor').classList.remove('hidden');
}

function editarFornecedorPorId(id) {
    const f = fornecedoresCache.find(item => item.id === id);
    if (f) abrirModalFornecedor(f);
}

function fecharModalFornecedor() {
    document.getElementById('modal-fornecedor')?.classList.add('hidden');
}

async function salvarFornecedor(e) {
    e.preventDefault();
    const id = document.getElementById('forn-id').value;
    const payload = {
        nome: document.getElementById('forn-nome').value,
        cnpj_cpf: document.getElementById('forn-cnpj').value || null,
        telefone: document.getElementById('forn-tel').value || null,
        email: document.getElementById('forn-email').value || null,
        plano_conta_id: document.getElementById('forn-plano').value || null,
        ativo: document.getElementById('forn-ativo').checked,
    };
    try {
        const url = id ? `/api/financeiro/gerencial/fornecedores/${id}` : '/api/financeiro/gerencial/fornecedores';
        const resp = await fetch(url, {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar fornecedor');
        showToast('Fornecedor Salvo', `${data.nome} salvo com sucesso.`, 'success');
        fecharModalFornecedor();
        await carregarSelectsTitulosContratos();
        carregarFornecedoresLista();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

function carregarFornecedoresLista() {
    const box = document.getElementById('lista-fornecedores');
    if (!box) return;
    if (!fornecedoresCache.length) {
        box.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhum fornecedor cadastrado ainda.</div>';
        return;
    }
    box.innerHTML = fornecedoresCache.map(f => `
        <div class="px-5 py-3 flex items-center justify-between gap-3 text-sm">
            <div>
                <p class="font-medium text-slate-800">${escapeHtml(f.nome)} ${f.ativo ? '' : '<span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 ml-1">Inativo</span>'}</p>
                <p class="text-xs text-slate-400">${escapeHtml(f.cnpj_cpf || 'Sem CNPJ/CPF')} · ${escapeHtml(f.plano_label || 'Sem plano padrão')}</p>
            </div>
            <button onclick="editarFornecedorPorId('${f.id}')" class="text-xs px-2.5 py-1 rounded border border-slate-200 text-sky-700 hover:bg-sky-50 cursor-pointer">Editar</button>
        </div>
    `).join('');
}

function abrirModalBaixa(tituloId, valor) {
    document.getElementById('baixa-titulo-id').value = tituloId;
    document.getElementById('baixa-valor').value = valor;
    if (document.getElementById('baixa-juros')) document.getElementById('baixa-juros').value = '0.00';
    if (document.getElementById('baixa-desconto')) document.getElementById('baixa-desconto').value = '0.00';
    document.getElementById('baixa-data').value = new Date().toISOString().slice(0, 10);
    document.getElementById('modal-baixa-titulo').classList.remove('hidden');
}

function fecharModalBaixa() {
    document.getElementById('modal-baixa-titulo')?.classList.add('hidden');
}

async function confirmarBaixaTitulo(e) {
    e.preventDefault();
    const tituloId = document.getElementById('baixa-titulo-id').value;
    const payload = {
        data_pagamento: document.getElementById('baixa-data').value,
        valor_pago: Number(document.getElementById('baixa-valor').value),
        juros: Number(document.getElementById('baixa-juros')?.value || 0),
        desconto: Number(document.getElementById('baixa-desconto')?.value || 0),
        conta_bancaria_id: document.getElementById('baixa-conta').value || null,
        gerar_movimentacao: document.getElementById('baixa-gerar-mov').checked,
    };
    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos/${tituloId}/baixar`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao baixar título');
        showToast('Baixa Efetuada', 'Título baixado e movimentação atualizada.', 'success');
        fecharModalBaixa();
        carregarTitulosGerenciais();
    } catch (err) {
        showToast('Erro na Baixa', err.message, 'error');
    }
}

async function cancelarTitulo(tituloId) {
    const ok = await showConfirm('Deseja cancelar este título?', 'Cancelar Título');
    if (!ok) return;
    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos/${tituloId}/cancelar`, { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao cancelar título');
        showToast('Cancelado', 'Título cancelado.', 'success');
        carregarTitulosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function estornarTitulo(tituloId) {
    const ok = await showConfirm('Deseja estornar a baixa deste título para reabri-lo?', 'Estornar Baixa');
    if (!ok) return;
    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos/${tituloId}/estornar`, { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao estornar baixa');
        showToast('Estornado', 'Baixa estornada e título reaberto.', 'success');
        carregarTitulosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function obterBoletoOmie(tituloId) {
    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos/${tituloId}/boleto-omie`, { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao consultar boleto na Omie');
        if (data.link_boleto) {
            window.open(data.link_boleto, '_blank');
        } else if (data.pix_copia_cola || data.codigo_barras) {
            await showAlert(
                `Linha Digitável: ${data.codigo_barras || '-'}\n\nPix Copia e Cola: ${data.pix_copia_cola || '-'}`,
                'Dados de Cobrança Omie'
            );
        } else {
            showToast('Omie', 'Boleto consultado, mas sem link disponível na Omie.', 'info');
        }
    } catch (err) {
        showToast('Erro Boleto Omie', err.message, 'error');
    }
}

async function abrirModalConciliar(movId, movTipo) {
    document.getElementById('conc-mov-id').value = movId;
    const nat = movTipo === 'entrada' ? 'receber' : 'pagar';
    const sel = document.getElementById('conc-titulo-id');
    sel.innerHTML = '<option value="">Carregando títulos em aberto...</option>';
    document.getElementById('modal-conciliar-mov').classList.remove('hidden');

    const resp = await fetch(`/api/financeiro/gerencial/titulos?natureza=${nat}&status=em_aberto`);
    const data = resp.ok ? await resp.json() : { itens: [] };
    if (!data.itens?.length) {
        sel.innerHTML = '<option value="">Nenhum título em aberto encontrado</option>';
        return;
    }
    sel.innerHTML = data.itens.map(t => `<option value="${t.id}">${formatarDataBR(t.data_vencimento)} · ${escapeHtml(t.parte_nome)} · ${formatarMoeda(t.valor)}</option>`).join('');
}

function fecharModalConciliar() {
    document.getElementById('modal-conciliar-mov')?.classList.add('hidden');
}

async function confirmarConciliacao(e) {
    e.preventDefault();
    const movId = document.getElementById('conc-mov-id').value;
    const tituloId = document.getElementById('conc-titulo-id').value;
    if (!tituloId) return;
    try {
        const resp = await fetch(`/api/financeiro/gerencial/movimentacoes/${movId}/conciliar`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ titulo_id: tituloId }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao conciliar');
        showToast('Conciliado', 'Movimentação vinculada e título baixado.', 'success');
        fecharModalConciliar();
        carregarMovimentacoes();
        if (typeof carregarCardsBancosConciliacao === 'function') carregarCardsBancosConciliacao();
    } catch (err) {
        showToast('Erro na Conciliação', err.message, 'error');
    }
}
