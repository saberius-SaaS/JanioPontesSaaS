/**
 * Central de Atendimento — Módulo de Conversas & Abas (conversations.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.conversations = {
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

            this.renderDashboardGrid(CA.state.currentConversationsList || []);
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

        previousConversationsMap: new Map(),
        hasInitialLoadDone: false,

        calculateSlaStatus(c) {
            if (!c || c.status === 'resolved') {
                return { level: 'normal', badgeHtml: '', pulseClass: '' };
            }

            // Se for template de início aguardando resposta/OK do cliente, não há atraso da equipe
            if (c.is_template_waiting || (c.last_message && c.last_message.includes('[WhatsApp Enviado]'))) {
                return {
                    level: 'template_waiting',
                    pulseClass: '',
                    badgeHtml: '<span class="px-1.5 py-0.5 text-[8.5px] font-semibold rounded-md bg-sky-50 text-sky-700 border border-sky-200 shrink-0 inline-flex items-center gap-1 shadow-2xs" title="Template enviado — Aguardando cliente visualizar/dar OK">💬 Aguardando Cliente</span>'
                };
            }

            if (c.is_waiting_customer) {
                return { level: 'waiting_customer', badgeHtml: '', pulseClass: '' };
            }

            const waitMins = CA.getConversationWaitMinutes ? CA.getConversationWaitMinutes(c) : 0;

            if (waitMins >= 5) {
                return {
                    level: 'critical',
                    pulseClass: 'sla-critical',
                    badgeHtml: `<span class="px-1.5 py-0.5 text-[8.5px] font-extrabold rounded-md bg-rose-50 text-rose-700 border border-rose-300 shrink-0 flex items-center gap-1 shadow-2xs" title="Sem interação há mais de ${waitMins} minutos"><span class="w-1.5 h-1.5 rounded-full bg-rose-500 animate-ping inline-block"></span>⏱️ ${waitMins}m</span>`
                };
            } else if (waitMins >= 3) {
                return {
                    level: 'warning',
                    pulseClass: 'sla-warning',
                    badgeHtml: `<span class="px-1.5 py-0.5 text-[8.5px] font-bold rounded-md bg-amber-50 text-amber-800 border border-amber-300 shrink-0 flex items-center gap-0.5 shadow-2xs" title="Sem interação há mais de ${waitMins} minutos">⏱️ ${waitMins}m</span>`
                };
            }

            return { level: 'normal', badgeHtml: '', pulseClass: '' };
        },

        tickLiveSla() {
            const conversations = CA.state.currentConversationsList || [];
            if (!conversations.length) return;

            let hasNewCriticalOverdue = false;

            conversations.forEach(c => {
                if (c.status !== 'open') return;

                const sla = this.calculateSlaStatus(c);
                const waitMins = CA.getConversationWaitMinutes ? CA.getConversationWaitMinutes(c) : 0;
                if (waitMins >= 5) {
                    hasNewCriticalOverdue = true;
                }

                // 1. Atualiza Card no Painel Central (Grid) se estiver renderizado
                const dashCard = document.querySelector(`.dashboard-card[data-id="${c.id}"][data-acc="${c.account_id}"]`);
                if (dashCard) {
                    dashCard.classList.remove('sla-critical', 'sla-warning');
                    if (sla.pulseClass) {
                        dashCard.classList.add(sla.pulseClass);
                    }
                    const badgeSlot = dashCard.querySelector('.sla-badge-slot');
                    if (badgeSlot && badgeSlot.innerHTML !== sla.badgeHtml) {
                        badgeSlot.innerHTML = sla.badgeHtml;
                    }
                }

                // 2. Atualiza Card na Sidebar
                const sideCard = document.querySelector(`.conv-card[data-id="${c.id}"][data-acc="${c.account_id}"]`);
                if (sideCard) {
                    sideCard.classList.remove('sla-critical', 'sla-warning');
                    if (sla.pulseClass) {
                        sideCard.classList.add(sla.pulseClass);
                    }
                    const badgeSlot = sideCard.querySelector('.sla-badge-slot');
                    if (badgeSlot && badgeSlot.innerHTML !== sla.badgeHtml) {
                        badgeSlot.innerHTML = sla.badgeHtml;
                    }
                    const timeAgoSlot = sideCard.querySelector('.time-ago-slot');
                    if (timeAgoSlot) {
                        const newTimeAgo = CA.formatTimeAgo(c.last_activity_at);
                        if (timeAgoSlot.textContent !== newTimeAgo) {
                            timeAgoSlot.textContent = newTimeAgo;
                        }
                    }
                }
            });

            // Dispara lembrete sonoro com cooldown nativo caso atinja o limiar crítico
            if (hasNewCriticalOverdue && CA.audio) {
                CA.audio.playOverdueReminder();
            }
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

        renderDashboardGrid(conversations) {
            const dashboardCardsGrid = document.getElementById('dashboard-cards-grid');
            const dashboardContainer = document.getElementById('chat-dashboard-container');
            const dashboardTitle = document.getElementById('dashboard-area-title');
            const dashboardCountBadge = document.getElementById('dashboard-area-count-badge');
            if (!dashboardCardsGrid) return;

            const areaTitle = CA.state.currentArea === 'ALL'
                ? 'Painel Geral — Todos os Departamentos'
                : `Painel Geral — Setor ${CA.DEPT_NAME_MAP[CA.state.currentArea] || CA.state.currentArea}`;
            if (dashboardTitle) dashboardTitle.innerText = areaTitle;

            const statusLabel = CA.state.currentStatus === 'resolved' ? 'Resolvidos' : 'Abertos';
            const countText = `${conversations.length} ${statusLabel}`;
            if (dashboardCountBadge) dashboardCountBadge.innerText = countText;

            // Sincroniza input de busca do painel se houver
            const dashSearchInput = document.getElementById('dashboard-search-input');
            const clearDashBtn = document.getElementById('btn-clear-dashboard-search');
            if (dashSearchInput && dashSearchInput.value !== (CA.state.searchQuery || '')) {
                dashSearchInput.value = CA.state.searchQuery || '';
            }
            if (clearDashBtn) {
                if (CA.state.searchQuery) clearDashBtn.classList.remove('hidden');
                else clearDashBtn.classList.add('hidden');
            }

            if (conversations.length === 0) {
                dashboardCardsGrid.className = 'grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-3';
                const emptyTitle = CA.state.searchQuery 
                    ? `Nenhum atendimento encontrado para "${CA.escapeHtml(CA.state.searchQuery)}"`
                    : (CA.state.currentStatus === 'resolved' ? 'Nenhum atendimento resolvido neste filtro' : 'Nenhum atendimento pendente neste filtro');
                dashboardCardsGrid.innerHTML = `
                    <div class="col-span-full bg-white p-8 rounded-2xl border border-slate-200/90 text-center shadow-2xs space-y-2">
                        <div class="w-12 h-12 rounded-2xl bg-teal-50 text-teal-600 font-bold text-xl flex items-center justify-center mx-auto mb-1">
                            ${CA.state.searchQuery ? '🔍' : '✨'}
                        </div>
                        <h3 class="text-xs sm:text-sm font-bold text-slate-800">${emptyTitle}</h3>
                        <p class="text-[11px] text-slate-500 max-w-sm mx-auto">
                            ${CA.state.searchQuery ? 'Tente buscar por outro nome ou número, ou alterne entre Abertos e Resolvidos.' : 'Tudo em dia por aqui! Alterne entre Abertos e Resolvidos para ver outros registros.'}
                        </p>
                    </div>
                `;
                return;
            }

            const renderCardHtml = (c) => {
                if (CA.state.activeConversation && String(CA.state.activeConversation.id) === String(c.id) && String(CA.state.activeConversation.account_id) === String(c.account_id)) {
                    c.unread_count = 0;
                }
                const deptStyle = CA.DEPT_STYLE_MAP[c.area_key] || 'bg-slate-100 text-slate-700 border border-slate-200';
                const assigneeName = (c.assignee && c.assignee.name) ? c.assignee.name : (c.auto_assigned ? CA.state.userName : null);
                const assigneeBadge = assigneeName
                    ? `<span class="px-1.5 py-0.5 text-[9.5px] font-semibold rounded bg-emerald-50 text-emerald-800 border border-emerald-200 truncate max-w-[140px] inline-flex items-center gap-1" title="Atribuído a ${CA.escapeHtml(assigneeName)}">👤 ${CA.escapeHtml(assigneeName)}</span>`
                    : '<span class="px-1.5 py-0.5 text-[9.5px] font-semibold rounded bg-slate-100 text-slate-600 border border-slate-200 inline-flex items-center gap-1">👤 Livre</span>';

                const sla = this.calculateSlaStatus(c);

                // Determinar nome do contato e empresa para exibição no card
                let contactName = (c.contact_name || '').trim();
                let companyName = (c.company_name || '').trim();

                if (!contactName && !companyName) {
                    const raw = (c.client_name || '').trim();
                    const parenMatch = raw.match(/^(.*?)\s*\((.*?)\)$/);
                    if (parenMatch) {
                        contactName = parenMatch[1].trim();
                        companyName = parenMatch[2].trim();
                    } else {
                        contactName = raw;
                        companyName = '';
                    }
                } else if (!contactName) {
                    contactName = (c.client_name || '').trim();
                }

                if (companyName && contactName.toLowerCase() === companyName.toLowerCase()) {
                    companyName = '';
                }

                return `
                    <div 
                        data-id="${c.id}" 
                        data-acc="${c.account_id}" 
                        class="dashboard-card bg-white hover:bg-teal-50/20 border border-slate-200/90 hover:border-teal-400 rounded-xl p-3 cursor-pointer transition-all duration-150 shadow-2xs hover:shadow-md flex flex-col justify-between space-y-2.5 group ${sla.pulseClass}"
                    >
                        <!-- LINHA 1: NÚMERO DA CONVERSA (#ID), SLA DE TEMPO DE ESPERA & JANELA -->
                        <div class="flex items-center justify-between gap-1.5 min-w-0">
                            <span class="px-1.5 py-0.5 text-[9.5px] font-mono font-bold rounded bg-teal-50 text-teal-800 border border-teal-200 shrink-0">#${c.id}</span>
                            <div class="flex items-center gap-1 shrink-0">
                                <span class="sla-badge-slot inline-flex items-center">${sla.badgeHtml}</span>
                                ${!c.is_template_waiting && c.can_reply === false ? '<span class="px-1.5 py-0.5 text-[8.5px] font-bold rounded bg-amber-50 text-amber-800 border border-amber-300 shrink-0" title="Janela de 24h Meta expirada">⏱️ Janela</span>' : (c.status === 'resolved' && c.can_reply === true ? '<span class="px-1.5 py-0.5 text-[8.5px] font-bold rounded bg-emerald-50 text-emerald-800 border border-emerald-300 shrink-0" title="Janela de 24h Meta ativa! Permite envio direto sem template.">🟢 Janela Ativa</span>' : '')}
                                ${c.unread_count > 0 ? `<span class="px-1.5 py-0.5 text-[9px] font-extrabold rounded-full bg-emerald-500 text-white shrink-0 shadow-2xs">${c.unread_count}</span>` : ''}
                            </div>
                        </div>

                        <!-- LINHA 2: NOME DO CONTATO E EMPRESA -->
                        <div class="min-w-0 py-0.5 space-y-0.5">
                            <h4 class="text-xs sm:text-[13px] font-bold text-slate-800 line-clamp-1 group-hover:text-teal-700 transition-colors leading-snug break-words" title="${CA.escapeHtml(contactName)}">
                                ${CA.escapeHtml(contactName)}
                            </h4>
                            ${companyName ? `
                                <div class="text-[11px] text-slate-500 font-medium truncate flex items-center gap-1 leading-tight group-hover:text-slate-600" title="${CA.escapeHtml(companyName)}">
                                    <span class="text-slate-400 text-[10.5px] shrink-0" aria-hidden="true">🏢</span>
                                    <span class="truncate">${CA.escapeHtml(companyName)}</span>
                                </div>
                            ` : ''}
                        </div>

                        <!-- LINHA 3: USUÁRIO E ÁREA -->
                        <div class="flex items-center justify-between gap-1.5 pt-2 border-t border-slate-100 min-w-0">
                            <div class="min-w-0 truncate">
                                ${assigneeBadge}
                            </div>
                            <span class="px-1.5 py-0.5 text-[9px] font-extrabold rounded ${deptStyle} shrink-0 truncate max-w-[130px]" title="${CA.escapeHtml(c.area_nome)}">
                                ${c.area_nome}
                            </span>
                        </div>
                    </div>
                `;
            };

            const isGroupedByArea = Boolean(CA.state.isAdmin) && CA.state.currentArea === 'ALL';
            let html = '';

            if (isGroupedByArea) {
                dashboardCardsGrid.className = 'space-y-6';

                const deptMeta = {
                    'DIRETORIA': {
                        icon: '💼',
                        name: 'Diretoria',
                        dotClass: 'bg-sky-500',
                        badgeClass: 'bg-sky-50 text-sky-800 border border-sky-200',
                        borderClass: 'border-sky-200',
                        titleClass: 'text-sky-900'
                    },
                    'SOCIETARIO': {
                        icon: '🏛️',
                        name: 'Societário',
                        dotClass: 'bg-amber-500',
                        badgeClass: 'bg-amber-50 text-amber-800 border border-amber-200',
                        borderClass: 'border-amber-200',
                        titleClass: 'text-amber-900'
                    },
                    'PESSOAL': {
                        icon: '👥',
                        name: 'Pessoal',
                        dotClass: 'bg-indigo-500',
                        badgeClass: 'bg-indigo-50 text-indigo-800 border border-indigo-200',
                        borderClass: 'border-indigo-200',
                        titleClass: 'text-indigo-900'
                    },
                    'FISCAL': {
                        icon: '📊',
                        name: 'Fiscal',
                        dotClass: 'bg-teal-500',
                        badgeClass: 'bg-teal-50 text-teal-800 border border-teal-200',
                        borderClass: 'border-teal-200',
                        titleClass: 'text-teal-900'
                    },
                    'CONTABIL': {
                        icon: '📈',
                        name: 'Contábil',
                        dotClass: 'bg-emerald-500',
                        badgeClass: 'bg-emerald-50 text-emerald-800 border border-emerald-200',
                        borderClass: 'border-emerald-200',
                        titleClass: 'text-emerald-900'
                    }
                };

                const areaPriority = ['DIRETORIA', 'SOCIETARIO', 'PESSOAL', 'FISCAL', 'CONTABIL'];
                const groups = {};

                conversations.forEach(c => {
                    const k = (c.area_key || 'OUTROS').toUpperCase().trim();
                    if (!groups[k]) {
                        groups[k] = [];
                    }
                    groups[k].push(c);
                });

                // Ordena os grupos: Diretoria primeiro e os demais na ordem definida, depois outros
                const orderedKeys = [];
                areaPriority.forEach(k => {
                    if (groups[k] && groups[k].length > 0) {
                        orderedKeys.push(k);
                    }
                });
                Object.keys(groups).forEach(k => {
                    if (!areaPriority.includes(k) && groups[k] && groups[k].length > 0) {
                        orderedKeys.push(k);
                    }
                });

                orderedKeys.forEach(k => {
                    const areaConvs = groups[k];
                    const meta = deptMeta[k] || {
                        icon: '📂',
                        name: CA.DEPT_NAME_MAP[k] || k,
                        dotClass: 'bg-slate-500',
                        badgeClass: 'bg-slate-100 text-slate-800 border border-slate-200',
                        borderClass: 'border-slate-200',
                        titleClass: 'text-slate-800'
                    };
                    const areaNome = (areaConvs[0] && areaConvs[0].area_nome) ? areaConvs[0].area_nome : meta.name;

                    let areaCardsHtml = '';
                    areaConvs.forEach(c => {
                        areaCardsHtml += renderCardHtml(c);
                    });

                    html += `
                        <section class="space-y-2.5">
                            <div class="flex items-center justify-between pb-1.5 border-b ${meta.borderClass}">
                                <div class="flex items-center gap-2">
                                    <span class="w-2.5 h-2.5 rounded-full ${meta.dotClass} shadow-2xs"></span>
                                    <h3 class="text-xs sm:text-sm font-bold ${meta.titleClass} flex items-center gap-1.5">
                                        <span aria-hidden="true">${meta.icon}</span>
                                        <span>${CA.escapeHtml(areaNome)}</span>
                                    </h3>
                                </div>
                                <span class="px-2 py-0.5 text-[10px] sm:text-[11px] font-extrabold rounded-md ${meta.badgeClass} shadow-2xs">
                                    ${areaConvs.length} ${statusLabel}
                                </span>
                            </div>
                            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-3">
                                ${areaCardsHtml}
                            </div>
                        </section>
                    `;
                });
            } else {
                dashboardCardsGrid.className = 'grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-3';
                conversations.forEach(c => {
                    html += renderCardHtml(c);
                });
            }

            const savedScroll = dashboardContainer ? dashboardContainer.scrollTop : 0;
            dashboardCardsGrid.innerHTML = html;
            if (dashboardContainer && savedScroll) {
                dashboardContainer.scrollTop = savedScroll;
            }

            dashboardCardsGrid.querySelectorAll('.dashboard-card').forEach(card => {
                card.addEventListener('click', () => {
                    const convId = card.getAttribute('data-id');
                    const accId = card.getAttribute('data-acc');
                    const convObj = conversations.find(c => String(c.id) === String(convId) && String(c.account_id) === String(accId));
                    if (convObj) this.selectConversation(convObj);
                });
            });
        },

        buildConversationsSignature(data) {
            if (!data || !data.conversations) return '';
            const convSig = (data.conversations || []).map(c => 
                `${c.account_id}:${c.id}:${c.status}:${c.unread_count}:${c.can_reply}:${c.last_activity_at || 0}:${(c.assignee && c.assignee.name) || ''}:${(c.last_message || '').substring(0, 30)}:${c.company_name || ''}`
            ).join('|');
            const areaSig = (data.areas_permitidas || []).map(a => `${a.key}:${a.count || 0}`).join('|');
            return `${CA.state.currentArea}_${CA.state.currentStatus}_${CA.state.searchQuery}_${areaSig}_${convSig}`;
        },

        lastConversationsSignature: null,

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

                    this.renderDepartmentTabs();
                    this.renderConversationsList(CA.state.currentConversationsList);

                    if (CA.state.isDashboardView) {
                        this.renderDashboardGrid(CA.state.currentConversationsList);
                    }
                } else if (!isSilent) {
                    this.renderConversationsError(data?.detail || 'Erro ao carregar lista de atendimentos.');
                }
            } catch (err) {
                console.error('Erro ao carregar conversas:', err);
                if (!isSilent) {
                    this.renderConversationsError('Não foi possível conectar à Central. Verifique a conexão.');
                }
            }
        },


        renderConversationsError(msg) {
            const convListContainer = document.getElementById('conversations-list-container');
            if (convListContainer) {
                convListContainer.innerHTML = `
                    <div class="p-6 text-center text-slate-500 text-xs">
                        <p class="font-bold text-amber-600 mb-1">⚠️ ${CA.escapeHtml(msg)}</p>
                        <button onclick="if(window.CentralAtendimento && window.CentralAtendimento.conversations) window.CentralAtendimento.conversations.loadConversations()" class="mt-2 px-3 py-1 bg-indigo-600 text-white rounded text-[11px] font-semibold hover:bg-indigo-700 transition">
                            Tentar Novamente
                        </button>
                    </div>
                `;
            }
        },

        renderDepartmentTabs() {
            const deptTabsContainer = document.getElementById('departments-tab-container');
            if (!deptTabsContainer || !CA.state.userAllowedAreas || CA.state.userAllowedAreas.length === 0) return;

            let totalCount = 0;
            CA.state.userAllowedAreas.forEach(a => { totalCount += (a.count || 0); });

            // Se as abas já existem no DOM, atualiza in-place para eliminar 100% de piscadas / re-render
            const existingButtons = deptTabsContainer.querySelectorAll('.dept-tab');
            if (existingButtons && existingButtons.length > 0) {
                existingButtons.forEach(btn => {
                    const areaKey = btn.getAttribute('data-area');
                    const isAll = (areaKey === 'ALL');
                    const isActive = isAll ? (CA.state.currentArea === 'ALL') : (CA.state.currentArea === areaKey);
                    const count = isAll ? totalCount : (CA.state.userAllowedAreas.find(a => a.key === areaKey)?.count || 0);

                    btn.className = `dept-tab px-1.5 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-between truncate ${
                        isActive 
                            ? 'bg-gradient-to-r from-teal-600 to-teal-700 text-white border-teal-600 font-bold shadow-sm' 
                            : 'bg-white/70 text-teal-800 border-teal-200/50 hover:text-teal-700 hover:bg-teal-50/50 backdrop-blur-sm'
                    }`;

                    const badge = btn.querySelector('.dept-tab-count');
                    if (badge) {
                        badge.innerText = count;
                        const badgeStyle = count > 0 
                            ? (isActive ? 'bg-white text-teal-700 font-extrabold' : 'bg-emerald-500 text-white font-extrabold shadow-xs')
                            : 'bg-teal-100/50 text-teal-500';
                        badge.className = `dept-tab-count ml-1 px-1.5 py-0.5 text-[9.5px] rounded-full shrink-0 ${badgeStyle}`;
                    }
                });
                return;
            }

            const isAllActive = CA.state.currentArea === 'ALL';
            const allBadgeStyle = totalCount > 0 
                ? (isAllActive ? 'bg-white text-teal-700 font-extrabold' : 'bg-emerald-500 text-white font-extrabold shadow-xs')
                : 'bg-teal-100/50 text-teal-500';

            let html = `
                <div class="grid grid-cols-3 gap-1.5">
                    <button data-area="ALL" class="dept-tab px-1.5 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-between truncate ${
                        isAllActive 
                            ? 'bg-gradient-to-r from-teal-600 to-teal-700 text-white border-teal-600 font-bold shadow-sm' 
                            : 'bg-white/70 text-teal-800 border-teal-200/50 hover:text-teal-700 hover:bg-teal-50/50 backdrop-blur-sm'
                    }">
                        <span class="truncate">Todos</span>
                        <span class="dept-tab-count ml-1 px-1.5 py-0.5 text-[9.5px] rounded-full shrink-0 ${allBadgeStyle}">${totalCount}</span>
                    </button>
            `;

            CA.state.userAllowedAreas.forEach(area => {
                const isActive = CA.state.currentArea === area.key;
                const cCount = area.count || 0;
                const badgeStyle = cCount > 0
                    ? (isActive ? 'bg-white text-teal-700 font-extrabold' : 'bg-emerald-500 text-white font-extrabold shadow-xs')
                    : 'bg-teal-100/50 text-teal-500';

                html += `
                    <button data-area="${area.key}" class="dept-tab px-1.5 py-1.5 text-[11px] font-semibold rounded-lg border text-center transition flex items-center justify-between truncate ${
                        isActive 
                            ? 'bg-gradient-to-r from-teal-600 to-teal-700 text-white border-teal-600 font-bold shadow-sm' 
                            : 'bg-white/70 text-teal-800 border-teal-200/50 hover:text-teal-700 hover:bg-teal-50/50 backdrop-blur-sm'
                    }">
                        <span class="truncate">${area.nome}</span>
                        <span class="dept-tab-count ml-1 px-1.5 py-0.5 text-[9.5px] rounded-full shrink-0 ${badgeStyle}">${cCount}</span>
                    </button>
                `;
            });

            html += '</div>';
            deptTabsContainer.innerHTML = html;

            deptTabsContainer.querySelectorAll('.dept-tab').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const selectedArea = e.currentTarget.getAttribute('data-area');
                    CA.state.currentArea = selectedArea;
                    this.loadConversations();
                });
            });
        },

        renderConversationsList(conversations) {
            const convListContainer = document.getElementById('conversations-list-container');
            if (!convListContainer) return;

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
                if (CA.state.activeConversation && 
                    String(CA.state.activeConversation.id) === String(c.id) && 
                    String(CA.state.activeConversation.account_id) === String(c.account_id)) {
                    c.unread_count = 0;
                }
                const isActive = CA.state.activeConversation && 
                    String(CA.state.activeConversation.id) === String(c.id) && 
                    String(CA.state.activeConversation.account_id) === String(c.account_id);
                const timeAgo = CA.formatTimeAgo(c.last_activity_at);
                const initial = (c.client_name || '?').charAt(0).toUpperCase();

                const assigneeName = (c.assignee && c.assignee.name) ? c.assignee.name : (c.auto_assigned ? CA.state.userName : null);
                const assigneeBadge = assigneeName
                    ? `<span class="px-1.5 py-0.5 text-[9px] font-bold rounded bg-emerald-50 text-emerald-700 border border-emerald-200 shrink-0 truncate max-w-[110px]" title="Atribuído a ${CA.escapeHtml(assigneeName)}">👤 ${CA.escapeHtml(assigneeName)}</span>`
                    : `<span class="px-1.5 py-0.5 text-[9px] font-medium rounded bg-slate-100 text-slate-500 border border-slate-200 shrink-0">👤 Livre</span>`;

                const deptStripe = {
                    'FISCAL': 'dept-stripe-fiscal',
                    'PESSOAL': 'dept-stripe-pessoal',
                    'CONTABIL': 'dept-stripe-contabil',
                    'SOCIETARIO': 'dept-stripe-societario',
                    'DIRETORIA': 'dept-stripe-diretoria'
                };
                const stripeClass = deptStripe[c.area_key] || '';
                const sla = this.calculateSlaStatus(c);

                html += `
                    <div 
                        data-id="${c.id}" 
                        data-acc="${c.account_id}" 
                        class="conv-card conv-card-enhanced ${stripeClass} p-3 cursor-pointer transition ${
                            isActive ? 'conv-active' : ''
                        } ${sla.pulseClass}"
                    >
                        <div class="flex items-start space-x-3">
                            <div class="w-8.5 h-8.5 rounded-full bg-gradient-to-br from-teal-100 to-teal-50 text-teal-700 font-bold text-xs flex items-center justify-center shrink-0 mt-0.5 border border-teal-200/60">
                                ${initial}
                            </div>
                            <div class="flex-1 min-w-0">
                                <div class="flex items-center justify-between">
                                    <div class="flex items-center gap-1.5 min-w-0">
                                        <h4 class="text-xs font-bold text-slate-800 truncate">${CA.escapeHtml(c.client_name)}</h4>
                                        <span class="px-1 py-0.2 text-[8.5px] font-mono font-bold rounded bg-indigo-50 text-indigo-700 border border-indigo-200 shrink-0">#${c.id}</span>
                                    </div>
                                    <div class="flex items-center gap-1 shrink-0">
                                        <span class="sla-badge-slot inline-flex items-center">${sla.badgeHtml}</span>
                                        <span class="time-ago-slot text-[10px] text-teal-500/70 font-mono shrink-0">${timeAgo}</span>
                                    </div>
                                </div>
                                <p class="text-[11px] text-slate-500 truncate mt-0.5">${CA.escapeHtml((c.last_message || '').replace(/^\s*\*([^*\n]+) - ([^*\n]+):\*\s*/, '').trim() || 'Sem mensagens')}</p>

                                <div class="flex items-center space-x-1.5 mt-1.5 flex-wrap gap-y-1">
                                    ${assigneeBadge}
                                    <span class="px-1.5 py-0.5 text-[9px] font-bold rounded bg-teal-50 text-teal-700 border border-teal-200/60 shrink-0">
                                        ${c.area_nome}
                                    </span>
                                    ${!c.is_template_waiting && c.can_reply === false ? '<span class="px-1.5 py-0.5 text-[8.5px] font-bold rounded bg-amber-50 text-amber-800 border border-amber-300 shrink-0" title="Janela de 24h Meta expirada">⏱️ Janela Expirada</span>' : (c.status === 'resolved' && c.can_reply === true ? '<span class="px-1.5 py-0.5 text-[8.5px] font-bold rounded bg-emerald-50 text-emerald-800 border border-emerald-300 shrink-0" title="Janela de 24h Meta ativa! Permite envio direto sem template.">🟢 Janela Ativa</span>' : '')}
                                    ${c.unread_count > 0 ? `<span class="px-1.5 py-0.5 text-[9px] font-bold rounded-full bg-emerald-500 text-white shrink-0 shadow-2xs">${c.unread_count}</span>` : ''}
                                </div>
                            </div>
                        </div>
                    </div>
                `;
            });

            const savedScroll = convListContainer.scrollTop;
            convListContainer.innerHTML = html;
            convListContainer.scrollTop = savedScroll;

            convListContainer.querySelectorAll('.conv-card').forEach(card => {
                card.addEventListener('click', () => {
                    const convId = card.getAttribute('data-id');
                    const accId = card.getAttribute('data-acc');
                    const convObj = conversations.find(c => String(c.id) === String(convId) && String(c.account_id) === String(accId));
                    if (convObj) this.selectConversation(convObj);
                });
            });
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

            // Update active state in sidebar list locally without destroying DOM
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
        },

        setStatusFilter(status) {
            CA.state.currentStatus = status;
            const statusFilterOpenBtn = document.getElementById('status-filter-open');
            const statusFilterResolvedBtn = document.getElementById('status-filter-resolved');
            const dashFilterOpenBtn = document.getElementById('dashboard-status-filter-open');
            const dashFilterResolvedBtn = document.getElementById('dashboard-status-filter-resolved');

            const applyPills = (openBtn, resolvedBtn, isSidebar) => {
                if (!openBtn || !resolvedBtn) return;
                if (status === 'open') {
                    openBtn.className = isSidebar 
                        ? 'status-pill-active flex-1 py-1.5 text-xs rounded-lg transition' 
                        : 'status-pill-active py-1 px-2.5 text-xs rounded-lg transition font-bold shadow-2xs';
                    resolvedBtn.className = isSidebar 
                        ? 'flex-1 py-1.5 text-xs font-semibold rounded-lg text-teal-800/70 hover:text-teal-900 hover:bg-white/40 transition' 
                        : 'py-1 px-2.5 text-xs font-semibold rounded-lg text-slate-600 hover:text-teal-900 hover:bg-white/60 transition';
                } else {
                    resolvedBtn.className = isSidebar 
                        ? 'status-pill-active flex-1 py-1.5 text-xs rounded-lg transition' 
                        : 'status-pill-active py-1 px-2.5 text-xs rounded-lg transition font-bold shadow-2xs';
                    openBtn.className = isSidebar 
                        ? 'flex-1 py-1.5 text-xs font-semibold rounded-lg text-teal-800/70 hover:text-teal-900 hover:bg-white/40 transition' 
                        : 'py-1 px-2.5 text-xs font-semibold rounded-lg text-slate-600 hover:text-teal-900 hover:bg-white/60 transition';
                }
            };

            applyPills(statusFilterOpenBtn, statusFilterResolvedBtn, true);
            applyPills(dashFilterOpenBtn, dashFilterResolvedBtn, false);

            this.loadConversations();
        }
    };

})(window.CentralAtendimento);
