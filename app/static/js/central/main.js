/**
 * Central de Atendimento Nativa SaaS (Headless Chatwoot Engine)
 * Main Orchestrator & Event Listener Binder (main.js)
 */

document.addEventListener('DOMContentLoaded', () => {
    'use strict';

    const CA = window.CentralAtendimento;
    if (!CA) {
        console.error('CentralAtendimento namespace não inicializado.');
        return;
    }

    // ELEMENTOS DOM - COLUNA 1
    const statusFilterOpenBtn = document.getElementById('status-filter-open');
    const statusFilterResolvedBtn = document.getElementById('status-filter-resolved');
    const searchInput = document.getElementById('search-conversation-input');
    const refreshBtn = document.getElementById('btn-refresh-central');

    // ELEMENTOS DOM - COLUNA 2
    const toggleResolveBtn = document.getElementById('btn-toggle-resolve');
    const btnMinimizeChat = document.getElementById('btn-minimize-chat');
    const composerModePublicBtn = document.getElementById('composer-mode-public');
    const composerModePrivateBtn = document.getElementById('composer-mode-private');
    const messageInput = document.getElementById('chat-message-input');
    const sendForm = document.getElementById('chat-send-form');
    const btnQuickPopover = document.getElementById('btn-quick-replies-popover');
    const quickDropdown = document.getElementById('quick-replies-dropdown');

    // MODAIS - RESPOSTAS RÁPIDAS
    const btnManageQuickReplies = document.getElementById('btn-manage-quick-replies');
    const modalQuickReplies = document.getElementById('modal-quick-replies');
    const btnCloseQuickModal = document.getElementById('btn-close-quick-modal');
    const formQuickReply = document.getElementById('form-quick-reply');
    const btnCancelQrEdit = document.getElementById('btn-cancel-qr-edit');

    // MODAIS - META TEMPLATES
    const modalMetaTemplates = document.getElementById('modal-meta-templates');
    const btnOpenTemplates = document.getElementById('btn-open-templates');
    const btnCloseTemplatesModal = document.getElementById('btn-close-templates-modal');
    const btnMetaExpired = document.getElementById('btn-trigger-meta-templates-expired');

    // MODAIS - CONTATOS UNIFICADOS
    const btnManageContacts = document.getElementById('btn-manage-contacts');
    const modalContacts = document.getElementById('modal-contacts');
    const btnCloseContactsModal = document.getElementById('btn-close-contacts-modal');
    const formContactEdit = document.getElementById('form-contact-edit');
    const btnCancelCtEdit = document.getElementById('btn-cancel-ct-edit');
    const searchContactInput = document.getElementById('search-contact-input');
    const btnImportChatwoot = document.getElementById('btn-import-chatwoot');

    // MODAIS - OUTBOUND CHAT
    const btnStartNewChat = document.getElementById('btn-start-new-chat');
    const btnCloseStartChatModal = document.getElementById('btn-close-start-chat-modal');
    const btnCancelStartChat = document.getElementById('btn-cancel-start-chat');
    const formStartChat = document.getElementById('form-start-chat');

    init();

    function init() {
        if (CA.audio) CA.audio.init();
        bindEvents();
        if (CA.modals) CA.modals.loadQuickReplies();
        if (CA.conversations) CA.conversations.loadConversations();
        if (CA.stream) CA.stream.startPolling();
    }

    function bindEvents() {
        // Botão de Áudio (Som / Mudo)
        const btnToggleAudio = document.getElementById('btn-toggle-audio');
        if (btnToggleAudio) {
            btnToggleAudio.addEventListener('click', () => {
                if (CA.audio) CA.audio.toggleAudio();
            });
        }

        // Filtros de status (Abertos / Encerrados) - Sidebar & Painel Geral
        if (statusFilterOpenBtn) {
            statusFilterOpenBtn.addEventListener('click', () => CA.conversations.setStatusFilter('open'));
        }
        if (statusFilterResolvedBtn) {
            statusFilterResolvedBtn.addEventListener('click', () => CA.conversations.setStatusFilter('resolved'));
        }
        const dashFilterOpenBtn = document.getElementById('dashboard-status-filter-open');
        const dashFilterResolvedBtn = document.getElementById('dashboard-status-filter-resolved');
        if (dashFilterOpenBtn) {
            dashFilterOpenBtn.addEventListener('click', () => CA.conversations.setStatusFilter('open'));
        }
        if (dashFilterResolvedBtn) {
            dashFilterResolvedBtn.addEventListener('click', () => CA.conversations.setStatusFilter('resolved'));
        }

        // Busca de conversas unificada (Sidebar + Painel Geral)
        let searchTimeout;
        const dashSearchInput = document.getElementById('dashboard-search-input');
        const clearDashBtn = document.getElementById('btn-clear-dashboard-search');

        const handleSearchInput = (val, source) => {
            CA.state.searchQuery = val;
            if (source !== 'sidebar' && searchInput && searchInput.value !== val) {
                searchInput.value = val;
            }
            if (source !== 'dashboard' && dashSearchInput && dashSearchInput.value !== val) {
                dashSearchInput.value = val;
            }
            if (clearDashBtn) {
                if (val) clearDashBtn.classList.remove('hidden');
                else clearDashBtn.classList.add('hidden');
            }
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                CA.conversations.loadConversations();
            }, 300);
        };

        if (searchInput) {
            searchInput.addEventListener('input', (e) => handleSearchInput(e.target.value, 'sidebar'));
        }
        if (dashSearchInput) {
            dashSearchInput.addEventListener('input', (e) => handleSearchInput(e.target.value, 'dashboard'));
        }
        if (clearDashBtn) {
            clearDashBtn.addEventListener('click', () => {
                handleSearchInput('', 'both');
                if (dashSearchInput) dashSearchInput.focus();
            });
        }

        // Botão Atualizar
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                CA.conversations.loadConversations();
                if (CA.state.activeConversation && CA.chat) {
                    CA.chat.loadMessages(CA.state.activeConversation.account_id, CA.state.activeConversation.id);
                }
            });
        }

        // Botão Limpar Conversas Expiradas (+24h)
        const btnCleanExpired = document.getElementById('btn-clean-expired');
        if (btnCleanExpired) {
            btnCleanExpired.addEventListener('click', async () => {
                if (btnCleanExpired.disabled) return;
                btnCleanExpired.disabled = true;
                const originalHtml = btnCleanExpired.innerHTML;
                btnCleanExpired.innerHTML = '<span>⏳</span> Limpando...';
                try {
                    const res = await CA.api.cleanExpiredConversations();
                    if (res && res.status === 'success') {
                        if (typeof showToast === 'function') {
                            showToast('Limpeza Concluída', res.message || `${res.total_encerradas} conversas encerradas.`, 'success');
                        }
                        if (CA.conversations) CA.conversations.loadConversations();
                    } else {
                        if (typeof showToast === 'function') {
                            showToast('Erro na Limpeza', res?.detail || 'Não foi possível completar a limpeza.', 'error');
                        }
                    }
                } catch (err) {
                    console.error('Erro ao limpar expiradas:', err);
                    if (typeof showToast === 'function') {
                        showToast('Erro na Limpeza', 'Falha na conexão com o servidor.', 'error');
                    }
                } finally {
                    btnCleanExpired.disabled = false;
                    btnCleanExpired.innerHTML = originalHtml;
                }
            });
        }

        // Alternar modo de mensagens (Público vs Nota Privada)
        if (composerModePublicBtn) {
            composerModePublicBtn.addEventListener('click', () => CA.chat.setComposerMode(false));
        }
        if (composerModePrivateBtn) {
            composerModePrivateBtn.addEventListener('click', () => CA.chat.setComposerMode(true));
        }

        // Envio de mensagens (Submit & Keydown Enter)
        if (sendForm) {
            sendForm.addEventListener('submit', (e) => CA.chat.handleSendMessage(e));
        }

        // Anexo de arquivos e imagens no composer
        const btnTriggerFileSelect = document.getElementById('btn-trigger-file-select');
        const chatFileInput = document.getElementById('chat-file-input');
        const btnClearAttachments = document.getElementById('btn-clear-attachments');

        if (btnTriggerFileSelect && chatFileInput) {
            btnTriggerFileSelect.addEventListener('click', () => chatFileInput.click());
        }

        if (chatFileInput) {
            chatFileInput.addEventListener('change', (e) => {
                if (CA.chat && e.target.files) {
                    CA.chat.addFiles(e.target.files);
                    chatFileInput.value = '';
                }
            });
        }

        if (btnClearAttachments) {
            btnClearAttachments.addEventListener('click', () => {
                if (CA.chat) CA.chat.clearFiles();
            });
        }
        
        if (messageInput) {
            messageInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (CA.chat) CA.chat.expandQuickRepliesInInput();
                    if (CA.chat) CA.chat.handleSendMessage(e);
                }
            });

            messageInput.addEventListener('input', () => {
                if (CA.chat) CA.chat.expandQuickRepliesInInput();
            });

            messageInput.addEventListener('focus', () => {
                if (window.innerWidth < 1024) {
                    setTimeout(() => {
                        const composer = document.getElementById('chat-composer-container');
                        if (composer) composer.scrollIntoView({ behavior: 'smooth', block: 'end' });
                        const messagesContainer = document.getElementById('chat-messages-container');
                        if (messagesContainer) messagesContainer.scrollTop = messagesContainer.scrollHeight;
                    }, 250);
                }
            });
        }

        // Resolução / Reabertura de conversa
        if (toggleResolveBtn) {
            toggleResolveBtn.addEventListener('click', () => CA.chat.handleToggleResolve());
        }

        // Sincronização direta de mensagens retidas na conversa
        const btnSyncChat = document.getElementById('btn-sync-chat-messages');
        if (btnSyncChat) {
            btnSyncChat.addEventListener('click', () => {
                if (CA.chat && CA.chat.executarSincronizacaoDireta) {
                    CA.chat.executarSincronizacaoDireta();
                }
            });
        }
        const btnDismissSync = document.getElementById('btn-dismiss-sync-banner');
        if (btnDismissSync) {
            btnDismissSync.addEventListener('click', () => {
                const banner = document.getElementById('chat-sync-banner');
                if (banner) banner.classList.add('hidden');
            });
        }

        // Sanitização de Conversa (Admin-only)
        const btnSanitizarConversa = document.getElementById('btn-sanitizar-conversa');
        if (btnSanitizarConversa) {
            btnSanitizarConversa.addEventListener('click', async () => {
                if (!CA.state || !CA.state.activeConversation) {
                    if (typeof showToast === 'function') {
                        showToast('Aviso', 'Nenhuma conversa selecionada para sanitizar.', 'warning');
                    }
                    return;
                }

                const confirmed = typeof showConfirm === 'function'
                    ? await showConfirm(
                        'Deseja sanitizar esta conversa?\n\n• O bot Typebot será bloqueado na Conta Principal.\n• A máquina de estados da IA será resetada.\n• O cache departamental será limpo.\n• As etiquetas e o status serão normalizados.\n• Uma nota interna de auditoria será registrada.',
                        'Sanitizar Conversa'
                    )
                    : true;

                if (!confirmed) return;

                const accId = CA.state.activeConversation.account_id;
                const convId = CA.state.activeConversation.id;
                const originalHtml = btnSanitizarConversa.innerHTML;
                btnSanitizarConversa.disabled = true;
                btnSanitizarConversa.innerHTML = '<span>⏳</span> <span class="hidden xs:inline">Sanitizando...</span>';

                try {
                    const res = await CA.api.sanitizarConversa(accId, convId);
                    if (res && res.status === 'success') {
                        if (typeof showToast === 'function') {
                            showToast('Sanitização Concluída', res.message || 'Conversa sanitizada com sucesso.', 'success');
                        }
                        if (CA.chat) {
                            CA.chat.loadMessages(accId, convId);
                        }
                        if (CA.conversations) {
                            CA.conversations.loadConversations();
                        }
                    } else {
                        const errMsg = res?.detail || res?.message || 'Erro ao sanitizar conversa.';
                        if (typeof showToast === 'function') {
                            showToast('Erro na Sanitização', errMsg, 'error');
                        }
                    }
                } catch (err) {
                    console.error('[SANITIZER ERRO]', err);
                    if (typeof showToast === 'function') {
                        showToast('Erro na Sanitização', 'Falha na comunicação com o servidor.', 'error');
                    }
                } finally {
                    btnSanitizarConversa.disabled = false;
                    btnSanitizarConversa.innerHTML = originalHtml;
                }
            });
        }

        // MODAL: Sanitização por Telefone (Admin-only no cabeçalho da Central)
        const btnHeaderSanitizar = document.getElementById('btn-header-sanitizar-telefone');
        const modalSanitizarTelefone = document.getElementById('modal-sanitizar-telefone');
        const btnCloseSanitizarModal = document.getElementById('btn-close-sanitizar-modal');
        const btnCancelSanitizarModal = document.getElementById('btn-cancel-sanitizar-modal');
        const formSanitizarTelefone = document.getElementById('form-sanitizar-telefone');
        const inputSanitizarPhone = document.getElementById('input-sanitizar-phone');
        const selectSanitizarArea = document.getElementById('select-sanitizar-area');
        const btnSubmitSanitizar = document.getElementById('btn-submit-sanitizar-modal');

        const fecharModalSanitizar = () => {
            if (modalSanitizarTelefone) {
                modalSanitizarTelefone.classList.add('hidden');
                modalSanitizarTelefone.classList.remove('flex');
            }
        };

        if (btnHeaderSanitizar && modalSanitizarTelefone) {
            btnHeaderSanitizar.addEventListener('click', () => {
                modalSanitizarTelefone.classList.remove('hidden');
                modalSanitizarTelefone.classList.add('flex');
                if (inputSanitizarPhone) {
                    inputSanitizarPhone.value = '';
                    setTimeout(() => inputSanitizarPhone.focus(), 60);
                }
            });
        }

        if (btnCloseSanitizarModal) {
            btnCloseSanitizarModal.addEventListener('click', fecharModalSanitizar);
        }
        if (btnCancelSanitizarModal) {
            btnCancelSanitizarModal.addEventListener('click', fecharModalSanitizar);
        }
        if (modalSanitizarTelefone) {
            modalSanitizarTelefone.addEventListener('click', (e) => {
                if (e.target === modalSanitizarTelefone) fecharModalSanitizar();
            });
        }

        if (formSanitizarTelefone) {
            formSanitizarTelefone.addEventListener('submit', async (e) => {
                e.preventDefault();
                const phoneVal = (inputSanitizarPhone?.value || '').trim();
                const areaVal = selectSanitizarArea?.value || null;

                if (!phoneVal) {
                    if (typeof showToast === 'function') {
                        showToast('Campo Obrigatório', 'Informe o telefone do cliente.', 'warning');
                    }
                    return;
                }

                const originalBtnHtml = btnSubmitSanitizar ? btnSubmitSanitizar.innerHTML : '';
                if (btnSubmitSanitizar) {
                    btnSubmitSanitizar.disabled = true;
                    btnSubmitSanitizar.innerHTML = '<span>⏳</span> <span>Sanitizando...</span>';
                }

                try {
                    const res = await CA.api.sanitizarPorTelefone(phoneVal, areaVal);
                    if (res && res.status === 'success') {
                        fecharModalSanitizar();
                        if (typeof showToast === 'function') {
                            showToast('Sanitização Concluída', res.message || 'Telefone sanitizado com sucesso.', 'success');
                        }
                        if (CA.conversations) {
                            CA.conversations.loadConversations();
                        }
                    } else {
                        const errMsg = res?.detail || res?.message || 'Erro ao sanitizar telefone.';
                        if (typeof showToast === 'function') {
                            showToast('Erro na Sanitização', errMsg, 'error');
                        }
                    }
                } catch (err) {
                    console.error('[SANITIZER TELEFONE ERRO]', err);
                    if (typeof showToast === 'function') {
                        showToast('Erro na Sanitização', 'Falha na comunicação com o servidor.', 'error');
                    }
                } finally {
                    if (btnSubmitSanitizar) {
                        btnSubmitSanitizar.disabled = false;
                        btnSubmitSanitizar.innerHTML = originalBtnHtml;
                    }
                }
            });
        }

        // Transferência de departamento
        document.querySelectorAll('.btn-transfer-target').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const targetArea = e.currentTarget.getAttribute('data-transfer');
                if (targetArea && CA.chat) CA.chat.handleTransfer(targetArea);
            });
        });

        // Dropdown de Atribuição de Agentes (Toggle no click + fechar fora)
        const btnAgentTransferDropdown = document.getElementById('btn-agent-transfer-dropdown');
        const dropdownAgentTransfer = document.getElementById('dropdown-agent-transfer');
        if (btnAgentTransferDropdown && dropdownAgentTransfer) {
            btnAgentTransferDropdown.addEventListener('click', (e) => {
                e.stopPropagation();
                dropdownAgentTransfer.classList.toggle('hidden');
            });
        }
        document.addEventListener('click', (e) => {
            if (dropdownAgentTransfer && !dropdownAgentTransfer.contains(e.target) && e.target !== btnAgentTransferDropdown) {
                dropdownAgentTransfer.classList.add('hidden');
            }
        });

        // Popover de respostas rápidas no composer
        if (btnQuickPopover) {
            btnQuickPopover.addEventListener('click', (e) => {
                e.stopPropagation();
                if (quickDropdown) quickDropdown.classList.toggle('hidden');
            });
        }
        document.addEventListener('click', (e) => {
            if (quickDropdown && btnQuickPopover && !quickDropdown.contains(e.target) && e.target !== btnQuickPopover) {
                quickDropdown.classList.add('hidden');
            }
        });

        // Modal de gerenciamento de respostas rápidas
        if (btnManageQuickReplies) {
            btnManageQuickReplies.addEventListener('click', () => {
                if (modalQuickReplies) {
                    modalQuickReplies.classList.remove('hidden');
                    modalQuickReplies.classList.add('flex');
                }
                if (CA.modals) CA.modals.renderQuickRepliesModal();
            });
        }
        if (btnCloseQuickModal) {
            btnCloseQuickModal.addEventListener('click', () => {
                if (modalQuickReplies) {
                    modalQuickReplies.classList.add('hidden');
                    modalQuickReplies.classList.remove('flex');
                }
                if (CA.modals) CA.modals.resetQuickReplyForm();
            });
        }
        if (formQuickReply && CA.modals) {
            formQuickReply.addEventListener('submit', (e) => CA.modals.handleSaveQuickReply(e));
        }
        if (btnCancelQrEdit && CA.modals) {
            btnCancelQrEdit.addEventListener('click', () => CA.modals.resetQuickReplyForm());
        }

        // Modal de templates Meta
        if (btnOpenTemplates && CA.modals) {
            btnOpenTemplates.addEventListener('click', () => CA.modals.openMetaTemplatesModal());
        }
        if (btnMetaExpired && CA.modals) {
            btnMetaExpired.addEventListener('click', () => CA.modals.openMetaTemplatesModal());
        }
        if (btnCloseTemplatesModal) {
            btnCloseTemplatesModal.addEventListener('click', () => {
                if (modalMetaTemplates) {
                    modalMetaTemplates.classList.add('hidden');
                    modalMetaTemplates.classList.remove('flex');
                }
            });
        }

        // Modal de Gestão Unificada de Contatos
        if (btnManageContacts && CA.modals) {
            btnManageContacts.addEventListener('click', () => CA.modals.openContactsModal());
        }
        if (btnCloseContactsModal) {
            btnCloseContactsModal.addEventListener('click', () => {
                if (modalContacts) {
                    modalContacts.classList.add('hidden');
                    modalContacts.classList.remove('flex');
                }
                if (CA.modals) CA.modals.resetContactForm();
            });
        }
        if (formContactEdit && CA.modals) {
            formContactEdit.addEventListener('submit', (e) => CA.modals.handleSaveContact(e));
        }
        if (btnCancelCtEdit && CA.modals) {
            btnCancelCtEdit.addEventListener('click', () => CA.modals.resetContactForm());
        }

        if (btnImportChatwoot && CA.modals) {
            btnImportChatwoot.addEventListener('click', () => CA.modals.handleImportChatwootContacts());
        }

        // Filtro por tipo de contato
        document.querySelectorAll('.btn-filter-ct-tipo').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const tipo = e.currentTarget.getAttribute('data-filter-tipo');
                CA.state.contactsFilterTipo = tipo;
                
                document.querySelectorAll('.btn-filter-ct-tipo').forEach(b => {
                    b.className = 'btn-filter-ct-tipo px-2.5 py-1 rounded-lg text-slate-700 hover:text-slate-900 transition';
                });
                e.currentTarget.className = 'btn-filter-ct-tipo px-2.5 py-1 rounded-lg bg-indigo-600 text-white font-bold transition';

                if (CA.modals) CA.modals.renderContactsModalList();
            });
        });

        if (searchContactInput) {
            let ctSearchTimeout;
            searchContactInput.addEventListener('input', (e) => {
                clearTimeout(ctSearchTimeout);
                ctSearchTimeout = setTimeout(() => {
                    CA.state.contactsSearchQuery = e.target.value.toLowerCase();
                    if (CA.modals) CA.modals.renderContactsModalList();
                }, 200);
            });
        }

        // Modal de Iniciar Nova Conversa Outbound
        if (btnStartNewChat && CA.modals) {
            btnStartNewChat.addEventListener('click', () => CA.modals.openStartChatModal());
        }
        if (btnCloseStartChatModal && CA.modals) {
            btnCloseStartChatModal.addEventListener('click', () => CA.modals.closeStartChatModal());
        }
        if (btnCancelStartChat && CA.modals) {
            btnCancelStartChat.addEventListener('click', () => CA.modals.closeStartChatModal());
        }

        document.querySelectorAll('input[name="start-chat-target-mode"]').forEach(r => {
            r.addEventListener('change', (e) => {
                if (CA.modals) CA.modals.setStartChatTargetMode(e.target.value);
            });
        });

        if (formStartChat && CA.modals) {
            formStartChat.addEventListener('submit', (e) => CA.modals.handleStartConversationSubmit(e));
        }

        // Minimizar chat e voltar ao Dashboard Central
        if (btnMinimizeChat && CA.conversations) {
            btnMinimizeChat.addEventListener('click', () => CA.conversations.showDashboardView());
        }

        // Mobile: Botão Voltar (do chat para a lista de conversas)
        const btnMobileBack = document.getElementById('btn-mobile-back');
        if (btnMobileBack && CA.conversations) {
            btnMobileBack.addEventListener('click', () => CA.conversations.showDashboardView());
        }

        // Mobile: Toggle Drawer do Raio-X
        const btnToggleRaioxMobile = document.getElementById('btn-toggle-raiox-mobile');
        const clientRaioxContainer = document.getElementById('client-raiox-container');
        const mobileRaioxBackdrop = document.getElementById('mobile-raiox-backdrop');

        if (btnToggleRaioxMobile && clientRaioxContainer) {
            btnToggleRaioxMobile.addEventListener('click', () => {
                const isHidden = clientRaioxContainer.classList.contains('hidden');
                if (isHidden) {
                    clientRaioxContainer.classList.remove('hidden');
                    clientRaioxContainer.classList.add('flex');
                    if (mobileRaioxBackdrop) mobileRaioxBackdrop.classList.remove('hidden');
                } else {
                    clientRaioxContainer.classList.add('hidden');
                    clientRaioxContainer.classList.remove('flex');
                    if (mobileRaioxBackdrop) mobileRaioxBackdrop.classList.add('hidden');
                }
            });
        }

        if (mobileRaioxBackdrop && clientRaioxContainer) {
            mobileRaioxBackdrop.addEventListener('click', () => {
                clientRaioxContainer.classList.add('hidden');
                clientRaioxContainer.classList.remove('flex');
                mobileRaioxBackdrop.classList.add('hidden');
            });
        }

        // Handler de redimensionamento de janela (Breakpoint lg = 1024px)
        window.addEventListener('resize', () => {
            const sidebarLeft = document.getElementById('central-sidebar-left');
            const panelCenter = document.getElementById('central-panel-center');
            const raioxContainer = document.getElementById('client-raiox-container');
            const raioxBackdrop = document.getElementById('mobile-raiox-backdrop');

            if (window.innerWidth >= 1024) {
                if (sidebarLeft) sidebarLeft.classList.remove('hidden');
                if (panelCenter) {
                    panelCenter.classList.remove('hidden');
                    panelCenter.classList.add('flex');
                }
                if (raioxContainer) {
                    raioxContainer.classList.remove('hidden');
                    raioxContainer.classList.add('flex');
                }
                if (raioxBackdrop) raioxBackdrop.classList.add('hidden');
            } else {
                if (CA.state.activeConversation) {
                    if (sidebarLeft) sidebarLeft.classList.add('hidden');
                    if (panelCenter) {
                        panelCenter.classList.remove('hidden');
                        panelCenter.classList.add('flex');
                    }
                } else {
                    if (sidebarLeft) sidebarLeft.classList.remove('hidden');
                    if (panelCenter) {
                        panelCenter.classList.add('hidden');
                        panelCenter.classList.remove('flex');
                    }
                }
                if (raioxContainer && !raioxBackdrop?.classList.contains('hidden')) {
                    // Mantém aberto se o backdrop estiver ativo
                } else if (raioxContainer) {
                    raioxContainer.classList.add('hidden');
                    raioxContainer.classList.remove('flex');
                }
            }
        });
    }
});
