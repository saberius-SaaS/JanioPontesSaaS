/**
 * Janio Pontes SaaS — Monitor Global de Alertas da Central de Atendimento (global_central_alerts.js)
 * Permite que operadores recebam sinais sonoros e visuais (badges na barra lateral)
 * mesmo enquanto navegam por outras áreas da plataforma (Tarefas, Clientes, Dashboard, etc.).
 */

(function() {
    'use strict';

    // Se já estiver na página dedicada da Central, não executa o monitor global para evitar polling duplicado
    if (window.location.pathname.startsWith('/atendimento')) {
        return;
    }

    const GlobalCentral = {
        previousConversationsMap: new Map(),
        hasInitialLoadDone: false,
        timer: null,
        POLL_INTERVAL_MS: 15000, // 15 segundos entre checagens globais leves

        init() {
            if (window.CentralAtendimento && window.CentralAtendimento.audio) {
                window.CentralAtendimento.audio.init();
            }

            this.fetchAndNotify();
            this.timer = setInterval(() => this.fetchAndNotify(), this.POLL_INTERVAL_MS);
        },

        async fetchAndNotify() {
            try {
                const res = await fetch('/api/central/conversas?area=ALL&status_filter=open', {
                    headers: { 'Accept': 'application/json' }
                });

                if (!res.ok) return;
                const data = await res.json();
                if (data.status !== 'success' || !Array.isArray(data.conversations)) return;

                const conversations = data.conversations;
                const CA = window.CentralAtendimento;

                let unreadTotal = 0;
                let hasCriticalSla = false;
                let hasNewConversation = false;
                let hasNewIncomingMessage = false;

                const now = Date.now();

                conversations.forEach(c => {
                    const key = `${c.account_id}_${c.id}`;
                    const prev = this.previousConversationsMap.get(key);
                    const unread = c.unread_count || 0;
                    unreadTotal += unread;

                    if (this.hasInitialLoadDone && CA && CA.audio) {
                        if (!prev) {
                            if (c.status === 'open') {
                                hasNewConversation = true;
                            }
                        } else if (unread > (prev.unread_count || 0)) {
                            hasNewIncomingMessage = true;
                        }
                    }

                    // Cálculo de SLA (> 5 min)
                    if (c.last_activity_at && (unread > 0 || !c.assignee)) {
                        const date = new Date(typeof c.last_activity_at === 'number' ? c.last_activity_at * 1000 : c.last_activity_at);
                        const diffMins = Math.floor((now - date) / 60000);
                        if (diffMins >= 5) {
                            hasCriticalSla = true;
                        }
                    }
                });

                // Disparo de sons sonoros no nível global
                if (this.hasInitialLoadDone && CA && CA.audio) {
                    if (hasNewConversation) {
                        CA.audio.playNewConversation();
                    } else if (hasNewIncomingMessage) {
                        CA.audio.playNewMessage();
                    } else if (hasCriticalSla) {
                        CA.audio.playOverdueReminder();
                    }
                }

                // Atualização do mapa de histórico
                this.previousConversationsMap.clear();
                conversations.forEach(c => {
                    this.previousConversationsMap.set(`${c.account_id}_${c.id}`, {
                        unread_count: c.unread_count || 0,
                        last_activity_at: c.last_activity_at || 0,
                        status: c.status
                    });
                });
                this.hasInitialLoadDone = true;

                // Atualização visual do Badge na Barra Lateral
                this.updateSidebarBadge(conversations.length, unreadTotal, hasCriticalSla);

            } catch (err) {
                // Silencioso para não poluir o console de outras páginas
            }
        },

        updateSidebarBadge(totalOpen, unreadTotal, hasCriticalSla) {
            const badge = document.getElementById('badge-central-atendimento');
            if (!badge) return;

            if (totalOpen > 0) {
                badge.classList.remove('hidden');
                
                if (hasCriticalSla) {
                    badge.className = 'ml-auto bg-rose-500 text-white text-[9px] font-extrabold px-1.5 py-0.5 rounded-full shadow-sm shadow-rose-900/30 animate-pulse flex items-center gap-0.5';
                    badge.innerHTML = `⏱️ ${unreadTotal > 0 ? unreadTotal : totalOpen}`;
                    badge.title = `${totalOpen} atendimento(s) aberto(s) — Atenção: há conversas aguardando há mais de 5 minutos!`;
                } else if (unreadTotal > 0) {
                    badge.className = 'ml-auto bg-emerald-500 text-white text-[9px] font-extrabold px-1.5 py-0.5 rounded-full shadow-sm shadow-emerald-900/30 flex items-center gap-0.5';
                    badge.innerHTML = `${unreadTotal}`;
                    badge.title = `${unreadTotal} mensagem(ns) não lida(s) na Central de Atendimento`;
                } else {
                    badge.className = 'ml-auto bg-teal-500/80 text-white text-[9px] font-bold px-1.5 py-0.5 rounded-full shadow-xs flex items-center gap-0.5';
                    badge.innerHTML = `${totalOpen}`;
                    badge.title = `${totalOpen} atendimento(s) em andamento`;
                }
            } else {
                badge.classList.add('hidden');
            }
        }
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => GlobalCentral.init());
    } else {
        GlobalCentral.init();
    }
})();
