/* Funções das abas Contas a Receber & Pagar, Contratos e Conciliação Bancária */

async function carregarSelectsTitulosContratos() {
    const [respCli, respPlanos, respContas] = await Promise.all([
        fetch('/api/financeiro/consultas/clientes-vinculados?limit=500'),
        fetch('/api/financeiro/gerencial/plano-contas'),
        fetch('/api/financeiro/gerencial/contas-bancarias'),
    ]);
    const clientes = respCli.ok ? await respCli.json() : [];
    const planos = respPlanos.ok ? await respPlanos.json() : [];
    const contas = respContas.ok ? await respContas.json() : [];

    const optsCli = clientes.map(c => `<option value="${c.cliente_id}">${c.cliente_nome}</option>`).join('');
    const optsPlanos = '<option value="">Sem classificação</option>' + planos.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
    const optsContas = contas.map(c => `<option value="${c.id}">${c.nome}</option>`).join('');

    const elTitCli = document.getElementById('tit-cliente');
    const elCtrCli = document.getElementById('ctr-cliente');
    const elTitPlano = document.getElementById('tit-plano');
    const elCtrPlano = document.getElementById('ctr-plano');
    const elBaixaConta = document.getElementById('baixa-conta');

    if (elTitCli) elTitCli.innerHTML = '<option value="">Selecione (se Receber)...</option>' + optsCli;
    if (elCtrCli) elCtrCli.innerHTML = optsCli || '<option value="">Nenhum cliente</option>';
    if (elTitPlano) elTitPlano.innerHTML = optsPlanos;
    if (elCtrPlano) elCtrPlano.innerHTML = optsPlanos;
    if (elBaixaConta) elBaixaConta.innerHTML = optsContas || '<option value="">Cadastre um banco</option>';
}

async function carregarTitulosGerenciais() {
    const tbody = document.getElementById('tbody-titulos');
    if (!tbody) return;
    const nat = document.getElementById('flt-tit-natureza')?.value || '';
    const status = document.getElementById('flt-tit-status')?.value || 'todos';
    const busca = document.getElementById('flt-tit-q')?.value || '';

    const params = new URLSearchParams();
    if (nat) params.set('natureza', nat);
    if (status) params.set('status', status);
    if (busca) params.set('busca', busca);

    try {
        const resp = await fetch(`/api/financeiro/gerencial/titulos?${params.toString()}`);
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao carregar títulos');

        const r = data.resumo || {};
        document.getElementById('res-tit-aberto').textContent = `R$ ${Number(r.total_receber_aberto || 0).toFixed(2)}`;
        document.getElementById('res-tit-pago').textContent = `R$ ${Number(r.total_pagar_aberto || 0).toFixed(2)}`;
        document.getElementById('res-tit-qtd').textContent = r.quantidade || 0;

        if (!data.itens?.length) {
            tbody.innerHTML = '<tr><td colspan="7" class="px-4 py-8 text-center text-slate-400">Nenhum título encontrado.</td></tr>';
            return;
        }
        tbody.innerHTML = data.itens.map(t => {
            const natBadge = t.natureza === 'pagar'
                ? '<span class="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 text-[10px] font-semibold">PAGAR</span>'
                : '<span class="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-semibold">RECEBER</span>';
            const stClass = t.status === 'pago'
                ? 'bg-emerald-50 text-emerald-700'
                : t.status === 'vencido'
                    ? 'bg-rose-50 text-rose-700'
                    : 'bg-amber-50 text-amber-700';
            const btnBaixa = t.status !== 'pago' && t.status !== 'cancelado'
                ? `<button onclick="abrirModalBaixa('${t.id}', '${Number(t.valor).toFixed(2)}')" class="text-xs px-2 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Baixar</button>`
                : '<span class="text-xs text-slate-400">-</span>';

            return `
                <tr class="hover:bg-slate-50">
                    <td class="px-4 py-2.5">${natBadge} <span class="font-medium text-slate-800 ml-1">${t.parte_nome}</span><div class="text-[11px] text-slate-400">${t.descricao || t.origem.toUpperCase()}</div></td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${t.numero_documento}${t.plano_label ? `<div class="text-[10px] text-emerald-700">${t.plano_label}</div>` : ''}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_vencimento)}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_pagamento)}</td>
                    <td class="px-4 py-2.5 text-right font-semibold ${t.natureza === 'pagar' ? 'text-rose-600' : 'text-emerald-700'}">R$ ${Number(t.valor).toFixed(2)}</td>
                    <td class="px-4 py-2.5 text-center"><span class="px-2 py-0.5 rounded-full text-xs font-medium ${stClass}">${t.status}</span></td>
                    <td class="px-4 py-2.5 text-center">${btnBaixa}</td>
                </tr>
            `;
        }).join('');
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-4 py-6 text-center text-rose-600">${err.message}</td></tr>`;
    }
}

