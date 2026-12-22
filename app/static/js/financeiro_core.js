/* Core helpers, navegação dos 5 fluxos e sincronização Omie */

function formatarDataBR(isoStr) {
    if (!isoStr) return '-';
    const parte = String(isoStr).slice(0, 10);
    const m = parte.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return m ? `${m[3]}/${m[2]}/${m[1]}` : isoStr;
}

function formatarMoeda(valor) {
    return Number(valor || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

async function lerJsonSeguro(resp) {
    const texto = await resp.text();
    try {
        return JSON.parse(texto);
    } catch (_) {
        return { detail: `Resposta inesperada do servidor (HTTP ${resp.status}).` };
    }
}

function abrirAba(nome, opts = {}) {
    const alvo = nome === 'movimentacoes' ? 'bancos'
        : (nome === 'dre' || nome === 'plano' || nome === 'integracoes') ? 'relatorios'
        : nome === 'nfse' ? 'contratos'
        : nome;

    document.querySelectorAll('.tab-panel').forEach(el => el.classList.add('hidden'));
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('border-sky-600', 'text-sky-700');
        btn.classList.add('border-transparent', 'text-slate-500');
    });

    const panel = document.getElementById(`panel-${alvo}`);
    const activeBtn = document.getElementById(`tab-${alvo}`);
    if (panel) panel.classList.remove('hidden');
    if (activeBtn) {
        activeBtn.classList.add('border-sky-600', 'text-sky-700');
        activeBtn.classList.remove('border-transparent', 'text-slate-500');
    }

    if (alvo === 'visao' && typeof carregarVisaoConsolidada === 'function') {
        carregarVisaoConsolidada();
    }
    if (alvo === 'bancos') {
        if (typeof carregarCardsBancosConciliacao === 'function') carregarCardsBancosConciliacao();
        if (typeof carregarSelectsMovimentacoes === 'function') {
            carregarSelectsMovimentacoes().then(() => {
                if (opts.contaId && document.getElementById('filtro-mov-conta')) {
                    document.getElementById('filtro-mov-conta').value = opts.contaId;
                }
                if (typeof opts.pendentes === 'boolean' && document.getElementById('filtro-mov-pendentes')) {
                    document.getElementById('filtro-mov-pendentes').checked = opts.pendentes;
                }
                if (typeof carregarMovimentacoes === 'function') carregarMovimentacoes();
            });
        }
    }
    if (alvo === 'titulos') {
        if (typeof carregarSelectsTitulosContratos === 'function') {
            carregarSelectsTitulosContratos().then(() => {
                if (opts.subAba && typeof selecionarSubAbaTitulos === 'function') {
                    selecionarSubAbaTitulos(opts.subAba, opts.status);
                } else if (typeof carregarTitulosGerenciais === 'function') {
                    carregarTitulosGerenciais();
                }
            });
        }
    }
    if (alvo === 'contratos') {
        if (typeof carregarSelectsTitulosContratos === 'function') {
            carregarSelectsTitulosContratos().then(() => {
                if (typeof carregarContratosGerenciais === 'function') carregarContratosGerenciais();
            });
        }
        if (typeof carregarClientesFiltroNfse === 'function') {
            carregarClientesFiltroNfse().then(() => {
                if (typeof carregarNfseConsulta === 'function') carregarNfseConsulta();
            });
        }
    }
    if (alvo === 'relatorios') {
        const sub = opts.subAba || (nome === 'plano' || nome === 'integracoes' ? 'config' : 'dre');
        if (typeof selecionarSubAbaRel === 'function') selecionarSubAbaRel(sub);
    }
    if (alvo === 'comportamento' && typeof carregarComportamentoNegocio === 'function') {
        carregarComportamentoNegocio();
    }
}

async function executarSyncOmie(url, btnId, label) {
    const btn = document.getElementById(btnId);
    if (btn) { btn.disabled = true; btn.classList.add('opacity-60'); }
    try {
        const resp = await fetch(url, { method: 'POST' });
        const data = await lerJsonSeguro(resp);
        if (!resp.ok) {
            showToast(`Erro (${label})`, data.detail || 'Falha ao sincronizar com a Omie.', 'error');
            return;
        }
        if (data.status === 'em_andamento') {
            showToast(`${label} em Andamento`, data.mensagem || 'Sincronização iniciada em segundo plano.', 'info');
            setTimeout(() => {
                if (typeof carregarVisaoConsolidada === 'function') carregarVisaoConsolidada();
                if (typeof carregarMovimentacoes === 'function' && !document.getElementById('panel-bancos')?.classList.contains('hidden')) carregarMovimentacoes();
                if (typeof carregarTitulosGerenciais === 'function' && !document.getElementById('panel-titulos')?.classList.contains('hidden')) carregarTitulosGerenciais();
            }, 3500);
            return;
        }
        showToast(`${label} Sincronizados`, `${data.vinculados || 0} vinculados, ${data.ignorados || 0} ignorados.`, 'success');
        if (typeof carregarVisaoConsolidada === 'function') carregarVisaoConsolidada();
        if (typeof carregarContratosGerenciais === 'function' && !document.getElementById('panel-contratos')?.classList.contains('hidden')) carregarContratosGerenciais();
    } catch (err) {
        showToast('Erro de Conexão', err.message, 'error');
    } finally {
        if (btn) { btn.disabled = false; btn.classList.remove('opacity-60'); }
    }
}
