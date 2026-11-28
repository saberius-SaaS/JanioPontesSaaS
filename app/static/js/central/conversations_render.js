/**
 * Central de Atendimento — Módulo de Renderização de Conversas (conversations_render.js)
 * Responsável pela renderização visual da lista lateral de conversas, da grade do
 * painel geral (dashboard) e dos estados de erro e vazio.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.conversationsRender = {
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
                const sla = (this.calculateSlaStatus ? this.calculateSlaStatus(c) : (CA.conversations && CA.conversations.calculateSlaStatus ? CA.conversations.calculateSlaStatus(c) : null)) || { level: 'normal', badgeHtml: '', pulseClass: '' };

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
                    if (convObj) {
                        if (this.selectConversation) {
                            this.selectConversation(convObj);
                        } else if (CA.conversations && typeof CA.conversations.selectConversation === 'function') {
                            CA.conversations.selectConversation(convObj);
                        }
                    }
                });
            });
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

                const sla = (this.calculateSlaStatus ? this.calculateSlaStatus(c) : (CA.conversations && CA.conversations.calculateSlaStatus ? CA.conversations.calculateSlaStatus(c) : null)) || { level: 'normal', badgeHtml: '', pulseClass: '' };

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
                    if (convObj) {
                        if (this.selectConversation) {
                            this.selectConversation(convObj);
                        } else if (CA.conversations && typeof CA.conversations.selectConversation === 'function') {
                            CA.conversations.selectConversation(convObj);
                        }
                    }
                });
            });
        }
    };

})(window.CentralAtendimento);
