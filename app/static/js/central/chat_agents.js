/**
 * Central de Atendimento — Módulo de Agentes, Status & Sincronização (chat_agents.js)
 * Responsável pela listagem e atribuição de atendentes, transferências de setor,
 * resolução/reabertura de conversas e integridade de sincronização com a Linha Geral.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.chatAgents = {
        _isTogglingResolve: false,
        _isSyncing: false,

        async loadAccountAgents(accountId) {
            const container = document.getElementById('container-agents-items');
            if (!container) return;

            container.innerHTML = '<div class="px-3 py-2 text-xs text-slate-400 italic">Carregando agentes...</div>';

            try {
                const data = await CA.api.fetchAccountAgents(accountId);
                if (data.status === 'success' && data.agents && data.agents.length > 0) {
                    let html = `
                        <button type="button" data-agent-id="0" class="btn-assign-agent-item w-full text-left px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 font-medium transition flex items-center gap-1.5">
                            <span>👤 Deixar Livre (Desatribuir)</span>
                        </button>
                    `;
                    data.agents.forEach(ag => {
                        const isCurrent = CA.state.activeConversation && CA.state.activeConversation.assignee && (CA.state.activeConversation.assignee.id === ag.id || CA.state.activeConversation.assignee.name === ag.name);
                        html += `
                            <button type="button" data-agent-id="${ag.id}" class="btn-assign-agent-item w-full text-left px-3 py-1.5 text-xs text-slate-800 hover:bg-indigo-50 font-medium transition flex items-center justify-between group/item ${isCurrent ? 'bg-indigo-50/80 text-indigo-700 font-bold' : ''}">
                                <span class="truncate">👤 ${CA.escapeHtml(ag.name)}</span>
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
                            this.handleAssignAgent(agId > 0 ? agId : null);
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
                            this.handleAssignAgent(null);
                        });
                    });
                }
            } catch (err) {
                console.error('Erro ao carregar agentes da conta:', err);
                container.innerHTML = '<div class="px-3 py-2 text-xs text-red-500 italic">Erro ao carregar agentes.</div>';
            }
        },

        async handleAssignAgent(agentId) {
            if (!CA.state.activeConversation) return;
            try {
                const data = await CA.api.assignAgent(CA.state.activeConversation.account_id, CA.state.activeConversation.id, agentId);
                if (data.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Atribuição Concluída', agentId ? 'Conversa atribuída ao novo agente.' : 'Conversa desatribuída (livre).', 'success');
                    }
                    // Fecha automaticamente a visualização do chat e retorna ao painel geral
                    CA.conversations.showDashboardView();
                    await CA.conversations.loadConversations();
                }
            } catch (err) {
                console.error('Erro ao reatribuir agente:', err);
            }
        },

        async handleTransfer(targetArea) {
            if (!CA.state.activeConversation) return;
            try {
                const data = await CA.api.transferArea(CA.state.activeConversation.account_id, CA.state.activeConversation.id, targetArea);
                if (data.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Transferência Realizada', `Conversa transferida para o setor ${targetArea}.`, 'success');
                    }
                    // Fecha a visualização do chat atual e volta ao painel geral
                    CA.conversations.showDashboardView();
                    await CA.conversations.loadConversations();
                }
            } catch (err) {
                console.error('Erro ao transferir:', err);
            }
        },

        async handleToggleResolve() {
            if (!CA.state.activeConversation || this._isTogglingResolve) return;
            this._isTogglingResolve = true;

            const btn = document.getElementById('btn-toggle-resolve');
            if (btn) btn.disabled = true;

            const conv = CA.state.activeConversation;
            const newStatus = conv.status === 'resolved' ? 'open' : 'resolved';
            const accId = conv.account_id;
            const convId = conv.id;

            try {
                const data = await CA.api.toggleStatus(accId, convId, newStatus);
                if (data && data.status === 'success') {
                    if (newStatus === 'resolved') {
                        // Fecha automaticamente a visualização do chat e retorna à grade do Painel
                        CA.conversations.showDashboardView();
                    } else {
                        conv.status = newStatus;
                        CA.conversations.selectConversation(conv);
                    }
                    await CA.conversations.loadConversations();
                    if (typeof showToast === 'function') {
                        showToast(
                            newStatus === 'resolved' ? 'Atendimento Finalizado' : 'Atendimento Reaberto',
                            newStatus === 'resolved' ? 'Conversa encerrada e mensagem de encerramento enviada ao cliente.' : 'Conversa reaberta para atendimento.',
                            newStatus === 'resolved' ? 'success' : 'info'
                        );
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao alterar status', data?.detail || 'Não foi possível alterar o status do atendimento.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao alterar status:', err);
                if (typeof showToast === 'function') {
                    showToast('Erro de Conexão', 'Não foi possível alterar o status do atendimento. Tente novamente.', 'error');
                }
            } finally {
                this._isTogglingResolve = false;
                if (btn) btn.disabled = false;
            }
        },

        async verificarSincronizacao(accId, convId) {
            const banner = document.getElementById('chat-sync-banner');
            if (!banner) return;
            try {
                const res = await CA.api.fetchConversationSyncStatus(accId, convId);
                if (CA.state.isDashboardView || 
                    !CA.state.activeConversation || 
                    String(CA.state.activeConversation.id) !== String(convId) || 
                    String(CA.state.activeConversation.account_id) !== String(accId)) {
                    banner.classList.add('hidden');
                    return;
                }
                if (res && res.desincronizado && res.missing_count > 0) {
                    const countBadge = document.getElementById('chat-sync-badge-count');
                    const textSpan = document.getElementById('chat-sync-banner-text');
                    if (countBadge) countBadge.textContent = res.missing_count;
                    if (textSpan) {
                        textSpan.textContent = res.missing_count === 1
                            ? '1 mensagem do cliente na Linha Geral aguarda sincronização neste setor.'
                            : `${res.missing_count} mensagens do cliente na Linha Geral aguardam sincronização neste setor.`;
                    }
                    banner.classList.remove('hidden');
                } else {
                    banner.classList.add('hidden');
                }
            } catch (err) {
                console.warn('Erro ao verificar integridade de sincronização:', err);
                banner.classList.add('hidden');
            }
        },

        async executarSincronizacaoDireta() {
            if (!CA.state.activeConversation || this._isSyncing) return;
            this._isSyncing = true;
            const accId = CA.state.activeConversation.account_id;
            const convId = CA.state.activeConversation.id;
            const syncBtn = document.getElementById('btn-sync-chat-messages');
            if (syncBtn) {
                syncBtn.disabled = true;
                syncBtn.innerHTML = '<span>⏳ Sincronizando...</span>';
            }
            try {
                const res = await CA.api.syncConversationMessages(accId, convId);
                if (res && res.status === 'success') {
                    const count = res.injected_count !== undefined ? res.injected_count : 1;
                    const msgTexto = count > 0
                        ? `${count} mensagem(ns) sincronizada(s) com sucesso!`
                        : 'Todas as mensagens já estão sincronizadas com sucesso!';
                    if (typeof showToast === 'function') {
                        showToast('Sincronização Concluída', msgTexto, 'success');
                    } else if (window.Toastify) {
                        Toastify({
                            text: `✅ ${msgTexto}`,
                            duration: 3500,
                            gravity: "top",
                            position: "center",
                            style: { background: "#059669", borderRadius: "12px", fontSize: "13px" }
                        }).showToast();
                    }
                    const banner = document.getElementById('chat-sync-banner');
                    if (banner) banner.classList.add('hidden');

                    try {
                        if (CA.chat && typeof CA.chat.loadMessages === 'function') {
                            await CA.chat.loadMessages(accId, convId, false, true);
                        }
                    } catch (loadErr) {
                        console.warn('Erro não bloqueante ao recarregar mensagens pós-sync:', loadErr);
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro na Sincronização', res?.detail || 'Não foi possível sincronizar as mensagens.', 'error');
                    } else if (window.Toastify) {
                        Toastify({
                            text: `❌ ${res?.detail || 'Não foi possível sincronizar as mensagens.'}`,
                            duration: 4000,
                            gravity: "top",
                            position: "center",
                            style: { background: "#e11d48", borderRadius: "12px", fontSize: "13px" }
                        }).showToast();
                    }
                }
            } catch (err) {
                console.error('Erro na sincronização direta:', err);
                if (typeof showToast === 'function') {
                    showToast('Erro de Conexão', 'Falha na conexão ao tentar sincronizar mensagens.', 'error');
                } else if (window.Toastify) {
                    Toastify({
                        text: '❌ Falha de conexão ao sincronizar mensagens.',
                        duration: 4000,
                        gravity: "top",
                        position: "center",
                        style: { background: "#e11d48", borderRadius: "12px", fontSize: "13px" }
                    }).showToast();
                }
            } finally {
                this._isSyncing = false;
                if (syncBtn) {
                    syncBtn.disabled = false;
                    syncBtn.innerHTML = '<span>⚡ Sincronizar Agora</span>';
                }
            }
        }
    };

    // Auto-registro no namespace CA.chat para backward compatibility
    CA.chat = CA.chat || {};
    Object.assign(CA.chat, CA.chatAgents);

})(window.CentralAtendimento);
