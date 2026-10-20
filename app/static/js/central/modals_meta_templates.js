/**
 * Central de Atendimento — Modal de Templates Oficiais Meta WhatsApp (modals_meta_templates.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    Object.assign(CA.modals, {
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

            const btnCloseModal = document.getElementById('btn-close-templates-modal');
            if (btnCloseModal) {
                btnCloseModal.onclick = () => {
                    modalMetaTemplates.classList.add('hidden');
                    modalMetaTemplates.classList.remove('flex');
                };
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
                                CA.chat.loadMessages(conv.account_id, conv.id, true, true);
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
        }
    });

})(window.CentralAtendimento);
