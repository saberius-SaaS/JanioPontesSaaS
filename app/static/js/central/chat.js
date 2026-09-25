/**
 * Central de Atendimento — Módulo de Chat, Mensagens & Raio-X (chat.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let lastRenderedMessagesCount = 0;

    CA.chat = {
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
                    await CA.conversations.loadConversations();
                    if (CA.state.activeConversation) {
                        const updated = (CA.state.currentConversationsList || []).find(c => c.id === CA.state.activeConversation.id && c.account_id === CA.state.activeConversation.account_id);
                        if (updated) {
                            CA.conversations.selectConversation(updated);
                        } else {
                            CA.chat.loadAccountAgents(CA.state.activeConversation.account_id);
                        }
                    }
                }
            } catch (err) {
                console.error('Erro ao reatribuir agente:', err);
            }
        },

        async loadMessages(accId, convId, isSilent = false) {
            try {
                const data = await CA.api.fetchMessages(accId, convId);
                if (data.status === 'success') {
                    const msgs = data.payload || [];
                    if (isSilent && msgs.length === lastRenderedMessagesCount) return;
                    lastRenderedMessagesCount = msgs.length;
                    this.renderMessages(msgs);
                }
            } catch (err) {
                console.error('Erro ao carregar mensagens:', err);
            }
        },

        renderMessages(messages) {
            const messagesContainer = document.getElementById('chat-messages-container');
            if (!messagesContainer) return;

            if (messages.length === 0) {
                messagesContainer.innerHTML = '<div class="text-center text-slate-500 text-xs py-8">Nenhuma mensagem registrada nesta conversa.</div>';
                return;
            }

            let html = '';
            messages.forEach(m => {
                const isPrivate = m.private;
                const isOutgoing = m.message_type === 1; // 1 = outgoing
                const createdTime = CA.formatTime(m.created_at);

                if (isPrivate) {
                    const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
                    html += `
                        <div class="flex justify-center my-2">
                            <div class="max-w-md w-full bg-amber-50 border border-amber-200/80 rounded-xl p-3 text-amber-950 text-xs shadow-sm">
                                <div class="flex items-center justify-between mb-1 text-[10px] text-amber-800 font-bold border-b border-amber-200 pb-1">
                                    <span>🔒 NOTA PRIVADA (Equipe) — ${CA.escapeHtml(senderName)}</span>
                                    <span class="font-mono text-amber-700/80">${createdTime}</span>
                                </div>
                                <div class="whitespace-pre-wrap leading-relaxed">${CA.escapeHtml(m.content)}</div>
                            </div>
                        </div>
                    `;
                } else if (isOutgoing) {
                    const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
                    html += `
                        <div class="flex justify-end my-1.5">
                            <div class="max-w-sm bg-emerald-600 text-white rounded-2xl rounded-tr-none px-4 py-2.5 text-xs shadow-md shadow-emerald-600/10">
                                <div class="text-[10px] font-bold text-emerald-100 mb-0.5 text-right flex items-center justify-end gap-1">
                                    <span>👤 ${CA.escapeHtml(senderName)}</span>
                                </div>
                                <div class="whitespace-pre-wrap leading-relaxed">${CA.escapeHtml(m.content)}</div>
                                <div class="text-[9px] text-emerald-100/80 text-right mt-1 font-mono">${createdTime}</div>
                            </div>
                        </div>
                    `;
                } else {
                    const senderName = m.sender && m.sender.name ? m.sender.name : 'Cliente';
                    html += `
                        <div class="flex justify-start my-1.5">
                            <div class="max-w-sm bg-white border border-slate-200 text-slate-800 rounded-2xl rounded-tl-none px-4 py-2.5 text-xs shadow-sm">
                                <div class="text-[10px] font-bold text-indigo-600 mb-0.5">${CA.escapeHtml(senderName)}</div>
                                <div class="whitespace-pre-wrap leading-relaxed">${CA.escapeHtml(m.content)}</div>
                                <div class="text-[9px] text-slate-400 text-right mt-1 font-mono">${createdTime}</div>
                            </div>
                        </div>
                    `;
                }
            });

            messagesContainer.innerHTML = html;
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        },

        expandQuickRepliesInInput() {
            const messageInput = document.getElementById('chat-message-input');
            if (!messageInput) return;
            let val = messageInput.value;
            if (!val || !CA.state.quickReplies || CA.state.quickReplies.length === 0) return;

            CA.state.quickReplies.forEach(qr => {
                if (qr.atalho) {
                    const regex = new RegExp(qr.atalho.replace('/', '\\/'), 'gi');
                    if (regex.test(val)) {
                        val = val.replace(regex, qr.conteudo);
                    }
                }
            });

            messageInput.value = val;
        },

        async handleSendMessage(e) {
            if (e) e.preventDefault();
            if (!CA.state.activeConversation) return;

            const messageInput = document.getElementById('chat-message-input');
            const activeAssigneeBadge = document.getElementById('active-assignee-badge');
            if (!messageInput) return;

            this.expandQuickRepliesInInput();
            const content = messageInput.value.trim();
            if (!content) return;

            CA.state.activeConversation.assignee = { name: CA.state.userName };
            CA.state.activeConversation.auto_assigned = true;
            if (activeAssigneeBadge) {
                activeAssigneeBadge.innerText = `👤 Atribuído: ${CA.state.userName}`;
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200";
            }

            try {
                const data = await CA.api.sendMessage(
                    CA.state.activeConversation.account_id,
                    CA.state.activeConversation.id,
                    content,
                    CA.state.isPrivateNote
                );

                if (data.status === 'success') {
                    messageInput.value = '';
                    this.loadMessages(CA.state.activeConversation.account_id, CA.state.activeConversation.id);
                } else {
                    if (typeof showToast === 'function') {
                        showToast('Erro ao enviar', data.detail || 'Falha no servidor', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao enviar resposta:', err);
            }
        },

        setComposerMode(isPrivate) {
            CA.state.isPrivateNote = isPrivate;
            const composerModePrivateBtn = document.getElementById('composer-mode-private');
            const composerModePublicBtn = document.getElementById('composer-mode-public');
            const messageInput = document.getElementById('chat-message-input');

            if (isPrivate) {
                if (composerModePrivateBtn) composerModePrivateBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-amber-600 text-white transition flex items-center gap-1';
                if (composerModePublicBtn) composerModePublicBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
                if (messageInput) messageInput.placeholder = 'Digite uma NOTA PRIVADA visível apenas para a equipe...';
            } else {
                if (composerModePublicBtn) composerModePublicBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-emerald-600 text-white transition flex items-center gap-1';
                if (composerModePrivateBtn) composerModePrivateBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
                if (messageInput) messageInput.placeholder = 'Digite sua resposta pública para o cliente (WhatsApp)...';
            }
        },

        async handleToggleResolve() {
            if (!CA.state.activeConversation) return;
            const newStatus = CA.state.activeConversation.status === 'resolved' ? 'open' : 'resolved';

            try {
                const data = await CA.api.toggleStatus(CA.state.activeConversation.account_id, CA.state.activeConversation.id, newStatus);
                if (data.status === 'success') {
                    CA.state.activeConversation.status = newStatus;
                    CA.conversations.selectConversation(CA.state.activeConversation);
                    if (typeof showToast === 'function') {
                        showToast('Status Atualizado', newStatus === 'resolved' ? 'Atendimento encerrado.' : 'Atendimento reaberto.', 'info');
                    }
                }
            } catch (err) {
                console.error('Erro ao alterar status:', err);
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
                    CA.conversations.loadConversations();
                }
            } catch (err) {
                console.error('Erro ao transferir:', err);
            }
        },

        async loadClientRaioX(phone) {
            try {
                const data = await CA.api.fetchClientRaioX(phone);
                this.renderClientRaioX(data, phone);
            } catch (err) {
                console.error('Erro ao carregar Raio-X:', err);
            }
        },

        renderClientRaioX(data, currentPhone) {
            const raioxContainer = document.getElementById('client-raiox-container');
            if (!raioxContainer) return;

            if (!data || data.status === 'not_found' || (!data.cliente && !data.contato)) {
                const availableClients = data.clientes_disponiveis || [];
                let clientOptionsHtml = '<option value="">-- Vincular a Cliente Cadastrado --</option>';
                availableClients.forEach(cl => {
                    clientOptionsHtml += `<option value="${cl.id}">${CA.escapeHtml(cl.nome)}</option>`;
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
                        const clientName = CA.state.activeConversation ? CA.state.activeConversation.client_name : '';
                        if (CA.modals) {
                            CA.modals.openContactsModal({
                                nome: clientName,
                                telefone: currentPhone
                            });
                        }
                    });
                }
                return;
            }

            const ct = data.contato;
            const c = data.cliente;

            let html = '<div class="space-y-4 text-xs">';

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
                                    <h4 class="font-bold text-slate-800 text-xs leading-tight">${CA.escapeHtml(ct.nome)}</h4>
                                    <span class="text-[10px] text-indigo-600 font-semibold block">${CA.escapeHtml(ct.cargo_funcao)}</span>
                                </div>
                            </div>
                            <button id="btn-edit-current-contact" data-ct-id="${ct.id}" class="text-slate-400 hover:text-indigo-600 p-1 transition" title="Editar Contato">✏️</button>
                        </div>
                        <div class="flex items-center justify-between pt-0.5">
                            <span class="text-[10px] text-slate-500 font-mono">${CA.escapeHtml(ct.telefone)}</span>
                            ${tipoBadges[ct.tipo] || tipoBadges['OUTROS']}
                        </div>
                    </div>
                `;
            }

            if (c) {
                html += `
                    <div class="text-center pb-3 border-b border-slate-200">
                        <div class="w-12 h-12 rounded-2xl bg-gradient-to-tr from-indigo-600 to-teal-500 text-white font-bold text-base flex items-center justify-center mx-auto mb-2 shadow-md">
                            ${(c.razao_social || 'C').charAt(0).toUpperCase()}
                        </div>
                        <h3 class="font-bold text-slate-800 leading-tight">${CA.escapeHtml(c.razao_social)}</h3>
                        <p class="text-[11px] text-slate-500 mt-0.5 font-medium">${CA.escapeHtml(c.nome_fantasia)}</p>
                        <span class="inline-block mt-2 px-2.5 py-0.5 text-[10px] font-extrabold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                            ${c.status}
                        </span>
                    </div>

                    <div class="space-y-2.5 bg-slate-50 p-3 rounded-xl border border-slate-200/80">
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">CNPJ / CPF</span>
                            <span class="text-slate-800 font-mono font-bold">${c.cnpj}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">Responsável</span>
                            <span class="text-slate-700 font-medium">${CA.escapeHtml(c.responsavel)}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">E-mail</span>
                            <span class="text-slate-700 truncate block font-medium">${CA.escapeHtml(c.email)}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">Regime Tributário</span>
                            <span class="px-2 py-0.5 text-[10px] rounded bg-indigo-50 text-indigo-700 border border-indigo-200 inline-block font-semibold mt-0.5">
                                ${c.regime}
                            </span>
                        </div>
                    </div>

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
            if (btnEditCurrentCt && ct && CA.modals) {
                btnEditCurrentCt.addEventListener('click', () => {
                    CA.modals.openContactsModal(ct);
                });
            }
        }
    };

})(window.CentralAtendimento);
