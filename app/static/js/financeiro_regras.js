/* Regras de Classificação Automática de Extratos Bancários */

async function carregarRegrasClassificacao() {
    const lista = document.getElementById('lista-regras-classif');
    const selPlano = document.getElementById('regra-plano');
    if (selPlano) {
        const respP = await fetch('/api/financeiro/gerencial/plano-contas');
        const planos = respP.ok ? await respP.json() : [];
        const analiticas = planos.filter(p => p.aceita_lancamento !== false && p.ativa !== false);
        const opts = analiticas.map(p => `<option value="${p.id}">${p.codigo} - ${p.nome}</option>`).join('');
        selPlano.innerHTML = opts;
        const selDpPlano = document.getElementById('depara-plano');
        if (selDpPlano) selDpPlano.innerHTML = opts;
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

async function carregarDeParaOmie() {
    const lista = document.getElementById('lista-depara-omie');
    if (!lista) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/depara-omie');
        const dados = await resp.json();
        if (!resp.ok) throw new Error(dados.detail || 'Erro ao carregar De-Para');
        if (!dados.length) {
            lista.innerHTML = '<div class="px-5 py-6 text-center text-sm text-slate-400">Nenhum mapeamento De-Para Omie cadastrado ainda.</div>';
            return;
        }
        lista.innerHTML = dados.map(d => `
            <div class="px-5 py-2.5 flex items-center justify-between gap-3 text-sm">
                <div>
                    <span class="font-mono text-xs bg-slate-100 px-1.5 py-0.5 rounded">${d.codigo_categoria_omie}</span>
                    <span class="font-medium text-slate-800 ml-1">${d.nome_categoria_omie || 'Categoria Omie'}</span>
                    <span class="text-xs text-emerald-700 ml-2">→ ${d.plano_label}</span>
                </div>
                <button onclick="excluirDeParaOmie('${d.id}')" class="text-xs px-2.5 py-1 rounded border border-rose-200 text-rose-600 hover:bg-rose-50 cursor-pointer">Excluir</button>
            </div>
        `).join('');
    } catch (err) {
        lista.innerHTML = `<div class="px-5 py-6 text-center text-sm text-rose-600">${err.message}</div>`;
    }
}

async function buscarCategoriasOmie() {
    const sel = document.getElementById('depara-cat-omie');
    if (!sel) return;
    sel.innerHTML = '<option value="">Carregando categorias da Omie...</option>';
    try {
        const resp = await fetch('/api/financeiro/gerencial/omie/categorias');
        const cats = await resp.json();
        if (!resp.ok) throw new Error(cats.detail || 'Erro ao buscar categorias Omie');
        sel.innerHTML = '<option value="">Selecione a categoria Omie...</option>' +
            cats.filter(c => !c.inativa).map(c => `<option value="${c.codigo}" data-nome="${c.descricao}">${c.codigo} - ${c.descricao}</option>`).join('');
    } catch (err) {
        sel.innerHTML = '<option value="">Falha ao consultar Omie</option>';
        showToast('Erro Omie', err.message, 'error');
    }
}

async function salvarDeParaOmie(e) {
    e.preventDefault();
    const selCat = document.getElementById('depara-cat-omie');
    const cod = selCat?.value;
    const nome = selCat?.selectedOptions?.[0]?.getAttribute('data-nome') || '';
    const planoId = document.getElementById('depara-plano')?.value;
    if (!cod || !planoId) return;
    try {
        const resp = await fetch('/api/financeiro/gerencial/depara-omie', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ codigo_categoria_omie: cod, nome_categoria_omie: nome, plano_conta_id: planoId }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.detail || 'Erro ao salvar De-Para');
        showToast('De-Para Salvo', `Categoria ${cod} vinculada ao Plano de Contas.`, 'success');
        carregarDeParaOmie();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}

async function excluirDeParaOmie(id) {
    try {
        const resp = await fetch(`/api/financeiro/gerencial/depara-omie/${id}`, { method: 'DELETE' });
        if (!resp.ok) throw new Error('Erro ao excluir mapeamento');
        showToast('Removido', 'Mapeamento De-Para removido.', 'success');
        carregarDeParaOmie();
    } catch (err) {
        showToast('Erro', err.message, 'error');
    }
}
