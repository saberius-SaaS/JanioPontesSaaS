let tarefaAtual = null;
const nivelUsuario = (window.TAREFAS_CONFIG && window.TAREFAS_CONFIG.nivelUsuario) || "";

async function executarBaixaAdmin(tarefaId, btnEl) {
    const confirmado = await showConfirm('Confirma a BAIXA ADMINISTRATIVA desta tarefa?\n\nA tarefa será finalizada sem envio ao cliente.', 'Baixa Administrativa');
    if (!confirmado) return;
    
    btnEl.disabled = true;
    btnEl.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';
    
    try {
        const resp = await fetch('/tarefas/' + tarefaId + '/baixa-admin', { method: 'POST' });
        const data = await resp.json();
        
        if (data.success) {
            const row = document.getElementById('row-' + tarefaId);
            if (row) {
                row.style.transition = 'opacity 0.5s, transform 0.5s';
                row.style.opacity = '0';
                row.style.transform = 'translateX(50px)';
                setTimeout(() => row.remove(), 500);
            }
        } else {
            showToast('Erro', data.message || data.detail || 'Erro ao processar baixa.', 'error');
            btnEl.disabled = false;
            btnEl.innerHTML = '<i class="fa-solid fa-stamp"></i> Baixa';
        }
    } catch (err) {
        showToast('Erro', 'Erro de conexão: ' + err.message, 'error');
        btnEl.disabled = false;
        btnEl.innerHTML = '<i class="fa-solid fa-stamp"></i> Baixa';
    }
}


function abrirModalEditAvulsa(id, cliente, obrigacao, mes_ano, vcto, vcto_legal, depto) {
    document.getElementById('editAvulsaId').value = id;
    document.getElementById('editAvulsaCliente').value = cliente;
    document.getElementById('editAvulsaObrigacao').value = obrigacao;
    document.getElementById('editAvulsaMesAno').value = mes_ano;
    document.getElementById('editAvulsaVcto').value = vcto;
    document.getElementById('editAvulsaVctoLegal').value = vcto_legal;
    document.getElementById('editAvulsaDepto').value = depto;
    
    const m = document.getElementById('modalEditAvulsa');
    const c = document.getElementById('modalEditContent');
    m.classList.remove('hidden');
    setTimeout(() => { m.classList.remove('opacity-0'); c.classList.remove('scale-95'); }, 10);
}
function fecharModalEditAvulsa() {
    const m = document.getElementById('modalEditAvulsa');
    const c = document.getElementById('modalEditContent');
    m.classList.add('opacity-0');
    c.classList.add('scale-95');
    setTimeout(() => m.classList.add('hidden'), 300);
}
async function salvarEditAvulsa(e) {
    e.preventDefault();
    const btn = document.getElementById('btnSaveEditAvulsa');
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';
    
    const id = document.getElementById('editAvulsaId').value;
    const form = new FormData(document.getElementById('formEditAvulsa'));
    
    try {
        const resp = await fetch(`/tarefas/${id}/editar-avulsa`, {
            method: 'POST',
            body: form
        });
        const data = await resp.json();
        if(data.success) {
            showToast('Sucesso', 'Tarefa atualizada com sucesso! A página será recarregada.', 'success');
            window.location.reload();
        } else {
            showToast('Erro', data.message || 'Erro ao atualizar.', 'error');
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-save mr-1"></i> Salvar';
        }
    } catch(err) {
        showToast('Erro', 'Erro de conexão.', 'error');
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-save mr-1"></i> Salvar';
    }
}


function abrirModalJustificativa(idControle) {
    document.getElementById('justIdControle').value = idControle;
    document.getElementById('txtJustificativaAtraso').value = '';
    document.getElementById('fileEvidenciasAtraso').value = '';
    document.getElementById('feedbackJustificativa').className = 'hidden';
    
    const m = document.getElementById('modalJustificativaAtraso');
    const c = document.getElementById('modalJustContent');
    m.classList.remove('hidden');
    setTimeout(() => {
        m.classList.remove('opacity-0');
        c.classList.remove('scale-95');
    }, 10);
}

