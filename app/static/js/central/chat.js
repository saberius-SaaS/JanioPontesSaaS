/**
 * Central de Atendimento — Módulo de Chat, Mensagens & Raio-X (chat.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let lastRenderedMessagesCount = 0;
    let lastRenderedLastMsgId = null;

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

        async loadMessages(accId, convId, isSilent = false) {
            try {
                const convKey = `${accId}_${convId}`;
                if (convKey !== CA.state.lastLoadedConvKey) {
                    CA.state.lastLoadedConvKey = convKey;
                    lastRenderedMessagesCount = -1;
                    lastRenderedLastMsgId = null;
                    isSilent = false;
                }

                const data = await CA.api.fetchMessages(accId, convId);
                if (data && data.status === 'success') {
                    if (data.can_reply !== undefined) {
                        CA.state.windowExpired = (data.can_reply === false);
                        if (CA.state.activeConversation) {
                            CA.state.activeConversation.can_reply = data.can_reply;
                        }
                        this.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                    }
                    const msgs = data.payload || [];
                    const currentLastId = msgs.length > 0 ? msgs[msgs.length - 1].id : null;
                    if (isSilent && msgs.length === 0 && lastRenderedMessagesCount > 0) return;
                    if (isSilent && msgs.length === lastRenderedMessagesCount && String(currentLastId) === String(lastRenderedLastMsgId)) return;
                    lastRenderedMessagesCount = msgs.length;
                    lastRenderedLastMsgId = currentLastId;
                    this.renderMessages(msgs);
                }
            } catch (err) {
                console.error('Erro ao carregar mensagens:', err);
            }
        },

        stagedFiles: [],

        addFiles(fileList) {
            if (!fileList || fileList.length === 0) return;
            for (let i = 0; i < fileList.length; i++) {
                this.stagedFiles.push(fileList[i]);
            }
            this.updateAttachmentPreview();
        },

        removeFile(index) {
            if (index >= 0 && index < this.stagedFiles.length) {
                this.stagedFiles.splice(index, 1);
                this.updateAttachmentPreview();
            }
        },

        clearFiles() {
            this.stagedFiles = [];
            const fileInput = document.getElementById('chat-file-input');
            if (fileInput) fileInput.value = '';
            this.updateAttachmentPreview();
        },

        updateAttachmentPreview() {
            const container = document.getElementById('attachment-preview-container');
            const list = document.getElementById('attachment-preview-list');
            const countLabel = document.getElementById('attachment-count-label');
            if (!container || !list) return;

            if (this.stagedFiles.length === 0) {
                container.classList.add('hidden');
                list.innerHTML = '';
                if (countLabel) countLabel.innerText = '0';
                return;
            }

            container.classList.remove('hidden');
            if (countLabel) countLabel.innerText = this.stagedFiles.length;

            let html = '';
            this.stagedFiles.forEach((file, idx) => {
                const isImage = file.type.startsWith('image/');
                const iconClass = isImage ? 'fa-image text-indigo-600' : 'fa-file-lines text-slate-500';
                const sizeKb = Math.round(file.size / 1024);

                html += `
                    <div class="flex items-center gap-1.5 bg-white border border-indigo-200 rounded-lg px-2.5 py-1 text-xs shadow-2xs">
                        <i class="fa-solid ${iconClass} text-xs"></i>
                        <span class="font-semibold text-slate-800 max-w-[140px] truncate">${CA.escapeHtml(file.name)}</span>
                        <span class="text-[9px] text-slate-400 font-mono">(${sizeKb}KB)</span>
                        <button type="button" onclick="CentralAtendimento.chat.removeFile(${idx})" class="ml-1 text-red-500 hover:text-red-700 font-bold text-xs hover:bg-red-50 rounded-full w-4 h-4 flex items-center justify-center transition">&times;</button>
                    </div>
                `;
            });
            list.innerHTML = html;
        },

        renderAttachmentsHTML(attachments) {
            if (!attachments || !Array.isArray(attachments) || attachments.length === 0) return '';
            let html = '<div class="mt-2 space-y-1.5 border-t border-slate-200/50 pt-1.5">';
            const chatwootBase = 'https://chat.janiopontes.com.br';

            attachments.forEach(att => {
                let fileUrl = att.data_url || att.thumb_url || att.file_url || att.url || '';
                if (fileUrl.startsWith('/')) {
                    fileUrl = `${chatwootBase}${fileUrl}`;
                } else if (fileUrl.includes('chatwoot-server-us') || fileUrl.includes('localhost') || fileUrl.includes('127.0.0.1')) {
                    fileUrl = fileUrl.replace(/^https?:\/\/[^\/]+/, chatwootBase);
                } else if (fileUrl.startsWith('http://')) {
                    fileUrl = fileUrl.replace('http://', 'https://');
                }

                const fileType = (att.file_type || '').toLowerCase();
                const ext = (att.extension || '').toLowerCase();

                const isImage = fileType === 'image' || fileType.startsWith('image/') ||
                                /\.(png|jpe?g|gif|webp|bmp|svg)(\?.*)?$/i.test(fileUrl) ||
                                ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'].includes(ext);

                const isAudio = fileType === 'audio' || fileType.startsWith('audio/') ||
                                /\.(mp3|ogg|wav|m4a)(\?.*)?$/i.test(fileUrl) ||
                                ['mp3', 'ogg', 'wav', 'm4a'].includes(ext);

                const isVideo = fileType === 'video' || fileType.startsWith('video/') ||
                                /\.(mp4|webm|mov)(\?.*)?$/i.test(fileUrl) ||
                                ['mp4', 'webm', 'mov'].includes(ext);

                if (isImage) {
                    html += `
                        <div class="my-1 max-w-xs overflow-hidden rounded-xl border border-slate-200/90 shadow-2xs bg-slate-100">
                            <a href="${fileUrl}" target="_blank" rel="noopener noreferrer" class="block">
                                <img src="${fileUrl}" alt="Foto / Imagem" class="max-h-60 w-full object-cover rounded-t-xl transition hover:opacity-95" onerror="this.onerror=null; this.parentElement.innerHTML='<span class=\\'text-xs text-rose-500 font-semibold p-2.5 block\\'>⚠️ Erro ao carregar imagem</span>';" />
                            </a>
                            <div class="p-1.5 bg-slate-50 border-t border-slate-200/80 flex items-center justify-between text-[10px]">
                                <span class="text-slate-500 font-medium">📷 Foto / Imagem</span>
                                <a href="${fileUrl}" target="_blank" download class="font-bold text-indigo-600 hover:text-indigo-800 hover:underline flex items-center gap-1">
                                    <i class="fa-solid fa-download"></i> Baixar Imagem
                                </a>
                            </div>
                        </div>
                    `;
                } else if (isAudio) {
                    html += `
                        <div class="my-1">
                            <audio controls class="w-full h-8 text-xs" src="${fileUrl}"></audio>
                        </div>
                    `;
                } else if (isVideo) {
                    html += `
                        <div class="my-1 overflow-hidden rounded-xl max-w-xs border border-slate-200">
                            <video controls class="max-h-56 w-full rounded-xl" src="${fileUrl}"></video>
                        </div>
                    `;
                } else {
                    const fileName = att.file_size ? `${Math.round(att.file_size / 1024)} KB` : 'Download';
                    html += `
                        <a href="${fileUrl}" target="_blank" download rel="noopener noreferrer" class="flex items-center gap-2 p-2.5 bg-slate-100/90 hover:bg-slate-200 text-slate-800 rounded-xl my-1 border border-slate-200/80 transition text-xs group">
                            <i class="fa-solid fa-file-arrow-down text-base text-indigo-600 shrink-0"></i>
                            <span class="truncate font-semibold flex-1">Documento / Arquivo</span>
                            <span class="text-[10px] text-indigo-600 font-bold group-hover:underline flex items-center gap-1">${fileName} <i class="fa-solid fa-download text-[9px]"></i></span>
                        </a>
                    `;
                }
            });
            html += '</div>';
            return html;
        },

        formatMessageText(text) {
            if (!text) return '';
            let cleaned = text
                .replace(/📎\s*\[(?:Arquivo\s*\/\s*Foto|Anexo)\s*enviad[ao]\s*pelo\s*cliente\]:?/gi, '')
                .replace(/🔗\s*https?:\/\/[^\s<>"]+/gi, '')
                .replace(/\[https?:\/\/[^\]]+\]\(https?:\/\/[^\)]+\)/gi, '')
                .trim();
            if (!cleaned) return '';
            const escaped = CA.escapeHtml(cleaned);
            return escaped.replace(/(https?:\/\/[^\s<>"]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer" class="underline font-bold hover:text-indigo-800 break-all">$1</a>');
        },

        /**
         * Determina se uma mensagem é "ruído de sistema" (atividades automáticas do Chatwoot)
         * que devem ser ocultadas da timeline do usuário.
         */
        _isSystemNoise(m) {
            // activity messages (type 2) are always system noise
            if (m.message_type === 2) return true;
            // content-based noise detection
            const c = (m.content || '').toLowerCase();
            const noisePatterns = [
                'adicionou', 'removeu', 'atribuiu a si mesmo',
                'atribuído a', 'assigned to', 'added label',
                'removed label', 'added system', 'changed status',
                'resolved the conversation', 'reopened the conversation',
                'marked the conversation', 'sistema saas adicionou',
                'sistema saas removeu', 'proativo'
            ];
            // If the message is outgoing+private with no real human content (just system tags), hide it
            if (m.message_type === 1 && !m.private) {
                // Only filter outgoing public messages that match noise
                for (const p of noisePatterns) {
                    if (c.includes(p) && c.length < 120) return true;
                }
            }
            // Filter incoming activity-like messages
            if (m.content_type === 'activity' || m.content_attributes?.activity_type) return true;
            return false;
        },

        /**
         * Determina se uma nota privada foi escrita por um humano (e não pelo sistema).
         */
        _isHumanPrivateNote(m) {
            if (!m.private) return false;
            const sender = m.sender || {};
            const name = (sender.name || '').toLowerCase();
            // System-generated notes to filter out of the "human notes" panel
            if (name === 'sistema saas' || name === 'system' || name === '') return false;
            const c = (m.content || '').trim();
            if (!c) return false;
            return true;
        },

        renderMessages(messages) {
            const messagesContainer = document.getElementById('chat-messages-container');
            if (!messagesContainer) return;

            if (messages.length === 0) {
                messagesContainer.innerHTML = '<div class="text-center text-slate-500 text-xs py-8">Nenhuma mensagem registrada nesta conversa.</div>';
                return;
            }

            // Classify messages into categories
            const transferNotes = [];
            const humanPrivateNotes = [];
            const timelineMessages = [];

            messages.forEach(m => {
                // Skip system noise entirely
                if (this._isSystemNoise(m)) return;

                const contentStr = (m.content || '').trim();

                if (m.private) {
                    const isTransferNote = contentStr.includes('[Atendimento Transferido]') || contentStr.includes('NOTAS PRIVADAS DA EQUIPE ANTERIOR');
                    if (isTransferNote) {
                        transferNotes.push(m);
                    } else if (this._isHumanPrivateNote(m)) {
                        humanPrivateNotes.push(m);
                    }
                    // System-generated private notes are silently dropped
                    return;
                }

                // Public messages go to the timeline
                timelineMessages.push(m);
            });

            let html = '';

            // ─── SECTION 1: Transfer Notes (if any) ───
            if (transferNotes.length > 0) {
                transferNotes.forEach(m => {
                    const createdTime = CA.formatTime(m.created_at);
                    const contentStr = m.content || '';
                    const attHtml = this.renderAttachmentsHTML(m.attachments);
                    html += `
                        <div class="flex justify-center my-3">
                            <div class="max-w-lg w-full bg-gradient-to-br from-amber-50 to-orange-50/80 border-2 border-amber-300 rounded-2xl p-4 text-amber-950 text-xs shadow-md shadow-amber-500/10">
                                <div class="flex items-center justify-between mb-2 text-[11px] text-amber-900 font-extrabold border-b border-amber-200/80 pb-1.5">
                                    <span class="flex items-center gap-1.5">
                                        <span class="text-base">🔄</span>
                                        <span>TRANSFERÊNCIA DE SETOR & OBSERVAÇÕES DA EQUIPE</span>
                                    </span>
                                    <span class="font-mono text-[10px] text-amber-700 bg-amber-100 px-2 py-0.5 rounded-full font-bold">${createdTime}</span>
                                </div>
                                <div class="whitespace-pre-wrap leading-relaxed font-medium">${this.formatMessageText(contentStr)}</div>
                                ${attHtml}
                            </div>
                        </div>
                    `;
                });
            }

            // ─── SECTION 2: Human Private Notes Panel (highlighted) ───
            if (humanPrivateNotes.length > 0) {
                html += `
                    <div class="mx-2 mb-4 mt-2 rounded-2xl border-2 border-amber-400/60 bg-gradient-to-br from-amber-50/90 via-yellow-50/60 to-orange-50/50 shadow-lg shadow-amber-200/20 overflow-hidden">
                        <div class="flex items-center gap-2 px-4 py-2.5 bg-gradient-to-r from-amber-500 to-amber-600 text-white">
                            <span class="text-sm">📝</span>
                            <span class="text-[11px] font-extrabold tracking-wide uppercase">Notas Privadas da Equipe</span>
                            <span class="ml-auto text-[10px] bg-white/20 px-2 py-0.5 rounded-full font-bold">${humanPrivateNotes.length}</span>
                        </div>
                        <div class="divide-y divide-amber-200/50 max-h-48 overflow-y-auto">
                `;
                humanPrivateNotes.forEach(m => {
                    const senderName = m.sender && m.sender.name ? m.sender.name : 'Atendente';
                    const createdTime = CA.formatTime(m.created_at);
                    const contentStr = m.content || '';
                    const attHtml = this.renderAttachmentsHTML(m.attachments);
                    html += `
                            <div class="px-4 py-2.5 hover:bg-amber-100/40 transition">
                                <div class="flex items-center justify-between mb-1">
                                    <span class="text-[10px] font-bold text-amber-800 flex items-center gap-1">
                                        <span class="w-5 h-5 rounded-full bg-amber-500 text-white text-[9px] font-bold flex items-center justify-center shrink-0">${(senderName.charAt(0) || 'A').toUpperCase()}</span>
                                        ${CA.escapeHtml(senderName)}
                                    </span>
                                    <span class="text-[9px] font-mono text-amber-600/70">${createdTime}</span>
                                </div>
                                <div class="text-xs text-amber-950 whitespace-pre-wrap leading-relaxed pl-6">${this.formatMessageText(contentStr)}</div>
                                ${attHtml ? `<div class="pl-6">${attHtml}</div>` : ''}
                            </div>
                    `;
                });
                html += `
                        </div>
                    </div>
                `;
            }

            // ─── SECTION 3: Public Timeline (clean) ───
            if (timelineMessages.length > 0) {
                timelineMessages.forEach(m => {
                    const isOutgoing = m.message_type === 1;
                    const createdTime = CA.formatTime(m.created_at);
                    const attHtml = this.renderAttachmentsHTML(m.attachments);

                    if (isOutgoing) {
                        const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
                        const isFailed = (m.status === 'failed');
                        const contentAttrs = m.content_attributes || {};
                        const extError = String(contentAttrs.external_error || '');
                        const is24hError = isFailed && (extError.includes('131047') || extError.toLowerCase().includes('re-engagement'));

                        let bubbleBg = isFailed
                            ? 'bg-rose-700 border border-rose-500 text-white shadow-md shadow-rose-900/20'
                            : 'bg-emerald-600 text-white shadow-md shadow-emerald-600/10';

                        let statusBadge = isFailed
                            ? `
                                <div class="mt-2 pt-1.5 border-t border-rose-500/70 flex items-center justify-between text-[10px] text-rose-100">
                                    <span class="flex items-center gap-1 font-bold text-amber-200">
                                        <i class="fa-solid fa-triangle-exclamation text-amber-300"></i> ${is24hError ? 'Janela 24h Meta Expirada' : 'Falha na entrega Meta'}
                                    </span>
                                    <span class="font-mono text-[9px] text-rose-200/90">${createdTime}</span>
                                </div>
                                ${is24hError ? '<div class="text-[9.5px] text-amber-100 mt-1 font-semibold bg-rose-800/80 p-1.5 rounded-lg flex items-center gap-1.5"><i class="fa-solid fa-clipboard-list text-amber-300"></i> Dispare um Template Meta para retomar o contato</div>' : ''}
                            `
                            : `<div class="text-[9px] text-emerald-100/80 text-right mt-1 font-mono">${createdTime}</div>`;

                        html += `
                            <div class="flex justify-end my-1.5">
                                <div class="max-w-sm ${bubbleBg} rounded-2xl rounded-tr-none px-4 py-2.5 text-xs">
                                    <div class="text-[10px] font-bold text-emerald-100 mb-0.5 text-right flex items-center justify-end gap-1">
                                        <span>👤 ${CA.escapeHtml(senderName)}</span>
                                    </div>
                                    ${m.content ? `<div class="whitespace-pre-wrap leading-relaxed">${this.formatMessageText(m.content)}</div>` : ''}
                                    ${attHtml}
                                    ${statusBadge}
                                </div>
                            </div>
                        `;
                    } else {
                        const senderName = m.sender && m.sender.name ? m.sender.name : 'Cliente';
                        html += `
                            <div class="flex justify-start my-1.5">
                                <div class="max-w-sm bg-white border border-slate-200 text-slate-800 rounded-2xl rounded-tl-none px-4 py-2.5 text-xs shadow-sm">
                                    <div class="text-[10px] font-bold text-indigo-600 mb-0.5">${CA.escapeHtml(senderName)}</div>
                                    ${m.content ? `<div class="whitespace-pre-wrap leading-relaxed">${this.formatMessageText(m.content)}</div>` : ''}
                                    ${attHtml}
                                    <div class="text-[9px] text-slate-400 text-right mt-1 font-mono">${createdTime}</div>
                                </div>
                            </div>
                        `;
                    }
                });
            }

            if (!html) {
                html = '<div class="text-center text-slate-400 text-xs py-8">Nenhuma mensagem pública nesta conversa.</div>';
            }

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
            const filesToSend = [...this.stagedFiles];
            const wasPrivateNote = CA.state.isPrivateNote;

            if (!content && filesToSend.length === 0) return;

            // Limpa o campo de texto e arquivos imediatamente (Optimistic UI)
            messageInput.value = '';
            this.clearFiles();

            // Se enviou nota privada, reverte automaticamente para o modo público (WhatsApp padrão)
            if (wasPrivateNote) {
                this.setComposerMode(false);
            }

            CA.state.activeConversation.assignee = { name: CA.state.userName };
            CA.state.activeConversation.auto_assigned = true;
            if (activeAssigneeBadge) {
                activeAssigneeBadge.innerText = `👤 Atribuído: ${CA.state.userName}`;
                activeAssigneeBadge.className = "px-2 py-0.5 text-[10px] font-semibold rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200";
            }

            const isTransferShortcut = ['#f', '#fiscal', '#s', '#societario', '#p', '#pessoal', '#c', '#contabil', '#d', '#diretoria'].includes(content.toLowerCase().trim());

            try {
                const data = await CA.api.sendMessage(
                    CA.state.activeConversation.account_id,
                    CA.state.activeConversation.id,
                    content,
                    wasPrivateNote,
                    filesToSend
                );

                if (data.status === 'success') {
                    if (isTransferShortcut) {
                        if (typeof showToast === 'function') {
                            showToast('Transferência Solicitada', 'Atendimento transferido para o novo setor.', 'success');
                        }
                        CA.conversations.showDashboardView();
                        await CA.conversations.loadConversations();
                    } else {
                        this.loadMessages(CA.state.activeConversation.account_id, CA.state.activeConversation.id);
                    }
                } else {
                    // Restaura o texto e o modo caso haja erro na requisição
                    messageInput.value = content;
                    if (wasPrivateNote) {
                        this.setComposerMode(true);
                    }
                    if (typeof showToast === 'function') {
                        showToast('Erro ao enviar', data.detail || 'Falha no servidor', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro ao enviar resposta:', err);
                // Restaura o texto e modo caso haja exceção
                messageInput.value = content;
                if (wasPrivateNote) {
                    this.setComposerMode(true);
                }
                if (typeof showToast === 'function') {
                    showToast('Erro de Conexão', 'Não foi possível enviar a mensagem. Verifique a conexão.', 'error');
                }
            }
        },

        applyWindowExpiredState(isExpired, isPrivate = false) {
            const banner = document.getElementById('banner-window-expired');
            const messageInput = document.getElementById('chat-message-input');
            const btnSendMessage = document.getElementById('btn-send-message');
            const btnFileSelect = document.getElementById('btn-trigger-file-select');
            const btnQuickPopover = document.getElementById('btn-quick-replies-popover');

            if (isExpired && !isPrivate) {
                if (banner) banner.classList.remove('hidden');
                if (messageInput) {
                    messageInput.disabled = true;
                    messageInput.placeholder = '⚠️ Janela de 24h expirada. Clique no botão de Template Meta acima para responder...';
                    messageInput.classList.add('bg-amber-50/50', 'border-amber-300', 'cursor-not-allowed');
                }
                if (btnSendMessage) {
                    btnSendMessage.disabled = true;
                    btnSendMessage.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
                if (btnFileSelect) {
                    btnFileSelect.disabled = true;
                    btnFileSelect.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
                if (btnQuickPopover) {
                    btnQuickPopover.disabled = true;
                    btnQuickPopover.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
            } else {
                if (banner) banner.classList.add('hidden');
                if (messageInput) {
                    messageInput.disabled = false;
                    messageInput.placeholder = isPrivate 
                        ? 'Digite uma NOTA PRIVADA visível apenas para a equipe...' 
                        : 'Digite sua resposta pública para o cliente (WhatsApp)...';
                    messageInput.classList.remove('bg-amber-50/50', 'border-amber-300', 'cursor-not-allowed');
                }
                if (btnSendMessage) {
                    btnSendMessage.disabled = false;
                    btnSendMessage.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
                if (btnFileSelect) {
                    btnFileSelect.disabled = false;
                    btnFileSelect.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
                if (btnQuickPopover) {
                    btnQuickPopover.disabled = false;
                    btnQuickPopover.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                }
            }
        },

        setComposerMode(isPrivate) {
            CA.state.isPrivateNote = isPrivate;
            const composerModePrivateBtn = document.getElementById('composer-mode-private');
            const composerModePublicBtn = document.getElementById('composer-mode-public');

            if (isPrivate) {
                if (composerModePrivateBtn) composerModePrivateBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-amber-600 text-white transition flex items-center gap-1';
                if (composerModePublicBtn) composerModePublicBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
                this.applyWindowExpiredState(CA.state.windowExpired, true);
            } else {
                if (composerModePublicBtn) composerModePublicBtn.className = 'px-3 py-1 text-xs font-semibold rounded-md bg-emerald-600 text-white transition flex items-center gap-1';
                if (composerModePrivateBtn) composerModePrivateBtn.className = 'px-3 py-1 text-xs font-medium rounded-md text-slate-400 hover:text-slate-200 transition flex items-center gap-1';
                this.applyWindowExpiredState(CA.state.windowExpired, false);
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
            const raioxBackdrop = document.getElementById('mobile-raiox-backdrop');
            if (!raioxContainer) return;

            const mobileHeaderHtml = `
                <div class="lg:hidden flex items-center justify-between pb-2 mb-2 border-b border-amber-200/50">
                    <span class="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                        <span>📋</span> Ficha / Raio-X do Cliente
                    </span>
                    <button id="btn-close-raiox-mobile" type="button" class="text-slate-400 hover:text-slate-700 p-1 font-bold text-lg">&times;</button>
                </div>
            `;

            if (!data || data.status === 'not_found' || (!data.cliente && !data.contato)) {
                const availableClients = data.clientes_disponiveis || [];
                let clientOptionsHtml = '<option value="">-- Vincular a Cliente Cadastrado --</option>';
                availableClients.forEach(cl => {
                    clientOptionsHtml += `<option value="${cl.id}">${CA.escapeHtml(cl.nome)}</option>`;
                });

                raioxContainer.innerHTML = `
                    ${mobileHeaderHtml}
                    <div class="space-y-4 text-xs">
                        <div class="raiox-card rounded-2xl p-4 text-center shadow-xs">
                            <div class="w-10 h-10 rounded-2xl bg-gradient-to-br from-amber-100 to-amber-50 border border-amber-200/50 text-amber-500 flex items-center justify-center mx-auto mb-2 text-lg font-bold">⚠️</div>
                            <h4 class="font-bold text-amber-900 text-xs">Contato Não Cadastrado</h4>
                            <p class="text-[11px] text-amber-700/70 mt-1 font-mono">${currentPhone || '--'}</p>
                        </div>

                        <div class="raiox-card p-3.5 rounded-xl space-y-3">
                            <span class="text-[10px] font-bold text-amber-600/70 uppercase block tracking-wider">Ações Rápidas de Cadastro:</span>
                            <button id="btn-quick-create-contact" class="w-full py-2 bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white font-bold text-xs rounded-xl shadow-xs transition flex items-center justify-center gap-1.5">
                                <span>➕ Cadastrar Novo Contato</span>
                            </button>
                        </div>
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

            let html = `${mobileHeaderHtml}<div class="space-y-4 text-xs">`;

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
                    <div class="raiox-card rounded-2xl p-3.5 space-y-2">
                        <div class="flex items-center justify-between border-b border-amber-200/30 pb-2">
                            <div class="flex items-center space-x-2">
                                <div class="w-8 h-8 rounded-xl bg-gradient-to-br from-amber-400 to-amber-500 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                                    ${(ct.nome || 'C').charAt(0).toUpperCase()}
                                </div>
                                <div>
                                    <h4 class="font-bold text-slate-800 text-xs leading-tight">${CA.escapeHtml(ct.nome)}</h4>
                                    <span class="text-[10px] text-amber-600 font-semibold block">${CA.escapeHtml(ct.cargo_funcao)}</span>
                                </div>
                            </div>
                            <button id="btn-edit-current-contact" data-ct-id="${ct.id}" class="text-amber-400 hover:text-amber-600 p-1 transition" title="Editar Contato">✏️</button>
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
                        <div class="w-12 h-12 rounded-2xl bg-gradient-to-tr from-amber-400 to-amber-500 text-white font-bold text-base flex items-center justify-center mx-auto mb-2 shadow-md">
                            ${(c.razao_social || 'C').charAt(0).toUpperCase()}
                        </div>
                        <h3 class="font-bold text-slate-800 leading-tight">${CA.escapeHtml(c.razao_social)}</h3>
                        <p class="text-[11px] text-slate-500 mt-0.5 font-medium">${CA.escapeHtml(c.nome_fantasia)}</p>
                        <span class="inline-block mt-2 px-2.5 py-0.5 text-[10px] font-extrabold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                            ${c.status}
                        </span>
                    </div>

                    <div class="space-y-2.5 raiox-card p-3 rounded-xl">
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
                            <span class="px-2 py-0.5 text-[10px] rounded bg-amber-50 text-amber-700 border border-amber-200 inline-block font-semibold mt-0.5">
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
                        <a href="/clientes?id=${c.id}" target="_blank" class="w-full py-2 bg-gradient-to-r from-amber-50 to-amber-100 hover:from-amber-100 hover:to-amber-200 text-amber-800 text-xs font-bold rounded-xl border border-amber-200/60 transition flex items-center justify-center gap-1 shadow-2xs">
                            <span>🔗 Abrir Ficha no SaaS</span>
                        </a>
                    </div>
                `;
            }

            html += '</div>';
            raioxContainer.innerHTML = html;

            const btnCloseMobile = document.getElementById('btn-close-raiox-mobile');
            if (btnCloseMobile) {
                btnCloseMobile.addEventListener('click', () => {
                    raioxContainer.classList.add('hidden');
                    raioxContainer.classList.remove('flex');
                    if (raioxBackdrop) raioxBackdrop.classList.add('hidden');
                });
            }

            const btnEditCurrentCt = document.getElementById('btn-edit-current-contact');
            if (btnEditCurrentCt && ct && CA.modals) {
                btnEditCurrentCt.addEventListener('click', () => {
                    CA.modals.openContactsModal(ct);
                });
            }
        }
    };

})(window.CentralAtendimento);
