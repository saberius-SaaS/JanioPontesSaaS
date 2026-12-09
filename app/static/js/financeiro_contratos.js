/* Fluxo 4: Contratos & Faturamento (Omie) e Consulta NFS-e */

let contratosCache = [];
let clientesFiltroNfseCarregados = false;

async function carregarContratosGerenciais() {
    const container = document.getElementById('lista-contratos');
    if (!container) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/contratos');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar contratos');
        contratosCache = dados;
        if (!dados.length) {
            container.innerHTML = '<div class="px-5 py-8 text-center text-sm text-slate-400">Nenhum contrato cadastrado.</div>';
            return;
        }
        container.innerHTML = dados.map(c => `
            <div class="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-sm hover:bg-slate-50">
                <div>
                    <p class="font-medium text-slate-800">
                        ${escapeHtml(c.cliente_nome)}
                        <span class="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 ml-1">${escapeHtml(c.origem.toUpperCase())}</span>
                        <span class="text-[10px] px-1.5 py-0.5 rounded ${c.status === 'ativo' ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'}">${escapeHtml(c.status)}</span>
                    </p>
                    <p class="text-xs text-slate-400">Contrato ${escapeHtml(c.numero_contrato)} · Venc. dia ${c.dia_vencimento || '-'} · ${escapeHtml(c.descricao || 'Honorários')}</p>
                </div>
                <div class="flex flex-wrap items-center gap-2 shrink-0">
                    <span class="font-semibold text-slate-900 mr-1">${formatarMoeda(c.valor_mensal)}</span>
                    <button onclick="editarContratoPorId('${c.id}')" class="text-xs px-2.5 py-1 rounded border border-slate-200 text-sky-700 hover:bg-sky-50 cursor-pointer">Editar</button>
                    <button onclick="gerarCobrancaContrato('${c.id}', ${c.dia_vencimento || 10})" class="text-xs px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-700 text-white cursor-pointer">Gerar Título</button>
                    <button onclick="alternarStatusContrato('${c.id}', '${c.status}')" class="text-xs px-2 py-1 rounded border border-slate-200 text-slate-600 hover:bg-slate-50 cursor-pointer">${c.status === 'ativo' ? 'Suspender' : 'Ativar'}</button>
                </div>
            </div>
        `).join('');
    } catch (err) {
        container.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${escapeHtml(err.message)}</div>`;
    }
}

function abrirModalContrato(c = null) {
    document.getElementById('ctr-id').value = c?.id || '';
    document.getElementById('ctr-modal-titulo').textContent = c ? 'Editar Contrato' : 'Novo Contrato';
    document.getElementById('ctr-btn-submit').textContent = c ? 'Salvar Alterações' : 'Cadastrar Contrato';
    const selCli = document.getElementById('ctr-cliente');
    if (c?.cliente_id && selCli) selCli.value = c.cliente_id;
    if (selCli) selCli.disabled = Boolean(c);
    document.getElementById('ctr-numero').value = c?.numero_contrato || '';
    document.getElementById('ctr-dia').value = c?.dia_vencimento || 10;
    document.getElementById('ctr-plano').value = c?.plano_conta_id || '';
    document.getElementById('ctr-valor').value = c ? Number(c.valor_mensal).toFixed(2) : '';
    document.getElementById('ctr-desc').value = c?.descricao || '';
    document.getElementById('ctr-enviar-omie').checked = true;
    document.getElementById('modal-contrato').classList.remove('hidden');
}

function editarContratoPorId(id) {
    const c = contratosCache.find(item => item.id === id);
    if (c) abrirModalContrato(c);
}

function fecharModalContrato() {
    document.getElementById('modal-contrato')?.classList.add('hidden');
}

async function salvarContratoGerencial(e) {
    e.preventDefault();
    const id = document.getElementById('ctr-id').value;
    const base = {
        numero_contrato: document.getElementById('ctr-numero').value || null,
        plano_conta_id: document.getElementById('ctr-plano').value || null,
        valor_mensal: Number(document.getElementById('ctr-valor').value),
        dia_vencimento: Number(document.getElementById('ctr-dia').value || 10),
        descricao: document.getElementById('ctr-desc').value || null,
        enviar_omie: Boolean(document.getElementById('ctr-enviar-omie')?.checked),
    };
    if (!id) base.cliente_id = document.getElementById('ctr-cliente').value;

    try {
        const url = id ? `/api/financeiro/gerencial/contratos/${id}` : '/api/financeiro/gerencial/contratos/integrado';
        const resp = await fetch(url, {
            method: id ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(base),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar contrato');
        showToast(
            id ? 'Contrato Atualizado' : 'Contrato Criado',
            data.codigo_contrato_omie ? `Sincronizado na Omie (#${data.codigo_contrato_omie}).` : 'Contrato salvo com sucesso.',
            'success'
        );
        fecharModalContrato();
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
        carregarNfseConsulta();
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

async function carregarClientesFiltroNfse() {
    if (clientesFiltroNfseCarregados) return;
    try {
        const resp = await fetch('/api/financeiro/consultas/clientes-vinculados?limit=500');
        const dados = await lerJsonSeguro(resp);
        if (!resp.ok || !Array.isArray(dados)) return;
        const opts = '<option value="">Todos os clientes</option>' + dados.map(c => `<option value="${c.cliente_id}">${escapeHtml(c.cliente_nome)} (${escapeHtml(c.cnpj || '-')})</option>`).join('');
        const elNf = document.getElementById('flt-nf-cliente');
        if (elNf) elNf.innerHTML = opts;
        clientesFiltroNfseCarregados = true;
    } catch (_) {}
}

async function carregarNfseConsulta() {
    const tbody = document.getElementById('tbody-nfse');
    if (!tbody) return;
    const q = document.getElementById('flt-nf-q')?.value || '';
    const cli = document.getElementById('flt-nf-cliente')?.value || '';
    const st = document.getElementById('flt-nf-status')?.value || 'todos';
    const params = new URLSearchParams({ status: st });
    if (q) params.set('q', q);
    if (cli) params.set('cliente_id', cli);
    try {
        const resp = await fetch(`/api/financeiro/consultas/nfse?${params.toString()}`);
        const dados = await lerJsonSeguro(resp);
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao consultar NFS-e');
        if (!dados.length) {
            tbody.innerHTML = '<tr><td colspan="6" class="px-4 py-8 text-center text-slate-400">Nenhuma NFS-e encontrada.</td></tr>';
            return;
        }
        tbody.innerHTML = dados.map(n => `
            <tr class="hover:bg-slate-50">
                <td class="px-4 py-3"><div class="font-medium text-slate-800">NFS-e ${escapeHtml(n.numero_nfse)}</div><div class="text-xs text-slate-400">RPS ${escapeHtml(n.rps)}</div></td>
                <td class="px-4 py-3"><div class="font-medium text-slate-800">${escapeHtml(n.cliente_nome)}</div><div class="text-xs text-slate-400">${escapeHtml(n.cnpj)}</div></td>
                <td class="px-4 py-3 text-slate-600">${formatarDataBR(n.data_emissao)}</td>
                <td class="px-4 py-3 text-right font-semibold text-slate-800">${formatarMoeda(n.valor)}</td>
                <td class="px-4 py-3 text-center"><span class="px-2 py-0.5 rounded-full text-xs font-medium ${n.status === 'emitida' ? 'bg-emerald-100 text-emerald-700' : 'bg-rose-100 text-rose-700'}">${escapeHtml(n.status)}</span></td>
                <td class="px-4 py-3 text-right">
                    <a href="/api/financeiro/consultas/nfse/${n.id}/imprimir" target="_blank" class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-slate-700 hover:bg-slate-800 text-white text-xs font-medium rounded-lg no-underline">
                        <i class="fa-solid fa-print"></i> Imprimir
                    </a>
                </td>
            </tr>
        `).join('');
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="6" class="px-4 py-6 text-center text-rose-600">${escapeHtml(err.message)}</td></tr>`;
    }
}
