/**
 * Central de Atendimento Nativa SaaS (Headless Chatwoot Engine)
 * Gerenciador de Estado, Streaming em Tempo Real, Atribuição Automática e Respostas Rápidas
 */

document.addEventListener('DOMContentLoaded', () => {
    // ESTADO DA APLICACAO
    const state = {
        currentArea: 'ALL',
        currentStatus: 'open',
        searchQuery: '',
        activeConversation: null, // { id, account_id, inbox_id, client_phone, area_key, ... }
        isPrivateNote: false,
        userName: 'Atendente',
        userAllowedAreas: [],
        quickReplies: [],
        contacts: [],
        contactsFilterTipo: 'TODOS',
        contactsSearchQuery: '',
        clientsList: [],
        messagesPollingTimer: null,
        conversationsPollingTimer: null,
        isPollingMessages: false,
        isPollingConversations: false
    };

    // ELEMENTOS DOM - COLUNA 1
    const deptTabsContainer = document.getElementById('departments-tab-container');
    const statusFilterOpenBtn = document.getElementById('status-filter-open');
    const statusFilterResolvedBtn = document.getElementById('status-filter-resolved');
    const searchInput = document.getElementById('search-conversation-input');
    const convListContainer = document.getElementById('conversations-list-container');
    const refreshBtn = document.getElementById('btn-refresh-central');
    const attendantNameDisplay = document.getElementById('attendant-name-display');

    // ELEMENTOS DOM - COLUNA 2
    const activeHeader = document.getElementById('chat-active-header');
    const avatarEl = document.getElementById('active-client-avatar');
    const nameEl = document.getElementById('active-client-name');
    const phoneEl = document.getElementById('active-client-phone');
    const areaBadgeEl = document.getElementById('active-area-badge');
    const activeAssigneeBadge = document.getElementById('active-assignee-badge');
    const chatActionsEl = document.getElementById('active-chat-actions');
    const toggleResolveBtn = document.getElementById('btn-toggle-resolve');
    const btnMinimizeChat = document.getElementById('btn-minimize-chat');
    const messagesContainer = document.getElementById('chat-messages-container');
    const composerContainer = document.getElementById('chat-composer-container');
    const composerModePublicBtn = document.getElementById('composer-mode-public');
    const composerModePrivateBtn = document.getElementById('composer-mode-private');
    const messageInput = document.getElementById('chat-message-input');
    const sendForm = document.getElementById('chat-send-form');
    const btnQuickPopover = document.getElementById('btn-quick-replies-popover');
    const quickDropdown = document.getElementById('quick-replies-dropdown');
    const quickItemsContainer = document.getElementById('quick-replies-items-container');

    // ELEMENTOS DASHBOARD CENTRAL
    const dashboardContainer = document.getElementById('chat-dashboard-container');
    const dashboardTitle = document.getElementById('dashboard-area-title');
    const dashboardSubtitle = document.getElementById('dashboard-area-subtitle');
    const dashboardCountBadge = document.getElementById('dashboard-area-count-badge');
    const dashboardCardsGrid = document.getElementById('dashboard-cards-grid');

    // ELEMENTOS DOM - COLUNA 3
    const raioxContainer = document.getElementById('client-raiox-container');

    // MODAIS
    const btnManageQuickReplies = document.getElementById('btn-manage-quick-replies');
    const modalQuickReplies = document.getElementById('modal-quick-replies');
    const btnCloseQuickModal = document.getElementById('btn-close-quick-modal');
    const formQuickReply = document.getElementById('form-quick-reply');
    const qrIdInput = document.getElementById('qr-id-input');
    const qrAtalhoInput = document.getElementById('qr-atalho-input');
    const qrTituloInput = document.getElementById('qr-titulo-input');
    const qrConteudoInput = document.getElementById('qr-conteudo-input');
    const btnCancelQrEdit = document.getElementById('btn-cancel-qr-edit');
    const modalQuickList = document.getElementById('modal-quick-replies-list');

    const modalMetaTemplates = document.getElementById('modal-meta-templates');
    const btnOpenTemplates = document.getElementById('btn-open-templates');
    const btnCloseTemplatesModal = document.getElementById('btn-close-templates-modal');
    const metaTemplatesList = document.getElementById('meta-templates-list');

    // MODAL DE CONTATOS
    const btnManageContacts = document.getElementById('btn-manage-contacts');
    const modalContacts = document.getElementById('modal-contacts');
    const btnCloseContactsModal = document.getElementById('btn-close-contacts-modal');
    const formContactEdit = document.getElementById('form-contact-edit');
    const ctIdInput = document.getElementById('ct-id-input');
    const ctNomeInput = document.getElementById('ct-nome-input');
    const ctTelefoneInput = document.getElementById('ct-telefone-input');
    const ctCargoInput = document.getElementById('ct-cargo-input');
    const ctEmailInput = document.getElementById('ct-email-input');
    const ctTipoInput = document.getElementById('ct-tipo-input');
    const ctClienteIdInput = document.getElementById('ct-cliente-id-input');
    const ctObsInput = document.getElementById('ct-obs-input');
    const btnCancelCtEdit = document.getElementById('btn-cancel-ct-edit');
    const modalContactsList = document.getElementById('modal-contacts-list');
    const searchContactInput = document.getElementById('search-contact-input');

    // INICIALIZACAO
    init();

    function init() {
        bindEvents();
        loadQuickReplies();
        loadConversations();
        startPolling();
    }

    function bindEvents() {
        // Filtros de status
        if (statusFilterOpenBtn) statusFilterOpenBtn.addEventListener('click', () => setStatusFilter('open'));
        if (statusFilterResolvedBtn) statusFilterResolvedBtn.addEventListener('click', () => setStatusFilter('resolved'));

        // Busca
        let searchTimeout;
        if (searchInput) {
            searchInput.addEventListener('input', (e) => {
                clearTimeout(searchTimeout);
                searchTimeout = setTimeout(() => {
                    state.searchQuery = e.target.value;
                    loadConversations();
                }, 300);
            });
        }

        // Botao atualizar
        if (refreshBtn) {
            refreshBtn.addEventListener('click', () => {
                loadConversations();
                if (state.activeConversation) {
                    loadMessages(state.activeConversation.account_id, state.activeConversation.id);
                }
            });
        }

        // Modos Publico vs Nota Privada
        if (composerModePublicBtn) composerModePublicBtn.addEventListener('click', () => setComposerMode(false));
        if (composerModePrivateBtn) composerModePrivateBtn.addEventListener('click', () => setComposerMode(true));

        // Envio de mensagem (Submit e Enter)
        if (sendForm) sendForm.addEventListener('submit', handleSendMessage);
        
        if (messageInput) {
            messageInput.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    expandQuickRepliesInInput();
                    handleSendMessage(e);
                }
            });

            messageInput.addEventListener('input', () => {
                expandQuickRepliesInInput();
            });
        }

        // Resolução / Reabertura
        if (toggleResolveBtn) toggleResolveBtn.addEventListener('click', handleToggleResolve);

        // Transferência de departamento
        document.querySelectorAll('.btn-transfer-target').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const targetArea = e.currentTarget.getAttribute('data-transfer');
                if (targetArea) handleTransfer(targetArea);
            });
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
                renderQuickRepliesModal();
            });
        }
        if (btnCloseQuickModal) {
            btnCloseQuickModal.addEventListener('click', () => {
                if (modalQuickReplies) {
                    modalQuickReplies.classList.add('hidden');
                    modalQuickReplies.classList.remove('flex');
                }
                resetQuickReplyForm();
            });
        }
        if (formQuickReply) formQuickReply.addEventListener('submit', handleSaveQuickReply);
        if (btnCancelQrEdit) btnCancelQrEdit.addEventListener('click', resetQuickReplyForm);

        // Modal de templates Meta
        if (btnOpenTemplates) btnOpenTemplates.addEventListener('click', openMetaTemplatesModal);
        if (btnCloseTemplatesModal) {
            btnCloseTemplatesModal.addEventListener('click', () => {
                if (modalMetaTemplates) {
                    modalMetaTemplates.classList.add('hidden');
                    modalMetaTemplates.classList.remove('flex');
                }
            });
        }

        // Modal de Gestão Unificada de Contatos
        if (btnManageContacts) {
            btnManageContacts.addEventListener('click', () => {
                openContactsModal();
            });
        }
        if (btnCloseContactsModal) {
            btnCloseContactsModal.addEventListener('click', () => {
                modalContacts.classList.add('hidden');
                modalContacts.classList.remove('flex');
                resetContactForm();
            });
        }
        if (formContactEdit) {
            formContactEdit.addEventListener('submit', handleSaveContact);
        }
        if (btnCancelCtEdit) {
            btnCancelCtEdit.addEventListener('click', resetContactForm);
        }

        const btnImportChatwoot = document.getElementById('btn-import-chatwoot');
        if (btnImportChatwoot) {
            btnImportChatwoot.addEventListener('click', handleImportChatwootContacts);
        }

        // Modal de Iniciar Nova Conversa Outbound
        const btnStartNewChat = document.getElementById('btn-start-new-chat');
        if (btnStartNewChat) {
            btnStartNewChat.addEventListener('click', () => openStartChatModal());
        }

        const btnCloseStartChatModal = document.getElementById('btn-close-start-chat-modal');
        const btnCancelStartChat = document.getElementById('btn-cancel-start-chat');
        if (btnCloseStartChatModal) btnCloseStartChatModal.addEventListener('click', closeStartChatModal);
        if (btnCancelStartChat) btnCancelStartChat.addEventListener('click', closeStartChatModal);

        document.querySelectorAll('input[name="start-chat-target-mode"]').forEach(r => {
            r.addEventListener('change', (e) => setStartChatTargetMode(e.target.value));
        });

        const formStartChat = document.getElementById('form-start-chat');
        if (formStartChat) {
            formStartChat.addEventListener('submit', handleStartConversationSubmit);
        }

        document.querySelectorAll('.btn-filter-ct-tipo').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const tipo = e.currentTarget.getAttribute('data-filter-tipo');
                state.contactsFilterTipo = tipo;
                
                document.querySelectorAll('.btn-filter-ct-tipo').forEach(b => {
                    b.className = 'btn-filter-ct-tipo px-2.5 py-1 rounded-lg text-slate-700 hover:text-slate-900 transition';
                });
                e.currentTarget.className = 'btn-filter-ct-tipo px-2.5 py-1 rounded-lg bg-indigo-600 text-white font-bold transition';

                renderContactsModalList();
            });
        });

        if (searchContactInput) {
            let ctSearchTimeout;
            searchContactInput.addEventListener('input', (e) => {
                clearTimeout(ctSearchTimeout);
                ctSearchTimeout = setTimeout(() => {
                    state.contactsSearchQuery = e.target.value.toLowerCase();
                    renderContactsModalList();
                }, 200);
            });
        }

        // Minimizar chat e voltar ao Dashboard Central
        if (btnMinimizeChat) {
            btnMinimizeChat.addEventListener('click', () => {
                showDashboardView();
            });
        }

        // Sincronização instantânea ao voltar o foco para a aba
        document.addEventListener('visibilitychange', () => {
            if (!document.hidden) {
                if (state.activeConversation && state.activeConversation.id && state.activeConversation.account_id) {
                    loadMessages(state.activeConversation.account_id, state.activeConversation.id, true);
                }
                loadConversations();
            }
        });
        window.addEventListener('focus', () => {
            if (state.activeConversation && state.activeConversation.id && state.activeConversation.account_id) {
                loadMessages(state.activeConversation.account_id, state.activeConversation.id, true);
            }
            loadConversations();
        });
    }

    // ==========================================
    // EXPANSÃO AUTOMÁTICA DE ATALHOS
    // ==========================================

    function expandQuickRepliesInInput() {
        let val = messageInput.value;
        if (!val || !state.quickReplies || state.quickReplies.length === 0) return;

        state.quickReplies.forEach(qr => {
            if (qr.atalho) {
                const regex = new RegExp(qr.atalho.replace('/', '\\/'), 'gi');
                if (regex.test(val)) {
                    val = val.replace(regex, qr.conteudo);
                }
            }
        });

        messageInput.value = val;
    }

    // ==========================================
    // CARREGAMENTO DE CONVERSAS & PERMISSOES
    // ==========================================

    // MAPA DE NOMES E CORES DE DEPARTAMENTO
    const DEPT_STYLE_MAP = {
        'FISCAL': 'bg-teal-100 text-teal-800 border border-teal-200',
        'PESSOAL': 'bg-indigo-100 text-indigo-800 border border-indigo-200',
        'CONTABIL': 'bg-emerald-100 text-emerald-800 border border-emerald-200',
        'SOCIETARIO': 'bg-amber-100 text-amber-800 border border-amber-200',
        'DIRETORIA': 'bg-sky-100 text-sky-800 border border-sky-200'
    };

    const DEPT_NAME_MAP = {
        'DIRETORIA': 'Diretoria',
        'SOCIETARIO': 'Societário',
        'PESSOAL': 'Pessoal',
        'FISCAL': 'Fiscal',
        'CONTABIL': 'Contábil'
    };

    // ==========================================
    // ALTERNÂNCIA DE MODO (DASHBOARD VS CHAT ATIVO)
    // ==========================================

    function showDashboardView() {
        state.isDashboardView = true;
        state.activeConversation = null;

        if (dashboardContainer) {
            dashboardContainer.classList.remove('hidden');
        }
        if (activeHeader) {
            activeHeader.classList.add('hidden');
            activeHeader.classList.remove('flex');
        }
        if (messagesContainer) {
            messagesContainer.classList.add('hidden');
        }
        if (composerContainer) {
            composerContainer.classList.add('hidden');
        }

        // Reseta destaque dos cards na coluna lateral
        if (convListContainer) {
            convListContainer.querySelectorAll('.conv-card').forEach(card => {
                card.className = 'conv-card p-3 cursor-pointer hover:bg-slate-100 transition border-l-4 border-transparent bg-white';
            });
        }

        // Reseta painel Raio-X
        if (raioxContainer) {
            raioxContainer.innerHTML = `
                <div class="flex flex-col items-center justify-center h-full text-center text-slate-400 text-xs p-4">
                    <div class="w-12 h-12 rounded-2xl bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center mx-auto mb-2 text-xl font-bold">
                        📊
                    </div>
                    <p class="font-bold text-slate-700 text-xs mb-1">Painel do Departamento</p>
                    <p class="text-[11px] text-slate-500">Selecione um atendimento na grade central ou na lista à esquerda para carregar a Ficha do Cliente.</p>
                </div>
            `;
        }

        renderDashboardGrid(state.currentConversationsList || []);
    }

    function showChatView() {
        state.isDashboardView = false;
        if (dashboardContainer) {
            dashboardContainer.classList.add('hidden');
        }
        if (activeHeader) {
            activeHeader.classList.remove('hidden');
            activeHeader.classList.add('flex');
        }
        if (messagesContainer) {
            messagesContainer.classList.remove('hidden');
        }
        if (composerContainer) {
            composerContainer.classList.remove('hidden');
        }
    }

    function renderDashboardGrid(conversations) {
        if (!dashboardCardsGrid) return;

        const areaTitle = state.currentArea === 'ALL' ? 'Painel Geral — Todos os Departamentos' : `Painel Geral — Setor ${DEPT_NAME_MAP[state.currentArea] || state.currentArea}`;
        if (dashboardTitle) dashboardTitle.innerText = areaTitle;

        const countText = `${conversations.length} Atendimento${conversations.length !== 1 ? 's' : ''}`;
        if (dashboardCountBadge) dashboardCountBadge.innerText = countText;

        if (conversations.length === 0) {
            dashboardCardsGrid.innerHTML = `
                <div class="col-span-full bg-white p-8 rounded-2xl border border-slate-200/90 text-center shadow-2xs space-y-2">
                    <div class="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 font-bold text-xl flex items-center justify-center mx-auto mb-1">
                        ✨
                    </div>
                    <h3 class="text-sm font-bold text-slate-800">Nenhum atendimento pendente neste filtro</h3>
                    <p class="text-xs text-slate-500">Tudo em dia por aqui! Novas mensagens do WhatsApp aparecerão automaticamente nesta grade.</p>
                </div>
            `;
            return;
        }

        let html = '';
        conversations.forEach(c => {
            const timeAgo = formatTimeAgo(c.last_activity_at);
            const initial = (c.client_name || '?').charAt(0).toUpperCase();
            const deptStyle = DEPT_STYLE_MAP[c.area_key] || 'bg-slate-100 text-slate-700 border border-slate-200';
            
            const assigneeName = (c.assignee && c.assignee.name) ? c.assignee.name : (c.auto_assigned ? state.userName : null);
            const assigneeBadge = assigneeName
                ? `<span class="px-2 py-0.5 text-[9.5px] font-semibold rounded-md bg-emerald-50 text-emerald-800 border border-emerald-200">👤 ${escapeHtml(assigneeName)}</span>`
                : '<span class="px-2 py-0.5 text-[9.5px] font-semibold rounded-md bg-slate-100 text-slate-600 border border-slate-200">👤 Livre</span>';

            html += `
                <div 
                    data-id="${c.id}" 
                    data-acc="${c.account_id}" 
                    class="dashboard-card bg-white hover:bg-slate-50 border border-slate-200/90 rounded-2xl p-4 cursor-pointer transition-all duration-200 shadow-2xs hover:shadow-md hover:border-indigo-300 flex flex-col justify-between space-y-3 group"
                >
                    <div>
                        <div class="flex items-start justify-between gap-2">
                            <div class="flex items-center space-x-2.5 min-w-0">
                                <div class="w-9 h-9 rounded-xl bg-gradient-to-tr from-indigo-600 to-teal-500 text-white font-bold text-sm flex items-center justify-center shrink-0 shadow-xs group-hover:scale-105 transition-transform">
                                    ${initial}
                                </div>
                                <div class="min-w-0">
                                    <h4 class="text-xs font-bold text-slate-800 truncate group-hover:text-indigo-600 transition-colors">${escapeHtml(c.client_name)}</h4>
                                    <span class="text-[10px] text-slate-400 font-mono">${escapeHtml(c.client_phone || '--')}</span>
                                </div>
                            </div>
                            <span class="text-[10px] text-slate-400 font-mono shrink-0">${timeAgo}</span>
                        </div>
                        <p class="text-xs text-slate-600 line-clamp-2 mt-2 bg-slate-50/90 p-2 rounded-lg border border-slate-200/60 font-medium">
                            "${escapeHtml(c.last_message || 'Sem mensagens no histórico')}"
                        </p>
                    </div>

                    <div class="flex items-center justify-between border-t border-slate-100 pt-2.5">
                        <div class="flex items-center space-x-1.5">
                            <span class="px-2 py-0.5 text-[9.5px] font-extrabold rounded-md ${deptStyle}">
                                ${c.area_nome}
                            </span>
                            ${assigneeBadge}
                        </div>
                        ${c.unread_count > 0 ? `<span class="px-2 py-0.5 text-[10px] font-extrabold rounded-full bg-emerald-500 text-white shadow-xs animate-pulse">${c.unread_count} nova${c.unread_count > 1 ? 's' : ''}</span>` : ''}
                    </div>
                </div>
            `;
        });

        dashboardCardsGrid.innerHTML = html;

        dashboardCardsGrid.querySelectorAll('.dashboard-card').forEach(card => {
            card.addEventListener('click', () => {
                const convId = parseInt(card.getAttribute('data-id'));
                const accId = parseInt(card.getAttribute('data-acc'));
                const convObj = conversations.find(c => c.id === convId && c.account_id === accId);
                if (convObj) selectConversation(convObj);
            });
        });
    }

    // ==========================================
    // CARREGAMENTO DE CONVERSAS & PERMISSOES
    // ==========================================

    async function loadConversations() {
        try {
            const params = new URLSearchParams({
                area: state.currentArea,
                status_filter: state.currentStatus,
                query: state.searchQuery
            });

            const res = await fetch(`/api/central/conversas?${params.toString()}`);
            const data = await res.json();

            if (data.status === 'success') {
                state.userName = data.user_name || 'Atendente';
                if (attendantNameDisplay) {
                    attendantNameDisplay.innerText = state.userName;
                }
                state.userAllowedAreas = data.areas_permitidas || [];
                state.currentConversationsList = data.conversations || [];
                renderDepartmentTabs();
                renderConversationsList(state.currentConversationsList);
                if (!state.activeConversation || state.isDashboardView) {
                    renderDashboardGrid(state.currentConversationsList);
                }
            } else {
                renderConversationsError(data?.detail || 'Erro ao carregar atendimentos.');
            }
        } catch (err) {
            console.error('Erro ao carregar conversas:', err);
            renderConversationsError('Falha de conexão com a Central de Atendimento.');
        }
    }

    function renderConversationsError(msg) {
        if (convListContainer) {
            convListContainer.innerHTML = `
                <div class="p-6 text-center text-slate-500 text-xs">
                    <p class="font-bold text-amber-600 mb-1">⚠️ ${escapeHtml(msg)}</p>
                    <button onclick="window.location.reload()" class="mt-2 px-3 py-1 bg-indigo-600 text-white rounded text-[11px] font-semibold hover:bg-indigo-700 transition">
                        Atualizar Página
                    </button>
                </div>
            `;
        }
    }

    function renderDepartmentTabs() {
        if (!state.userAllowedAreas || state.userAllowedAreas.length === 0) return;

        let totalCount = 0;
        state.userAllowedAreas.forEach(a => {
            totalCount += (a.count || 0);
        });

        const isAllActive = state.currentArea === 'ALL';
        const allBadgeStyle = totalCount > 0 
            ? (isAllActive ? 'bg-white text-indigo-700 font-extrabold' : 'bg-emerald-500 text-white font-extrabold shadow-xs animate-pulse')
            : 'bg-slate-200/80 text-slate-500';

        let html = `
            <div class="grid grid-cols-3 gap-1.5">
                <button data-area="ALL" class="dept-tab px-1.5 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-between truncate ${
                    isAllActive 
                        ? 'bg-indigo-600 text-white border-indigo-600 font-bold shadow-sm' 
                        : 'bg-white text-slate-600 border-slate-200 hover:text-indigo-600 hover:bg-slate-100'
                }">
                    <span class="truncate">Todos</span>
                    <span class="ml-1 px-1.5 py-0.5 text-[9.5px] rounded-full shrink-0 ${allBadgeStyle}">${totalCount}</span>
                </button>
        `;

        state.userAllowedAreas.forEach(area => {
            const isActive = state.currentArea === area.key;
            const cCount = area.count || 0;
            const badgeStyle = cCount > 0
                ? (isActive ? 'bg-white text-indigo-700 font-extrabold' : 'bg-emerald-500 text-white font-extrabold shadow-xs animate-pulse')
                : 'bg-slate-200/80 text-slate-500';

            html += `
                <button data-area="${area.key}" class="dept-tab px-1.5 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-between truncate ${
                    isActive 
                        ? 'bg-indigo-600 text-white border-indigo-600 font-bold shadow-sm' 
                        : 'bg-white text-slate-600 border-slate-200 hover:text-indigo-600 hover:bg-slate-100'
                }">
                    <span class="truncate">${area.nome}</span>
                    <span class="ml-1 px-1.5 py-0.5 text-[9.5px] rounded-full shrink-0 ${badgeStyle}">${cCount}</span>
                </button>
            `;
        });

        html += '</div>';

        deptTabsContainer.innerHTML = html;

        deptTabsContainer.querySelectorAll('.dept-tab').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const selectedArea = e.currentTarget.getAttribute('data-area');
                state.currentArea = selectedArea;
                loadConversations();
            });
        });
    }

    function renderConversationsList(conversations) {
        if (conversations.length === 0) {
            convListContainer.innerHTML = `
                <div class="p-6 text-center text-slate-500 text-xs">
                    Nenhum atendimento encontrado neste filtro.
                </div>
            `;
            return;
        }

        let html = '';
        conversations.forEach(c => {
            const isActive = state.activeConversation && state.activeConversation.id === c.id && state.activeConversation.account_id === c.account_id;
            const timeAgo = formatTimeAgo(c.last_activity_at);
            const initial = (c.client_name || '?').charAt(0).toUpperCase();

            html += `
                <div 
                    data-id="${c.id}" 
                    data-acc="${c.account_id}" 
                    class="conv-card p-3 cursor-pointer hover:bg-slate-100 transition border-l-4 ${
                        isActive ? 'bg-indigo-50/80 border-indigo-600 shadow-sm' : 'border-transparent bg-white'
                    }"
                >
                    <div class="flex items-start space-x-3">
                        <div class="w-8.5 h-8.5 rounded-full bg-indigo-100 text-indigo-700 font-bold text-xs flex items-center justify-center shrink-0 mt-0.5 border border-indigo-200">
                            ${initial}
                        </div>
                        <div class="flex-1 min-w-0">
                            <div class="flex items-center justify-between">
                                <h4 class="text-xs font-bold text-slate-800 truncate">${escapeHtml(c.client_name)}</h4>
                                <span class="text-[10px] text-slate-400 font-mono">${timeAgo}</span>
                            </div>
                            <p class="text-[11px] text-slate-500 truncate mt-0.5">${escapeHtml(c.last_message || 'Sem mensagens')}</p>
                            <div class="flex items-center space-x-1.5 mt-1.5">
                                <span class="px-1.5 py-0.5 text-[9px] font-bold rounded bg-slate-100 text-slate-600 border border-slate-200">
                                    ${c.area_nome}
                                </span>
                                ${c.unread_count > 0 ? `<span class="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-emerald-500 text-white">${c.unread_count}</span>` : ''}
                            </div>
                        </div>
                    </div>
                </div>
            `;
        });

        convListContainer.innerHTML = html;

        convListContainer.querySelectorAll('.conv-card').forEach(card => {
            card.addEventListener('click', () => {
                const convId = parseInt(card.getAttribute('data-id'));
                const accId = parseInt(card.getAttribute('data-acc'));
                const convObj = conversations.find(c => c.id === convId && c.account_id === accId);
                if (convObj) selectConversation(convObj);
            });
        });
    }

    // ==========================================
    // SELECAO E MENSAGENS DO CHAT ATIVO
    // ==========================================

    function selectConversation(conv) {
        state.activeConversation = conv;
        showChatView();
        
        // Atualizar Header
        avatarEl.innerText = (conv.client_name || '?').charAt(0).toUpperCase();
        nameEl.innerText = conv.client_name;
        phoneEl.innerText = conv.client_phone || '--';
        areaBadgeEl.innerText = conv.area_nome;

        if (activeAssigneeBadge) {
            const assigneeName = (conv.assignee && conv.assignee.name) ? conv.assignee.name : (conv.auto_assigned ? state.userName : null);
            if (assigneeName) {
                activeAssigneeBadge.innerText = `👤 Atribuído: ${assigneeName}`;
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200";
            } else {
                activeAssigneeBadge.innerText = "👤 Livre (Atribui ao responder)";
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-slate-100 text-slate-600 border border-slate-200";
            }
        }

        chatActionsEl.classList.remove('hidden');
        chatActionsEl.classList.add('flex');
        composerContainer.classList.remove('hidden');

        toggleResolveBtn.innerText = conv.status === 'resolved' ? '🔄 Reabrir' : '✅ Encerrar';
        toggleResolveBtn.className = conv.status === 'resolved'
            ? 'px-3.5 py-1.5 bg-slate-700 hover:bg-slate-600 text-white text-xs font-bold rounded-xl transition'
            : 'px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-xs transition';

        // Carregar Mensagens e Raio-X
        loadMessages(conv.account_id, conv.id);
        loadClientRaioX(conv.client_phone);
        loadAccountAgents(conv.account_id);

        loadConversations();
    }

    async function loadAccountAgents(accountId) {
        const container = document.getElementById('container-agents-items');
        if (!container) return;

        container.innerHTML = '<div class="px-3 py-2 text-xs text-slate-400 italic">Carregando agentes...</div>';

        try {
            const res = await fetch(`/api/central/agentes/${accountId}`);
            const data = await res.json();
            if (data.status === 'success' && data.agents && data.agents.length > 0) {
                let html = `
                    <button type="button" data-agent-id="0" class="btn-assign-agent-item w-full text-left px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 font-medium transition flex items-center gap-1.5">
                        <span>👤 Deixar Livre (Desatribuir)</span>
                    </button>
                `;
                data.agents.forEach(ag => {
                    const isCurrent = state.activeConversation && state.activeConversation.assignee && (state.activeConversation.assignee.id === ag.id || state.activeConversation.assignee.name === ag.name);
                    html += `
                        <button type="button" data-agent-id="${ag.id}" class="btn-assign-agent-item w-full text-left px-3 py-1.5 text-xs text-slate-800 hover:bg-indigo-50 font-medium transition flex items-center justify-between group/item ${isCurrent ? 'bg-indigo-50/80 text-indigo-700 font-bold' : ''}">
                            <span class="truncate">👤 ${escapeHtml(ag.name)}</span>
                            ${isCurrent ? '<span class="text-[10px] text-emerald-600 font-bold">✓</span>' : ''}
                        </button>
                    `;
                });
                container.innerHTML = html;

                container.querySelectorAll('.btn-assign-agent-item').forEach(btn => {
                    btn.addEventListener('click', (e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        const agId = parseInt(btn.getAttribute('data-agent-id'));
                        handleAssignAgent(agId > 0 ? agId : null);
                    });
                });
            } else {
                container.innerHTML = `
                    <button type="button" data-agent-id="0" class="btn-assign-agent-item w-full text-left px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 font-medium transition flex items-center gap-1.5">
                        <span>👤 Deixar Livre (Desatribuir)</span>
                    </button>
                    <div class="px-3 py-1.5 text-[11px] text-slate-400 italic">Nenhum agente cadastrado nesta conta.</div>
                `;
                container.querySelectorAll('.btn-assign-agent-item').forEach(btn => {
                    btn.addEventListener('click', (e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        handleAssignAgent(null);
                    });
                });
            }
        } catch (err) {
            console.error('Erro ao carregar agentes da conta:', err);
            container.innerHTML = '<div class="px-3 py-2 text-xs text-red-500 italic">Erro ao carregar agentes.</div>';
        }
    }

    async function handleAssignAgent(agentId) {
        if (!state.activeConversation) return;

        try {
            const res = await fetch(`/api/central/conversas/${state.activeConversation.account_id}/${state.activeConversation.id}/atribuir-agente`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ agent_id: agentId })
            });
            const data = await res.json();
            if (data.status === 'success') {
                await loadConversations();
                if (state.activeConversation) {
                    const updated = (state.currentConversationsList || []).find(c => c.id === state.activeConversation.id && c.account_id === state.activeConversation.account_id);
                    if (updated) {
                        selectConversation(updated);
                    } else {
                        loadAccountAgents(state.activeConversation.account_id);
                    }
                }
            }
        } catch (err) {
            console.error('Erro ao reatribuir agente:', err);
        }
    }

    let lastRenderedMessagesCount = 0;
    let lastRenderedSignature = null;

    function startPolling() {
        if (state.messagesPollingTimer) clearInterval(state.messagesPollingTimer);
        if (state.conversationsPollingTimer) clearInterval(state.conversationsPollingTimer);

        // Polling para o Chat Ativo (2.0 segundos em foreground, pausa em background)
        state.messagesPollingTimer = setInterval(async () => {
            if (document.hidden) return;
            if (state.activeConversation && state.activeConversation.id && state.activeConversation.account_id) {
                if (state.isPollingMessages) return;
                state.isPollingMessages = true;
                try {
                    await loadMessages(state.activeConversation.account_id, state.activeConversation.id, true);
                } finally {
                    state.isPollingMessages = false;
                }
            }
        }, 2000);

        // Polling para a Grade / Lista de Conversas (5.0 segundos em foreground, pausa em background)
        state.conversationsPollingTimer = setInterval(async () => {
            if (document.hidden) return;
            if (state.isPollingConversations) return;
            state.isPollingConversations = true;
            try {
                await loadConversations();
            } finally {
                state.isPollingConversations = false;
            }
        }, 5000);
    }

    async function loadMessages(accId, convId, isSilent = false) {
        try {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/mensagens`);
            const data = await res.json();
            if (data.status === 'success') {
                const msgs = data.payload || [];
                const currentLastMsg = msgs.length > 0 ? msgs[msgs.length - 1] : null;
                const currentLastId = currentLastMsg ? currentLastMsg.id : null;
                const totalAtts = msgs.reduce((acc, m) => acc + (m.attachments ? m.attachments.length : 0), 0);
                const lastMsgContentLen = currentLastMsg && currentLastMsg.content ? currentLastMsg.content.length : 0;
                const currentSignature = `${msgs.length}_${currentLastId}_${totalAtts}_${lastMsgContentLen}`;

                if (isSilent && msgs.length === 0 && lastRenderedMessagesCount > 0) return;
                if (isSilent && currentSignature === lastRenderedSignature) {
                    return;
                }
                lastRenderedMessagesCount = msgs.length;
                lastRenderedSignature = currentSignature;
                renderMessages(msgs);
            }
        } catch (err) {
            console.error('Erro ao carregar mensagens:', err);
        }
    }

    function renderMessageBody(m, isOutgoing) {
        const rawContent = m.content;
        const isUnsupported = (m.content_attributes && m.content_attributes.is_unsupported) || 
                              (rawContent && String(rawContent).toLowerCase().includes('this message is unavailable'));
        
        let bodyHtml = '';

        if (isUnsupported) {
            return `
                <div class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg ${isOutgoing ? 'bg-emerald-700/60 text-emerald-100' : 'bg-slate-100 text-slate-600'} text-[11px] italic border ${isOutgoing ? 'border-emerald-500/40' : 'border-slate-200'}">
                    <span>✨</span>
                    <span>Reação / Figurinha / Mídia efêmera do WhatsApp</span>
                </div>
            `;
        }

        // Texto da mensagem (oculta se for 'None', nulo ou apenas placeholder)
        if (rawContent && String(rawContent).trim() !== '' && String(rawContent).trim().toLowerCase() !== 'none') {
            let formattedText = escapeHtml(rawContent);
            // Transformar links em <a> clicáveis
            formattedText = formattedText.replace(
                /(https?:\/\/[^\s]+)/g,
                `<a href="$1" target="_blank" rel="noopener noreferrer" class="${isOutgoing ? 'text-amber-200 underline' : 'text-indigo-600 underline hover:text-indigo-800'} font-semibold break-all">$1</a>`
            );
            bodyHtml += `<div class="whitespace-pre-wrap leading-relaxed">${formattedText}</div>`;
        }

        // Renderização de Anexos (Imagens, Áudios, PDFs, Documentos)
        const attachments = m.attachments || [];
        if (attachments && attachments.length > 0) {
            let attsHtml = '<div class="flex flex-col gap-1.5 mt-1.5">';
            attachments.forEach(att => {
                const fileType = (att.file_type || '').toLowerCase();
                const ext = (att.extension || '').toLowerCase();
                const url = att.data_url || att.file_url || att.thumb_url || '';
                const thumb = att.thumb_url || url;

                if (!url) return;

                if (fileType === 'image' || ['jpg', 'jpeg', 'png', 'webp', 'gif'].includes(ext)) {
                    attsHtml += `
                        <div class="relative group mt-1">
                            <a href="${url}" target="_blank" rel="noopener noreferrer" class="block overflow-hidden rounded-xl border ${isOutgoing ? 'border-emerald-500/40' : 'border-slate-200'}">
                                <img src="${thumb}" alt="Foto" class="max-h-64 max-w-full rounded-xl object-contain hover:scale-[1.02] transition-transform duration-200 bg-black/5" loading="lazy" />
                            </a>
                            <a href="${url}" target="_blank" class="text-[10px] ${isOutgoing ? 'text-emerald-100' : 'text-indigo-600'} font-semibold flex items-center gap-1 mt-1 hover:underline">
                                <span>🔍</span> Ver imagem ampliada
                            </a>
                        </div>
                    `;
                } else if (fileType === 'audio' || fileType === 'voice' || ['ogg', 'oga', 'opus', 'mp3', 'wav', 'm4a', 'aac', 'weba', 'flac'].includes(ext) || /\.(mp3|ogg|oga|opus|m4a|aac|wav|amr|weba|flac)(\?.*)?$/i.test(url)) {
                    attsHtml += `
                        <div class="mt-1 p-1 bg-black/10 rounded-xl">
                            <audio controls src="${url}" class="w-full max-w-xs h-9"></audio>
                        </div>
                    `;
                } else {
                    // Documentos (PDF, DOCX, Planilhas, etc.)
                    const fileName = att.file_name || `Arquivo_${ext.toUpperCase() || 'DOCUMENTO'}`;
                    attsHtml += `
                        <a href="${url}" target="_blank" rel="noopener noreferrer" class="flex items-center gap-2 p-2.5 rounded-xl ${isOutgoing ? 'bg-emerald-700/50 hover:bg-emerald-700/80 text-white' : 'bg-slate-50 hover:bg-slate-100 text-slate-800'} border ${isOutgoing ? 'border-emerald-500/50' : 'border-slate-200'} transition group shadow-2xs">
                            <span class="text-base shrink-0">📄</span>
                            <div class="min-w-0 flex-1">
                                <p class="text-xs font-bold truncate group-hover:underline">${escapeHtml(fileName)}</p>
                                <span class="text-[9.5px] ${isOutgoing ? 'text-emerald-200' : 'text-slate-400'} font-mono">${(att.file_size ? `${Math.round(att.file_size / 1024)} KB` : 'Baixar Documento')}</span>
                            </div>
                            <span class="text-xs shrink-0 font-bold ${isOutgoing ? 'text-emerald-200' : 'text-indigo-600'}">⬇</span>
                        </a>
                    `;
                }
            });
            attsHtml += '</div>';
            bodyHtml += attsHtml;
        }

        return bodyHtml || '<div class="italic text-slate-400 text-xs">[Mensagem sem texto]</div>';
    }

    function renderMessages(messages) {
        if (messages.length === 0) {
            messagesContainer.innerHTML = '<div class="text-center text-slate-500 text-xs py-8">Nenhuma mensagem registrada nesta conversa.</div>';
            return;
        }

        let html = '';
        messages.forEach(m => {
            const isPrivate = m.private;
            const isOutgoing = m.message_type === 1; // 1 = outgoing
            const createdTime = formatTime(m.created_at);

            if (isPrivate) {
                // Nota Privada (Amarelo / Amber Suave)
                const senderName = m.sender && m.sender.name ? m.sender.name : (state.userName || 'Atendente');
                html += `
                    <div class="flex justify-center my-2">
                        <div class="max-w-md w-full bg-amber-50 border border-amber-200/80 rounded-xl p-3 text-amber-950 text-xs shadow-sm">
                            <div class="flex items-center justify-between mb-1 text-[10px] text-amber-800 font-bold border-b border-amber-200 pb-1">
                                <span>🔒 NOTA PRIVADA (Equipe) — ${escapeHtml(senderName)}</span>
                                <span class="font-mono text-amber-700/80">${createdTime}</span>
                            </div>
                            ${renderMessageBody(m, false)}
                        </div>
                    </div>
                `;
            } else if (isOutgoing) {
                // Mensagem Enviada (Atendente / WhatsApp Verde Vibrante)
                const senderName = m.sender && m.sender.name ? m.sender.name : (state.userName || 'Atendente');
                html += `
                    <div class="flex justify-end my-1.5">
                        <div class="max-w-md bg-emerald-600 text-white rounded-2xl rounded-tr-none px-4 py-2.5 text-xs shadow-md shadow-emerald-600/10">
                            <div class="text-[10px] font-bold text-emerald-100 mb-1 text-right flex items-center justify-end gap-1">
                                <span>👤 ${escapeHtml(senderName)}</span>
                            </div>
                            ${renderMessageBody(m, true)}
                            <div class="text-[9px] text-emerald-100/80 text-right mt-1 font-mono">${createdTime}</div>
                        </div>
                    </div>
                `;
            } else {
                // Mensagem Recebida (Cliente / Branco Limpo com Borda)
                const senderName = m.sender && m.sender.name ? m.sender.name : 'Cliente';
                html += `
                    <div class="flex justify-start my-1.5">
                        <div class="max-w-md bg-white border border-slate-200 text-slate-800 rounded-2xl rounded-tl-none px-4 py-2.5 text-xs shadow-sm">
                            <div class="text-[10px] font-bold text-indigo-600 mb-1">${escapeHtml(senderName)}</div>
                            ${renderMessageBody(m, false)}
                            <div class="text-[9px] text-slate-400 text-right mt-1 font-mono">${createdTime}</div>
                        </div>
                    </div>
                `;
            }
        });

        messagesContainer.innerHTML = html;
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    // ==========================================
    // ENVIO DE MENSAGENS, NOTAS E ATRIBUIÇÃO AUTOMÁTICA
    // ==========================================

    async function handleSendMessage(e) {
        if (e) e.preventDefault();
        if (!state.activeConversation) return;

        expandQuickRepliesInInput();
        const content = messageInput.value.trim();
        if (!content) return;

        // Atribuição automática imediata na interface
        state.activeConversation.assignee = { name: state.userName };
        state.activeConversation.auto_assigned = true;
        if (activeAssigneeBadge) {
            activeAssigneeBadge.innerText = `👤 Atribuído: ${state.userName}`;
            activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200";
        }

        try {
            const res = await fetch(`/api/central/conversas/${state.activeConversation.account_id}/${state.activeConversation.id}/responder`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    content: content,
                    is_private: state.isPrivateNote
                })
            });

            const wasPrivate = state.isPrivateNote;
            if (wasPrivate) {
                setComposerMode(false);
            }

            const data = await res.json();
            if (data.status === 'success') {
                messageInput.value = '';
                loadMessages(state.activeConversation.account_id, state.activeConversation.id);
            } else {
                if (wasPrivate) setComposerMode(true);
                if (typeof showToast === 'function') {
                    showToast('Erro ao enviar', data.detail || 'Falha no servidor', 'error');
                }
            }
        } catch (err) {
            console.error('Erro ao enviar resposta:', err);
        }
    }

    function setComposerMode(isPrivate) {
        state.isPrivateNote = isPrivate;
        if (isPrivate) {
            composerModePrivateBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-amber-600 text-white transition flex items-center gap-1';
            composerModePublicBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
            messageInput.placeholder = 'Digite uma NOTA PRIVADA visível apenas para a equipe...';
        } else {
            composerModePublicBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-emerald-600 text-white transition flex items-center gap-1';
            composerModePrivateBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
            messageInput.placeholder = 'Digite sua resposta pública para o cliente (WhatsApp)...';
        }
    }

    // ==========================================
    // ACOES DE CONVERSA (STATUS & TRANSFERENCIA)
    // ==========================================

    async function handleToggleResolve() {
        if (!state.activeConversation) return;
        const newStatus = state.activeConversation.status === 'resolved' ? 'open' : 'resolved';

        try {
            const res = await fetch(`/api/central/conversas/${state.activeConversation.account_id}/${state.activeConversation.id}/status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: newStatus })
            });
            const data = await res.json();
            if (data.status === 'success') {
                state.activeConversation.status = newStatus;
                if (newStatus === 'resolved') {
                    showDashboardView();
                } else {
                    selectConversation(state.activeConversation);
                }
                loadConversations();
                if (typeof showToast === 'function') {
                    showToast('Status Atualizado', newStatus === 'resolved' ? 'Atendimento encerrado.' : 'Atendimento reaberto.', 'info');
                }
            }
        } catch (err) {
            console.error('Erro ao alterar status:', err);
        }
    }

    async function handleTransfer(targetArea) {
        if (!state.activeConversation) return;

        try {
            const res = await fetch(`/api/central/conversas/${state.activeConversation.account_id}/${state.activeConversation.id}/transferir`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ target_area: targetArea })
            });
            const data = await res.json();
            if (data.status === 'success') {
                if (typeof showToast === 'function') {
                    showToast('Transferência Realizada', `Conversa transferida para o setor ${targetArea}.`, 'success');
                }
                showDashboardView();
                loadConversations();
            }
        } catch (err) {
            console.error('Erro ao transferir:', err);
        }
    }

    function setStatusFilter(status) {
        state.currentStatus = status;
        if (status === 'open') {
            statusFilterOpenBtn.className = 'flex-1 py-1.5 text-xs font-bold rounded-lg bg-indigo-600 text-white shadow-sm transition';
            statusFilterResolvedBtn.className = 'flex-1 py-1.5 text-xs font-semibold rounded-lg text-slate-600 hover:text-slate-900 transition';
        } else {
            statusFilterResolvedBtn.className = 'flex-1 py-1.5 text-xs font-bold rounded-lg bg-indigo-600 text-white shadow-sm transition';
            statusFilterOpenBtn.className = 'flex-1 py-1.5 text-xs font-semibold rounded-lg text-slate-600 hover:text-slate-900 transition';
        }
        loadConversations();
    }

    // ==========================================
    // RAIO-X DO CLIENTE SAAS
    // ==========================================

    async function loadClientRaioX(phone) {
        try {
            const res = await fetch(`/api/central/cliente-info?phone=${encodeURIComponent(phone || '')}`);
            const data = await res.json();
            renderClientRaioX(data, phone);
        } catch (err) {
            console.error('Erro ao carregar Raio-X:', err);
        }
    }

    function renderClientRaioX(data, currentPhone) {
        if (!data || data.status === 'not_found' || (!data.cliente && !data.contato)) {
            const availableClients = data.clientes_disponiveis || [];
            let clientOptionsHtml = '<option value="">-- Vincular a Cliente Cadastrado --</option>';
            availableClients.forEach(cl => {
                clientOptionsHtml += `<option value="${cl.id}">${escapeHtml(cl.nome)}</option>`;
            });

            raioxContainer.innerHTML = `
                <div class="space-y-4 text-xs">
                    <div class="bg-amber-50/90 border border-amber-200/90 rounded-2xl p-4 text-center shadow-xs">
                        <div class="w-10 h-10 rounded-2xl bg-amber-500/15 border border-amber-400/30 text-amber-700 flex items-center justify-center mx-auto mb-2 text-lg font-bold">⚠️</div>
                        <h4 class="font-bold text-amber-950 text-xs">Contato Não Cadastrado</h4>
                        <p class="text-[11px] text-amber-800 mt-1 font-mono">${currentPhone || '--'}</p>
                    </div>

                    <div class="bg-white p-3.5 border border-slate-200 rounded-xl space-y-3 shadow-xs">
                        <span class="text-[10px] font-bold text-slate-500 uppercase block tracking-wider">Ações Rápidas de Cadastro:</span>
                        <button id="btn-quick-create-contact" class="w-full py-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs rounded-xl shadow-xs transition flex items-center justify-center gap-1.5">
                            <span>➕ Cadastrar Novo Contato</span>
                        </button>
                    </div>
                </div>
            `;

            const btnQuickCreate = document.getElementById('btn-quick-create-contact');
            if (btnQuickCreate) {
                btnQuickCreate.addEventListener('click', () => {
                    const clientName = state.activeConversation ? state.activeConversation.client_name : '';
                    openContactsModal({
                        nome: clientName,
                        telefone: currentPhone
                    });
                });
            }
            return;
        }

        const ct = data.contato;
        const c = data.cliente;

        let html = '<div class="space-y-4 text-xs">';

        // SE TIVER CONTATO CADASTRADO: CRACHÁ DO CONTATO
        if (ct) {
            const tipoBadges = {
                'CLIENTE_VINCULADO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-emerald-100 text-emerald-800 border border-emerald-200">👤 Cliente</span>',
                'FORNECEDOR': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-indigo-100 text-indigo-800 border border-indigo-200">🏭 Fornecedor</span>',
                'PARCEIRO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-sky-100 text-sky-800 border border-sky-200">🤝 Parceiro</span>',
                'ORGAO_PUBLICO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-amber-100 text-amber-800 border border-amber-200">🏛️ Órgão Público</span>',
                'PROSPECT': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-purple-100 text-purple-800 border border-purple-200">🎯 Prospect</span>',
                'OUTROS': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-slate-100 text-slate-700 border border-slate-200">📌 Outros</span>'
            };

            html += `
                <div class="bg-gradient-to-br from-indigo-50/80 via-white to-slate-50 p-3.5 rounded-2xl border border-indigo-200/80 shadow-xs space-y-2">
                    <div class="flex items-center justify-between border-b border-indigo-100 pb-2">
                        <div class="flex items-center space-x-2">
                            <div class="w-8 h-8 rounded-xl bg-indigo-600 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                                ${(ct.nome || 'C').charAt(0).toUpperCase()}
                            </div>
                            <div>
                                <h4 class="font-bold text-slate-800 text-xs leading-tight">${escapeHtml(ct.nome)}</h4>
                                <span class="text-[10px] text-indigo-600 font-semibold block">${escapeHtml(ct.cargo_funcao)}</span>
                            </div>
                        </div>
                        <button id="btn-edit-current-contact" data-ct-id="${ct.id}" class="text-slate-400 hover:text-indigo-600 p-1 transition" title="Editar Contato">✏️</button>
                    </div>
                    <div class="flex items-center justify-between pt-0.5">
                        <span class="text-[10px] text-slate-500 font-mono">${escapeHtml(ct.telefone)}</span>
                        ${tipoBadges[ct.tipo] || tipoBadges['OUTROS']}
                    </div>
                </div>
            `;
        }

        // SE TIVER CLIENTE VINCULADO: FICHA COMPLETA DO CLIENTE
        if (c) {
            html += `
                <!-- CABEÇALHO DO CLIENTE -->
                <div class="text-center pb-3 border-b border-slate-200">
                    <div class="w-12 h-12 rounded-2xl bg-gradient-to-tr from-indigo-600 to-teal-500 text-white font-bold text-base flex items-center justify-center mx-auto mb-2 shadow-md">
                        ${(c.razao_social || 'C').charAt(0).toUpperCase()}
                    </div>
                    <h3 class="font-bold text-slate-800 leading-tight">${escapeHtml(c.razao_social)}</h3>
                    <p class="text-[11px] text-slate-500 mt-0.5 font-medium">${escapeHtml(c.nome_fantasia)}</p>
                    <span class="inline-block mt-2 px-2.5 py-0.5 text-[10px] font-extrabold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                        ${c.status}
                    </span>
                </div>

                <!-- DADOS CADASTRAIS DA FICHA -->
                <div class="space-y-2.5 bg-slate-50 p-3 rounded-xl border border-slate-200/80">
                    <div>
                        <span class="text-[10px] font-bold text-slate-400 uppercase block">CNPJ / CPF</span>
                        <span class="text-slate-800 font-mono font-bold">${c.cnpj}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-400 uppercase block">Responsável</span>
                        <span class="text-slate-700 font-medium">${escapeHtml(c.responsavel)}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-400 uppercase block">E-mail</span>
                        <span class="text-slate-700 truncate block font-medium">${escapeHtml(c.email)}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-400 uppercase block">Regime Tributário</span>
                        <span class="px-2 py-0.5 text-[10px] rounded bg-indigo-50 text-indigo-700 border border-indigo-200 inline-block font-semibold mt-0.5">
                            ${c.regime}
                        </span>
                    </div>
                </div>

                <!-- RESPONSAVEIS POR SETOR NO ESCRITORIO -->
                <div class="pt-2 border-t border-slate-200">
                    <span class="text-[10px] font-bold text-slate-500 uppercase block mb-2">Equipes Responsáveis:</span>
                    <div class="grid grid-cols-2 gap-1.5 text-[11px]">
                        <div class="bg-teal-50/70 p-2 rounded-lg border border-teal-200/80">
                            <span class="text-[9px] text-teal-700 font-bold block">Fiscal</span>
                            <span class="text-slate-800 font-bold">${c.setor_fiscal}</span>
                        </div>
                        <div class="bg-indigo-50/70 p-2 rounded-lg border border-indigo-200/80">
                            <span class="text-[9px] text-indigo-700 font-bold block">Pessoal</span>
                            <span class="text-slate-800 font-bold">${c.setor_pessoal}</span>
                        </div>
                        <div class="bg-emerald-50/70 p-2 rounded-lg border border-emerald-200/80">
                            <span class="text-[9px] text-emerald-700 font-bold block">Contábil</span>
                            <span class="text-slate-800 font-bold">${c.setor_contabil}</span>
                        </div>
                        <div class="bg-amber-50/70 p-2 rounded-lg border border-amber-200/80">
                            <span class="text-[9px] text-amber-700 font-bold block">Societário</span>
                            <span class="text-slate-800 font-bold">${c.setor_societario}</span>
                        </div>
                    </div>
                </div>

                <!-- ATALHOS SAAS -->
                <div class="pt-2 border-t border-slate-200 space-y-2">
                    <a href="/clientes?id=${c.id}" target="_blank" class="w-full py-2 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-bold rounded-xl border border-indigo-200 transition flex items-center justify-center gap-1 shadow-2xs">
                        <span>🔗 Abrir Ficha no SaaS</span>
                    </a>
                </div>
            `;
        }

        html += '</div>';
        raioxContainer.innerHTML = html;

        const btnEditCurrentCt = document.getElementById('btn-edit-current-contact');
        if (btnEditCurrentCt && ct) {
            btnEditCurrentCt.addEventListener('click', () => {
                openContactsModal(ct);
            });
        }
    }

    // ==========================================
    // RESPOSTAS RÁPIDAS (CADASTRO E POPOVER)
    // ==========================================

    async function loadQuickReplies() {
        try {
            const res = await fetch('/api/central/respostas-rapidas');
            const data = await res.json();
            if (data.status === 'success') {
                state.quickReplies = data.respostas || [];
                renderQuickRepliesPopover();
            }
        } catch (err) {
            console.error('Erro ao carregar respostas rápidas:', err);
        }
    }

    function renderQuickRepliesPopover() {
        if (state.quickReplies.length === 0) {
            quickItemsContainer.innerHTML = '<div class="px-2 py-1 text-[11px] text-slate-400 italic">Nenhum atalho cadastrado.</div>';
            return;
        }

        let html = '';
        state.quickReplies.forEach(qr => {
            html += `
                <button 
                    data-content="${escapeAttr(qr.conteudo)}"
                    class="btn-insert-qr w-full text-left px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100 rounded-lg transition flex items-center justify-between group"
                >
                    <span class="font-bold text-indigo-600 group-hover:text-indigo-700">${escapeHtml(qr.atalho)}</span>
                    <span class="text-[10px] text-slate-400 truncate max-w-[120px] font-medium">${escapeHtml(qr.titulo)}</span>
                </button>
            `;
        });

        quickItemsContainer.innerHTML = html;

        quickItemsContainer.querySelectorAll('.btn-insert-qr').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const text = e.currentTarget.getAttribute('data-content');
                if (text) {
                    messageInput.value = text;
                    quickDropdown.classList.add('hidden');
                    messageInput.focus();
                }
            });
        });
    }

    function renderQuickRepliesModal() {
        if (state.quickReplies.length === 0) {
            modalQuickList.innerHTML = '<div class="text-xs text-slate-500 italic">Nenhuma resposta rápida cadastrada ainda.</div>';
            return;
        }

        let html = '';
        state.quickReplies.forEach(qr => {
            html += `
                <div class="bg-slate-50 p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-2 shadow-2xs">
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-2">
                            <span class="font-bold text-xs text-indigo-600">${escapeHtml(qr.atalho)}</span>
                            <span class="text-xs text-slate-800 font-bold">${escapeHtml(qr.titulo)}</span>
                        </div>
                        <p class="text-[11px] text-slate-500 truncate mt-0.5">${escapeHtml(qr.conteudo)}</p>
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
                const qr = state.quickReplies.find(q => q.id === id);
                if (qr) {
                    qrIdInput.value = qr.id;
                    qrAtalhoInput.value = qr.atalho;
                    qrTituloInput.value = qr.titulo;
                    qrConteudoInput.value = qr.conteudo;
                    btnCancelQrEdit.classList.remove('hidden');
                }
            });
        });

        modalQuickList.querySelectorAll('.btn-delete-qr').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = btn.getAttribute('data-id');
                if (confirm('Deseja excluir esta resposta rápida?')) {
                    await fetch(`/api/central/respostas-rapidas/${id}`, { method: 'DELETE' });
                    await loadQuickReplies();
                    renderQuickRepliesModal();
                }
            });
        });
    }

    async function handleSaveQuickReply(e) {
        e.preventDefault();
        const id = qrIdInput.value;
        const payload = {
            atalho: qrAtalhoInput.value,
            titulo: qrTituloInput.value,
            conteudo: qrConteudoInput.value
        };

        try {
            const url = id ? `/api/central/respostas-rapidas/${id}` : '/api/central/respostas-rapidas';
            const method = id ? 'PUT' : 'POST';

            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            const data = await res.json();
            if (data.status === 'success') {
                resetQuickReplyForm();
                await loadQuickReplies();
                renderQuickRepliesModal();
            }
        } catch (err) {
            console.error('Erro ao salvar resposta rápida:', err);
        }
    }

    function resetQuickReplyForm() {
        qrIdInput.value = '';
        qrAtalhoInput.value = '';
        qrTituloInput.value = '';
        qrConteudoInput.value = '';
        btnCancelQrEdit.classList.add('hidden');
    }

    // ==========================================
    // TEMPLATES META WHATSAPP
    // ==========================================

    async function openMetaTemplatesModal() {
        if (!state.activeConversation) return;

        try {
            const res = await fetch(`/api/central/templates/${state.activeConversation.account_id}`);
            const data = await res.json();

            if (data.status === 'success' && data.templates) {
                let html = '';
                data.templates.forEach(t => {
                    html += `
                        <div class="bg-slate-50 p-3.5 rounded-xl border border-slate-200 space-y-2 shadow-2xs">
                            <div class="flex items-center justify-between">
                                <h4 class="text-xs font-bold text-indigo-700">${escapeHtml(t.label)}</h4>
                                <span class="text-[9px] font-mono text-slate-400">${t.name}</span>
                            </div>
                            <p class="text-[11px] text-slate-700 bg-white p-2.5 rounded-lg border border-slate-200 font-mono">${escapeHtml(t.body)}</p>
                            <button 
                                data-body="${escapeAttr(t.body)}" 
                                class="btn-use-template w-full py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg shadow-sm transition"
                            >
                                Usar Template na Mensagem
                            </button>
                        </div>
                    `;
                });

                metaTemplatesList.innerHTML = html;
                modalMetaTemplates.classList.remove('hidden');
                modalMetaTemplates.classList.add('flex');

                metaTemplatesList.querySelectorAll('.btn-use-template').forEach(btn => {
                    btn.addEventListener('click', (e) => {
                        const bodyText = e.currentTarget.getAttribute('data-body');
                        if (bodyText) {
                            messageInput.value = bodyText;
                            modalMetaTemplates.classList.add('hidden');
                            modalMetaTemplates.classList.remove('flex');
                            messageInput.focus();
                        }
                    });
                });
            }
        } catch (err) {
            console.error('Erro ao abrir templates Meta:', err);
        }
    }

    // ==========================================
    // POLLING EM TEMPO REAL
    // ==========================================

    function startPolling() {
        if (state.pollingTimer) clearInterval(state.pollingTimer);
        state.pollingTimer = setInterval(() => {
            loadConversations();
            if (state.activeConversation) {
                loadMessages(state.activeConversation.account_id, state.activeConversation.id);
            }
        }, 4000); // Polling a cada 4 segundos
    }

    // ==========================================
    // GESTÃO UNIFICADA DE CONTATOS
    // ==========================================

    async function openContactsModal(prefillData = null) {
        if (modalContacts) {
            modalContacts.classList.remove('hidden');
            modalContacts.classList.add('flex');
        }
        await populateClientsDropdown();
        await loadContacts();

        if (prefillData) {
            if (prefillData.id) {
                ctIdInput.value = prefillData.id;
                ctNomeInput.value = prefillData.nome || '';
                ctTelefoneInput.value = prefillData.telefone || '';
                ctCargoInput.value = prefillData.cargo_funcao || '';
                ctEmailInput.value = prefillData.email || '';
                ctTipoInput.value = prefillData.tipo || 'CLIENTE_VINCULADO';
                ctClienteIdInput.value = prefillData.cliente_id || '';
                ctObsInput.value = prefillData.observacoes || '';
                if (btnCancelCtEdit) btnCancelCtEdit.classList.remove('hidden');
            } else {
                resetContactForm();
                if (prefillData.nome) ctNomeInput.value = prefillData.nome;
                if (prefillData.telefone) ctTelefoneInput.value = prefillData.telefone;
            }
        }
    }

    async function populateClientsDropdown() {
        if (!ctClienteIdInput) return;
        try {
            let res = await fetch('/api/central/clientes-lista');
            if (!res.ok) {
                res = await fetch('/api/central/cliente-info?phone=test_list');
            }
            const data = await res.json();
            const clients = data.clientes_disponiveis || [];
            let html = '<option value="">-- Sem Vínculo (Avulso) --</option>';
            clients.forEach(c => {
                html += `<option value="${c.id}">${escapeHtml(c.nome)}</option>`;
            });
            ctClienteIdInput.innerHTML = html;
        } catch (err) {
            console.error('Erro ao listar clientes para select:', err);
        }
    }

    async function loadContacts() {
        try {
            const res = await fetch('/api/central/contatos');
            const data = await res.json();
            if (data.status === 'success') {
                state.contacts = data.contatos || [];
                renderContactsModalList();
            }
        } catch (err) {
            console.error('Erro ao carregar contatos:', err);
        }
    }

    function renderContactsModalList() {
        if (!modalContactsList) return;

        let filtered = state.contacts || [];

        if (state.contactsFilterTipo && state.contactsFilterTipo !== 'TODOS') {
            filtered = filtered.filter(c => c.tipo === state.contactsFilterTipo);
        }

        if (state.contactsSearchQuery) {
            const q = state.contactsSearchQuery;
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

            const vinculationText = ct.cliente_nome ? `<span class="text-[10px] text-slate-500 font-medium">Vinculado a: <strong>${escapeHtml(ct.cliente_nome)}</strong></span>` : '<span class="text-[10px] text-slate-400 italic">Contato Avulso</span>';

            html += `
                <div class="bg-white p-3 rounded-xl border border-slate-200 flex items-center justify-between gap-3 shadow-2xs">
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-2">
                            <h4 class="font-bold text-xs text-slate-800">${escapeHtml(ct.nome)}</h4>
                            ${tipoLabels[ct.tipo] || tipoLabels['OUTROS']}
                            ${ct.cargo_funcao ? `<span class="text-[10px] bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded border border-slate-200">${escapeHtml(ct.cargo_funcao)}</span>` : ''}
                        </div>
                        <div class="flex items-center gap-3 mt-1">
                            <span class="text-[11px] font-mono font-semibold text-indigo-600">${escapeHtml(ct.telefone)}</span>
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
                const ct = state.contacts.find(c => c.id === id);
                if (ct) {
                    if (modalContacts) {
                        modalContacts.classList.add('hidden');
                        modalContacts.classList.remove('flex');
                    }
                    openStartChatModal(ct.id, ct.telefone, ct.nome);
                }
            });
        });

        modalContactsList.querySelectorAll('.btn-edit-ct').forEach(btn => {
            btn.addEventListener('click', () => {
                const id = btn.getAttribute('data-ct-id');
                const ct = state.contacts.find(c => c.id === id);
                if (ct) {
                    openContactsModal(ct);
                }
            });
        });

        modalContactsList.querySelectorAll('.btn-delete-ct').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = btn.getAttribute('data-ct-id');
                if (id) {
                    await handleDeleteContact(id);
                }
            });
        });
    }

    async function handleSaveContact(e) {
        if (e) e.preventDefault();
        const id = ctIdInput.value;
        const payload = {
            nome: ctNomeInput.value,
            telefone: ctTelefoneInput.value,
            cargo_funcao: ctCargoInput.value,
            email: ctEmailInput.value,
            tipo: ctTipoInput.value,
            cliente_id: ctClienteIdInput.value,
            observacoes: ctObsInput.value
        };

        try {
            const url = id ? `/api/central/contatos/${id}` : '/api/central/contatos';
            const method = id ? 'PUT' : 'POST';

            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            const data = await res.json();
            if (data.status === 'success') {
                if (typeof showToast === 'function') {
                    showToast('Contato Salvo', 'As informações do contato foram atualizadas.', 'success');
                }
                resetContactForm();
                await loadContacts();
                if (state.activeConversation) {
                    loadClientRaioX(state.activeConversation.client_phone);
                }
            } else {
                if (typeof showToast === 'function') {
                    showToast('Erro ao salvar', data.detail || 'Falha ao salvar contato', 'error');
                }
            }
        } catch (err) {
            console.error('Erro ao salvar contato:', err);
        }
    }

    async function handleDeleteContact(id) {
        try {
            const res = await fetch(`/api/central/contatos/${id}`, { method: 'DELETE' });
            const data = await res.json();
            if (data.status === 'success') {
                if (typeof showToast === 'function') {
                    showToast('Contato Excluído', 'O contato foi removido do sistema.', 'info');
                }
                await loadContacts();
                if (state.activeConversation) {
                    loadClientRaioX(state.activeConversation.client_phone);
                }
            }
        } catch (err) {
            console.error('Erro ao deletar contato:', err);
        }
    }

    function resetContactForm() {
        ctIdInput.value = '';
        ctNomeInput.value = '';
        ctTelefoneInput.value = '';
        ctCargoInput.value = '';
        ctEmailInput.value = '';
        ctTipoInput.value = 'CLIENTE_VINCULADO';
        ctClienteIdInput.value = '';
        ctObsInput.value = '';
        if (btnCancelCtEdit) btnCancelCtEdit.classList.add('hidden');
    }

    // ==========================================
    // UTILITARIOS DE FORMATACAO & SEGURANCA
    // ==========================================

    function formatTime(timestamp) {
        if (!timestamp) return '';
        const d = new Date(typeof timestamp === 'number' ? (timestamp < 1e11 ? timestamp * 1000 : timestamp) : timestamp);
        if (isNaN(d.getTime())) return '';

        const now = new Date();
        const timeStr = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });

        const isSameDay = d.getDate() === now.getDate() &&
                          d.getMonth() === now.getMonth() &&
                          d.getFullYear() === now.getFullYear();

        if (isSameDay) {
            return timeStr;
        }

        const day = String(d.getDate()).padStart(2, '0');
        const month = String(d.getMonth() + 1).padStart(2, '0');

        const isSameYear = d.getFullYear() === now.getFullYear();
        if (isSameYear) {
            return `${day}/${month} ${timeStr}`;
        }

        return `${day}/${month}/${d.getFullYear()} ${timeStr}`;
    }

    function formatTimeAgo(timestamp) {
        if (!timestamp) return '';
        const date = new Date(typeof timestamp === 'number' ? timestamp * 1000 : timestamp);
        const now = new Date();
        const diffMs = now - date;
        const diffMins = Math.floor(diffMs / 60000);
        if (diffMins < 1) return 'Agora';
        if (diffMins < 60) return `${diffMins}m`;
        const diffHours = Math.floor(diffMins / 60);
        if (diffHours < 24) return `${diffHours}h`;
        return `${Math.floor(diffHours / 24)}d`;
    }

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    function escapeAttr(str) {
        if (!str) return '';
        return String(str).replace(/"/g, '&quot;').replace(/'/g, '&#039;');
    }

    // ==========================================
    // IMPORTAR CONTATOS DO CHATWOOT & NOVA CONVERSA OUTBOUND
    // ==========================================

    async function handleImportChatwootContacts() {
        const btnImport = document.getElementById('btn-import-chatwoot');
        if (btnImport) {
            btnImport.disabled = true;
            btnImport.innerHTML = '<span>⏳</span> Importando...';
        }

        try {
            const res = await fetch('/api/central/contatos/importar-chatwoot', { method: 'POST' });
            const data = await res.json();
            if (data.status === 'success') {
                if (typeof showToast === 'function') {
                    showToast('Importação Chatwoot', data.message, 'success');
                }
                await loadContacts();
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

    async function openStartChatModal(prefillContactId = null, prefillPhone = null, prefillName = null) {
        const modalStartChat = document.getElementById('modal-start-chat');
        const contactSelect = document.getElementById('start-chat-contact-select');
        const manualName = document.getElementById('start-chat-manual-name');
        const manualPhone = document.getElementById('start-chat-manual-phone');
        
        if (!modalStartChat) return;

        // Garantir que contatos locais estão carregados
        if (!state.contacts || state.contacts.length === 0) {
            await loadContacts();
        }

        // Preencher dropdown de contatos salvos
        if (contactSelect) {
            let html = '<option value="">-- Selecione um Contato Salvo --</option>';
            (state.contacts || []).forEach(c => {
                html += `<option value="${c.id}">${escapeHtml(c.nome)} (${escapeHtml(c.telefone)})</option>`;
            });
            contactSelect.innerHTML = html;
        }

        // Pre-selecionar a área/departamento atualmente ativa no painel se houver
        const areaSelect = document.getElementById('start-chat-area-select');
        if (areaSelect) {
            let targetArea = null;
            if (state.currentArea && state.currentArea !== 'ALL') {
                targetArea = state.currentArea;
            } else if (state.activeConversation && state.activeConversation.area_key) {
                targetArea = state.activeConversation.area_key;
            } else if (state.userAllowedAreas && state.userAllowedAreas.length > 0) {
                targetArea = state.userAllowedAreas[0].key;
            }

            if (targetArea) {
                const targetUpper = String(targetArea).toUpperCase();
                const matchedOption = Array.from(areaSelect.options).find(
                    opt => opt.value.toUpperCase() === targetUpper
                );
                if (matchedOption) {
                    areaSelect.value = matchedOption.value;
                }
            }
        }

        // Função interna para carregar templates da área selecionada
        async function updateModalTemplates() {
            const templateSelect = document.getElementById('start-chat-template-select');
            if (!templateSelect) return;
            try {
                const selectedArea = areaSelect ? areaSelect.value : 'FISCAL';
                const resp = await fetch(`/api/central/templates/${selectedArea}`);
                if (resp.ok) {
                    const data = await resp.json();
                    if (data.templates && data.templates.length > 0) {
                        let tHtml = '';
                        data.templates.forEach(t => {
                            tHtml += `<option value="${t.name}">${escapeHtml(t.display_name || t.label || t.name)}</option>`;
                        });
                        templateSelect.innerHTML = tHtml;
                    }
                }
            } catch (err) {
                console.warn('Erro ao carregar templates Meta:', err);
            }
        }

        await updateModalTemplates();

        // Adicionar event listener para mudar templates caso o usuário troque a área no modal
        if (areaSelect && !areaSelect.dataset.listenerAttached) {
            areaSelect.dataset.listenerAttached = 'true';
            areaSelect.addEventListener('change', () => {
                updateModalTemplates();
            });
        }

        if (prefillContactId && contactSelect) {
            contactSelect.value = prefillContactId;
            setStartChatTargetMode('CONTACT');
        } else if (prefillPhone) {
            if (manualPhone) manualPhone.value = prefillPhone;
            if (manualName) manualName.value = prefillName || '';
            setStartChatTargetMode('PHONE');
        } else {
            setStartChatTargetMode('CONTACT');
        }

        modalStartChat.classList.remove('hidden');
        modalStartChat.classList.add('flex');
    }

    function closeStartChatModal() {
        const modalStartChat = document.getElementById('modal-start-chat');
        if (modalStartChat) {
            modalStartChat.classList.add('hidden');
            modalStartChat.classList.remove('flex');
        }
    }

    function setStartChatTargetMode(mode) {
        const wrapperSelect = document.getElementById('wrapper-start-chat-contact-select');
        const wrapperManual = document.getElementById('wrapper-start-chat-manual-inputs');
        const radios = document.querySelectorAll('input[name="start-chat-target-mode"]');

        radios.forEach(r => {
            r.checked = (r.value === mode);
        });

        if (mode === 'CONTACT') {
            if (wrapperSelect) wrapperSelect.classList.remove('hidden');
            if (wrapperManual) wrapperManual.classList.add('hidden');
        } else {
            if (wrapperSelect) wrapperSelect.classList.add('hidden');
            if (wrapperManual) wrapperManual.classList.remove('hidden');
        }
    }

    async function handleStartConversationSubmit(e) {
        if (e) e.preventDefault();

        const area = document.getElementById('start-chat-area-select').value;
        const targetMode = document.querySelector('input[name="start-chat-target-mode"]:checked')?.value || 'CONTACT';
        const contactId = document.getElementById('start-chat-contact-select').value;
        const manualName = document.getElementById('start-chat-manual-name').value;
        const manualPhone = document.getElementById('start-chat-manual-phone').value;
        const templateName = document.getElementById('start-chat-template-select').value;
        const param1 = document.getElementById('start-chat-template-param1').value;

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

        const btnSubmit = document.getElementById('btn-submit-start-chat');
        if (btnSubmit) {
            btnSubmit.disabled = true;
            btnSubmit.innerHTML = '<span>⏳</span> Iniciando...';
        }

        try {
            const res = await fetch('/api/central/iniciar-conversa', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            const data = await res.json();
            if (data.status === 'success') {
                closeStartChatModal();
                if (typeof showToast === 'function') {
                    showToast('Conversa Iniciada', data.message, 'success');
                }

                // Alternar para a área destinatária e carregar conversas
                state.currentArea = area;
                renderDepartmentTabs();
                await loadConversations();

                // Focar e carregar mensagens da nova conversa criada se retornada no payload
                if (data.conversation_id && data.account_id) {
                    const found = (state.currentConversationsList || []).find(c => c.id === data.conversation_id && c.account_id === data.account_id);
                    if (found) {
                        selectConversation(found);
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
