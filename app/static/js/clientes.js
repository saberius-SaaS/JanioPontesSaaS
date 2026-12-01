let currentPanoramaId = null;

function fecharPanorama() {
    document.getElementById('modal-panorama').classList.add('hidden');
    document.body.style.overflow = '';
}

async function abrirPanorama(id, nome) {
    currentPanoramaId = id;
    const modal = document.getElementById('modal-panorama');
    if (modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
    document.body.style.overflow = 'hidden';
    document.getElementById('titulo-panorama').textContent = nome;
    document.getElementById('modal-panorama').classList.remove('hidden');
    document.getElementById('panorama-periodo').value = '30';
    await carregarDadosPanorama(30);
}

async function recarregarPanorama() {
    const dias = document.getElementById('panorama-periodo').value;
    await carregarDadosPanorama(dias);
}

async function carregarDadosPanorama(dias) {
    const container = document.getElementById('panorama-timeline');
    const loader = document.getElementById('panorama-loading');
    
    container.innerHTML = '';
    loader.classList.remove('hidden');
    
    try {
        const response = await fetch('/api/clientes/' + currentPanoramaId + '/panorama?dias=' + dias);
        const data = await response.json();
        
        loader.classList.add('hidden');
        
        if (data.eventos && data.eventos.length > 0) {
            // Linha vertical
            const linha = document.createElement('div');
            linha.className = 'absolute left-0 top-0 bottom-0 w-0.5 bg-slate-200';
            container.appendChild(linha);
            
            data.eventos.forEach(ev => {
                const dataObj = new Date(ev.data);
                let dataFormatada = dataObj.toLocaleDateString('pt-BR');
                if (ev.has_time !== false) {
                    dataFormatada += ' ' + dataObj.toLocaleTimeString('pt-BR', {hour: '2-digit', minute:'2-digit'});
                }
                
                const div = document.createElement('div');
                div.className = 'relative pl-8 pb-6 group';
                
                let badgesHtml = '';
                if (ev.linhas) {
                    badgesHtml = `
                        <div class="mt-3 space-y-2 text-[11px] text-slate-600 bg-slate-50/70 p-3 rounded-lg border border-slate-100">
                            <div class="flex flex-wrap gap-x-4 gap-y-1">
                                <div><span class="font-bold text-slate-400 mr-1">Tarefa:</span><span class="font-medium text-slate-700">${ev.linhas.linha1.tarefa}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Ref:</span><span class="font-medium text-slate-700">${ev.linhas.linha1.mes_ano}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Vcto Int:</span><span class="font-medium text-slate-700">${ev.linhas.linha1.vcto_interno}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Vcto Legal:</span><span class="font-medium text-slate-700">${ev.linhas.linha1.vcto_legal}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Ação:</span><span class="font-medium text-slate-700">${ev.linhas.linha1.acao}</span></div>
                            </div>
                            <div class="flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100/80 pt-1.5">
                                <div><span class="font-bold text-slate-400 mr-1">Depto:</span><span class="font-medium text-slate-700">${ev.linhas.linha2.depto}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Resp:</span><span class="font-medium text-slate-700">${ev.linhas.linha2.responsavel}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Destino:</span><span class="font-medium text-slate-700">${ev.linhas.linha2.destino}</span></div>
                            </div>
                            <div class="flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100/80 pt-1.5">
                                <div><span class="font-bold text-slate-400 mr-1">Protocolo:</span><span class="font-medium text-slate-700">${ev.linhas.linha3.protocolo}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Status:</span><span class="font-medium text-indigo-600">${ev.linhas.linha3.status}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Entrega:</span><span class="font-medium text-slate-700">${ev.linhas.linha3.data_entrega}</span></div>
                                <div><span class="font-bold text-slate-400 mr-1">Lido:</span><span class="font-medium ${ev.linhas.linha3.lido !== 'NÃO' ? 'text-emerald-600' : 'text-slate-700'}">${ev.linhas.linha3.lido}</span></div>
                            </div>
                        </div>
                    `;
                } else if (ev.detalhes && Array.isArray(ev.detalhes)) {
                    badgesHtml = '<div class="flex flex-wrap gap-2 mt-2">';
                    ev.detalhes.forEach(det => {
                        badgesHtml += `<span class="inline-flex items-center px-2 py-1 rounded-md text-[10px] font-medium bg-${det.cor}-50 text-${det.cor}-600 border border-${det.cor}-100">
                            <span class="font-bold mr-1 opacity-70">${det.label}:</span> ${det.valor}
                        </span>`;
                    });
                    badgesHtml += '</div>';
                } else if (ev.detalhe) {
                    badgesHtml = `<p class="text-xs text-slate-500 mt-1">${ev.detalhe}</p>`;
                }

                div.innerHTML = `
                    <div class="absolute left-[-15px] top-1 w-8 h-8 rounded-full ${ev.cor} text-white flex items-center justify-center border-4 border-slate-50 shadow-sm z-10">
                        <i class="fa-solid ${ev.icone} text-[11px]"></i>
                    </div>
                    <div class="bg-white border border-slate-100 rounded-xl p-4 shadow-sm hover:border-indigo-100 transition-colors">
                        <div class="flex justify-between items-start">
                            <h4 class="font-bold text-content-primary text-sm">${ev.titulo}</h4>
                            <span class="text-[10px] text-slate-500 font-medium whitespace-nowrap ml-2 bg-slate-100 px-2 py-0.5 rounded-full"><i class="fa-regular fa-clock mr-1"></i>${dataFormatada}</span>
                        </div>
                        ${badgesHtml}
                    </div>
                `;
                container.appendChild(div);
            });
        } else {
            container.innerHTML = '<div class="text-center py-10"><i class="fa-solid fa-folder-open text-3xl text-slate-300 mb-3"></i><p class="text-sm text-slate-500">Nenhum evento encontrado no período selecionado.</p></div>';
        }
    } catch (err) {
        loader.classList.add('hidden');
        container.innerHTML = '<div class="text-center py-10 text-red-500"><i class="fa-solid fa-triangle-exclamation text-3xl mb-3"></i><p class="text-sm">Erro ao carregar os dados.</p></div>';
    }
}

// CNPJ formatting utilities
function mascaraCNPJ(input) {
    let v = input.value.replace(/\D/g, '').substring(0, 14);
    v = v.replace(/^(\d{2})(\d)/, '$1.$2');
    v = v.replace(/^(\d{2})\.(\d{3})(\d)/, '$1.$2.$3');
    v = v.replace(/\.(\d{3})(\d)/, '.$1/$2');
    v = v.replace(/\/(\d{4})(\d)/, '/$1-$2');
    input.value = v;
}

function formatarCNPJ(cnpj) {
    if (!cnpj) return '';
    const d = cnpj.replace(/\D/g, '');
    if (d.length !== 14) return cnpj;
    return d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
}

function fecharModalCliente() {
    document.getElementById('modal-novo-cliente').classList.add('hidden');
    document.body.style.overflow = '';
}

// Status Toggle
const toggleStatus = document.getElementById('toggle-status-cliente');
const labelStatus = document.getElementById('label-status-cliente');
const inputStatus = document.getElementById('input-status-cliente');

toggleStatus.addEventListener('change', function() {
    if (this.checked) {
        inputStatus.value = 'ATIVO';
        labelStatus.textContent = 'ATIVO';
        labelStatus.className = 'text-sm font-bold text-emerald-600';
    } else {
        inputStatus.value = 'INATIVO';
        labelStatus.textContent = 'INATIVO';
        labelStatus.className = 'text-sm font-bold text-slate-400';
    }
});

function abrirNovoCliente() {
    const form = document.getElementById('form-cliente');
    form.reset();
    form.removeAttribute('hx-put');
    form.setAttribute('hx-post', '/clientes');
    htmx.process(form);
    
    // Reset regras de roteamento
    _regrasRoteamento = {};
    renderizarRegrasRoteamento();
    
    // Header
    document.getElementById('titulo-modal-cliente').textContent = 'Cadastrar Cliente';
    document.getElementById('subtitulo-modal-cliente').textContent = 'Preencha os dados do novo cliente';
    document.getElementById('icone-modal-cliente').innerHTML = '<i class="fa-solid fa-building text-lg"></i>';
    
    // Hide status field and portal key for new clients
    document.getElementById('campo-status-cliente').classList.add('hidden');
    document.getElementById('campo-chave-portal').classList.add('hidden');
    toggleStatus.checked = true;
    inputStatus.value = 'ATIVO';
    labelStatus.textContent = 'ATIVO';
    labelStatus.className = 'text-sm font-bold text-emerald-600';
    
    // Move modal to body to avoid transform-breaking fixed positioning
    const modal = document.getElementById('modal-novo-cliente');
    if (modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
    document.body.style.overflow = 'hidden';
    modal.classList.remove('hidden');
}

function abrirEdicaoCliente(dados) {
    const form = document.getElementById('form-cliente');
    form.reset();
    form.removeAttribute('hx-post');
    form.setAttribute('hx-put', '/clientes/' + dados.id);
    htmx.process(form);
    
    const campos = ['cliente', 'cnpj', 'responsavel', 'email', 'telefone', 'fiscal', 'contabil', 'pessoal', 'societario', 'regime', 'nivel', 'excecoes', 'data_entrada', 'email_fiscal', 'email_contabil', 'email_pessoal', 'email_societario', 'email_acesso_sensivel', 'canal_entrega'];
    
    campos.forEach(campo => {
        if(form.elements[campo]) {
            let val = dados[campo];
            if (val === null || val === undefined) {
                if (campo === 'nivel') val = 1;
                else if (campo === 'canal_entrega') val = 'EMAIL';
                else val = '';
            }
            if (campo === 'cnpj') val = formatarCNPJ(val);
            form.elements[campo].value = val;
        }
    });
    
    // Regras de Roteamento
    _regrasRoteamento = {};
    if (dados.regras_roteamento) {
        try { _regrasRoteamento = JSON.parse(dados.regras_roteamento); } catch(e) {}
    }
    renderizarRegrasRoteamento();
    
    // Perfis
    const checkboxes = form.querySelectorAll('input[name="perfis_ativos"]');
    checkboxes.forEach(cb => cb.checked = false);
    if(dados.perfis_ativos) {
        const perfisAtivosArray = dados.perfis_ativos.split(',').map(p => p.trim());
        checkboxes.forEach(cb => {
            if(perfisAtivosArray.includes(cb.value)) {
                cb.checked = true;
            }
        });
    }
    
    // Status toggle
    document.getElementById('campo-status-cliente').classList.remove('hidden');
    const isAtivo = (dados.status || 'ATIVO') === 'ATIVO';
    toggleStatus.checked = isAtivo;
    inputStatus.value = isAtivo ? 'ATIVO' : 'INATIVO';
    labelStatus.textContent = isAtivo ? 'ATIVO' : 'INATIVO';
    labelStatus.className = isAtivo ? 'text-sm font-bold text-emerald-600' : 'text-sm font-bold text-slate-400';
    
    // Portal Key Setup
    document.getElementById('campo-chave-portal').classList.remove('hidden');
    document.getElementById('btn-gerar-chave-portal').setAttribute('data-cliente-id', dados.id);
    const chaveStatus = document.getElementById('portal-chave-status');
    if (dados.chave_portal_gerada_em) {
        const dataGerada = new Date(dados.chave_portal_gerada_em);
        const dataFormatada = dataGerada.toLocaleDateString('pt-BR') + ' às ' + dataGerada.toLocaleTimeString('pt-BR', {hour: '2-digit', minute:'2-digit'});
        chaveStatus.innerHTML = `Chaves ativas processadas em <strong class="text-indigo-900">${dataFormatada}</strong>`;
    } else {
        chaveStatus.textContent = 'Nenhuma chave gerada para este cliente.';
    }

    // Header
    document.getElementById('titulo-modal-cliente').textContent = 'Editar Cliente';
    document.getElementById('subtitulo-modal-cliente').textContent = dados.cliente || 'Atualizar dados';
    document.getElementById('icone-modal-cliente').innerHTML = '<i class="fa-solid fa-pen text-lg"></i>';
    
    // Move modal to body to avoid transform-breaking fixed positioning
    const modal = document.getElementById('modal-novo-cliente');
    if (modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
    document.body.style.overflow = 'hidden';
    modal.classList.remove('hidden');
}

// ========== Regras de Roteamento ==========
let _regrasRoteamento = {};

function prepararFormularioRoteamento() {
    const selObrigacao = document.getElementById('sel-roteamento-obrigacao');
    const inpEmail = document.getElementById('inp-roteamento-email');
    if (selObrigacao && inpEmail && selObrigacao.value.trim() && inpEmail.value.trim()) {
        _regrasRoteamento[selObrigacao.value.trim()] = inpEmail.value.trim();
        selObrigacao.value = '';
        inpEmail.value = '';
        renderizarRegrasRoteamento();
    }
}

function sincronizarRegrasHidden() {
    const hidden = document.getElementById('input-regras-roteamento');
    hidden.value = Object.keys(_regrasRoteamento).length > 0 ? JSON.stringify(_regrasRoteamento) : '';
}

function renderizarRegrasRoteamento() {
    const container = document.getElementById('lista-regras-roteamento');
    container.innerHTML = '';
    const entries = Object.entries(_regrasRoteamento);
    if (entries.length === 0) {
        container.innerHTML = '<p class="text-[11px] text-slate-400 italic">Nenhuma regra de roteamento configurada.</p>';
    } else {
        entries.forEach(([obrigacao, email]) => {
            const row = document.createElement('div');
            row.className = 'flex items-center justify-between bg-white border border-slate-200 rounded-lg px-3 py-2 shadow-sm';
            row.innerHTML = `
                <div class="flex-1 min-w-0">
                    <span class="text-xs font-bold text-content-primary">${obrigacao}</span>
                    <span class="text-[10px] text-slate-400 mx-2">→</span>
                    <span class="text-xs text-indigo-600 font-medium">${email}</span>
                </div>
                <button type="button" onclick="removerRegraRoteamento('${obrigacao.replace(/'/g, "\\'")}')"
                        class="ml-2 w-6 h-6 flex items-center justify-center rounded hover:bg-red-50 text-slate-300 hover:text-red-500 transition-colors flex-shrink-0">
                    <i class="fa-solid fa-xmark text-xs"></i>
                </button>
            `;
            container.appendChild(row);
        });
    }
    sincronizarRegrasHidden();
}

function adicionarRegraRoteamento() {
    const selObrigacao = document.getElementById('sel-roteamento-obrigacao');
    const inpEmail = document.getElementById('inp-roteamento-email');
    const obrigacao = selObrigacao.value.trim();
    const email = inpEmail.value.trim();
    if (!obrigacao) { selObrigacao.focus(); return; }
    if (!email) { inpEmail.focus(); return; }
    _regrasRoteamento[obrigacao] = email;
    selObrigacao.value = '';
    inpEmail.value = '';
    renderizarRegrasRoteamento();
}

function removerRegraRoteamento(obrigacao) {
    delete _regrasRoteamento[obrigacao];
    renderizarRegrasRoteamento();
}

async function gerarChavePortal() {
    const btn = document.getElementById('btn-gerar-chave-portal');
    const clienteId = btn.getAttribute('data-cliente-id');
    if (!clienteId) return;

    const preservar = document.getElementById('preservar-chaves').checked;
    
    // Usar o modal de confirmação padrão do sistema
    const msgConfirmacao = preservar 
        ? 'Deseja gerar chaves apenas para os novos e-mails (que ainda não possuem acesso)?' 
        : 'Deseja realmente gerar NOVAS chaves para todos os e-mails? As chaves atuais serão invalidadas e todos receberão novos acessos.';
        
    const confirmed = await showConfirm(msgConfirmacao, 'Gerar Chaves');
    if (!confirmed) {
        return;
    }

    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner animate-spin"></i> Gerando...';

    try {
        const response = await fetch(`/api/clientes/${clienteId}/gerar-chave-portal?forcar_todos=${!preservar}`, {
            method: 'POST'
        });

        if (!response.ok) {
            throw new Error('Falha ao gerar chave de acesso.');
        }

        const data = await response.json();
        
        if (data.ok) {
            if (data.nenhum_novo) {
                showToast('Aviso', data.message, 'info');
            } else {
                const emails = data.destinatarios && data.destinatarios.length > 0 
                    ? data.destinatarios.join(', ') 
                    : 'nenhum e-mail configurado';
                
                showToast('Chaves Geradas', `Enviadas para: ${emails}`, 'success');
                
                const chaveStatus = document.getElementById('portal-chave-status');
                const agora = new Date();
                const dataFormatada = agora.toLocaleDateString('pt-BR') + ' às ' + agora.toLocaleTimeString('pt-BR', {hour: '2-digit', minute:'2-digit'});
                chaveStatus.innerHTML = `Chaves ativas processadas em <strong class="text-indigo-900">${dataFormatada}</strong>`;
            }
        } else {
            showToast('Erro', data.error || 'Não foi possível gerar a chave.', 'error');
        }
    } catch (err) {
        showToast('Erro', 'Falha ao gerar chaves: ' + err.message, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-key"></i> Gerar e Enviar';
    }
}