function fecharModalJustificativa() {
    const m = document.getElementById('modalJustificativaAtraso');
    const c = document.getElementById('modalJustContent');
    m.classList.add('opacity-0');
    c.classList.add('scale-95');
    setTimeout(() => m.classList.add('hidden'), 300);
}

async function pularJustificativa() {
    const confirmado = await showConfirm("Atenção: Se você não enviar a justificativa com as provas agora, a tarefa poderá ser penalizada financeiramente. Deseja fechar mesmo assim?", "Atenção");
    if (confirmado) {
        fecharModalJustificativa();
    }
}

async function enviarJustificativaAtraso() {
    const idControle = document.getElementById('justIdControle').value;
    const texto = document.getElementById('txtJustificativaAtraso').value.trim();
    const files = document.getElementById('fileEvidenciasAtraso').files;
    const feedback = document.getElementById('feedbackJustificativa');
    const btn = document.getElementById('btnEnviarJustificativa');
    
    if (!texto) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
        feedback.innerHTML = 'Por favor, descreva o motivo do atraso.';
        return;
    }
    
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Enviando...';
    feedback.className = 'hidden';
    
    const formData = new FormData();
    formData.append('id_controle_tarefa', idControle);
    formData.append('justificativa_texto', texto);
    
    for (let i = 0; i < files.length; i++) {
        formData.append('arquivos', files[i]);
    }
    
    try {
        const res = await fetch('/justificativas', {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        
        if (data.success) {
            feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-emerald-50 border border-emerald-200 text-emerald-700 block';
            feedback.innerHTML = 'Justificativa enviada com sucesso!';
            setTimeout(() => {
                fecharModalJustificativa();
            }, 1500);
        } else {
            feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
            feedback.innerHTML = data.message || 'Erro ao enviar.';
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Justificativa';
        }
    } catch (err) {
        console.error(err);
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
        feedback.innerHTML = 'Erro de conexão: ' + err.message;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Justificativa';
    }
}

function abrirModal(id, cliente, obrigacao, vencimento, acao, depto, mesAno, revisaoFlag, notasValidacao, exigeComprovanteFlag) {
    tarefaAtual = { id, cliente, obrigacao, vencimento, acao: acao.toUpperCase(), depto, mesAno, revisaoFlag, notasValidacao, exigeComprovanteFlag };
    
    document.getElementById('modalCliente').textContent = cliente;
    document.getElementById('modalObrigacao').textContent = obrigacao;
    document.getElementById('modalCompetencia').textContent = 'Competência: ' + mesAno + ' | ' + depto;
    document.getElementById('modalVcto').textContent = '📅 Vcto: ' + vencimento;
    document.getElementById('modalVcto').className = 'text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded border bg-slate-100 text-slate-600 border-slate-200';
    
    // Ação badge
    const badge = document.getElementById('modalAcaoBadge');
    let acaoLabel = acao.toUpperCase();
    let acaoClass = 'bg-slate-100 text-slate-600 border-slate-200';
    
    if (acaoLabel.indexOf('ENVIAR') > -1) {
        acaoClass = 'bg-emerald-50 text-emerald-700 border-emerald-200';
        acaoLabel = 'AÇÃO: ENVIAR PARA CLIENTE';
    } else if (acaoLabel.indexOf('COMUNICAR') > -1) {
        acaoClass = 'bg-indigo-600 text-white border-indigo-500';
        acaoLabel = 'AÇÃO: COMUNICAR AO CLIENTE';
    } else if (acaoLabel.indexOf('ARQUIVAR') > -1) {
        acaoClass = 'bg-slate-200 text-slate-700 border-slate-300';
        acaoLabel = 'AÇÃO: ARQUIVAMENTO INTERNO';
    } else if (acaoLabel.indexOf('AUDITAR') > -1) {
        acaoClass = 'bg-amber-50 text-amber-700 border-amber-200';
        acaoLabel = 'AÇÃO: AUDITAR';
    }
    badge.className = 'text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded border ' + acaoClass;
    badge.textContent = acaoLabel;
    
    // Mostrar/ocultar campos conforme ação
    const areaJust = document.getElementById('areaJustificativa');
    const areaCom = document.getElementById('areaComunicar');
    const areaUp = document.getElementById('areaUpload');
    
    // ENVIAR → arquivo opcional (exige justificativa se não enviar)
    // AUDITAR → arquivo obrigatório
    // COMUNICAR → campo de mensagem
    // ARQUIVAR → justificativa simples (nota) e comprovante se exigido
    areaJust.classList.add('hidden');
    areaCom.classList.add('hidden');
    areaUp.classList.add('hidden');
    
    if (acaoLabel.indexOf('ENVIAR') > -1) {
        areaUp.classList.remove('hidden');
        areaJust.classList.remove('hidden');
        document.querySelector('#areaUpload label').innerHTML = '<i class="fa-solid fa-cloud-arrow-up mr-1 text-indigo-500"></i> Anexar Documento(s)';
    } else if (acaoLabel.indexOf('AUDITAR') > -1) {
        areaUp.classList.remove('hidden');
        document.querySelector('#areaUpload label').innerHTML = '<i class="fa-solid fa-cloud-arrow-up mr-1 text-indigo-500"></i> Anexar Documento(s)';
    } else if (acaoLabel.indexOf('COMUNICAR') > -1) {
        areaCom.classList.remove('hidden');
        areaJust.classList.remove('hidden');
    } else if (acaoLabel.indexOf('ARQUIVAR') > -1) {
        areaJust.classList.remove('hidden');
        document.querySelector('#areaJustificativa label').innerHTML = '<i class="fa-solid fa-sticky-note mr-1 text-slate-500"></i> Anotação de Registro (opcional)';
        if (exigeComprovanteFlag === 'S') {
            areaUp.classList.remove('hidden');
            document.querySelector('#areaUpload label').innerHTML = '<i class="fa-solid fa-paperclip mr-1 text-amber-600"></i> Anexar Comprovante/Recibo Interno (Obrigatório)';
        }
    }
    
    // Regra de Revisão: Se estiver sujeita à revisão e usuário não for ADMIN
    if (tarefaAtual.revisaoFlag === 'S' && nivelUsuario !== 'ADMIN' && nivelUsuario !== 'MASTER') {
        areaUp.classList.remove('hidden');
        document.querySelector('#areaUpload label').innerHTML = '<i class="fa-solid fa-cloud-arrow-up mr-1 text-indigo-500"></i> Anexar Documento (Obrigatório p/ Revisão)';
    }

    // Regra de Validação Dupla para competência futura
    const areaValidacao = document.getElementById('areaValidacaoDupla');
    const chkValidacao = document.getElementById('chkValidacaoDupla');
    areaValidacao.classList.add('hidden');
    chkValidacao.checked = false;

    if (mesAno) {
        const parts = mesAno.split('/');
        if (parts.length === 2) {
            const taskMonth = parseInt(parts[0], 10);
            const taskYear = parseInt(parts[1], 10);
            const hoje = new Date();
            const currMonth = hoje.getMonth() + 1;
            const currYear = hoje.getFullYear();
            
            if (taskYear > currYear || (taskYear === currYear && taskMonth > currMonth)) {
                areaValidacao.classList.remove('hidden');
            }
        }
    }
    
    // Ajustar botão
    const btn = document.getElementById('btnFinalizar');
    if (acaoLabel.indexOf('COMUNICAR') > -1) {
        btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Comunicado';
    } else if (acaoLabel.indexOf('ARQUIVAR') > -1) {
        btn.innerHTML = '<i class="fa-solid fa-box-archive"></i> Arquivar Tarefa';
    } else {
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Confirmar Fechamento';
    }
    
    // Reset
    document.getElementById('fileInput').value = '';
    document.getElementById('txtJustificativa').value = '';
    document.getElementById('txtComunicar').value = '';
    document.getElementById('modalFeedback').className = 'hidden';
    btn.disabled = false;

    // Notas de validação (se tarefa rejeitada voltou com notas)
    const areaNotas = document.getElementById('areaNotasRevisao');
    const notasDiv = document.getElementById('notasRevisaoConteudo');
    if (tarefaAtual.notasValidacao) {
        notasDiv.innerHTML = tarefaAtual.notasValidacao;
        areaNotas.classList.remove('hidden');
    } else {
        areaNotas.classList.add('hidden');
        notasDiv.innerHTML = '';
    }
    
    // Abrir com animação
    const modal = document.getElementById('modalTarefa');
    const content = document.getElementById('modalContent');
    modal.classList.remove('hidden');
    setTimeout(() => {
        modal.classList.remove('opacity-0');
        content.classList.remove('scale-95');
    }, 10);
}

function fecharModal() {
    const modal = document.getElementById('modalTarefa');
    const content = document.getElementById('modalContent');
    modal.classList.add('opacity-0');
    content.classList.add('scale-95');
    setTimeout(() => modal.classList.add('hidden'), 300);
    tarefaAtual = null;
}

async function executarFinalizacao() {
    if (!tarefaAtual) return;
    
    const btn = document.getElementById('btnFinalizar');
    const feedback = document.getElementById('modalFeedback');
    
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Processando...';
    feedback.className = 'hidden';
    
    const formData = new FormData();
    formData.append('justificativa', document.getElementById('txtJustificativa').value);
    formData.append('mensagem_comunicar', document.getElementById('txtComunicar').value);
    
    const files = document.getElementById('fileInput').files;
    for (let i = 0; i < files.length; i++) {
        formData.append('arquivos', files[i]);
    }
    
    // Validação básica cliente-side
    const ehEnviar = tarefaAtual.acao.indexOf('ENVIAR') > -1;
    const ehAuditar = tarefaAtual.acao.indexOf('AUDITAR') > -1;
    const ehRevisao = (tarefaAtual.revisaoFlag === 'S' && nivelUsuario !== 'ADMIN' && nivelUsuario !== 'MASTER');
    
    const areaValidacao = document.getElementById('areaValidacaoDupla');
    const chkValidacao = document.getElementById('chkValidacaoDupla');
    if (!areaValidacao.classList.contains('hidden') && !chkValidacao.checked) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
        feedback.innerHTML = '<i class="fa-solid fa-triangle-exclamation mr-2"></i> Confirme a caixa de validação dupla para competências futuras.';
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Confirmar Fechamento';
        return;
    }

    if ((ehAuditar || ehRevisao) && files.length === 0) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-amber-50 border border-amber-200 text-amber-700 block';
        feedback.innerHTML = '<i class="fa-solid fa-triangle-exclamation mr-2"></i> Você precisa anexar um arquivo/comprovante obrigatório.';
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Confirmar Fechamento';
        return;
    }
    
    if (ehEnviar && files.length === 0 && !formData.get('justificativa')) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
        feedback.innerHTML = '<i class="fa-solid fa-triangle-exclamation mr-2"></i> Anexe um arquivo OU informe uma justificativa.';
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Confirmar Fechamento';
        return;
    }
    
    const ehComunicar = tarefaAtual.acao.indexOf('COMUNICAR') > -1;
    if (ehComunicar && !formData.get('mensagem_comunicar') && !formData.get('justificativa')) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600 block';
        feedback.innerHTML = '<i class="fa-solid fa-triangle-exclamation mr-2"></i> Preencha a mensagem ao cliente OU uma justificativa para finalizar sem envio.';
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Enviar Comunicado';
        return;
    }
    
    try {
        const resp = await fetch('/tarefas/' + tarefaAtual.id + '/finalizar', {
            method: 'POST',
            body: formData
        });
        
        const data = await resp.json();
        
        if (data.success) {
            feedback.className = 'rounded-lg p-4 text-sm font-medium text-center bg-emerald-50 border border-emerald-200 text-emerald-700';
            
            let msg = '<i class="fa-solid fa-check-circle mr-2"></i>' + data.message;
            msg += '<br><span class="text-[10px] text-emerald-500 uppercase tracking-wider">Protocolo: ' + data.protocolo + '</span>';
            if (data.email_destino && data.email_destino !== 'N/A') {
                msg += '<br><span class="text-[10px] text-emerald-500">Email → ' + data.email_destino + '</span>';
            }
            feedback.innerHTML = msg;
            
            // Remover a linha da tabela
            const row = document.getElementById('row-' + tarefaAtual.id);
            if (row) {
                row.style.transition = 'opacity 0.5s, transform 0.5s';
                row.style.opacity = '0';
                row.style.transform = 'translateX(50px)';
                setTimeout(() => row.remove(), 500);
            }
            
            // Fechar modal de resolução e, após animação concluir, abrir justificativa se atrasada
            const idControleAtraso = data.atraso ? data.id_controle : null;
            setTimeout(() => {
                fecharModal();
                if (idControleAtraso) {
                    // Aguarda os 300ms da animação de fechar antes de abrir o próximo modal
                    setTimeout(() => abrirModalJustificativa(idControleAtraso), 350);
                }
            }, 2500);
        } else {
            feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600';
            feedback.innerHTML = '<i class="fa-solid fa-exclamation-circle mr-2"></i>' + (data.message || 'Erro ao processar.');
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-check"></i> Tentar Novamente';
        }
    } catch (err) {
        feedback.className = 'rounded-lg p-3 text-sm font-medium text-center bg-red-50 border border-red-200 text-red-600';
        feedback.innerHTML = '<i class="fa-solid fa-exclamation-circle mr-2"></i> Erro de conexão: ' + err.message;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Tentar Novamente';
    }
}

