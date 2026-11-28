/**
 * Central de Atendimento — Facade Coordenador de Conversas & Abas (conversations.js)
 * Agrega e expõe a API unificada de conversas (conversationsFilter, conversationsRender)
 * e gerencia o fluxo SWR, sincronização de estado, alternância de views e alertas sonoros.
 * Mantém 100% de compatibilidade retroativa sob window.CentralAtendimento.conversations.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    // Inicializa o namespace principal CA.conversations
    CA.conversations = CA.conversations || {};

    // 1. Incorpora métodos de Filtros, Abas e SLA
    if (CA.conversationsFilter) {
        Object.assign(CA.conversations, CA.conversationsFilter);
    }

    // 2. Incorpora métodos de Renderização de Lista, Grade do Dashboard e Erros
    if (CA.conversationsRender) {
        Object.assign(CA.conversations, CA.conversationsRender);
    }

    // 3. Métodos Coordenadores de Visualização, Estado SWR e Navegação
    Object.assign(CA.conversations, {
        previousConversationsMap: new Map(),
        hasInitialLoadDone: false,
        lastConversationsSignature: null,

        showDashboardView() {
            CA.state.isDashboardView = true;
            CA.state.activeConversation = null;

            const sidebarLeft = document.getElementById('central-sidebar-left');
            const panelCenter = document.getElementById('central-panel-center');
            const dashboardContainer = document.getElementById('chat-dashboard-container');
            const activeHeader = document.getElementById('chat-active-header');
            const messagesContainer = document.getElementById('chat-messages-container');
            const composerContainer = document.getElementById('chat-composer-container');
            const syncBanner = document.getElementById('chat-sync-banner');
            const convListContainer = document.getElementById('conversations-list-container');
            const raioxContainer = document.getElementById('client-raiox-container');
            const raioxBackdrop = document.getElementById('mobile-raiox-backdrop');

            if (sidebarLeft) sidebarLeft.classList.remove('hidden');
            if (panelCenter) {
                if (window.innerWidth < 1024) {
                    panelCenter.classList.add('hidden');
                    panelCenter.classList.remove('flex');
                } else {
                    panelCenter.classList.remove('hidden');
                    panelCenter.classList.add('flex');
                }
            }

            if (raioxContainer && window.innerWidth < 1024) {
                raioxContainer.classList.add('hidden');
                raioxContainer.classList.remove('flex');
            }
            if (raioxBackdrop) raioxBackdrop.classList.add('hidden');

            if (dashboardContainer) dashboardContainer.classList.remove('hidden');
            if (activeHeader) {
                activeHeader.classList.add('hidden');
                activeHeader.classList.remove('flex');
            }
            if (messagesContainer) messagesContainer.classList.add('hidden');
            if (composerContainer) composerContainer.classList.add('hidden');
            if (syncBanner) syncBanner.classList.add('hidden');

            if (convListContainer) {
                convListContainer.querySelectorAll('.conv-card').forEach(card => {
                    card.className = 'conv-card conv-card-enhanced p-3 cursor-pointer transition';
                });
            }

            if (raioxContainer) {
                raioxContainer.innerHTML = `
                    <div class="lg:hidden flex items-center justify-between pb-3 mb-2 border-b border-amber-200/50">
                        <span class="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                            <span>📋</span> Ficha / Raio-X do Cliente
                        </span>
                        <button id="btn-close-raiox-mobile" type="button" class="text-slate-400 hover:text-slate-700 p-1 font-bold text-lg">&times;</button>
                    </div>
                    <div class="flex flex-col items-center justify-center h-full text-center text-amber-600/50 text-xs p-4">
                        <div class="w-12 h-12 rounded-2xl bg-gradient-to-br from-amber-100 to-amber-50 border border-amber-200/60 text-amber-400 flex items-center justify-center mx-auto mb-3 shadow-sm text-xl font-bold">
                            📊
                        </div>
                        <p class="font-bold text-amber-700/70 text-xs mb-1">Painel do Departamento</p>
                        <p class="text-[11px] text-amber-600/50">Selecione um atendimento na grade central ou na lista à esquerda para carregar a Ficha do Cliente.</p>
                    </div>
                `;
                const btnClose = document.getElementById('btn-close-raiox-mobile');
                if (btnClose) {
                    btnClose.addEventListener('click', () => {
                        raioxContainer.classList.add('hidden');
                        raioxContainer.classList.remove('flex');
                        if (raioxBackdrop) raioxBackdrop.classList.add('hidden');
                    });
                }
            }

            if (typeof this.renderDashboardGrid === 'function') {
                this.renderDashboardGrid(CA.state.currentConversationsList || []);
            }
        },

        showChatView() {
            CA.state.isDashboardView = false;
            const sidebarLeft = document.getElementById('central-sidebar-left');
            const panelCenter = document.getElementById('central-panel-center');
            const dashboardContainer = document.getElementById('chat-dashboard-container');
            const activeHeader = document.getElementById('chat-active-header');
            const messagesContainer = document.getElementById('chat-messages-container');
            const composerContainer = document.getElementById('chat-composer-container');
            const syncBanner = document.getElementById('chat-sync-banner');

            if (sidebarLeft && window.innerWidth < 1024) {
                sidebarLeft.classList.add('hidden');
            }
            if (panelCenter) {
                panelCenter.classList.remove('hidden');
                panelCenter.classList.add('flex');
            }

            if (dashboardContainer) dashboardContainer.classList.add('hidden');
            if (activeHeader) {
                activeHeader.classList.remove('hidden');
                activeHeader.classList.add('flex');
            }
            if (messagesContainer) messagesContainer.classList.remove('hidden');
            if (composerContainer) composerContainer.classList.remove('hidden');
            if (syncBanner) syncBanner.classList.add('hidden');
        },

        checkSoundAlerts(conversations, isSilent) {
            if (!isSilent || !this.hasInitialLoadDone || !CA.audio) return;

            let hasNewConversation = false;
            let hasNewIncomingMessage = false;
            let hasCriticalOverdue = false;

            conversations.forEach(c => {
                const key = `${c.account_id}_${c.id}`;
                const prev = this.previousConversationsMap.get(key);

                if (!prev) {
                    // Nova conversa na lista da área!
                    if (c.status === 'open') {
                        hasNewConversation = true;
                    }
                } else {
                    // Conversa já existente: verifica se recebeu nova mensagem
                    const isActive = CA.state.activeConversation && 
                        String(CA.state.activeConversation.id) === String(c.id) && 
                        String(CA.state.activeConversation.account_id) === String(c.account_id);
                    
                    if (!isActive && (c.unread_count || 0) > (prev.unread_count || 0)) {
                        hasNewIncomingMessage = true;
                    }
                }

                // Verifica inatividade / sem interação (> 5 min) em conversas abertas
                const waitMins = CA.getConversationWaitMinutes ? CA.getConversationWaitMinutes(c) : 0;
                if (c.status === 'open' && waitMins >= 5) {
                    hasCriticalOverdue = true;
                }
            });

            // Disparo prioritário de som
            if (hasNewConversation) {
                CA.audio.playNewConversation();
            } else if (hasNewIncomingMessage) {
                CA.audio.playNewMessage();
            } else if (hasCriticalOverdue) {
                CA.audio.playOverdueReminder();
            }
        },

        buildConversationsSignature(data) {
            if (!data || !data.conversations) return '';
            const areaSig = (data.areas_permitidas || []).map(a => `${a.key}:${a.count}`).join('|');
            const convSig = (data.conversations || []).map(c => 
                `${c.id}:${c.account_id}:${c.status}:${c.unread_count || 0}:${c.last_activity_at || 0}:${c.can_reply}:${c.assignee ? c.assignee.id : ''}`
            ).join('|');
            return `${CA.state.currentArea}_${CA.state.currentStatus}_${CA.state.searchQuery}_${areaSig}_${convSig}`;
        },

        async loadConversations(isSilent = false) {
            try {
                const data = await CA.api.fetchConversations(CA.state.currentArea, CA.state.currentStatus, CA.state.searchQuery);
                if (data && data.status === 'success') {
                    // Se for polling silencioso e a API retornou vazia por falha temporária do Chatwoot, não apaga o que já está na tela
                    if (isSilent && (!data.conversations || data.conversations.length === 0) && (CA.state.currentConversationsList && CA.state.currentConversationsList.length > 0)) {
                        return;
                    }

                    // Checa e dispara alertas sonoros se houver novas conversas, novas mensagens ou SLA estourado
                    this.checkSoundAlerts(data.conversations || [], isSilent);

                    // Atualiza o mapa de estado anterior das conversas
                    this.previousConversationsMap.clear();
                    (data.conversations || []).forEach(c => {
                        this.previousConversationsMap.set(`${c.account_id}_${c.id}`, {
                            unread_count: c.unread_count || 0,
                            last_activity_at: c.last_activity_at || 0,
                            status: c.status
                        });
                    });
                    this.hasInitialLoadDone = true;

                    const newSignature = this.buildConversationsSignature(data);

                    if (isSilent && this.lastConversationsSignature === newSignature) {
                        return;
                    }
                    this.lastConversationsSignature = newSignature;

                    CA.state.userName = data.user_name || 'Atendente';
                    CA.state.isAdmin = Boolean(data.is_admin);
                    const attendantNameDisplay = document.getElementById('attendant-name-display');
                    if (attendantNameDisplay && attendantNameDisplay.innerText !== CA.state.userName) {
                        attendantNameDisplay.innerText = CA.state.userName;
                    }

                    CA.state.userAllowedAreas = data.areas_permitidas || [];
                    CA.state.currentConversationsList = data.conversations || [];
                    
                    if (CA.state.activeConversation) {
                        const freshActive = CA.state.currentConversationsList.find(c =>
                            String(c.id) === String(CA.state.activeConversation.id) &&
                            String(c.account_id) === String(CA.state.activeConversation.account_id)
                        );
                        if (freshActive) {
                            CA.state.activeConversation = freshActive;
                            if (CA.chat) {
                                const isExpired = (freshActive.can_reply === false);
                                CA.state.windowExpired = isExpired;
                                CA.chat.applyWindowExpiredState(isExpired, CA.state.isPrivateNote || false);

                                const toggleResolveBtn = document.getElementById('btn-toggle-resolve');
                                if (toggleResolveBtn) {
                                    const isResolved = freshActive.status === 'resolved';
                                    const hasActiveWindow = freshActive.can_reply === true;
                                    toggleResolveBtn.innerText = isResolved ? (hasActiveWindow ? '🔄 Reabrir (Janela Ativa)' : '🔄 Reabrir') : '✅ Encerrar';
                                    toggleResolveBtn.className = isResolved
                                        ? (hasActiveWindow ? 'px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-xs transition' : 'px-3.5 py-1.5 bg-slate-700 hover:bg-slate-600 text-white text-xs font-bold rounded-xl transition')
                                        : 'px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-xs transition';
                                }
                            }
                        }
                    }

                    if (typeof this.renderDepartmentTabs === 'function') {
                        this.renderDepartmentTabs();
                    }
                    if (typeof this.renderConversationsList === 'function') {
                        this.renderConversationsList(CA.state.currentConversationsList);
                    }

                    if (CA.state.isDashboardView && typeof this.renderDashboardGrid === 'function') {
                        this.renderDashboardGrid(CA.state.currentConversationsList);
                    }
                } else if (!isSilent) {
                    if (typeof this.renderConversationsError === 'function') {
                        this.renderConversationsError(data?.detail || 'Erro ao carregar lista de atendimentos.');
                    }
                }
            } catch (err) {
                console.error('Erro ao carregar conversas:', err);
                if (!isSilent && typeof this.renderConversationsError === 'function') {
                    this.renderConversationsError('Não foi possível conectar à Central. Verifique a conexão.');
                }
            }
        },

        selectConversation(conv) {
            conv.unread_count = 0;
            CA.state.activeConversation = conv;
            this.showChatView();
            
            const avatarEl = document.getElementById('active-client-avatar');
            const nameEl = document.getElementById('active-client-name');
            const phoneEl = document.getElementById('active-client-phone');
            const convIdEl = document.getElementById('active-conv-id-badge');
            const areaBadgeEl = document.getElementById('active-area-badge');
            const activeAssigneeBadge = document.getElementById('active-assignee-badge');
            const chatActionsEl = document.getElementById('active-chat-actions');
            const composerContainer = document.getElementById('chat-composer-container');
            const toggleResolveBtn = document.getElementById('btn-toggle-resolve');

            if (avatarEl) avatarEl.innerText = (conv.client_name || '?').charAt(0).toUpperCase();
            if (nameEl) nameEl.innerText = conv.client_name;
            if (phoneEl) phoneEl.innerText = conv.client_phone || '--';
            if (convIdEl) convIdEl.innerText = `#${conv.id} (Conta ${conv.account_id})`;
            if (areaBadgeEl) areaBadgeEl.innerText = conv.area_nome;

            if (activeAssigneeBadge) {
                const assigneeName = (conv.assignee && conv.assignee.name) ? conv.assignee.name : (conv.auto_assigned ? CA.state.userName : null);
                if (assigneeName) {
                    activeAssigneeBadge.innerText = `👤 Atribuído: ${assigneeName}`;
                    activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200";
                } else {
                    activeAssigneeBadge.innerText = "👤 Livre (Atribui ao responder)";
                    activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-slate-100 text-slate-600 border border-slate-200";
                }
            }

            if (chatActionsEl) {
                chatActionsEl.classList.remove('hidden');
                chatActionsEl.classList.add('flex');
            }
            if (composerContainer) composerContainer.classList.remove('hidden');

            if (toggleResolveBtn) {
                const isResolved = conv.status === 'resolved';
                const hasActiveWindow = conv.can_reply === true;
                toggleResolveBtn.innerText = isResolved ? (hasActiveWindow ? '🔄 Reabrir (Janela Ativa)' : '🔄 Reabrir') : '✅ Encerrar';
                toggleResolveBtn.className = isResolved
                    ? (hasActiveWindow ? 'px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-xs transition' : 'px-3.5 py-1.5 bg-slate-700 hover:bg-slate-600 text-white text-xs font-bold rounded-xl transition')
                    : 'px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold rounded-xl shadow-xs transition';
            }

            const btnDiag = document.getElementById('btn-diagnostico-conversa');
            if (btnDiag) {
                if (CA.state.isAdmin) {
                    btnDiag.classList.remove('hidden');
                    btnDiag.classList.add('flex');
                } else {
                    btnDiag.classList.add('hidden');
                    btnDiag.classList.remove('flex');
                }
            }

            if (CA.chat) {
                CA.state.windowExpired = (conv.can_reply === false);
                CA.chat.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                CA.chat.loadMessages(conv.account_id, conv.id);
                CA.chat.loadClientRaioX(conv.client_phone);
                CA.chat.loadAccountAgents(conv.account_id);
            }

            // Atualiza estado ativo na sidebar sem destruir o DOM
            const convListContainer = document.getElementById('conversations-list-container');
            if (convListContainer) {
                convListContainer.querySelectorAll('.conv-card').forEach(card => {
                    const cardId = parseInt(card.getAttribute('data-id'));
                    const cardAcc = parseInt(card.getAttribute('data-acc'));
                    if (cardId === conv.id && cardAcc === conv.account_id) {
                        card.classList.add('conv-active');
                    } else {
                        card.classList.remove('conv-active');
                    }
                });
            }
        }
    });

})(window.CentralAtendimento);
