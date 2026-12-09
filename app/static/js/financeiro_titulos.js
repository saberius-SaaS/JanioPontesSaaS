/* Funções das abas Contas a Receber & Pagar, Contratos Omie e Conciliação Bancária */

let fornecedoresCache = [];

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
    const optsCli = clientes.map(c => `<option value="${c.cliente_id}">${c.cliente_nome}${c.vinculado_omie ? '' : ' (SaaS)'}</option>`).join('');
    const optsPlanos = '<option value="">Sem classificação</option>' + analiticas.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
    const optsContas = contas.map(c => `<option value="${c.id}">${c.nome}</option>`).join('');
    const optsForn = '<option value="">Selecione fornecedor cadastrado...</option>' + fornecedoresCache.filter(f => f.ativo).map(f => `<option value="${f.id}">${f.nome}</option>`).join('');

    const elTitCli = document.getElementById('tit-cliente');
    const elCtrCli = document.getElementById('ctr-cliente');
    const elTitPlano = document.getElementById('tit-plano');
    const elCtrPlano = document.getElementById('ctr-plano');
    const elBaixaConta = document.getElementById('baixa-conta');
    const elForn = document.getElementById('tit-fornecedor-id');
    const elFatMes = document.getElementById('ctr-fat-mes');

    if (elTitCli) elTitCli.innerHTML = '<option value="">Selecione (se Receber)...</option>' + optsCli;
    if (elCtrCli) elCtrCli.innerHTML = optsCli || '<option value="">Nenhum cliente</option>';
    if (elTitPlano) elTitPlano.innerHTML = optsPlanos;
    if (elCtrPlano) elCtrPlano.innerHTML = optsPlanos;
    if (elBaixaConta) elBaixaConta.innerHTML = optsContas || '<option value="">Cadastre um banco</option>';
    if (elForn) elForn.innerHTML = optsForn;
    if (elFatMes && !elFatMes.value) elFatMes.value = new Date().toISOString().slice(0, 7);
}

function aoSelecionarFornecedor(sel) {
    const f = fornecedoresCache.find(item => item.id === sel.value);
    if (!f) return;
    const inpForn = document.getElementById('tit-fornecedor');
    const selPlano = document.getElementById('tit-plano');
    if (inpForn && !inpForn.value) inpForn.value = f.nome;
    if (selPlano && f.plano_conta_id) selPlano.value = f.plano_conta_id;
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
                    : t.status === 'cancelado'
                        ? 'bg-slate-100 text-slate-500'
                        : 'bg-amber-50 text-amber-700';

            const acoes = [];
            if (t.status !== 'pago' && t.status !== 'cancelado') {
                acoes.push(`<button onclick="abrirModalBaixa('${t.id}', '${Number(t.valor).toFixed(2)}')" class="text-[11px] px-2 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Baixar</button>`);
                acoes.push(`<button onclick="cancelarTitulo('${t.id}')" class="text-[11px] px-2 py-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer">Cancelar</button>`);
            } else if (t.status === 'pago') {
                acoes.push(`<button onclick="estornarTitulo('${t.id}')" class="text-[11px] px-2 py-1 rounded border border-amber-200 text-amber-700 hover:bg-amber-50 cursor-pointer">Estornar</button>`);
            }
            if (t.codigo_lancamento_omie && t.status !== 'cancelado') {
                acoes.push(`<button onclick="obterBoletoOmie('${t.id}')" title="Obter Boleto/Pix Omie" class="text-[11px] px-2 py-1 rounded border border-indigo-200 text-indigo-700 hover:bg-indigo-50 cursor-pointer">Boleto</button>`);
            }

            return `
                <tr class="hover:bg-slate-50">
                    <td class="px-4 py-2.5">${natBadge} <span class="font-medium text-slate-800 ml-1">${t.parte_nome}</span><div class="text-[11px] text-slate-400">${t.descricao || t.origem.toUpperCase()}</div></td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${t.numero_documento}${t.plano_label ? `<div class="text-[10px] text-emerald-700">${t.plano_label}</div>` : ''}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_vencimento)}</td>
                    <td class="px-4 py-2.5 text-xs text-slate-600">${formatarDataBR(t.data_pagamento)}</td>
                    <td class="px-4 py-2.5 text-right font-semibold ${t.natureza === 'pagar' ? 'text-rose-600' : 'text-emerald-700'}">R$ ${Number(t.valor).toFixed(2)}</td>
                    <td class="px-4 py-2.5 text-center"><span class="px-2 py-0.5 rounded-full text-xs font-medium ${stClass}">${t.status}</span></td>
                    <td class="px-4 py-2.5 text-center"><div class="flex items-center justify-center gap-1">${acoes.join('') || '<span class="text-xs text-slate-400">-</span>'}</div></td>
                </tr>
            `;
        }).join('');
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-4 py-6 text-center text-rose-600">${err.message}</td></tr>`;
    }
}

