function abrirModalNovaComunicacao() {
    document.getElementById('modal-nova-comunicacao').classList.remove('hidden');
}

function fecharModalNovaComunicacao() {
    document.getElementById('modal-nova-comunicacao').classList.add('hidden');
}

async function enviarNovaComunicacao(e) {
    e.preventDefault();
    const form = document.getElementById('formNovaComunicacao');
    const btn = document.getElementById('btnSalvarComunicacao');
    
    // Validar se selecionou pelo menos um destinatário
    const dests = form.querySelectorAll('input[name="destinatarios_ids"]:checked');
    if (dests.length === 0) {
        showToast('Atenção', 'Por favor, selecione ao menos um destinatário principal.', 'warning');
        return;
    }

    const formData = new FormData(form);
    
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner animate-spin"></i> Enviando...';

    try {
        const resp = await fetch('/comunicacoes', {
            method: 'POST',
            body: formData
        });
        const res = await resp.json();

        if (resp.ok && res.success) {
            showToast('Sucesso', 'Comunicação criada com sucesso!', 'success');
            setTimeout(() => {
                window.location.href = `/comunicacoes/${res.id}`;
            }, 300);
        } else {
            showToast('Erro', res.detail || res.message || 'Erro ao criar comunicação.', 'error');
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Iniciar Comunicação';
        }
    } catch (err) {
        console.error(err);
        showToast('Erro de Conexão', 'Falha ao salvar comunicação.', 'error');
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Iniciar Comunicação';
    }
}
