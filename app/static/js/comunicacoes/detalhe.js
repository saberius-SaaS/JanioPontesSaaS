const COMUNICACAO_ID = window.COMUNICACAO_ID || "";
function mostrarNomesArquivos(input) {
    const el = document.getElementById('nomeArquivosSelecionados');
    if (input.files && input.files.length > 0) {
        el.textContent = `${input.files.length} arquivo(s) selecionado(s)`;
    } else {
        el.textContent = '';
    }
}

async function confirmarCiencia() {
    const confirmado = await showConfirm('Deseja registrar formalmente que está ciente de todo o conteúdo desta comunicação?', 'Confirmar Ciência Formal');
    if (!confirmado) return;

    try {
        const resp = await fetch(`/comunicacoes/${COMUNICACAO_ID}/ciente`, {
            method: 'POST'
        });
        const res = await resp.json();
        if (resp.ok && res.success) {
            showToast('Sucesso', 'Ciência confirmada e carimbada com sucesso!', 'success');
            setTimeout(() => window.location.reload(), 400);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao registrar ciência.', 'error');
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao confirmar ciência.', 'error');
    }
}

async function alterarStatus(novoStatus) {
    const acao = novoStatus === 'CONCLUIDO' ? 'concluir' : 'reabrir';
    const confirmado = await showConfirm(`Deseja realmente ${acao} este tópico de comunicação?`, novoStatus === 'CONCLUIDO' ? 'Concluir Tópico' : 'Reabrir Tópico');
    if (!confirmado) return;

    const fd = new FormData();
    fd.append('novo_status', novoStatus);

    try {
        const resp = await fetch(`/comunicacoes/${COMUNICACAO_ID}/status`, {
            method: 'POST',
            body: fd
        });
        const res = await resp.json();
        if (resp.ok && res.success) {
            showToast('Status Atualizado', `Tópico ${acao === 'concluir' ? 'concluído' : 'reaberto'} com sucesso!`, 'success');
            setTimeout(() => window.location.reload(), 400);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao alterar status.', 'error');
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao alterar status.', 'error');
    }
}

async function enviarResposta(e) {
    e.preventDefault();
    const form = document.getElementById('formResposta');
    const btn = document.getElementById('btnEnviarResposta');
    const fd = new FormData(form);

    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner animate-spin"></i> Enviando...';

    try {
        const resp = await fetch(`/comunicacoes/${COMUNICACAO_ID}/responder`, {
            method: 'POST',
            body: fd
        });
        const res = await resp.json();
        if (resp.ok && res.success) {
            showToast('Sucesso', 'Resposta enviada com sucesso!', 'success');
            setTimeout(() => window.location.reload(), 400);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao enviar resposta.', 'error');
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Resposta';
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao enviar resposta.', 'error');
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Resposta';
    }
}

function abrirModalAddParticipante() {
    document.getElementById('modalAddParticipante').classList.remove('hidden');
}

function fecharModalAddParticipante() {
    document.getElementById('modalAddParticipante').classList.add('hidden');
}

async function enviarAddParticipante(e) {
    e.preventDefault();
    const form = document.getElementById('formAddPart');
    const fd = new FormData(form);

    try {
        const resp = await fetch(`/comunicacoes/${COMUNICACAO_ID}/adicionar-participante`, {
            method: 'POST',
            body: fd
        });
        const res = await resp.json();
        if (resp.ok && res.success) {
            showToast('Sucesso', 'Participante adicionado à conversa com sucesso!', 'success');
            setTimeout(() => window.location.reload(), 400);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao adicionar participante.', 'error');
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao adicionar participante.', 'error');
    }
}

async function removerParticipante(usuarioId, nomeUsuario) {
    const confirmado = await showConfirm(`Deseja realmente remover ${nomeUsuario} desta comunicação? O usuário deixará de ter acesso à thread.`, 'Remover Participante');
    if (!confirmado) return;

    const fd = new FormData();
    fd.append('usuario_id', usuarioId);

    try {
        const resp = await fetch(`/comunicacoes/${COMUNICACAO_ID}/remover-participante`, {
            method: 'POST',
            body: fd
        });
        const res = await resp.json();
        if (resp.ok && res.success) {
            showToast('Sucesso', 'Participante removido com sucesso!', 'success');
            setTimeout(() => window.location.reload(), 400);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao remover participante.', 'error');
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao remover participante.', 'error');
    }
}

function filtrarQuadro(tipo, btn) {
    document.querySelectorAll('.btn-filtro-quadro').forEach(b => {
        b.classList.remove('bg-indigo-50', 'text-indigo-700', 'border-indigo-200', 'font-bold');
        b.classList.add('text-slate-500', 'border-transparent', 'font-medium');
    });
    btn.classList.add('bg-indigo-50', 'text-indigo-700', 'border-indigo-200', 'font-bold');
    btn.classList.remove('text-slate-500', 'border-transparent', 'font-medium');

    const itens = document.querySelectorAll('.item-participante-quadro');
    itens.forEach(item => {
        if (tipo === 'todos') {
            item.classList.remove('hidden');
        } else if (tipo === 'nao_lido') {
            item.classList.toggle('hidden', item.dataset.tipo !== 'nao_lido');
        } else if (tipo === 'sem_ciencia') {
            item.classList.toggle('hidden', item.dataset.tipo === 'ciente');
        } else if (tipo === 'ciente') {
            item.classList.toggle('hidden', item.dataset.tipo !== 'ciente');
        }
    });
}