async function salvarTituloGerencial(e) {
    e.preventDefault();
    const fornId = document.getElementById('tit-fornecedor-id')?.value || null;
    const fornNome = document.getElementById('tit-fornecedor').value || null;
    const payload = {
        natureza: document.getElementById('tit-natureza').value,
        origem: document.getElementById('tit-origem').value,
        cliente_id: document.getElementById('tit-cliente').value || null,
        fornecedor_id: fornId,
        fornecedor_nome: fornNome,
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
    if (document.getElementById('baixa-juros')) document.getElementById('baixa-juros').value = '0.00';
    if (document.getElementById('baixa-desconto')) document.getElementById('baixa-desconto').value = '0.00';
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
                    <p class="font-medium text-slate-800">${c.cliente_nome} <span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 ml-1">${c.origem.toUpperCase()}</span> <span class="text-[10px] px-1.5 py-0.5 rounded ${c.status === 'ativo' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'}">${c.status}</span></p>
                    <p class="text-xs text-slate-400">Contrato ${c.numero_contrato} · Venc. dia ${c.dia_vencimento || '-'} · ${c.descricao || 'Honorários'}</p>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                    <span class="font-semibold text-slate-800">R$ ${Number(c.valor_mensal).toFixed(2)}</span>
                    <button onclick="gerarCobrancaContrato('${c.id}', ${c.dia_vencimento || 10})" class="text-xs px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Gerar Título</button>
                    <button onclick="alternarStatusContrato('${c.id}', '${c.status}')" class="text-xs px-2 py-1 rounded border border-slate-200 text-slate-600 hover:bg-slate-50 cursor-pointer">${c.status === 'ativo' ? 'Suspender' : 'Ativar'}</button>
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
        numero_contrato: document.getElementById('ctr-numero').value || null,
        plano_conta_id: document.getElementById('ctr-plano').value || null,
        valor_mensal: Number(document.getElementById('ctr-valor').value),
        dia_vencimento: Number(document.getElementById('ctr-dia').value || 10),
        descricao: document.getElementById('ctr-desc').value || null,
        enviar_omie: Boolean(document.getElementById('ctr-enviar-omie')?.checked),
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/contratos/integrado', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar contrato');
        showToast('Contrato Criado', data.codigo_contrato_omie ? `Contrato sincronizado na Omie (#${data.codigo_contrato_omie}).` : 'Contrato cadastrado no SaaS.', 'success');
        e.target.reset();
        carregarContratosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function alternarStatusContrato(contratoId, statusAtual) {
    const novoStatus = statusAtual === 'ativo' ? 'suspenso' : 'ativo';
    try {
        const resp = await fetch(`/api/financeiro/gerencial/contratos/${contratoId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: novoStatus, enviar_omie: true }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao atualizar contrato');
        showToast('Contrato Atualizado', `Status alterado para ${novoStatus}.`, 'success');
        carregarContratosGerenciais();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function faturarCompetenciaContratos() {
    const comp = document.getElementById('ctr-fat-mes')?.value;
    if (!comp) return;
    const [anoStr, mesStr] = comp.split('-');
    const ok = await showConfirm(`Disparar faturamento recorrente (Omie + SaaS) para a competência ${mesStr}/${anoStr}?`, 'Faturar Competência');
    if (!ok) return;

    try {
        const resp = await fetch('/api/financeiro/gerencial/contratos/faturar-competencia', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ano: Number(anoStr), mes: Number(mesStr), enviar_omie: true }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao faturar competência');
        showToast(
            'Faturamento Concluído',
            `${data.faturados} contrato(s) faturado(s), ${data.ignorados_ja_faturados} já faturado(s).`,
            data.erros?.length ? 'warning' : 'success'
        );
    } catch (err) {
        showToast('Erro no Faturamento', err.message, 'error');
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
