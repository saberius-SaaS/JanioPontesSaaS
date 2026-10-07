/**
 * Central de Atendimento — Modal de Início de Conversa Outbound (modals_start_chat.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    Object.assign(CA.modals, {
        async openStartChatModal(prefillContactId = null, prefillPhone = null, prefillName = null) {
            const modalStartChat = document.getElementById('modal-start-chat');
            const contactSelect = document.getElementById('start-chat-contact-select');
            const manualName = document.getElementById('start-chat-manual-name');
            const manualPhone = document.getElementById('start-chat-manual-phone');
            const areaSelect = document.getElementById('start-chat-area-select');
            if (!modalStartChat) return;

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
    });

})(window.CentralAtendimento);
