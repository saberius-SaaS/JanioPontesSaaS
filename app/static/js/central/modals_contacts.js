/**
 * Central de Atendimento — Modal e Gestão Unificada de Contatos (modals_contacts.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    Object.assign(CA.modals, {
        async openContactsModal(prefillData = null) {
            const modalContacts = document.getElementById('modal-contacts');
            const ctIdInput = document.getElementById('ct-id-input');
            const ctNomeInput = document.getElementById('ct-nome-input');
            const ctTelefoneInput = document.getElementById('ct-telefone-input');
            const ctCargoInput = document.getElementById('ct-cargo-input');
            const ctEmailInput = document.getElementById('ct-email-input');
            const ctTipoInput = document.getElementById('ct-tipo-input');
            const ctClienteIdInput = document.getElementById('ct-cliente-id-input');
            const ctObsInput = document.getElementById('ct-obs-input');
            const btnCancelCtEdit = document.getElementById('btn-cancel-ct-edit');

            if (modalContacts) {
                modalContacts.classList.remove('hidden');
                modalContacts.classList.add('flex');
            }
            await this.populateClientsDropdown();
            await this.loadContacts();

            if (prefillData) {
                if (prefillData.id) {
                    if (ctIdInput) ctIdInput.value = prefillData.id;
                    if (ctNomeInput) ctNomeInput.value = prefillData.nome || '';
                    if (ctTelefoneInput) ctTelefoneInput.value = prefillData.telefone || '';
                    if (ctCargoInput) ctCargoInput.value = prefillData.cargo_funcao || '';
                    if (ctEmailInput) ctEmailInput.value = prefillData.email || '';
                    if (ctTipoInput) ctTipoInput.value = prefillData.tipo || 'CLIENTE_VINCULADO';
                    if (ctClienteIdInput) ctClienteIdInput.value = prefillData.cliente_id || '';
                    if (ctObsInput) ctObsInput.value = prefillData.observacoes || '';
                    if (btnCancelCtEdit) btnCancelCtEdit.classList.remove('hidden');
                } else {
                    this.resetContactForm();
                    if (prefillData.nome && ctNomeInput) ctNomeInput.value = prefillData.nome;
                    if (prefillData.telefone && ctTelefoneInput) ctTelefoneInput.value = prefillData.telefone;
                }
            } else {
                this.resetContactForm();
            }
        },

        async populateClientsDropdown() {
            const ctClienteIdInput = document.getElementById('ct-cliente-id-input');
            if (!ctClienteIdInput) return;
            try {
                const data = await CA.api.fetchClientsList();
                const clients = data.clientes_disponiveis || [];
                let html = '<option value="">-- Sem Vínculo (Avulso) --</option>';
                clients.forEach(c => {
                    html += `<option value="${c.id}">${CA.escapeHtml(c.nome)}</option>`;
                });
                ctClienteIdInput.innerHTML = html;
            } catch (err) {
                console.error('Erro ao listar clientes para select:', err);
            }
        },

        async loadContacts() {
            try {
                const data = await CA.api.fetchContacts();
                if (data.status === 'success') {
                    CA.state.contacts = data.contatos || [];
                    this.renderContactsModalList();
                }
            } catch (err) {
                console.error('Erro ao carregar contatos:', err);
            }
        },

        renderContactsModalList() {
            const modalContactsList = document.getElementById('modal-contacts-list');
            const modalContacts = document.getElementById('modal-contacts');
            if (!modalContactsList) return;

            let filtered = CA.state.contacts || [];

            if (CA.state.contactsFilterTipo && CA.state.contactsFilterTipo !== 'TODOS') {
                filtered = filtered.filter(c => c.tipo === CA.state.contactsFilterTipo);
            }

            if (CA.state.contactsSearchQuery) {
                const q = CA.state.contactsSearchQuery;
                filtered = filtered.filter(c => 
                    (c.nome && c.nome.toLowerCase().includes(q)) ||
                    (c.telefone && c.telefone.toLowerCase().includes(q)) ||
                    (c.cargo_funcao && c.cargo_funcao.toLowerCase().includes(q)) ||
                    (c.cliente_nome && c.cliente_nome.toLowerCase().includes(q))
                );
            }

            if (filtered.length === 0) {
                modalContactsList.innerHTML = '<div class="text-xs text-slate-500 italic p-3 text-center">Nenhum contato encontrado neste filtro.</div>';
                return;
            }

            let html = '';
            filtered.forEach(ct => {
                const tipoLabels = {
                    'CLIENTE_VINCULADO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-emerald-100 text-emerald-800 border border-emerald-200">👤 Cliente</span>',
                    'FORNECEDOR': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-indigo-100 text-indigo-800 border border-indigo-200">🏭 Fornecedor</span>',
                    'PARCEIRO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-sky-100 text-sky-800 border border-sky-200">🤝 Parceiro</span>',
                    'ORGAO_PUBLICO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-amber-100 text-amber-800 border border-amber-200">🏛️ Órgão Público</span>',
                    'PROSPECT': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-purple-100 text-purple-800 border border-purple-200">🎯 Prospect</span>',
                    'OUTROS': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-slate-100 text-slate-700 border border-slate-200">📌 Outros</span>'
                };

                const vinculationText = ct.cliente_nome ? `<span class="text-[10px] text-slate-500 font-medium">Vinculado a: <strong>${CA.escapeHtml(ct.cliente_nome)}</strong></span>` : '<span class="text-[10px] text-slate-400 italic">Contato Avulso</span>';

                html += `
                    <div class="bg-white p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-3 shadow-2xs">
                        <div class="min-w-0 flex-1">
                            <div class="flex items-center gap-2">
                                <h4 class="font-bold text-xs text-slate-800">${CA.escapeHtml(ct.nome)}</h4>
                                ${tipoLabels[ct.tipo] || tipoLabels['OUTROS']}
                                ${ct.cargo_funcao ? `<span class="text-[10px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded border border-slate-200">${CA.escapeHtml(ct.cargo_funcao)}</span>` : ''}
                            </div>
                            <div class="flex items-center gap-3 mt-1">
                                <span class="text-[11px] font-mono font-semibold text-indigo-600">${CA.escapeHtml(ct.telefone)}</span>
                                ${vinculationText}
                            </div>
                        </div>
                        <div class="flex items-center space-x-1 shrink-0">
                            <button data-ct-id="${ct.id}" class="btn-start-chat-from-ct px-2 py-1 bg-emerald-100 hover:bg-emerald-200 text-emerald-800 text-[10px] font-bold rounded-lg transition" title="Iniciar Conversa">💬 Conversar</button>
                            <button data-ct-id="${ct.id}" class="btn-edit-ct p-1.5 text-slate-400 hover:text-indigo-600 transition" title="Editar Contato">✏️</button>
                            <button data-ct-id="${ct.id}" class="btn-delete-ct p-1.5 text-slate-400 hover:text-red-600 transition" title="Excluir Contato">🗑️</button>
                        </div>
                    </div>
                `;
            });

            modalContactsList.innerHTML = html;

            modalContactsList.querySelectorAll('.btn-start-chat-from-ct').forEach(btn => {
                btn.addEventListener('click', () => {
                    const id = btn.getAttribute('data-ct-id');
                    const ct = CA.state.contacts.find(c => c.id === id);
                    if (ct) {
                        if (modalContacts) {
                            modalContacts.classList.add('hidden');
                            modalContacts.classList.remove('flex');
                        }
                        this.openStartChatModal(ct.id, ct.telefone, ct.nome);
                    }
                });
            });

            modalContactsList.querySelectorAll('.btn-edit-ct').forEach(btn => {
                btn.addEventListener('click', () => {
                    const id = btn.getAttribute('data-ct-id');
                    const ct = CA.state.contacts.find(c => c.id === id);
                    if (ct) this.openContactsModal(ct);
                });
            });

            modalContactsList.querySelectorAll('.btn-delete-ct').forEach(btn => {
                btn.addEventListener('click', async () => {
                    const id = btn.getAttribute('data-ct-id');
                    if (id) await this.handleDeleteContact(id);
                });
            });
        },

        async handleSaveContact(e) {
            if (e) e.preventDefault();
            const ctIdInput = document.getElementById('ct-id-input');
            const ctNomeInput = document.getElementById('ct-nome-input');
            const ctTelefoneInput = document.getElementById('ct-telefone-input');
            const ctCargoInput = document.getElementById('ct-cargo-input');
            const ctEmailInput = document.getElementById('ct-email-input');
            const ctTipoInput = document.getElementById('ct-tipo-input');
            const ctClienteIdInput = document.getElementById('ct-cliente-id-input');
            const ctObsInput = document.getElementById('ct-obs-input');

            const id = ctIdInput ? ctIdInput.value : null;
            const payload = {
                nome: ctNomeInput ? ctNomeInput.value : '',
                telefone: ctTelefoneInput ? ctTelefoneInput.value : '',
                cargo_funcao: ctCargoInput ? ctCargoInput.value : '',
                email: ctEmailInput ? ctEmailInput.value : '',
                tipo: ctTipoInput ? ctTipoInput.value : 'CLIENTE_VINCULADO',
                cliente_id: ctClienteIdInput ? ctClienteIdInput.value : '',
                observacoes: ctObsInput ? ctObsInput.value : ''
            };

            try {
                const data = await CA.api.saveContact(payload, id);
                if (data.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Contato Salvo', 'As informações do contato foram atualizadas.', 'success');
                    }
                    this.resetContactForm();
                    await this.loadContacts();
                    if (CA.state.activeConversation && CA.chat) {
                        CA.chat.loadClientRaioX(CA.state.activeConversation.client_phone);
                    }
                    if (CA.conversations && typeof CA.conversations.loadConversations === 'function') {
                        CA.conversations.loadConversations(true);
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao salvar', data.detail || 'Falha ao salvar contato', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao salvar contato:', err);
            }
        },

        async handleDeleteContact(id) {
            try {
                const data = await CA.api.deleteContact(id);
                if (data.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Contato Excluído', 'O contato foi removido do sistema.', 'info');
                    }
                    await this.loadContacts();
                    if (CA.state.activeConversation && CA.chat) {
                        CA.chat.loadClientRaioX(CA.state.activeConversation.client_phone);
                    }
                    if (CA.conversations && typeof CA.conversations.loadConversations === 'function') {
                        CA.conversations.loadConversations(true);
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao excluir', data.detail || 'Falha ao excluir contato.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao deletar contato:', err);
            }
        },

        resetContactForm() {
            const ctIdInput = document.getElementById('ct-id-input');
            const ctNomeInput = document.getElementById('ct-nome-input');
            const ctTelefoneInput = document.getElementById('ct-telefone-input');
            const ctCargoInput = document.getElementById('ct-cargo-input');
            const ctEmailInput = document.getElementById('ct-email-input');
            const ctTipoInput = document.getElementById('ct-tipo-input');
            const ctClienteIdInput = document.getElementById('ct-cliente-id-input');
            const ctObsInput = document.getElementById('ct-obs-input');
            const btnCancelCtEdit = document.getElementById('btn-cancel-ct-edit');

            if (ctIdInput) ctIdInput.value = '';
            if (ctNomeInput) ctNomeInput.value = '';
            if (ctTelefoneInput) ctTelefoneInput.value = '';
            if (ctCargoInput) ctCargoInput.value = '';
            if (ctEmailInput) ctEmailInput.value = '';
            if (ctTipoInput) ctTipoInput.value = 'CLIENTE_VINCULADO';
            if (ctClienteIdInput) ctClienteIdInput.value = '';
            if (ctObsInput) ctObsInput.value = '';
            if (btnCancelCtEdit) btnCancelCtEdit.classList.add('hidden');
        },

        async handleImportChatwootContacts() {
            const btnImport = document.getElementById('btn-import-chatwoot');
            if (btnImport) {
                btnImport.disabled = true;
                btnImport.innerHTML = '<span>⏳</span> Importando...';
            }

            try {
                const data = await CA.api.importChatwootContacts();
                if (data.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Importação Chatwoot', data.message, 'success');
                    }
                    await this.loadContacts();
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro na Importação', data.detail || 'Falha ao importar contatos.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao importar contatos do Chatwoot:', err);
            } finally {
                if (btnImport) {
                    btnImport.disabled = false;
                    btnImport.innerHTML = '<span>📥</span> Importar do Chatwoot';
                }
            }
        }
    });

})(window.CentralAtendimento);
