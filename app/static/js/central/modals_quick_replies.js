/**
 * Central de Atendimento — Modal e Gestão de Respostas Rápidas (modals_quick_replies.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    Object.assign(CA.modals, {
        async loadQuickReplies() {
            try {
                const data = await CA.api.fetchQuickReplies();
                if (data.status === 'success') {
                    CA.state.quickReplies = data.respostas || [];
                    this.renderQuickRepliesPopover();
                }
            } catch (err) {
                console.error('Erro ao carregar respostas rápidas:', err);
            }
        },

        renderQuickRepliesPopover() {
            const quickItemsContainer = document.getElementById('quick-replies-items-container');
            const quickDropdown = document.getElementById('quick-replies-dropdown');
            const messageInput = document.getElementById('chat-message-input');
            if (!quickItemsContainer) return;

            if (CA.state.quickReplies.length === 0) {
                quickItemsContainer.innerHTML = '<div class="px-2 py-1 text-[11px] text-slate-400 italic">Nenhum atalho cadastrado.</div>';
                return;
            }

            let html = '';
            CA.state.quickReplies.forEach(qr => {
                html += `
                    <button 
                        data-content="${CA.escapeAttr(qr.conteudo)}"
                        class="btn-insert-qr w-full text-left px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100 rounded-lg transition flex items-center justify-between group"
                    >
                        <span class="font-bold text-indigo-600 group-hover:text-indigo-700">${CA.escapeHtml(qr.atalho)}</span>
                        <span class="text-[10px] text-slate-400 truncate max-w-[120px] font-medium">${CA.escapeHtml(qr.titulo)}</span>
                    </button>
                `;
            });

            quickItemsContainer.innerHTML = html;

            quickItemsContainer.querySelectorAll('.btn-insert-qr').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const text = e.currentTarget.getAttribute('data-content');
                    if (text && messageInput) {
                        messageInput.value = text;
                        if (quickDropdown) quickDropdown.classList.add('hidden');
                        messageInput.focus();
                    }
                });
            });
        },

        renderQuickRepliesModal() {
            const modalQuickList = document.getElementById('modal-quick-replies-list');
            const qrIdInput = document.getElementById('qr-id-input');
            const qrAtalhoInput = document.getElementById('qr-atalho-input');
            const qrTituloInput = document.getElementById('qr-titulo-input');
            const qrConteudoInput = document.getElementById('qr-conteudo-input');
            const btnCancelQrEdit = document.getElementById('btn-cancel-qr-edit');
            if (!modalQuickList) return;

            if (CA.state.quickReplies.length === 0) {
                modalQuickList.innerHTML = '<div class="text-xs text-slate-500 italic">Nenhuma resposta rápida cadastrada ainda.</div>';
                return;
            }

            let html = '';
            CA.state.quickReplies.forEach(qr => {
                html += `
                    <div class="bg-slate-50 p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-2 shadow-2xs">
                        <div class="min-w-0 flex-1">
                            <div class="flex items-center gap-2">
                                <span class="font-bold text-xs text-indigo-600">${CA.escapeHtml(qr.atalho)}</span>
                                <span class="text-xs text-slate-800 font-bold">${CA.escapeHtml(qr.titulo)}</span>
                            </div>
                            <p class="text-[11px] text-slate-500 truncate mt-0.5">${CA.escapeHtml(qr.conteudo)}</p>
                        </div>
                        <div class="flex items-center space-x-1 shrink-0">
                            <button data-id="${qr.id}" class="btn-edit-qr p-1 text-slate-400 hover:text-slate-700 transition" title="Editar">✏️</button>
                            <button data-id="${qr.id}" class="btn-delete-qr p-1 text-slate-400 hover:text-red-500 transition" title="Excluir">🗑️</button>
                        </div>
                    </div>
                `;
            });

            modalQuickList.innerHTML = html;

            modalQuickList.querySelectorAll('.btn-edit-qr').forEach(btn => {
                btn.addEventListener('click', () => {
                    const id = btn.getAttribute('data-id');
                    const qr = CA.state.quickReplies.find(q => q.id === id);
                    if (qr && qrIdInput && qrAtalhoInput && qrTituloInput && qrConteudoInput) {
                        qrIdInput.value = qr.id;
                        qrAtalhoInput.value = qr.atalho;
                        qrTituloInput.value = qr.titulo;
                        qrConteudoInput.value = qr.conteudo;
                        if (btnCancelQrEdit) btnCancelQrEdit.classList.remove('hidden');
                    }
                });
            });

            modalQuickList.querySelectorAll('.btn-delete-qr').forEach(btn => {
                btn.addEventListener('click', async () => {
                    const id = btn.getAttribute('data-id');
                    if (confirm('Deseja excluir esta resposta rápida?')) {
                        await CA.api.deleteQuickReply(id);
                        await this.loadQuickReplies();
                        this.renderQuickRepliesModal();
                    }
                });
            });
        },

        async handleSaveQuickReply(e) {
            if (e) e.preventDefault();
            const qrIdInput = document.getElementById('qr-id-input');
            const qrAtalhoInput = document.getElementById('qr-atalho-input');
            const qrTituloInput = document.getElementById('qr-titulo-input');
            const qrConteudoInput = document.getElementById('qr-conteudo-input');
            if (!qrAtalhoInput || !qrTituloInput || !qrConteudoInput) return;

            const id = qrIdInput ? qrIdInput.value : null;
            const payload = {
                atalho: qrAtalhoInput.value,
                titulo: qrTituloInput.value,
                conteudo: qrConteudoInput.value
            };

            try {
                const data = await CA.api.saveQuickReply(payload, id);
                if (data.status === 'success') {
                    this.resetQuickReplyForm();
                    await this.loadQuickReplies();
                    this.renderQuickRepliesModal();
                }
            } catch (err) {
                console.error('Erro ao salvar resposta rápida:', err);
            }
        },

        resetQuickReplyForm() {
            const qrIdInput = document.getElementById('qr-id-input');
            const qrAtalhoInput = document.getElementById('qr-atalho-input');
            const qrTituloInput = document.getElementById('qr-titulo-input');
            const qrConteudoInput = document.getElementById('qr-conteudo-input');
            const btnCancelQrEdit = document.getElementById('btn-cancel-qr-edit');

            if (qrIdInput) qrIdInput.value = '';
            if (qrAtalhoInput) qrAtalhoInput.value = '';
            if (qrTituloInput) qrTituloInput.value = '';
            if (qrConteudoInput) qrConteudoInput.value = '';
            if (btnCancelQrEdit) btnCancelQrEdit.classList.add('hidden');
        }
    });

})(window.CentralAtendimento);
