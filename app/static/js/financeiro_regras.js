/* Regras de Classificação Automática de Extratos Bancários */

async function carregarRegrasClassificacao() {
    const lista = document.getElementById('lista-regras-classif');
    const selPlano = document.getElementById('regra-plano');
    if (selPlano) {
        const respP = await fetch('/api/financeiro/gerencial/plano-contas');
        const planos = respP.ok ? await respP.json() : [];
        selPlano.innerHTML = planos.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
    }
    if (!lista) return;

    try {
        const resp = await fetch('/api/financeiro/gerencial/regras-classificacao');
        const regras = await resp.json();
        if (!resp.ok) throw new Error(regras.detail || 'Erro ao carregar regras');
        if (!regras.length) {
            lista.innerHTML = '<div class="px-5 py-6 text-center text-sm text-slate-400">Nenhuma regra automática cadastrada ainda.</div>';
            return;
        }
        lista.innerHTML = regras.map(r => `
            <div class="px-5 py-3 flex items-center justify-between gap-3 text-sm">
                <div>
                    <p class="font-medium text-slate-800">Contém: <code class="bg-slate-100 px-1.5 py-0.5 rounded text-xs">${r.texto_contem}</code></p>
                    <p class="text-xs text-slate-500 mt-0.5">→ ${r.plano_label} · ${r.tipo_movimento ? r.tipo_movimento.toUpperCase() : 'Entrada/Saída'} · Prioridade ${r.prioridade}</p>
                </div>
                <button onclick="excluirRegraClassificacao('${r.id}')" class="text-xs px-2.5 py-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer">Excluir</button>
            </div>
        `).join('');
    } catch (err) {
        lista.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${err.message}</div>`;
    }
}

async function salvarRegraClassificacao(e) {
    e.preventDefault();
    const payload = {
        texto_contem: document.getElementById('regra-texto').value,
        tipo_movimento: document.getElementById('regra-tipo').value || null,
        plano_conta_id: document.getElementById('regra-plano').value,
        prioridade: Number(document.getElementById('regra-prioridade').value || 100),
    };
    try {
        const resp = await fetch('/api/financeiro/gerencial/regras-classificacao', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar regra');
        showToast('Regra Salva', `Regra "${data.texto_contem}" cadastrada.`, 'success');
        e.target.reset();
        carregarRegrasClassificacao();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function excluirRegraClassificacao(id) {
    try {
        const resp = await fetch(`/api/financeiro/gerencial/regras-classificacao/${id}`, { method: 'DELETE' });
        if (!resp.ok) throw new Error('Erro ao excluir regra');
        showToast('Removida', 'Regra excluída.', 'success');
        carregarRegrasClassificacao();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function aplicarRegrasEmPendentes() {
    try {
        const resp = await fetch('/api/financeiro/gerencial/regras-classificacao/aplicar-pendentes', { method: 'POST' });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao aplicar regras');
        showToast('Regras Aplicadas', `${data.atualizadas} movimentações pendentes foram classificadas.`, 'success');
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}
