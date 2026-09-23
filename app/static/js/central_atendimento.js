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
        pollingTimer: null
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
    const messagesContainer = document.getElementById('chat-messages-container');
    const composerContainer = document.getElementById('chat-composer-container');
    const composerModePublicBtn = document.getElementById('composer-mode-public');
    const composerModePrivateBtn = document.getElementById('composer-mode-private');
    const messageInput = document.getElementById('chat-message-input');
    const sendForm = document.getElementById('chat-send-form');
    const btnQuickPopover = document.getElementById('btn-quick-replies-popover');
    const quickDropdown = document.getElementById('quick-replies-dropdown');
    const quickItemsContainer = document.getElementById('quick-replies-items-container');
    const btnOpenTemplates = document.getElementById('btn-open-meta-templates');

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
    const btnCloseTemplatesModal = document.getElementById('btn-close-templates-modal');
    const metaTemplatesList = document.getElementById('meta-templates-list');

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
        statusFilterOpenBtn.addEventListener('click', () => setStatusFilter('open'));
        statusFilterResolvedBtn.addEventListener('click', () => setStatusFilter('resolved'));

        // Busca
        let searchTimeout;
        searchInput.addEventListener('input', (e) => {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                state.searchQuery = e.target.value;
                loadConversations();
            }, 300);
        });

        // Botao atualizar
        refreshBtn.addEventListener('click', () => {
            loadConversations();
            if (state.activeConversation) {
                loadMessages(state.activeConversation.account_id, state.activeConversation.id);
            }
        });

        // Modos Publico vs Nota Privada
        composerModePublicBtn.addEventListener('click', () => setComposerMode(false));
        composerModePrivateBtn.addEventListener('click', () => setComposerMode(true));

        // Envio de mensagem (Submit e Enter)
        sendForm.addEventListener('submit', handleSendMessage);
        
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

        // Resolução / Reabertura
        toggleResolveBtn.addEventListener('click', handleToggleResolve);

        // Transferência de departamento
        document.querySelectorAll('.btn-transfer-target').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const targetArea = e.currentTarget.getAttribute('data-transfer');
                if (targetArea) handleTransfer(targetArea);
            });
        });

        // Popover de respostas rápidas no composer
        btnQuickPopover.addEventListener('click', (e) => {
            e.stopPropagation();
            quickDropdown.classList.toggle('hidden');
        });
        document.addEventListener('click', (e) => {
            if (!quickDropdown.contains(e.target) && e.target !== btnQuickPopover) {
                quickDropdown.classList.add('hidden');
            }
        });

        // Modal de gerenciamento de respostas rápidas
        btnManageQuickReplies.addEventListener('click', () => {
            modalQuickReplies.classList.remove('hidden');
            modalQuickReplies.classList.add('flex');
            renderQuickRepliesModal();
        });
        btnCloseQuickModal.addEventListener('click', () => {
            modalQuickReplies.classList.add('hidden');
            modalQuickReplies.classList.remove('flex');
            resetQuickReplyForm();
        });
        formQuickReply.addEventListener('submit', handleSaveQuickReply);
        btnCancelQrEdit.addEventListener('click', resetQuickReplyForm);

        // Modal de templates Meta
        btnOpenTemplates.addEventListener('click', openMetaTemplatesModal);
        btnCloseTemplatesModal.addEventListener('click', () => {
            modalMetaTemplates.classList.add('hidden');
            modalMetaTemplates.classList.remove('flex');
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
                renderDepartmentTabs();
                renderConversationsList(data.conversations || []);
            }
        } catch (err) {
            console.error('Erro ao carregar conversas:', err);
        }
    }

    function renderDepartmentTabs() {
        if (!state.userAllowedAreas || state.userAllowedAreas.length === 0) return;

        let html = `
            <div class="grid grid-cols-3 gap-1.5">
                <button data-area="ALL" class="dept-tab px-2 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-center truncate ${
                    state.currentArea === 'ALL' 
                        ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40 font-bold shadow-sm' 
                        : 'bg-slate-800/80 text-slate-400 border-slate-700/80 hover:text-slate-200 hover:bg-slate-700'
                }">
                    Todos
                </button>
        `;

        state.userAllowedAreas.forEach(area => {
            const isActive = state.currentArea === area.key;
            html += `
                <button data-area="${area.key}" class="dept-tab px-2 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-center truncate ${
                    isActive 
                        ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40 font-bold shadow-sm' 
                        : 'bg-slate-800/80 text-slate-400 border-slate-700/80 hover:text-slate-200 hover:bg-slate-700'
                }">
                    ${area.nome}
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
                    class="conv-card p-3 cursor-pointer hover:bg-slate-800/70 transition border-l-2 ${
                        isActive ? 'bg-slate-800 border-emerald-500' : 'border-transparent'
                    }"
                >
                    <div class="flex items-start space-x-3">
                        <div class="w-8 h-8 rounded-full bg-slate-700 text-slate-200 font-bold text-xs flex items-center justify-center shrink-0 mt-0.5">
                            ${initial}
                        </div>
                        <div class="flex-1 min-w-0">
                            <div class="flex items-center justify-between">
                                <h4 class="text-xs font-semibold text-white truncate">${escapeHtml(c.client_name)}</h4>
                                <span class="text-[10px] text-slate-500 font-mono">${timeAgo}</span>
                            </div>
                            <p class="text-[11px] text-slate-400 truncate mt-0.5">${escapeHtml(c.last_message || 'Sem mensagens')}</p>
                            <div class="flex items-center space-x-1.5 mt-1.5">
                                <span class="px-1.5 py-0.5 text-[9px] font-bold rounded bg-slate-800 text-slate-300 border border-slate-700">
                                    ${c.area_nome}
                                </span>
                                ${c.unread_count > 0 ? `<span class="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-emerald-500 text-slate-950">${c.unread_count}</span>` : ''}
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
        
        // Atualizar Header
        avatarEl.innerText = (conv.client_name || '?').charAt(0).toUpperCase();
        nameEl.innerText = conv.client_name;
        phoneEl.innerText = conv.client_phone || '--';
        areaBadgeEl.innerText = conv.area_nome;

        if (activeAssigneeBadge) {
            const assigneeName = (conv.assignee && conv.assignee.name) ? conv.assignee.name : (conv.auto_assigned ? state.userName : null);
            if (assigneeName) {
                activeAssigneeBadge.innerText = `👤 Atribuído: ${assigneeName}`;
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30";
            } else {
                activeAssigneeBadge.innerText = "👤 Livre (Atribui ao responder)";
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded bg-slate-800 text-slate-400 border border-slate-700";
            }
        }

        chatActionsEl.classList.remove('hidden');
        chatActionsEl.classList.add('flex');
        composerContainer.classList.remove('hidden');

        toggleResolveBtn.innerText = conv.status === 'resolved' ? '🔄 Reabrir' : '✅ Encerrar';
        toggleResolveBtn.className = conv.status === 'resolved'
            ? 'px-3 py-1.5 bg-slate-700 hover:bg-slate-600 text-white text-xs font-semibold rounded-lg transition'
            : 'px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold rounded-lg shadow transition';

        // Carregar Mensagens e Raio-X
        loadMessages(conv.account_id, conv.id);
        loadClientRaioX(conv.client_phone);

        loadConversations();
    }

    async function loadMessages(accId, convId) {
        try {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/mensagens`);
            const data = await res.json();
            if (data.status === 'success') {
                renderMessages(data.payload || []);
            }
        } catch (err) {
            console.error('Erro ao carregar mensagens:', err);
        }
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
                // Nota Privada (Amarelo / Amber)
                const senderName = m.sender && m.sender.name ? m.sender.name : (state.userName || 'Atendente');
                html += `
                    <div class="flex justify-center my-2">
                        <div class="max-w-md w-full bg-amber-950/40 border border-amber-500/30 rounded-xl p-3 text-amber-200 text-xs shadow-lg">
                            <div class="flex items-center justify-between mb-1 text-[10px] text-amber-400 font-semibold border-b border-amber-500/20 pb-1">
                                <span>🔒 NOTA PRIVADA (Interna) — ${escapeHtml(senderName)}</span>
                                <span>${createdTime}</span>
                            </div>
                            <div class="whitespace-pre-wrap">${escapeHtml(m.content)}</div>
                        </div>
                    </div>
                `;
            } else if (isOutgoing) {
                // Mensagem Enviada (Atendente / WhatsApp Verde)
                const senderName = m.sender && m.sender.name ? m.sender.name : (state.userName || 'Atendente');
                html += `
                    <div class="flex justify-end my-1.5">
                        <div class="max-w-sm bg-emerald-900/60 border border-emerald-600/40 text-emerald-100 rounded-2xl rounded-tr-none px-3.5 py-2 text-xs shadow">
                            <div class="text-[10px] font-semibold text-emerald-300/90 mb-0.5 text-right flex items-center justify-end gap-1">
                                <span>👤 ${escapeHtml(senderName)}</span>
                            </div>
                            <div class="whitespace-pre-wrap">${escapeHtml(m.content)}</div>
                            <div class="text-[9px] text-emerald-400/80 text-right mt-1 font-mono">${createdTime}</div>
                        </div>
                    </div>
                `;
            } else {
                // Mensagem Recebida (Cliente / Cinza-Slate)
                html += `
                    <div class="flex justify-start my-1.5">
                        <div class="max-w-sm bg-slate-800 border border-slate-700 text-slate-100 rounded-2xl rounded-tl-none px-3.5 py-2 text-xs shadow">
                            <div class="text-[10px] font-semibold text-emerald-400 mb-0.5">${escapeHtml(m.sender.name)}</div>
                            <div class="whitespace-pre-wrap">${escapeHtml(m.content)}</div>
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
            activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30";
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

            const data = await res.json();
            if (data.status === 'success') {
                messageInput.value = '';
                loadMessages(state.activeConversation.account_id, state.activeConversation.id);
            } else {
                alert('Erro ao enviar mensagem: ' + (data.detail || 'Falha no servidor'));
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
                selectConversation(state.activeConversation);
            }
        } catch (err) {
            console.error('Erro ao alterar status:', err);
        }
    }

    async function handleTransfer(targetArea) {
        if (!state.activeConversation) return;

        if (!confirm(`Deseja transferir esta conversa para o setor ${targetArea}?`)) return;

        try {
            const res = await fetch(`/api/central/conversas/${state.activeConversation.account_id}/${state.activeConversation.id}/transferir`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ target_area: targetArea })
            });
            const data = await res.json();
            if (data.status === 'success') {
                alert(`Conversa transferida com sucesso para ${targetArea}!`);
                loadConversations();
            }
        } catch (err) {
            console.error('Erro ao transferir:', err);
        }
    }

    function setStatusFilter(status) {
        state.currentStatus = status;
        if (status === 'open') {
            statusFilterOpenBtn.className = 'flex-1 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 text-white shadow transition';
            statusFilterResolvedBtn.className = 'flex-1 py-1.5 text-xs font-medium rounded-lg bg-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-700 transition';
        } else {
            statusFilterResolvedBtn.className = 'flex-1 py-1.5 text-xs font-semibold rounded-lg bg-emerald-600 text-white shadow transition';
            statusFilterOpenBtn.className = 'flex-1 py-1.5 text-xs font-medium rounded-lg bg-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-700 transition';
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
            if (data.status === 'success' && data.cliente) {
                renderClientRaioX(data.cliente);
            } else {
                raioxContainer.innerHTML = `
                    <div class="p-4 text-center text-slate-400 text-xs">
                        <div class="w-10 h-10 rounded-full bg-slate-800 flex items-center justify-center mx-auto mb-2 text-slate-500">❓</div>
                        <p class="font-semibold text-slate-300">Cliente Não Cadastrado</p>
                        <p class="text-[11px] text-slate-500 mt-1">Nenhum cadastro vinculado no SaaS para este telefone.</p>
                    </div>
                `;
            }
        } catch (err) {
            console.error('Erro ao carregar Raio-X:', err);
        }
    }

    function renderClientRaioX(c) {
        raioxContainer.innerHTML = `
            <div class="space-y-4 text-xs">
                
                <!-- CABEÇALHO DO CLIENTE -->
                <div class="text-center pb-3 border-b border-slate-800">
                    <div class="w-12 h-12 rounded-xl bg-gradient-to-tr from-indigo-500 to-teal-500 text-white font-bold text-base flex items-center justify-center mx-auto mb-2 shadow-lg">
                        ${(c.razao_social || 'C').charAt(0).toUpperCase()}
                    </div>
                    <h3 class="font-bold text-white leading-tight">${escapeHtml(c.razao_social)}</h3>
                    <p class="text-[11px] text-slate-400 mt-0.5">${escapeHtml(c.nome_fantasia)}</p>
                    <span class="inline-block mt-2 px-2 py-0.5 text-[10px] font-bold rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                        ${c.status}
                    </span>
                </div>

                <!-- DADOS CADASTRAIS DA FICHA -->
                <div class="space-y-2.5">
                    <div>
                        <span class="text-[10px] font-bold text-slate-500 uppercase block">CNPJ / CPF</span>
                        <span class="text-slate-200 font-mono font-medium">${c.cnpj}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-500 uppercase block">Responsável</span>
                        <span class="text-slate-200 font-medium">${escapeHtml(c.responsavel)}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-500 uppercase block">E-mail</span>
                        <span class="text-slate-200 truncate block">${escapeHtml(c.email)}</span>
                    </div>
                    <div>
                        <span class="text-[10px] font-bold text-slate-500 uppercase block">Regime Tributário</span>
                        <span class="px-2 py-0.5 text-[10px] rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 inline-block mt-0.5">
                            ${c.regime}
                        </span>
                    </div>
                </div>

                <!-- RESPONSAVEIS POR SETOR NO ESCRITORIO -->
                <div class="pt-3 border-t border-slate-800">
                    <span class="text-[10px] font-bold text-slate-400 uppercase block mb-2">Equipes Responsáveis:</span>
                    <div class="grid grid-cols-2 gap-1.5 text-[11px]">
                        <div class="bg-slate-800/60 p-1.5 rounded border border-slate-700/50">
                            <span class="text-[9px] text-slate-500 block">Fiscal</span>
                            <span class="text-slate-200 font-semibold">${c.setor_fiscal}</span>
                        </div>
                        <div class="bg-slate-800/60 p-1.5 rounded border border-slate-700/50">
                            <span class="text-[9px] text-slate-500 block">Pessoal</span>
                            <span class="text-slate-200 font-semibold">${c.setor_pessoal}</span>
                        </div>
                        <div class="bg-slate-800/60 p-1.5 rounded border border-slate-700/50">
                            <span class="text-[9px] text-slate-500 block">Contábil</span>
                            <span class="text-slate-200 font-semibold">${c.setor_contabil}</span>
                        </div>
                        <div class="bg-slate-800/60 p-1.5 rounded border border-slate-700/50">
                            <span class="text-[9px] text-slate-500 block">Societário</span>
                            <span class="text-slate-200 font-semibold">${c.setor_societario}</span>
                        </div>
                    </div>
                </div>

                <!-- ATALHOS SAAS -->
                <div class="pt-3 border-t border-slate-800 space-y-2">
                    <a href="/clientes?id=${c.id}" target="_blank" class="w-full py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded border border-slate-700 transition flex items-center justify-center gap-1">
                        <span>🔗 Abrir Ficha no SaaS</span>
                    </a>
                </div>

            </div>
        `;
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
                    class="btn-insert-qr w-full text-left px-2 py-1.5 text-xs text-slate-200 hover:bg-slate-700 rounded transition flex items-center justify-between group"
                >
                    <span class="font-semibold text-emerald-400 group-hover:text-emerald-300">${escapeHtml(qr.atalho)}</span>
                    <span class="text-[10px] text-slate-400 truncate max-w-[120px]">${escapeHtml(qr.titulo)}</span>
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
                <div class="bg-slate-950 p-2.5 rounded border border-slate-800 flex items-center justify-between gap-2">
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-2">
                            <span class="font-bold text-xs text-emerald-400">${escapeHtml(qr.atalho)}</span>
                            <span class="text-xs text-white font-medium">${escapeHtml(qr.titulo)}</span>
                        </div>
                        <p class="text-[11px] text-slate-400 truncate mt-0.5">${escapeHtml(qr.conteudo)}</p>
                    </div>
                    <div class="flex items-center space-x-1 shrink-0">
                        <button data-id="${qr.id}" class="btn-edit-qr p-1 text-slate-400 hover:text-white" title="Editar">✏️</button>
                        <button data-id="${qr.id}" class="btn-delete-qr p-1 text-slate-400 hover:text-red-400" title="Excluir">🗑️</button>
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
                        <div class="bg-slate-950 p-3 rounded border border-slate-800 space-y-2">
                            <div class="flex items-center justify-between">
                                <h4 class="text-xs font-bold text-indigo-300">${escapeHtml(t.label)}</h4>
                                <span class="text-[9px] font-mono text-slate-500">${t.name}</span>
                            </div>
                            <p class="text-[11px] text-slate-300 bg-slate-900 p-2 rounded border border-slate-800 font-mono">${escapeHtml(t.body)}</p>
                            <button 
                                data-body="${escapeAttr(t.body)}" 
                                class="btn-use-template w-full py-1 bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold rounded shadow transition"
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
    // UTILITARIOS DE FORMATACAO & SEGURANCA
    // ==========================================

    function formatTime(timestamp) {
        if (!timestamp) return '';
        const d = new Date(typeof timestamp === 'number' ? timestamp * 1000 : timestamp);
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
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
});