async function salvarTituloGerencial(e) {
    e.preventDefault();
    const payload = {
        natureza: document.getElementById('tit-natureza').value,
        origem: document.getElementById('tit-origem').value,
        cliente_id: document.getElementById('tit-cliente').value || null,
        fornecedor_nome: document.getElementById('tit-fornecedor').value || null,
        plano_conta_id: document.getElementById('tit-plano').value || null,
        numero_documento: document.getElementById('tit-doc').value || null,
        quantidade_parcelas: Number(document.getElementById('tit-parcelas')?.value || 1),
        valor: Number(document.getElementById('tit-valor').value),
        data_vencimento: document.getElementById('tit-venc').value,
        descricao: document.getElementById('tit-desc').value,
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/titulos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao criar título');
        showToast('Título Criado', 'Título registrado com sucesso.', 'success');
        e.target.reset();
        carregarTitulosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

function abrirModalBaixa(tituloId, valor) {
    document.getElementById('baixa-titulo-id').value = tituloId;
    document.getElementById('baixa-valor').value = valor;
    document.getElementById('baixa-data').value = new Date().toISOString().slice(0, 10);
    document.getElementById('modal-baixa-titulo').classList.remove('hidden');
}

function fecharModalBaixa() {
    document.getElementById('modal-baixa-titulo').classList.add('hidden');
}

async function confirmarBaixaTitulo(e) {
    e.preventDefault();
    const tituloId = document.getElementById('baixa-titulo-id').value;
    const payload = {
        data_pagamento: document.getElementById('baixa-data').value,
        valor_pago: Number(document.getElementById('baixa-valor').value),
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

async function carregarContratosGerenciais() {
    const container = document.getElementById('lista-contratos');
    if (!container) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/contratos');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar contratos');
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhum contrato cadastrado.</div>';
            return;
        }
        container.innerHTML = dados.map(c => `
            <div class="px-5 py-3 flex items-center justify-between gap-3 text-sm">
                <div>
                    <p class="font-medium text-slate-800">${c.cliente_nome} <span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 ml-1">${c.origem.toUpperCase()}</span></p>
                    <p class="text-xs text-slate-400">Contrato ${c.numero_contrato} · Venc. dia ${c.dia_vencimento || '-'} · ${c.descricao || 'Honorários'}</p>
                </div>
                <div class="flex items-center gap-3 shrink-0">
                    <span class="font-semibold text-slate-800">R$ ${Number(c.valor_mensal).toFixed(2)}</span>
                    <button onclick="gerarCobrancaContrato('${c.id}', ${c.dia_vencimento || 10})" class="text-xs px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Gerar Título</button>
                </div>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${err.message}</div>`;
    }
}

async function salvarContratoGerencial(e) {
    e.preventDefault();
    const payload = {
        cliente_id: document.getElementById('ctr-cliente').value,
        origem: document.getElementById('ctr-origem').value,
        numero_contrato: document.getElementById('ctr-numero').value || null,
        plano_conta_id: document.getElementById('ctr-plano').value || null,
        valor_mensal: Number(document.getElementById('ctr-valor').value),
        dia_vencimento: Number(document.getElementById('ctr-dia').value || 10),
        descricao: document.getElementById('ctr-desc').value || null,
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/contratos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar contrato');
        showToast('Contrato Criado', 'Contrato cadastrado com sucesso.', 'success');
        e.target.reset();
        carregarContratosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function gerarCobrancaContrato(contratoId, diaVenc) {
    const hoje = new Date();
    const diaStr = String(Math.min(28, Math.max(1, diaVenc))).padStart(2, '0');
    const venc = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}-${diaStr}`;
    try {
        const resp = await fetch(`/api/financeiro/gerencial/contratos/${contratoId}/gerar-titulo`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ data_vencimento: venc }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao gerar título');
        showToast('Cobrança Gerada', `Título criado com vencimento ${formatarDataBR(venc)}.`, 'success');
    } catch (err) {
        showToast('Erro', err.message, 'error');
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
    sel.innerHTML = data.itens.map(t => `<option value="${t.id}">${formatarDataBR(t.data_vencimento)} · ${t.parte_nome} · R$ ${Number(t.valor).toFixed(2)}</option>`).join('');
}

function fecharModalConciliar() {
    document.getElementById('modal-conciliar-mov').classList.add('hidden');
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
        if (typeof carregarContasBancarias === 'function') carregarContasBancarias();
    } catch (err) {
        showToast('Erro na Conciliação', err.message, 'error');
    }
}
