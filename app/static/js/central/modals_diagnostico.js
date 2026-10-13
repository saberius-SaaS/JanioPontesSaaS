/**
 * Central de Atendimento — Módulo de Diagnóstico e Recuperação Técnica (modals_diagnostico.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let currentDiagAccId = null;
    let currentDiagConvId = null;
    let isRecovering = false;

    CA.diagnostico = {
        async openModal(accId, convId) {
            const modal = document.getElementById('modal-conversa-diagnostico');
            if (!modal) return;

            currentDiagAccId = accId || (CA.state.activeConversation ? CA.state.activeConversation.account_id : null);
            currentDiagConvId = convId || (CA.state.activeConversation ? CA.state.activeConversation.id : null);

            if (!currentDiagAccId || !currentDiagConvId) {
                if (typeof showToast === 'function') {
                    showToast('Diagnóstico', 'Selecione uma conversa para auditar.', 'warning');
                }
                return;
            }

            modal.classList.remove('hidden');
            await this.carregarDiagnostico();
        },

        fecharModal() {
            const modal = document.getElementById('modal-conversa-diagnostico');
            if (modal) modal.classList.add('hidden');
        },

        async carregarDiagnostico() {
            const loading = document.getElementById('diag-loading-state');
            const content = document.getElementById('diag-content-container');

            if (loading) loading.classList.remove('hidden');
            if (content) content.classList.add('hidden');

            try {
                const data = await CA.api.fetchConversationDiagnostic(currentDiagAccId, currentDiagConvId);
                if (data && data.status === 'success') {
                    this.renderizarDiagnostico(data);
                    if (loading) loading.classList.add('hidden');
                    if (content) content.classList.remove('hidden');
                } else {
                    if (loading) {
                        loading.innerHTML = `
                            <div class="text-rose-600 font-bold text-xs flex flex-col items-center gap-2">
                                <i class="fa-solid fa-triangle-exclamation text-2xl"></i>
                                <span>${CA.escapeHtml(data?.detail || 'Erro ao auditar a conversa.')}</span>
                            </div>
                        `;
                    }
                }
            } catch (err) {
                console.error('Erro ao auditar conversa:', err);
                if (loading) {
                    loading.innerHTML = `
                        <div class="text-rose-600 font-bold text-xs flex flex-col items-center gap-2">
                            <i class="fa-solid fa-triangle-exclamation text-2xl"></i>
                            <span>Falha na comunicação ao auditar a conversa.</span>
                        </div>
                    `;
                }
            }
        },

        renderizarDiagnostico(d) {
            // Header
            const badgeConv = document.getElementById('diag-badge-conversation');
            const badgeArea = document.getElementById('diag-badge-area');
            const clientSubtitle = document.getElementById('diag-client-subtitle');

            if (badgeConv) badgeConv.innerText = `#${d.conversation_id} (Conta ${d.account_id})`;
            if (badgeArea) badgeArea.innerText = d.area_nome || d.area_key;
            if (clientSubtitle) {
                clientSubtitle.innerText = `Cliente: ${d.client_name || '--'} | Telefone: ${d.client_phone || '--'}`;
            }

            // Status Banner
            const banner = document.getElementById('diag-status-banner');
            const iconEl = document.getElementById('diag-status-icon');
            const pillEl = document.getElementById('diag-status-pill');
            const titleEl = document.getElementById('diag-status-title');
            const summaryEl = document.getElementById('diag-status-summary');
            const btnRecoverTop = document.getElementById('btn-diag-action-recover-top');
            const btnRecoverBottom = document.getElementById('btn-diag-action-recover-bottom');

            const diag = d.diagnostico || {};
            const state = diag.state; // 'desincronizado' | 'janela_fechada' | 'ok'

            if (titleEl) titleEl.innerText = diag.title || 'Diagnóstico';
            if (summaryEl) summaryEl.innerText = diag.summary || '';

            if (state === 'desincronizado') {
                if (banner) banner.className = "p-3.5 sm:p-4 rounded-xl border border-rose-300 bg-rose-50/90 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs";
                if (iconEl) {
                    iconEl.className = "w-9 h-9 rounded-xl bg-rose-600 flex items-center justify-center text-white shrink-0 mt-0.5 shadow-xs";
                    iconEl.innerHTML = '<i class="fa-solid fa-triangle-exclamation text-sm"></i>';
                }
                if (pillEl) {
                    pillEl.className = "px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide rounded-md bg-rose-200 text-rose-800";
                    pillEl.innerText = "Divergência Detectada";
                }
                if (btnRecoverTop) {
                    btnRecoverTop.classList.remove('hidden');
                    btnRecoverTop.classList.add('flex');
                }
                if (btnRecoverBottom) {
                    btnRecoverBottom.classList.remove('hidden');
                    btnRecoverBottom.classList.add('flex');
                }
            } else if (state === 'janela_fechada') {
                if (banner) banner.className = "p-3.5 sm:p-4 rounded-xl border border-amber-300 bg-amber-50/90 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs";
                if (iconEl) {
                    iconEl.className = "w-9 h-9 rounded-xl bg-amber-600 flex items-center justify-center text-white shrink-0 mt-0.5 shadow-xs";
                    iconEl.innerHTML = '<i class="fa-solid fa-lock text-sm"></i>';
                }
                if (pillEl) {
                    pillEl.className = "px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide rounded-md bg-amber-200 text-amber-900";
                    pillEl.innerText = "Janela Meta Fechada";
                }
                if (btnRecoverTop) {
                    btnRecoverTop.classList.remove('hidden');
                    btnRecoverTop.classList.add('flex');
                }
                if (btnRecoverBottom) {
                    btnRecoverBottom.classList.remove('hidden');
                    btnRecoverBottom.classList.add('flex');
                }
            } else {
                if (banner) banner.className = "p-3.5 sm:p-4 rounded-xl border border-emerald-300 bg-emerald-50/90 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 shadow-xs";
                if (iconEl) {
                    iconEl.className = "w-9 h-9 rounded-xl bg-emerald-600 flex items-center justify-center text-white shrink-0 mt-0.5 shadow-xs";
                    iconEl.innerHTML = '<i class="fa-solid fa-circle-check text-sm"></i>';
                }
                if (pillEl) {
                    pillEl.className = "px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide rounded-md bg-emerald-200 text-emerald-800";
                    pillEl.innerText = "100% Sincronizado";
                }
                if (btnRecoverTop) {
                    btnRecoverTop.classList.add('hidden');
                    btnRecoverTop.classList.remove('flex');
                }
                if (btnRecoverBottom) {
                    btnRecoverBottom.classList.add('hidden');
                    btnRecoverBottom.classList.remove('flex');
                }
            }

            // Missing Messages Box
            const missingBox = document.getElementById('diag-missing-box');
            const missingCount = document.getElementById('diag-missing-count');
            const missingList = document.getElementById('diag-missing-list');
            const missingArr = diag.missing_messages || [];

            if (missingArr.length > 0) {
                if (missingBox) missingBox.classList.remove('hidden');
                if (missingCount) missingCount.innerText = missingArr.length;
                if (missingList) {
                    missingList.innerHTML = missingArr.map(m => `
                        <div class="bg-white p-2 rounded-lg border border-rose-200 text-xs shadow-2xs flex items-center justify-between gap-2">
                            <div class="min-w-0">
                                <span class="font-bold text-slate-800 truncate block">💬 "${CA.escapeHtml(m.content)}"</span>
                                <span class="text-[10px] text-slate-400 font-mono">${CA.formatTime(m.created_at)}</span>
                            </div>
                            <span class="px-2 py-0.5 bg-rose-100 text-rose-700 font-bold text-[9px] rounded shrink-0">Retida na Linha Principal</span>
                        </div>
                    `).join('');
                }
            } else {
                if (missingBox) missingBox.classList.add('hidden');
            }

            // Sector Card
            const sConv = d.sector_conversation || {};
            const sectorCardTitle = document.getElementById('diag-sector-card-title');
            const sectorIdBadge = document.getElementById('diag-sector-id-badge');
            const sectorStatus = document.getElementById('diag-sector-status');
            const sectorCanReply = document.getElementById('diag-sector-canreply');
            const sectorAssignee = document.getElementById('diag-sector-assignee');
            const sectorMsgCount = document.getElementById('diag-sector-msgcount');
            const sectorRecent = document.getElementById('diag-sector-recent-msgs');

            if (sectorCardTitle) sectorCardTitle.innerText = `${d.area_nome} (Conta ${d.account_id})`;
            if (sectorIdBadge) sectorIdBadge.innerText = `#${sConv.id || '--'}`;
            if (sectorStatus) {
                sectorStatus.innerText = sConv.status === 'open' ? '🟢 Aberta' : (sConv.status === 'resolved' ? '⚪ Resolvida' : sConv.status);
            }
            if (sectorCanReply) {
                sectorCanReply.innerText = sConv.can_reply ? '🟢 Aberta (Ativa)' : '🔴 Fechada';
                sectorCanReply.className = sConv.can_reply ? 'font-bold text-emerald-600' : 'font-bold text-rose-600';
            }
            if (sectorAssignee) sectorAssignee.innerText = sConv.assignee ? `👤 ${sConv.assignee}` : '👤 Livre';
            if (sectorMsgCount) sectorMsgCount.innerText = sConv.messages_count || 0;

            if (sectorRecent) {
                const msgs = sConv.recent_messages || [];
                if (msgs.length === 0) {
                    sectorRecent.innerHTML = '<div class="text-slate-400 italic text-[10px]">Sem mensagens registradas.</div>';
                } else {
                    sectorRecent.innerHTML = msgs.map(m => `
                        <div class="p-1.5 rounded bg-slate-50 border border-slate-100 flex items-center justify-between gap-1">
                            <span class="truncate ${m.is_client ? 'font-bold text-teal-800' : 'text-slate-700'}">${m.is_client ? '👤' : '🎧'} ${CA.escapeHtml(m.content || '[Anexo/Template]')}</span>
                            <span class="text-[9px] font-mono text-slate-400 shrink-0">${CA.formatTime(m.created_at)}</span>
                        </div>
                    `).join('');
                }
            }

            // Main Account (Conta 1) Card
            const mConv = d.main_conversation || {};
            const mainIdBadge = document.getElementById('diag-main-id-badge');
            const mainStatus = document.getElementById('diag-main-status');
            const mainCanReply = document.getElementById('diag-main-canreply');
            const cacheStatus = document.getElementById('diag-cache-status');
            const mainMsgCount = document.getElementById('diag-main-msgcount');
            const mainRecent = document.getElementById('diag-main-recent-msgs');

            if (mainIdBadge) mainIdBadge.innerText = mConv.id ? `#${mConv.id}` : 'Sem conversa';
            if (mainStatus) {
                mainStatus.innerText = mConv.status === 'open' ? '🟢 Aberta (Bot travado)' : (mConv.status || 'Inexistente');
            }
            if (mainCanReply) {
                mainCanReply.innerText = mConv.can_reply ? '🟢 Aberta' : '🔴 Fechada';
                mainCanReply.className = mConv.can_reply ? 'font-bold text-emerald-600' : 'font-bold text-rose-600';
            }
            if (cacheStatus) {
                const cDept = d.cache_active;
                cacheStatus.innerText = cDept ? `Conta ${cDept.account_id} (#${cDept.conversation_id})` : 'Sem cache ativo';
            }
            if (mainMsgCount) mainMsgCount.innerText = mConv.messages_count || 0;

            if (mainRecent) {
                const msgs = mConv.recent_messages || [];
                if (msgs.length === 0) {
                    mainRecent.innerHTML = '<div class="text-slate-400 italic text-[10px]">Sem mensagens na Linha Principal.</div>';
                } else {
                    mainRecent.innerHTML = msgs.map(m => `
                        <div class="p-1.5 rounded bg-slate-50 border border-slate-100 flex items-center justify-between gap-1">
                            <span class="truncate ${m.is_client ? 'font-bold text-emerald-800' : 'text-slate-700'}">${m.is_client ? '👤' : '🤖'} ${CA.escapeHtml(m.content || '[Anexo/Template]')}</span>
                            <span class="text-[9px] font-mono text-slate-400 shrink-0">${CA.formatTime(m.created_at)}</span>
                        </div>
                    `).join('');
                }
            }
        },

        async executarRecuperacao() {
            if (isRecovering || !currentDiagAccId || !currentDiagConvId) return;
            isRecovering = true;

            const btnTop = document.getElementById('btn-diag-action-recover-top');
            const btnBottom = document.getElementById('btn-diag-action-recover-bottom');

            const setButtonsState = (loading) => {
                [btnTop, btnBottom].forEach(btn => {
                    if (!btn) return;
                    btn.disabled = loading;
                    if (loading) {
                        btn.classList.add('opacity-70', 'cursor-wait');
                        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i><span>Sincronizando...</span>';
                    } else {
                        btn.classList.remove('opacity-70', 'cursor-wait');
                        btn.innerHTML = '<i class="fa-solid fa-bolt"></i><span>Forçar Sincronização & Reabertura</span>';
                    }
                });
            };

            setButtonsState(true);

            try {
                const res = await CA.api.recoverConversationDiagnostic(currentDiagAccId, currentDiagConvId);
                if (res && res.status === 'success') {
                    if (typeof showToast === 'function') {
                        showToast('Sincronização Concluída', res.message, 'success');
                    }

                    // 1. Atualizar o estado da janela ativa se for a conversa aberta no chat
                    if (CA.state.activeConversation && String(CA.state.activeConversation.id) === String(currentDiagConvId)) {
                        CA.state.windowExpired = false;
                        if (CA.chat) {
                            CA.chat.applyWindowExpiredState(false, CA.state.isPrivateNote || false);
                            await CA.chat.loadMessages(currentDiagAccId, currentDiagConvId);
                        }
                    }

                    // 2. Re-auditar dados do modal em tempo real para exibir o status verde
                    await this.carregarDiagnostico();

                    // 3. Atualizar a lista de conversas silenciosamente
                    if (CA.conversations) {
                        await CA.conversations.loadConversations(true);
                    }
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro na Sincronização', res?.detail || 'Não foi possível concluir a ação corretiva.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao executar recuperação:', err);
                if (typeof showToast === 'function') {
                    showToast('Instabilidade', 'Falha ao conectar com o serviço de sincronização.', 'error');
                }
            } finally {
                isRecovering = false;
                setButtonsState(false);
            }
        },

        init() {
            // Botão de Diagnóstico no Chat Header
            const btnDiag = document.getElementById('btn-diagnostico-conversa');
            if (btnDiag) {
                btnDiag.addEventListener('click', (e) => {
                    e.preventDefault();
                    if (CA.state.activeConversation) {
                        this.openModal(CA.state.activeConversation.account_id, CA.state.activeConversation.id);
                    }
                });
            }

            // Fechar modal
            const btnCloseHeader = document.getElementById('btn-diag-close-header');
            const btnCloseFooter = document.getElementById('btn-diag-close-footer');
            if (btnCloseHeader) btnCloseHeader.addEventListener('click', () => this.fecharModal());
            if (btnCloseFooter) btnCloseFooter.addEventListener('click', () => this.fecharModal());

            // Atualizar auditoria
            const btnRefresh = document.getElementById('btn-diag-refresh');
            if (btnRefresh) btnRefresh.addEventListener('click', () => this.carregarDiagnostico());

            // Ação corretiva
            const btnRecTop = document.getElementById('btn-diag-action-recover-top');
            const btnRecBottom = document.getElementById('btn-diag-action-recover-bottom');
            if (btnRecTop) btnRecTop.addEventListener('click', () => this.executarRecuperacao());
            if (btnRecBottom) btnRecBottom.addEventListener('click', () => this.executarRecuperacao());

            // Fechar com ESC ou clique fora
            const modal = document.getElementById('modal-conversa-diagnostico');
            if (modal) {
                modal.addEventListener('click', (e) => {
                    if (e.target === modal) this.fecharModal();
                });
            }
        }
    };

    // Inicialização quando o DOM carregar
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => CA.diagnostico.init());
    } else {
        CA.diagnostico.init();
    }

})(window.CentralAtendimento);
