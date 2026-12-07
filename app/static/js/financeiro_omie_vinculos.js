/* Diagnóstico e vínculo manual de clientes ativos da Omie a clientes existentes no SaaS */

async function carregarOmieNaoVinculados() {
    const box = document.getElementById('lista-omie-nao-vinculados');
    const btn = document.getElementById('btn-diag-omie');
    if (!box) return;
    if (btn) { btn.disabled = true; btn.classList.add('opacity-60'); }
    box.innerHTML = '<div class="px-5 py-6 text-center text-sm text-slate-400">Consultando clientes ativos na Omie...</div>';

    try {
        const resp = await fetch('/api/financeiro/omie/clientes-nao-vinculados');
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao consultar Omie');

        const lista = data.nao_vinculados || [];
        const clientesSaas = data.clientes_saas || [];
        if (!lista.length) {
            box.innerHTML = '<div class="px-5 py-6 text-center text-sm text-emerald-700">Todos os clientes ativos da Omie já estão vinculados ao SaaS.</div>';
            return;
        }

        const optsSaas = '<option value="">Selecione o cliente do SaaS...</option>' +
            clientesSaas.map(c => `<option value="${c.id}">${c.nome}${c.cnpj ? ` (${c.cnpj})` : ''}</option>`).join('');

        box.innerHTML = lista.map(item => {
            const motivoLabel = item.motivo === 'sem_documento'
                ? '<span class="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 text-[10px]">Sem CNPJ/CPF na Omie</span>'
                : '<span class="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px]">CNPJ/CPF não casou no SaaS</span>';
            return `
                <div id="omie-unlinked-${item.codigo_cliente_omie}" class="px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-sm">
                    <div class="min-w-[220px] flex-1">
                        <p class="font-medium text-slate-800">${item.razao_social}</p>
                        <p class="text-xs text-slate-400">Cód. Omie: ${item.codigo_cliente_omie} · Doc: ${item.cnpj_cpf || 'N/D'} ${motivoLabel}</p>
                    </div>
                    <div class="flex items-center gap-2 shrink-0">
                        <select id="sel-saas-${item.codigo_cliente_omie}" class="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg max-w-[260px]">
                            ${optsSaas}
                        </select>
                        <button onclick="vincularOmieExistente('${item.codigo_cliente_omie}', '${(item.cnpj_cpf || '').replace(/'/g, '')}')" class="px-3 py-1.5 bg-sky-600 hover:bg-sky-700 text-white text-xs font-medium rounded-lg cursor-pointer">
                            Vincular
                        </button>
                    </div>
                </div>
            `;
        }).join('');
    } catch (err) {
        box.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${err.message}</div>`;
    } finally {
        if (btn) { btn.disabled = false; btn.classList.remove('opacity-60'); }
    }
}

async function vincularOmieExistente(codigoOmie, cnpjCpf) {
    const sel = document.getElementById(`sel-saas-${codigoOmie}`);
    const clienteId = sel?.value;
    if (!clienteId) {
        showToast('Atenção', 'Selecione um cliente existente do SaaS para vincular.', 'warning');
        return;
    }
    try {
        const resp = await fetch('/api/financeiro/omie/vincular-manual', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                codigo_cliente_omie: codigoOmie,
                cnpj_cpf: cnpjCpf,
                cliente_id: clienteId,
            }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao vincular cliente');
        showToast('Vínculo Criado', 'Cliente Omie vinculado ao SaaS com sucesso.', 'success');
        const row = document.getElementById(`omie-unlinked-${codigoOmie}`);
        if (row) row.remove();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}