let timerBusca = null;
function buscarTarefasBackEnd(termo) {
    if (timerBusca) clearTimeout(timerBusca);
    timerBusca = setTimeout(() => {
        const url = termo.trim() !== '' ? `/tarefas/pesquisa?q=${encodeURIComponent(termo)}` : '/tarefas/pesquisa';
        const tabela = document.getElementById('tabelaTarefas');
        
        tabela.style.opacity = '0.5';
        
        fetch(url)
            .then(res => res.text())
            .then(html => {
                tabela.innerHTML = html;
                tabela.style.opacity = '1';
                
                const spanCount = document.getElementById('contadorTarefas');
                if (spanCount) {
                    const foundCount = tabela.querySelectorAll('.task-card').length;
                    if (foundCount >= 100) {
                        spanCount.innerHTML = `100+ registros`;
                    } else {
                        spanCount.innerHTML = `${foundCount} registros`;
                    }
                }
            })
            .catch(err => {
                console.error('Erro na busca', err);
                tabela.style.opacity = '1';
            });
    }, 400);
}

// Fechar modal ativo com ESC
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        const mJust = document.getElementById('modalJustificativaAtraso');
        if (mJust && !mJust.classList.contains('hidden')) {
            pularJustificativa();
        } else {
            fecharModal();
        }
    }
});

// Prevenção de duplo clique no formulário de tarefa avulsa
document.getElementById('formAvulsa')?.addEventListener('submit', function() {
    const btn = document.getElementById('btnSalvarAvulsa');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-2"></i> Criando...';
        btn.classList.add('opacity-75', 'cursor-not-allowed');
    }
});

// Feedback via Toast de sucesso ou erro ao criar tarefa avulsa
window.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    if (params.get('sucesso') === '1') {
        showToast('Sucesso', 'Tarefa avulsa criada com sucesso!', 'success');
        window.history.replaceState({}, document.title, window.location.pathname);
    } else if (params.get('erro')) {
        showToast('Erro ao Criar Tarefa', 'Não foi possível cadastrar a tarefa avulsa. Verifique se os dados estão corretos ou tente novamente.', 'error');
        window.history.replaceState({}, document.title, window.location.pathname);
    }
});
