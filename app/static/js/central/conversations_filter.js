/**
 * Central de Atendimento — Módulo de Filtros, Abas e SLA (conversations_filter.js)
 * Responsável pelo cálculo e atualização de SLA em tempo real, renderização de abas
 * departamentais e controle dos filtros de status (abertos/resolvidos).
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.conversationsFilter = {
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

                const sla = (this.calculateSlaStatus ? this.calculateSlaStatus(c) : (CA.conversations && CA.conversations.calculateSlaStatus ? CA.conversations.calculateSlaStatus(c) : null)) || { level: 'normal', badgeHtml: '', pulseClass: '' };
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
                    if (this.loadConversations) {
                        this.loadConversations();
                    } else if (CA.conversations && typeof CA.conversations.loadConversations === 'function') {
                        CA.conversations.loadConversations();
                    }
                });
            });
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

            if (this.loadConversations) {
                this.loadConversations();
            } else if (CA.conversations && typeof CA.conversations.loadConversations === 'function') {
                CA.conversations.loadConversations();
            }
        }
    };

})(window.CentralAtendimento);
