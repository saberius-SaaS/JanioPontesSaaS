/**
 * Central de Atendimento — Módulo de Modais e Diálogos (modals.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.modals = {
        // ==========================================
        // RESPOSTAS RÁPIDAS
        // ==========================================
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
        },

        // ==========================================
        // TEMPLATES META WHATSAPP
        // ==========================================
        async openMetaTemplatesModal() {
            const modalMetaTemplates = document.getElementById('modal-meta-templates');
            const clientNameEl = document.getElementById('modal-template-client-name');
            const clientPhoneEl = document.getElementById('modal-template-client-phone');
            const templateSelect = document.getElementById('modal-template-select');
            const param1Input = document.getElementById('modal-template-param1');
            const previewEl = document.getElementById('modal-template-preview');
            const btnConfirmSend = document.getElementById('btn-confirm-send-template');
            const btnCancelModal = document.getElementById('btn-cancel-template-modal');

            const conv = CA.state.activeConversation || {};
            const rawClientName = conv.client_name || (conv.meta && conv.meta.sender && conv.meta.sender.name) || 'Cliente';
            const rawClientPhone = conv.client_phone || (conv.meta && conv.meta.sender && conv.meta.sender.phone_number) || '--';
            
            // Se o nome for o genérico "Cliente WhatsApp" ou "Cliente", sugerir vazio para o atendente preencher
            let cleanFirstName = '';
            if (rawClientName && !['Cliente WhatsApp', 'Cliente', 'WhatsApp', '?'].includes(rawClientName)) {
                cleanFirstName = rawClientName.split(' ')[0] || '';
            }

            if (clientNameEl) clientNameEl.innerText = rawClientName;
            if (clientPhoneEl) clientPhoneEl.innerText = rawClientPhone;
            if (param1Input) param1Input.value = cleanFirstName;

            // Template padrão oficial garantido
            const defaultBody = "Olá, {{1}}! Tudo bem? Aqui é da Janio Pontes Contabilidade. Estamos atualizando nosso WhatsApp para facilitar o atendimento e o envio de documentos. Por favor, responda com um 'OK' para confirmarmos este número como seu canal oficial de suporte.";
            
            if (templateSelect && (!templateSelect.options || templateSelect.options.length === 0)) {
                templateSelect.innerHTML = `<option value="primeiro_contato" data-body="${CA.escapeAttr(defaultBody)}">👋 Primeiro Contato / Atualização de Cadastro</option>`;
            }

            const updatePreview = () => {
                if (!previewEl || !templateSelect) return;
                const selectedOption = templateSelect.options[templateSelect.selectedIndex];
                const rawBody = selectedOption ? (selectedOption.getAttribute('data-body') || defaultBody) : defaultBody;
                const param1Val = param1Input ? (param1Input.value.trim() || '[Nome do Cliente]') : '[Nome do Cliente]';
                const replaced = rawBody.replace(/\{\{1\}\}/g, param1Val);
                previewEl.innerText = replaced || defaultBody;
            };

            if (param1Input) {
                param1Input.oninput = updatePreview;
            }
            if (templateSelect) {
                templateSelect.onchange = updatePreview;
            }

            updatePreview();

            // Abre o modal imediatamente para resposta instantânea ao clique
            if (modalMetaTemplates) {
                modalMetaTemplates.classList.remove('hidden');
                modalMetaTemplates.classList.add('flex');
            }

            if (btnCancelModal) {
                btnCancelModal.onclick = () => {
                    modalMetaTemplates.classList.add('hidden');
                    modalMetaTemplates.classList.remove('flex');
                };
            }

            if (btnConfirmSend) {
                btnConfirmSend.onclick = async () => {
                    const templateName = templateSelect ? templateSelect.value : 'primeiro_contato';
                    const param1Val = param1Input ? param1Input.value.trim() : '';

                    if (!param1Val) {
                        if (typeof showToast === 'function') {
                            showToast('Atenção', 'Informe o nome do cliente no campo (Variável {1}) antes de enviar.', 'warning');
                        }
                        if (param1Input) param1Input.focus();
                        return;
                    }

                    if (!conv || !conv.id) {
                        if (typeof showToast === 'function') {
                            showToast('Aviso', 'Nenhuma conversa selecionada no painel.', 'error');
                        }
                        return;
                    }

                    btnConfirmSend.disabled = true;
                    const originalHtml = btnConfirmSend.innerHTML;
                    btnConfirmSend.innerHTML = '<span>⏳</span> <span>Disparando...</span>';

                    try {
                        const res = await CA.api.sendConversationTemplate(conv.account_id, conv.id, {
                            template_name: templateName,
                            template_params: [param1Val]
                        });

                        if (res.status === 'success') {
                            if (typeof showToast === 'function') {
                                showToast('Template Enviado!', res.message || 'Template oficial WhatsApp disparado com sucesso.', 'success');
                            }
                            if (modalMetaTemplates) {
                                modalMetaTemplates.classList.add('hidden');
                                modalMetaTemplates.classList.remove('flex');
                            }
                            if (CA.chat) {
                                CA.chat.loadMessages(conv.account_id, conv.id);
                            }
                            if (CA.conversations) {
                                CA.conversations.loadConversations(true);
                            }
                        } else {
                            if (typeof showToast === 'function') {
                                showToast('Erro no Envio', res.detail || 'Não foi possível enviar o template WhatsApp.', 'error');
                            }
                        }
                    } catch (err) {
                        console.error('Erro ao disparar template:', err);
                        if (typeof showToast === 'function') {
                            showToast('Erro de Conexão', 'Falha ao comunicar com o servidor.', 'error');
                        }
                    } finally {
                        btnConfirmSend.disabled = false;
                        btnConfirmSend.innerHTML = originalHtml;
                    }
                };
            }

            // Busca templates adicionais cadastrados no backend em background
            if (conv.account_id) {
                try {
                    const data = await CA.api.fetchTemplates(conv.account_id);
                    if (data && data.status === 'success' && data.templates && data.templates.length > 0) {
                        let optsHtml = '';
                        data.templates.forEach((t, idx) => {
                            optsHtml += `<option value="${t.name}" data-body="${CA.escapeAttr(t.body)}" ${idx === 0 ? 'selected' : ''}>${CA.escapeHtml(t.label)}</option>`;
                        });
                        if (templateSelect) {
                            templateSelect.innerHTML = optsHtml;
                            updatePreview();
                        }
                    }
                } catch (err) {
                    console.warn('Templates adicionais não puderam ser carregados, usando padrão:', err);
                }
            }
        },

        // ==========================================
        // GESTÃO UNIFICADA DE CONTATOS
        // ==========================================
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
        },

        // ==========================================
        // NOVA CONVERSA OUTBOUND
        // ==========================================
        async openStartChatModal(prefillContactId = null, prefillPhone = null, prefillName = null) {
            const modalStartChat = document.getElementById('modal-start-chat');
            const contactSelect = document.getElementById('start-chat-contact-select');
            const manualName = document.getElementById('start-chat-manual-name');
            const manualPhone = document.getElementById('start-chat-manual-phone');
            const areaSelect = document.getElementById('start-chat-area-select');
            if (!modalStartChat) return;

            if (!CA.state.contacts || CA.state.contacts.length === 0) {
                await this.loadContacts();
            }

            if (contactSelect) {
                let html = '<option value="">-- Selecione um Contato Salvo --</option>';
                (CA.state.contacts || []).forEach(c => {
                    html += `<option value="${c.id}">${CA.escapeHtml(c.nome)} (${CA.escapeHtml(c.telefone)})</option>`;
                });
                contactSelect.innerHTML = html;
            }

            if (areaSelect) {
                let targetArea = null;
                if (CA.state.currentArea && CA.state.currentArea !== 'ALL') {
                    targetArea = CA.state.currentArea;
                } else if (CA.state.activeConversation && CA.state.activeConversation.area_key) {
                    targetArea = CA.state.activeConversation.area_key;
                } else if (CA.state.userAllowedAreas && CA.state.userAllowedAreas.length > 0) {
                    targetArea = CA.state.userAllowedAreas[0].key;
                }

                if (targetArea) {
                    const targetUpper = String(targetArea).toUpperCase();
                    const matchedOption = Array.from(areaSelect.options).find(opt => opt.value.toUpperCase() === targetUpper);
                    if (matchedOption) areaSelect.value = matchedOption.value;
                }
            }

            const updateModalTemplates = async () => {
                const templateSelect = document.getElementById('start-chat-template-select');
                if (!templateSelect) return;
                try {
                    const selectedArea = areaSelect ? areaSelect.value : 'FISCAL';
                    const data = await CA.api.fetchTemplates(selectedArea);
                    if (data.templates && data.templates.length > 0) {
                        let tHtml = '';
                        data.templates.forEach(t => {
                            tHtml += `<option value="${t.name}">${CA.escapeHtml(t.display_name || t.label || t.name)}</option>`;
                        });
                        templateSelect.innerHTML = tHtml;
                    }
                } catch (err) {
                    console.warn('Erro ao carregar templates Meta:', err);
                }
            };

            await updateModalTemplates();

            if (areaSelect && !areaSelect.dataset.listenerAttached) {
                areaSelect.dataset.listenerAttached = 'true';
                areaSelect.addEventListener('change', () => { updateModalTemplates(); });
            }

            if (prefillContactId && contactSelect) {
                contactSelect.value = prefillContactId;
                this.setStartChatTargetMode('CONTACT');
            } else if (prefillPhone) {
                if (manualPhone) manualPhone.value = prefillPhone;
                if (manualName) manualName.value = prefillName || '';
                this.setStartChatTargetMode('PHONE');
            } else {
                this.setStartChatTargetMode('CONTACT');
            }

            modalStartChat.classList.remove('hidden');
            modalStartChat.classList.add('flex');
        },

        closeStartChatModal() {
            const modalStartChat = document.getElementById('modal-start-chat');
            if (modalStartChat) {
                modalStartChat.classList.add('hidden');
                modalStartChat.classList.remove('flex');
            }
        },

        setStartChatTargetMode(mode) {
            const wrapperSelect = document.getElementById('wrapper-start-chat-contact-select');
            const wrapperManual = document.getElementById('wrapper-start-chat-manual-inputs');
            const radios = document.querySelectorAll('input[name="start-chat-target-mode"]');

            radios.forEach(r => { r.checked = (r.value === mode); });

            if (mode === 'CONTACT') {
                if (wrapperSelect) wrapperSelect.classList.remove('hidden');
                if (wrapperManual) wrapperManual.classList.add('hidden');
            } else {
                if (wrapperSelect) wrapperSelect.classList.add('hidden');
                if (wrapperManual) wrapperManual.classList.remove('hidden');
            }
        },

        async handleStartConversationSubmit(e) {
            if (e) e.preventDefault();

            const areaSelect = document.getElementById('start-chat-area-select');
            const contactSelect = document.getElementById('start-chat-contact-select');
            const manualNameInput = document.getElementById('start-chat-manual-name');
            const manualPhoneInput = document.getElementById('start-chat-manual-phone');
            const templateSelect = document.getElementById('start-chat-template-select');
            const param1Input = document.getElementById('start-chat-template-param1');
            const btnSubmit = document.getElementById('btn-submit-start-chat');

            const area = areaSelect ? areaSelect.value : 'FISCAL';
            const targetMode = document.querySelector('input[name="start-chat-target-mode"]:checked')?.value || 'CONTACT';
            const contactId = contactSelect ? contactSelect.value : '';
            const manualName = manualNameInput ? manualNameInput.value : '';
            const manualPhone = manualPhoneInput ? manualPhoneInput.value : '';
            const templateName = templateSelect ? templateSelect.value : '';
            const param1 = param1Input ? param1Input.value : '';

            if (targetMode === 'CONTACT' && !contactId) {
                if (typeof showToast === 'function') showToast('Atenção', 'Selecione um contato salvo ou mude para Novo Número.', 'warning');
                return;
            }
            if (targetMode === 'PHONE' && !manualPhone) {
                if (typeof showToast === 'function') showToast('Atenção', 'Informe o número de telefone/WhatsApp.', 'warning');
                return;
            }
            if (!templateName) {
                if (typeof showToast === 'function') showToast('Atenção', 'A mensagem inicial deve ser obrigatoriamente um template aprovado.', 'warning');
                return;
            }

            const payload = {
                area: area,
                template_name: templateName,
                template_params: param1 ? [param1] : []
            };

            if (targetMode === 'CONTACT') {
                payload.contato_id = contactId;
            } else {
                payload.nome = manualName || 'Novo Contato';
                payload.telefone = manualPhone;
            }

            if (btnSubmit) {
                btnSubmit.disabled = true;
                btnSubmit.innerHTML = '<span>⏳</span> Iniciando...';
            }

            try {
                const data = await CA.api.startOutboundConversation(payload);
                if (data.status === 'success') {
                    this.closeStartChatModal();
                    if (typeof showToast === 'function') {
                        showToast('Conversa Iniciada', data.message, 'success');
                    }

                    CA.state.currentArea = area;
                    if (CA.conversations) {
                        CA.conversations.renderDepartmentTabs();
                        await CA.conversations.loadConversations();
                        if (data.conversation_id && data.account_id) {
                            const found = (CA.state.currentConversationsList || []).find(c => c.id === data.conversation_id && c.account_id === data.account_id);
                            if (found) CA.conversations.selectConversation(found);
                        }
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao Iniciar Conversa', data.detail || 'Falha ao iniciar conversa', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao iniciar conversa:', err);
            } finally {
                if (btnSubmit) {
                    btnSubmit.disabled = false;
                    btnSubmit.innerHTML = '<span>🚀</span> Iniciar Conversa';
                }
            }
        }
    };

})(window.CentralAtendimento);
