/**
 * Central de Atendimento — Modal de Início de Conversa Outbound (modals_start_chat.js)
 * Suporte a detecção inteligente de Janela Meta 24h, envio de mensagens diretas e reabertura rápida.
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    let _debounceTimer = null;
    let _currentWindowStatus = null;
    let _currentSendMode = 'TEMPLATE'; // 'DIRECT' | 'TEMPLATE'

    Object.assign(CA.modals, {
        async openStartChatModal(prefillContactId = null, prefillPhone = null, prefillName = null) {
            const modalStartChat = document.getElementById('modal-start-chat');
            const contactSelect = document.getElementById('start-chat-contact-select');
            const manualName = document.getElementById('start-chat-manual-name');
            const manualPhone = document.getElementById('start-chat-manual-phone');
            const areaSelect = document.getElementById('start-chat-area-select');
            if (!modalStartChat) return;

            // Resetar estados
            _currentWindowStatus = null;
            _currentSendMode = 'TEMPLATE';
            this.setStartChatSendMode('TEMPLATE');

            const statusContainer = document.getElementById('start-chat-window-status-container');
            if (statusContainer) {
                statusContainer.classList.add('hidden');
                statusContainer.innerHTML = '';
            }

            if (!CA.state.contacts || CA.state.contacts.length === 0) {
                if (typeof this.loadContacts === 'function') {
                    await this.loadContacts();
                }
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

            // Inicializar abas de modo de envio (se ainda não vinculadas)
            this.initStartChatTabs();

            // Vincular ouvintes para checagem em tempo real da janela de 24h
            if (contactSelect && !contactSelect.dataset.windowCheckAttached) {
                contactSelect.dataset.windowCheckAttached = 'true';
                contactSelect.addEventListener('change', () => this.checkContactWindowStatus());
            }

            if (manualPhone && !manualPhone.dataset.windowCheckAttached) {
                manualPhone.dataset.windowCheckAttached = 'true';
                manualPhone.addEventListener('input', () => {
                    clearTimeout(_debounceTimer);
                    _debounceTimer = setTimeout(() => this.checkContactWindowStatus(), 500);
                });
            }

            if (prefillContactId && contactSelect) {
                contactSelect.value = prefillContactId;
                this.setStartChatTargetMode('CONTACT');
                this.checkContactWindowStatus();
            } else if (prefillPhone) {
                if (manualPhone) manualPhone.value = prefillPhone;
                if (manualName) manualName.value = prefillName || '';
                this.setStartChatTargetMode('PHONE');
                this.checkContactWindowStatus();
            } else {
                this.setStartChatTargetMode('CONTACT');
            }

            modalStartChat.classList.remove('hidden');
            modalStartChat.classList.add('flex');
        },

        initStartChatTabs() {
            const tabDirect = document.getElementById('tab-start-chat-direct');
            const tabTemplate = document.getElementById('tab-start-chat-template');

            if (tabDirect && !tabDirect.dataset.listenerAttached) {
                tabDirect.dataset.listenerAttached = 'true';
                tabDirect.addEventListener('click', () => this.setStartChatSendMode('DIRECT'));
            }

            if (tabTemplate && !tabTemplate.dataset.listenerAttached) {
                tabTemplate.dataset.listenerAttached = 'true';
                tabTemplate.addEventListener('click', () => this.setStartChatSendMode('TEMPLATE'));
            }
        },

        setStartChatSendMode(mode) {
            _currentSendMode = mode;
            const tabDirect = document.getElementById('tab-start-chat-direct');
            const tabTemplate = document.getElementById('tab-start-chat-template');
            const wrapperDirect = document.getElementById('wrapper-start-chat-direct-message');
            const wrapperTemplate = document.getElementById('wrapper-start-chat-template');
            const btnSubmit = document.getElementById('btn-submit-start-chat');

            if (mode === 'DIRECT') {
                if (tabDirect) {
                    tabDirect.className = 'flex-1 py-1.5 px-3 rounded-lg bg-white text-emerald-800 shadow-2xs font-bold transition';
                }
                if (tabTemplate) {
                    tabTemplate.className = 'flex-1 py-1.5 px-3 rounded-lg text-slate-600 hover:text-slate-800 transition';
                }
                if (wrapperDirect) wrapperDirect.classList.remove('hidden');
                if (wrapperTemplate) wrapperTemplate.classList.add('hidden');
                if (btnSubmit) {
                    btnSubmit.innerHTML = '<span>🚀</span> Enviar Mensagem Direta';
                }
            } else {
                if (tabDirect) {
                    tabDirect.className = 'flex-1 py-1.5 px-3 rounded-lg text-slate-600 hover:text-slate-800 transition';
                }
                if (tabTemplate) {
                    tabTemplate.className = 'flex-1 py-1.5 px-3 rounded-lg bg-white text-indigo-700 shadow-2xs font-bold transition';
                }
                if (wrapperDirect) wrapperDirect.classList.add('hidden');
                if (wrapperTemplate) wrapperTemplate.classList.remove('hidden');
                if (btnSubmit) {
                    btnSubmit.innerHTML = '<span>🚀</span> Iniciar com Template';
                }
            }
        },

        async checkContactWindowStatus() {
            const contactSelect = document.getElementById('start-chat-contact-select');
            const manualPhoneInput = document.getElementById('start-chat-manual-phone');
            const targetMode = document.querySelector('input[name="start-chat-target-mode"]:checked')?.value || 'CONTACT';
            const statusContainer = document.getElementById('start-chat-window-status-container');
            const wrapperTabs = document.getElementById('wrapper-start-chat-message-type-tabs');
            const badgeMandatory = document.getElementById('badge-template-mandatory');

            const contactId = (targetMode === 'CONTACT' && contactSelect) ? contactSelect.value : null;
            const phone = (targetMode === 'PHONE' && manualPhoneInput) ? manualPhoneInput.value.trim() : null;

            if (!contactId && (!phone || phone.length < 8)) {
                if (statusContainer) {
                    statusContainer.classList.add('hidden');
                    statusContainer.innerHTML = '';
                }
                if (wrapperTabs) wrapperTabs.classList.add('hidden');
                this.setStartChatSendMode('TEMPLATE');
                return;
            }

            if (statusContainer) {
                statusContainer.classList.remove('hidden');
                statusContainer.innerHTML = `
                    <div class="p-2.5 rounded-xl border border-slate-200 bg-slate-50 text-slate-600 flex items-center gap-2 text-xs">
                        <span class="animate-spin text-indigo-600 text-sm">⏳</span> Verificando status da janela de 24h Meta...
                    </div>
                `;
            }

            try {
                const data = await CA.api.fetchWindowStatus(phone, contactId);
                _currentWindowStatus = data;

                if (!statusContainer) return;

                if (data && data.janela_aberta) {
                    const ult = data.ultima_conversa || {};
                    const horas = data.horas_restantes || 0;
                    const areaNome = ult.area_nome || 'Setor Anterior';

                    statusContainer.innerHTML = `
                        <div class="p-3 rounded-xl border border-emerald-300 bg-emerald-50 text-emerald-950 flex flex-col gap-2 shadow-2xs">
                            <div class="flex items-center justify-between">
                                <span class="text-xs font-bold flex items-center gap-1.5 text-emerald-800">
                                    <span class="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse"></span>
                                    🟢 Janela de 24h Meta Aberta (~${horas}h restantes)
                                </span>
                                <span class="text-[10px] font-semibold bg-emerald-200/90 text-emerald-900 px-2 py-0.5 rounded-md">
                                    ${CA.escapeHtml(areaNome)}
                                </span>
                            </div>
                            <p class="text-[11px] text-emerald-800 leading-tight">
                                Este cliente interagiu recentemente. Você <strong>pode enviar mensagem livre direta</strong> sem gastar template oficial!
                            </p>
                            ${ult.id ? `
                            <div class="flex items-center gap-2 pt-1 border-t border-emerald-200/70">
                                <button type="button" id="btn-reopen-previous-conv" class="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-[10.5px] font-bold transition flex items-center gap-1.5 shadow-2xs">
                                    <span>🔄</span> Reabrir Atendimento Anterior (#${ult.id} - ${CA.escapeHtml(areaNome)})
                                </button>
                            </div>` : ''}
                        </div>
                    `;

                    // Vincular botão de reabertura rápida
                    const btnReopen = document.getElementById('btn-reopen-previous-conv');
                    if (btnReopen) {
                        btnReopen.addEventListener('click', async () => {
                            await this.reopenPreviousConversation(ult.account_id, ult.id);
                        });
                    }

                    // Exibir abas de escolha e ativar Mensagem Direta por padrão
                    if (wrapperTabs) wrapperTabs.classList.remove('hidden');
                    if (badgeMandatory) badgeMandatory.innerText = 'Opcional';
                    this.setStartChatSendMode('DIRECT');

                } else {
                    // Janela Fechada
                    statusContainer.innerHTML = `
                        <div class="p-2.5 rounded-xl border border-amber-300 bg-amber-50 text-amber-900 flex items-center justify-between text-xs shadow-2xs">
                            <span class="font-bold flex items-center gap-1.5 text-amber-800">
                                <span class="w-2 h-2 rounded-full bg-amber-500"></span>
                                ⚠️ Janela de 24h Fechada
                            </span>
                            <span class="text-[10.5px] text-amber-700 font-semibold bg-amber-200/70 px-2 py-0.5 rounded-md">
                                Requer Template Meta
                            </span>
                        </div>
                    `;
                    if (wrapperTabs) wrapperTabs.classList.add('hidden');
                    if (badgeMandatory) badgeMandatory.innerText = 'Obrigatório';
                    this.setStartChatSendMode('TEMPLATE');
                }
            } catch (err) {
                console.error('Erro ao verificar status da janela:', err);
                if (statusContainer) statusContainer.classList.add('hidden');
            }
        },

        async reopenPreviousConversation(accountId, conversationId) {
            if (!accountId || !conversationId) return;
            const btnReopen = document.getElementById('btn-reopen-previous-conv');
            if (btnReopen) {
                btnReopen.disabled = true;
                btnReopen.innerHTML = '<span>⏳</span> Reabrindo...';
            }

            try {
                const data = await CA.api.toggleStatus(accountId, conversationId, 'open');
                if (data && data.status === 'success') {
                    this.closeStartChatModal();
                    if (typeof showToast === 'function') {
                        showToast('Atendimento Reaberto', `Conversa #${conversationId} reaberta com sucesso.`, 'success');
                    }
                    if (CA.conversations) {
                        await CA.conversations.loadConversations();
                        const found = (CA.state.currentConversationsList || []).find(c => c.id === conversationId && c.account_id === accountId);
                        if (found) {
                            CA.conversations.selectConversation(found);
                        }
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao Reabrir', data?.detail || 'Não foi possível reabrir o atendimento anterior.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao reabrir atendimento:', err);
            } finally {
                if (btnReopen) {
                    btnReopen.disabled = false;
                    btnReopen.innerHTML = '<span>🔄</span> Reabrir Atendimento Anterior';
                }
            }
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
            const directMsgInput = document.getElementById('start-chat-direct-message-input');
            const templateSelect = document.getElementById('start-chat-template-select');
            const param1Input = document.getElementById('start-chat-template-param1');
            const btnSubmit = document.getElementById('btn-submit-start-chat');

            const area = areaSelect ? areaSelect.value : 'FISCAL';
            const targetMode = document.querySelector('input[name="start-chat-target-mode"]:checked')?.value || 'CONTACT';
            const contactId = contactSelect ? contactSelect.value : '';
            const manualName = manualNameInput ? manualNameInput.value : '';
            const manualPhone = manualPhoneInput ? manualPhoneInput.value : '';
            const directMsg = directMsgInput ? directMsgInput.value.trim() : '';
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

            const payload = { area: area };

            if (_currentSendMode === 'DIRECT') {
                if (!directMsg) {
                    if (typeof showToast === 'function') showToast('Atenção', 'Digite o texto da mensagem direta para o cliente.', 'warning');
                    return;
                }
                payload.mensagem_texto = directMsg;
            } else {
                if (!templateName) {
                    if (typeof showToast === 'function') showToast('Atenção', 'Selecione um template aprovado da Meta.', 'warning');
                    return;
                }
                payload.template_name = templateName;
                payload.template_params = param1 ? [param1] : [];
            }

            if (targetMode === 'CONTACT') {
                payload.contato_id = contactId;
            } else {
                payload.nome = manualName || 'Novo Contato';
                payload.telefone = manualPhone;
            }

            if (btnSubmit) {
                btnSubmit.disabled = true;
                btnSubmit.innerHTML = '<span>⏳</span> Enviando...';
            }

            try {
                const data = await CA.api.startOutboundConversation(payload);
                if (data.status === 'success') {
                    this.closeStartChatModal();
                    if (typeof showToast === 'function') {
                        showToast('Conversa Iniciada', data.message, 'success');
                    }

                    if (directMsgInput) directMsgInput.value = '';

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
                    btnSubmit.innerHTML = _currentSendMode === 'DIRECT' ? '<span>🚀</span> Enviar Mensagem Direta' : '<span>🚀</span> Iniciar com Template';
                }
            }
        }
    });

})(window.CentralAtendimento);
