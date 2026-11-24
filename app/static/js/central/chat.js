/**
 * Central de Atendimento — Módulo de Chat, Mensagens & Raio-X (chat.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let lastRenderedMessagesCount = 0;
    let lastRenderedLastMsgId = null;
    let lastRenderedSignature = null;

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

        async loadMessages(accId, convId, isSilent = false, forceRefresh = false) {
            try {
                const convKey = `${accId}_${convId}`;
                const isNewSelection = (convKey !== CA.state.lastLoadedConvKey);
                
                CA.state.messagesClientCache = CA.state.messagesClientCache || {};

                if (forceRefresh) {
                    delete CA.state.messagesClientCache[convKey];
                    lastRenderedMessagesCount = -1;
                    lastRenderedLastMsgId = null;
                    lastRenderedSignature = null;
                }

                const cachedEntry = CA.state.messagesClientCache[convKey];

                if (isNewSelection && !forceRefresh) {
                    CA.state.lastLoadedConvKey = convKey;
                    lastRenderedMessagesCount = -1;
                    lastRenderedLastMsgId = null;
                    lastRenderedSignature = null;

                    // 1. STALE-WHILE-REVALIDATE: Se já temos mensagens em cache no cliente, renderiza IMEDIATAMENTE (0ms!)
                    if (cachedEntry && Array.isArray(cachedEntry.msgs) && cachedEntry.msgs.length > 0) {
                        isSilent = true; // Não precisa exibir spinner
                        if (cachedEntry.can_reply !== undefined) {
                            CA.state.windowExpired = (cachedEntry.can_reply === false);
                            if (CA.state.activeConversation) {
                                CA.state.activeConversation.can_reply = cachedEntry.can_reply;
                            }
                            this.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                        }
                        this.renderMessages(cachedEntry.msgs);
                    } else {
                        // Se nunca foi carregada, exibe o indicador de carregamento
                        isSilent = false;
                    }
                }

                // Se não há cache prévio e for clique explícito, exibe indicador de carregamento
                if (!isSilent) {
                    const banner = document.getElementById('chat-sync-banner');
                    if (banner) banner.classList.add('hidden');
                    const messagesContainer = document.getElementById('chat-messages-container');
                    if (messagesContainer) {
                        messagesContainer.innerHTML = `
                            <div class="flex flex-col items-center justify-center h-48 text-slate-400 text-xs py-8">
                                <i class="fa-solid fa-circle-notch fa-spin text-lg text-indigo-500 mb-2"></i>
                                <span>Carregando mensagens...</span>
                            </div>
                        `;
                    }
                }

                const data = await CA.api.fetchMessages(accId, convId);

                // Se a requisição foi abortada porque o atendente já clicou em outro card, encerra silenciosamente
                if (data && data.status === 'aborted') {
                    return;
                }

                // Prevenção de race condition: se o usuário já clicou em outro card enquanto esta requisição carregava, descarta
                if (!CA.state.activeConversation || 
                    String(CA.state.activeConversation.id) !== String(convId) || 
                    String(CA.state.activeConversation.account_id) !== String(accId)) {
                    return;
                }

                if (data && data.status === 'success') {
                    if (data.can_reply !== undefined) {
                        CA.state.windowExpired = (data.can_reply === false);
                        if (CA.state.activeConversation) {
                            CA.state.activeConversation.can_reply = data.can_reply;
                        }
                        this.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                    }
                    const msgs = data.payload || [];

                    // Salva no cache em memória do cliente para alternância instantânea
                    CA.state.messagesClientCache[convKey] = {
                        msgs: msgs,
                        can_reply: data.can_reply,
                        timestamp: Date.now()
                    };

                    const currentLastMsg = msgs.length > 0 ? msgs[msgs.length - 1] : null;
                    const currentLastId = currentLastMsg ? currentLastMsg.id : null;
                    const totalAtts = msgs.reduce((acc, m) => acc + (m.attachments ? m.attachments.length : 0), 0);
                    const lastMsgContentLen = currentLastMsg && currentLastMsg.content ? currentLastMsg.content.length : 0;
                    const currentSignature = `${msgs.length}_${currentLastId}_${totalAtts}_${lastMsgContentLen}`;

                    if (isSilent && msgs.length === 0 && lastRenderedMessagesCount > 0) return;
                    // Só ignora se quantidade de mensagens, ID da última mensagem e quantidade de anexos/conteúdo forem idênticos
                    if (isSilent && currentSignature === lastRenderedSignature) return;

                    // Se for polling silencioso e chegou nova mensagem do cliente, toca som de nova mensagem
                    if (isSilent && lastRenderedLastMsgId && currentLastId && String(currentLastId) !== String(lastRenderedLastMsgId)) {
                        const latestMsg = msgs[msgs.length - 1];
                        if (latestMsg && (latestMsg.message_type === 0 || latestMsg.message_type === 'incoming') && !latestMsg.private) {
                            if (CA.audio) CA.audio.playNewMessage();
                        }
                    }

                    lastRenderedMessagesCount = msgs.length;
                    lastRenderedLastMsgId = currentLastId;
                    lastRenderedSignature = currentSignature;
                    this.renderMessages(msgs);
                    if (!isSilent) {
                        this.verificarSincronizacao(accId, convId);
                    }
                } else {
                    // Se falhou e NÃO tínhamos mensagens em cache exibidas, mostra botão de retry
                    if (!cachedEntry || !cachedEntry.msgs || cachedEntry.msgs.length === 0) {
                        const messagesContainer = document.getElementById('chat-messages-container');
                        if (messagesContainer) {
                            messagesContainer.innerHTML = `
                                <div class="flex flex-col items-center justify-center h-56 text-slate-500 text-xs py-8 gap-2.5">
                                    <div class="w-10 h-10 rounded-full bg-amber-50 text-amber-600 flex items-center justify-center text-lg border border-amber-200">
                                        <i class="fa-solid fa-cloud-arrow-down"></i>
                                    </div>
                                    <div class="text-center max-w-xs">
                                        <p class="font-bold text-slate-700">Instabilidade temporária no servidor</p>
                                        <p class="text-[11px] text-slate-400 mt-0.5">Não foi possível carregar as mensagens desta conversa no momento.</p>
                                    </div>
                                    <button type="button" class="mt-1 px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 active:scale-95 text-white rounded-xl font-bold text-xs shadow-xs transition flex items-center gap-1.5 cursor-pointer" onclick="CA.chat.loadMessages('${accId}', '${convId}')">
                                        <i class="fa-solid fa-rotate-right text-[11px]"></i> Tentar Novamente
                                    </button>
                                </div>
                            `;
                        }
                    }
                }
            } catch (err) {
                console.error('Erro ao carregar mensagens:', err);
                const convKey = `${accId}_${convId}`;
                const cachedEntry = (CA.state.messagesClientCache || {})[convKey];
                if (!cachedEntry || !cachedEntry.msgs || cachedEntry.msgs.length === 0) {
                    const messagesContainer = document.getElementById('chat-messages-container');
                    if (messagesContainer) {
                        messagesContainer.innerHTML = `
                            <div class="flex flex-col items-center justify-center h-56 text-slate-500 text-xs py-8 gap-2.5">
                                <div class="w-10 h-10 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center text-lg border border-rose-200">
                                    <i class="fa-solid fa-triangle-exclamation"></i>
                                </div>
                            <div class="text-center max-w-xs">
                                <p class="font-bold text-slate-700">Falha na conexão</p>
                                <p class="text-[11px] text-slate-400 mt-0.5">Ocorreu um erro ao buscar o histórico.</p>
                            </div>
                            <button type="button" class="mt-1 px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-700 active:scale-95 text-white rounded-xl font-bold text-xs shadow-xs transition flex items-center gap-1.5 cursor-pointer" onclick="CA.chat.loadMessages('${accId}', '${convId}')">
                                <i class="fa-solid fa-rotate-right text-[11px]"></i> Tentar Novamente
                            </button>
                        </div>
                    `;
                    }
                }
            }
        },

        stagedFiles: [],

        addFiles(fileList) {
            if (!fileList || fileList.length === 0) return;
            const VIDEO_MAX_BYTES = 16 * 1024 * 1024; // 16 MB limite Meta WhatsApp Cloud API
            let hasOverlimitVideo = false;
            let overlimitName = '';
            let overlimitMb = 0;

            for (let i = 0; i < fileList.length; i++) {
                const f = fileList[i];
                const isVid = (f.type && f.type.startsWith('video/')) || /\.(mp4|webm|mov|3gp|avi|mkv)$/i.test(f.name);
                if (isVid && f.size > VIDEO_MAX_BYTES) {
                    hasOverlimitVideo = true;
                    overlimitName = f.name;
                    overlimitMb = (Math.round((f.size / (1024 * 1024)) * 10) / 10);
                }
                this.stagedFiles.push(f);
            }
            this.updateAttachmentPreview();

            if (hasOverlimitVideo && typeof showToast === 'function') {
                showToast(
                    'Vídeo Acima do Limite Meta',
                    `O vídeo "${overlimitName}" (${overlimitMb} MB) excede o limite de 16 MB da Meta WhatsApp. A Meta recusará o envio. Comprima o vídeo para enviá-lo pelo WhatsApp.`,
                    'warning'
                );
            }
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
                const isImage = file.type && file.type.startsWith('image/');
                const isVideo = (file.type && file.type.startsWith('video/')) || /\.(mp4|webm|mov|3gp|avi|mkv)$/i.test(file.name);
                const isOverlimitVideo = isVideo && file.size > (16 * 1024 * 1024);

                let iconClass = 'fa-file-lines text-slate-500';
                if (isImage) iconClass = 'fa-image text-indigo-600';
                else if (isVideo) iconClass = 'fa-video text-purple-600';

                const sizeKb = Math.round(file.size / 1024);
                const sizeMb = (Math.round((file.size / (1024 * 1024)) * 10) / 10);
                const sizeDisplay = file.size > (1024 * 1024) ? `${sizeMb} MB` : `${sizeKb} KB`;

                html += `
                    <div class="flex items-center gap-1.5 ${isOverlimitVideo ? 'bg-amber-50 border-amber-300 ring-1 ring-amber-400' : 'bg-white border-indigo-200'} border rounded-lg px-2.5 py-1 text-xs shadow-2xs">
                        <i class="fa-solid ${iconClass} text-xs"></i>
                        <span class="font-semibold text-slate-800 max-w-[140px] truncate" title="${CA.escapeHtml(file.name)}">${CA.escapeHtml(file.name)}</span>
                        <span class="text-[9px] ${isOverlimitVideo ? 'text-amber-800 font-bold' : 'text-slate-400 font-mono'}">(${sizeDisplay})</span>
                        ${isOverlimitVideo ? '<span class="text-[9px] bg-amber-200 text-amber-900 font-bold px-1 rounded" title="Limite oficial de vídeos no WhatsApp Cloud API é 16 MB">⚠️ >16MB</span>' : ''}
                        <button type="button" onclick="CentralAtendimento.chat.removeFile(${idx})" class="ml-1 text-red-500 hover:text-red-700 font-bold text-xs hover:bg-red-50 rounded-full w-4 h-4 flex items-center justify-center transition" title="Remover anexo">&times;</button>
                    </div>
                `;
            });
            list.innerHTML = html;
        },

        renderAttachmentsHTML(attachments, isOutgoing = false, isPrivate = false) {
            return CA.media ? CA.media.renderAttachmentsHTML(attachments, isOutgoing, isPrivate) : '';
        },

        formatMessageText(text) {
            if (!text) return '';
            if (CA.media && typeof CA.media.formatMessageText === 'function') {
                return CA.media.formatMessageText(text);
            }
            return String(text).replace(/^\s*\*([^*\n]+) - ([^*\n]+):\*\s*/, '').trim();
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
            const c = (m.content || '').trim();
            if (!c) return false;
            // Transferências possuem tratamento de card dedicado
            if (c.includes('[Atendimento Transferido]') || c.includes('NOTAS PRIVADAS DA EQUIPE ANTERIOR')) return false;
            // Ruído de sistema ou atividades automáticas não são notas da equipe
            if (this._isSystemNoise(m)) return false;
            return true;
        },

        /**
         * Renderiza a Nota Privada Interna diretamente no fluxo cronológico da conversa.
         */
        _renderPrivateNoteCard(m) {
            const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
            const createdTime = CA.formatTime(m.created_at);
            const fullTime = CA.formatFullDateTime(m.created_at);
            const contentStr = m.content || '';
            const attHtml = this.renderAttachmentsHTML(m.attachments, false, true);

            return `
                <div class="flex justify-center my-3 px-2">
                    <div class="w-full max-w-xl bg-amber-50/95 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700/80 rounded-2xl p-3.5 shadow-sm shadow-amber-500/5 transition-all">
                        <div class="flex items-center justify-between pb-2 mb-2 border-b border-amber-200/80 dark:border-amber-800/60">
                            <div class="flex items-center gap-2">
                                <span class="w-6 h-6 rounded-full bg-amber-500 text-white text-[10px] font-extrabold flex items-center justify-center shrink-0 shadow-2xs">
                                    ${(senderName.charAt(0) || 'A').toUpperCase()}
                                </span>
                                <span class="text-xs font-bold text-amber-900 dark:text-amber-200">
                                    ${CA.escapeHtml(senderName)}
                                </span>
                                <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[9.5px] font-bold bg-amber-200/80 text-amber-900 dark:bg-amber-900/60 dark:text-amber-200">
                                    <i class="fa-solid fa-lock text-[8px]"></i> Nota Privada
                                </span>
                            </div>
                            <span class="font-mono text-[10px] text-amber-700/80 dark:text-amber-400" title="${fullTime}">
                                ${createdTime}
                            </span>
                        </div>
                        <div class="text-xs text-amber-950 dark:text-amber-100 whitespace-pre-wrap leading-relaxed pl-1 font-medium">
                            ${this.formatMessageText(contentStr)}
                        </div>
                        ${attHtml ? `<div class="mt-2 pt-2 border-t border-amber-200/60 dark:border-amber-800/50">${attHtml}</div>` : ''}
                    </div>
                </div>
            `;
        },

        /**
         * Renderiza o Card Executivo de Transferência de Setor com blocos visualmente separados:
         * 1. Cabeçalho com rota de setores (Origem ➔ Destino) e timestamp
         * 2. Bloco de Observações & Notas Internas da Equipe (com autor e destaque)
         * 3. Bloco de Histórico do Diálogo Anterior (com identificação nítida de Cliente vs Atendente)
         */
        _renderTransferCard(m) {
            const createdTime = CA.formatTime(m.created_at);
            const fullTime = CA.formatFullDateTime(m.created_at);
            const contentStr = (m.content || '').trim();
            const attHtml = this.renderAttachmentsHTML(m.attachments);

            // 1. Extração de Setores (Origem e Destino)
            let origem = 'Setor Anterior';
            let destino = 'Novo Setor';
            const transferMatch = contentStr.match(/Conversa transferida de\s+([^\n\r.]+?)\s+para\s+([^\n\r.]+?)(?:\.|\n|$)/i) ||
                                 contentStr.match(/transferid[ao]\s+de\s+([^\n\r.]+?)\s+para\s+([^\n\r.]+?)(?:\.|\n|$)/i);
            if (transferMatch) {
                origem = transferMatch[1].trim();
                destino = transferMatch[2].trim();
            }

            // 2. Parser das Seções do Conteúdo
            const lines = contentStr.split('\n').map(l => l.trim()).filter(Boolean);
            const privateNotes = [];
            const recentMessages = [];
            let currentSection = 'header'; // 'header' | 'notes' | 'history' | 'other'
            const otherLines = [];

            lines.forEach(line => {
                // Checar marcadores de seção
                if (line.includes('[Atendimento Transferido]')) {
                    return; // Já capturado no header
                }
                if (line.includes('NOTAS PRIVADAS DA EQUIPE') || line.includes('NOTAS PRIVADAS')) {
                    currentSection = 'notes';
                    return;
                }
                if (line.includes('Histórico Recente de Mensagens') || line.includes('Histórico Recente')) {
                    currentSection = 'history';
                    return;
                }
                if (line.startsWith('⚠️') && line.includes('verifique as observações')) {
                    // Ignora aviso boilerplate antigo
                    return;
                }

                // Parser de Linha de Nota Privada: 🔒 [Nome]: Mensagem  ou 🔒 Nome: Mensagem
                const privateNoteMatch = line.match(/^🔒\s*(?:\[(.*?)\]|(.*?)):\s*(.*)/s);
                if (privateNoteMatch || (currentSection === 'notes' && line.startsWith('🔒'))) {
                    const author = (privateNoteMatch ? (privateNoteMatch[1] || privateNoteMatch[2]) : 'Equipe').trim();
                    const text = (privateNoteMatch ? privateNoteMatch[3] : line.replace(/^🔒\s*/, '')).trim();
                    if (text) {
                        privateNotes.push({ author, text });
                    }
                    return;
                }

                // Parser de Linha de Diálogo: • [Nome]: Mensagem ou • Nome: Mensagem
                const msgMatch = line.match(/^•\s*(?:\[(.*?)\]|(.*?)):\s*(.*)/s);
                if (msgMatch || (currentSection === 'history' && line.startsWith('•'))) {
                    const rawSender = (msgMatch ? (msgMatch[1] || msgMatch[2]) : 'Interlocutor').trim();
                    const text = (msgMatch ? msgMatch[3] : line.replace(/^•\s*/, '')).trim();
                    const isClient = rawSender.toLowerCase().includes('cliente');
                    if (text) {
                        recentMessages.push({ sender: rawSender, text, isClient });
                    }
                    return;
                }

                // Linhas adicionais/não estruturadas
                if (currentSection === 'notes') {
                    if (privateNotes.length > 0) {
                        privateNotes[privateNotes.length - 1].text += '\n' + line;
                    } else {
                        privateNotes.push({ author: 'Equipe', text: line });
                    }
                } else if (currentSection === 'history') {
                    if (recentMessages.length > 0) {
                        recentMessages[recentMessages.length - 1].text += '\n' + line;
                    } else {
                        recentMessages.push({ sender: 'Mensagem', text: line, isClient: false });
                    }
                } else {
                    otherLines.push(line);
                }
            });

            // 3. Construção do HTML do Card

            // Seção: Notas Privadas da Equipe
            let notesHtml = '';
            if (privateNotes.length > 0) {
                let noteItems = '';
                privateNotes.forEach(n => {
                    const authorName = CA.escapeHtml(n.author);
                    const authorInitial = (n.author.charAt(0) || 'E').toUpperCase();
                    const noteText = this.formatMessageText(n.text);
                    noteItems += `
                        <div class="bg-amber-50/90 dark:bg-amber-950/40 border border-amber-200/90 dark:border-amber-800/80 rounded-xl p-3 shadow-2xs">
                            <div class="flex items-center gap-1.5 mb-1.5">
                                <span class="w-5 h-5 rounded-full bg-amber-500 text-white text-[9px] font-extrabold flex items-center justify-center shrink-0">
                                    ${authorInitial}
                                </span>
                                <span class="text-[11px] font-bold text-amber-900 dark:text-amber-200">
                                    ${authorName}
                                </span>
                                <span class="text-[9px] font-semibold text-amber-800 dark:text-amber-400 bg-amber-200/70 dark:bg-amber-900/60 px-1.5 py-0.5 rounded">
                                    Nota Interna
                                </span>
                            </div>
                            <div class="text-xs text-amber-950 dark:text-amber-100 font-medium whitespace-pre-wrap leading-relaxed pl-6">
                                ${noteText}
                            </div>
                        </div>
                    `;
                });

                notesHtml = `
                    <div class="space-y-2">
                        <div class="flex items-center gap-1.5 text-xs font-bold text-amber-800 dark:text-amber-300">
                            <i class="fa-solid fa-lock text-[11px]"></i>
                            <span>Observações & Notas Internas da Equipe (${CA.escapeHtml(origem)})</span>
                            <span class="ml-auto text-[10px] bg-amber-200/80 dark:bg-amber-800/80 text-amber-900 dark:text-amber-100 px-2 py-0.5 rounded-full font-bold">
                                ${privateNotes.length} ${privateNotes.length === 1 ? 'nota' : 'notas'}
                            </span>
                        </div>
                        <div class="space-y-2">
                            ${noteItems}
                        </div>
                    </div>
                `;
            }

            // Seção: Histórico do Diálogo Anterior
            let historyHtml = '';
            if (recentMessages.length > 0) {
                let msgItems = '';
                recentMessages.forEach(m => {
                    const senderName = CA.escapeHtml(m.sender);
                    const msgText = this.formatMessageText(m.text);
                    if (m.isClient) {
                        msgItems += `
                            <div class="flex flex-col items-start gap-1">
                                <div class="flex items-center gap-1 text-[10px] font-bold text-slate-600 dark:text-slate-300">
                                    <span class="w-4 h-4 rounded-full bg-slate-300 dark:bg-slate-700 text-slate-700 dark:text-slate-200 text-[8px] font-bold flex items-center justify-center shrink-0">
                                        <i class="fa-solid fa-user text-[7px]"></i>
                                    </span>
                                    <span>${senderName}</span>
                                </div>
                                <div class="max-w-[90%] bg-white dark:bg-slate-800 border border-slate-200/90 dark:border-slate-700/80 text-slate-800 dark:text-slate-100 text-xs rounded-xl rounded-tl-xs px-3 py-2 shadow-2xs leading-relaxed whitespace-pre-wrap">
                                    ${msgText}
                                </div>
                            </div>
                        `;
                    } else {
                        msgItems += `
                            <div class="flex flex-col items-end gap-1">
                                <div class="flex items-center gap-1 text-[10px] font-bold text-indigo-700 dark:text-indigo-300">
                                    <span class="px-1.5 py-0.5 rounded bg-indigo-100 dark:bg-indigo-900/60 text-indigo-700 dark:text-indigo-300 text-[9.5px] font-extrabold flex items-center gap-1">
                                        <i class="fa-solid fa-headset text-[8px]"></i>
                                        <span>${senderName}</span>
                                    </span>
                                </div>
                                <div class="max-w-[90%] bg-indigo-50/90 dark:bg-indigo-950/40 border border-indigo-200/80 dark:border-indigo-800/60 text-indigo-950 dark:text-indigo-100 text-xs rounded-xl rounded-tr-xs px-3 py-2 shadow-2xs leading-relaxed whitespace-pre-wrap font-medium">
                                    ${msgText}
                                </div>
                            </div>
                        `;
                    }
                });

                historyHtml = `
                    <div class="space-y-2 pt-1 border-t border-slate-200/70 dark:border-slate-700/70">
                        <div class="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-300">
                            <i class="fa-solid fa-comments text-[11px] text-indigo-500"></i>
                            <span>Últimas Mensagens do Atendimento Anterior</span>
                            <span class="ml-auto text-[10px] bg-slate-200/80 dark:bg-slate-700/80 text-slate-700 dark:text-slate-300 px-2 py-0.5 rounded-full font-bold">
                                ${recentMessages.length} ${recentMessages.length === 1 ? 'mensagem' : 'mensagens'}
                            </span>
                        </div>
                        <div class="bg-slate-50/90 dark:bg-slate-900/60 border border-slate-200/80 dark:border-slate-700/60 rounded-xl p-3 space-y-2.5 max-h-72 overflow-y-auto">
                            ${msgItems}
                        </div>
                    </div>
                `;
            }

            // Fallback para caso nenhum bloco estruturado tenha sido capturado
            let fallbackHtml = '';
            if (!notesHtml && !historyHtml && otherLines.length > 0) {
                fallbackHtml = `
                    <div class="text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap leading-relaxed font-medium bg-slate-50 dark:bg-slate-900/50 p-3 rounded-xl border border-slate-200 dark:border-slate-800">
                        ${this.formatMessageText(otherLines.join('\n'))}
                    </div>
                `;
            }

            return `
                <div class="flex justify-center my-4 px-2">
                    <div class="w-full max-w-xl bg-gradient-to-b from-white to-slate-50/90 dark:from-slate-900 dark:to-slate-950 border border-slate-200 dark:border-slate-700/80 rounded-2xl p-4 shadow-md shadow-slate-900/5 space-y-3.5 transition-all">
                        <!-- Header de Rota -->
                        <div class="flex items-center justify-between pb-2.5 border-b border-slate-200/80 dark:border-slate-800">
                            <div class="flex items-center gap-2">
                                <div class="w-7 h-7 rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 flex items-center justify-center font-bold text-sm shadow-2xs">
                                    <i class="fa-solid fa-arrows-split-up-and-left rotate-90"></i>
                                </div>
                                <div class="flex items-center gap-1.5 flex-wrap">
                                    <span class="text-[11px] font-extrabold uppercase tracking-wide text-slate-700 dark:text-slate-300">Transferência de Setor:</span>
                                    <div class="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-lg border border-slate-200/60 dark:border-slate-700">
                                        <span class="text-[11px] font-bold text-slate-800 dark:text-slate-200">${CA.escapeHtml(origem)}</span>
                                        <span class="text-[10px] text-slate-400 font-black">➔</span>
                                        <span class="text-[11px] font-extrabold text-indigo-600 dark:text-indigo-400">${CA.escapeHtml(destino)}</span>
                                    </div>
                                </div>
                            </div>
                            <span class="font-mono text-[10px] text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-full font-semibold shrink-0" title="${fullTime}">
                                ${createdTime}
                            </span>
                        </div>

                        <!-- Bloco 1: Notas Internas -->
                        ${notesHtml}

                        <!-- Bloco 2: Histórico Recente de Diálogo -->
                        ${historyHtml}

                        <!-- Fallback / Texto Restante -->
                        ${fallbackHtml}

                        <!-- Anexos -->
                        ${attHtml ? `<div class="pt-2 border-t border-slate-200/60 dark:border-slate-800">${attHtml}</div>` : ''}
                    </div>
                </div>
            `;
        },

        renderMessages(messages) {
            const messagesContainer = document.getElementById('chat-messages-container');
            if (!messagesContainer) return;

            if (messages.length === 0) {
                // Se o card da conversa já possui resumo de mensagem anterior ou unread_count, a conversa tem mensagens e está sincronizando
                if (CA.state.activeConversation && (CA.state.activeConversation.last_message || CA.state.activeConversation.unread_count > 0)) {
                    messagesContainer.innerHTML = `
                        <div class="flex flex-col items-center justify-center h-48 text-slate-400 text-xs py-8">
                            <i class="fa-solid fa-circle-notch fa-spin text-lg text-indigo-500 mb-2"></i>
                            <span>Sincronizando histórico de mensagens...</span>
                        </div>
                    `;
                    return;
                }
                messagesContainer.innerHTML = '<div class="text-center text-slate-500 text-xs py-8">Nenhuma mensagem registrada nesta conversa.</div>';
                return;
            }

            let html = `
                <div class="flex items-center justify-center my-3 text-slate-400 text-[11px] gap-2 select-none">
                    <span class="h-px bg-slate-200/80 flex-1"></span>
                    <span class="px-2.5 py-0.5 rounded-full bg-slate-100/90 border border-slate-200/80 text-slate-500 font-medium flex items-center gap-1.5 shadow-2xs">
                        <i class="fa-solid fa-clock-rotate-left text-slate-400 text-[10px]"></i> Início do histórico da conversa
                    </span>
                    <span class="h-px bg-slate-200/80 flex-1"></span>
                </div>
            `;

            messages.forEach(m => {
                // Pula ruído ou atividade de sistema
                if (this._isSystemNoise(m)) return;

                const contentStr = (m.content || '').trim();

                // 1. Mensagens Privadas (Notas da Equipe e Transferências de Setor)
                if (m.private) {
                    const isTransferNote = contentStr.includes('[Atendimento Transferido]') || contentStr.includes('NOTAS PRIVADAS DA EQUIPE ANTERIOR');
                    if (isTransferNote) {
                        html += this._renderTransferCard(m);
                    } else if (this._isHumanPrivateNote(m)) {
                        html += this._renderPrivateNoteCard(m);
                    }
                    return;
                }

                // 2. Mensagens Públicas no Fluxo Cronológico Normal da Linha do Tempo
                const isOutgoing = m.message_type === 1;
                const createdTime = CA.formatTime(m.created_at);
                const fullTime = CA.formatFullDateTime(m.created_at);
                const attHtml = this.renderAttachmentsHTML(m.attachments, isOutgoing);

                if (isOutgoing) {
                    const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
                    const contentAttrs = m.content_attributes || {};
                    const isTemplateLog = (m.content && m.content.includes('[WhatsApp Enviado]')) || contentAttrs.is_template_log || m.message_type === 3;
                    const isFailed = (m.status === 'failed') && !isTemplateLog;
                    const extError = String(contentAttrs.external_error || '');
                    const is24hError = isFailed && (extError.includes('131047') || extError.toLowerCase().includes('re-engagement'));
                    const isMediaSizeError = isFailed && (extError.includes('131053') || extError.toLowerCase().includes('media upload error'));

                    let bubbleBg = isFailed
                        ? 'bg-rose-700 border border-rose-500 text-white shadow-md shadow-rose-900/20'
                        : (isTemplateLog ? 'bg-gradient-to-br from-teal-700 to-emerald-700 text-white border border-teal-500/80 shadow-md shadow-teal-900/10' : 'bg-emerald-600 text-white shadow-md shadow-emerald-600/10');

                    let statusBadge = isFailed
                        ? `
                            <div class="mt-2 pt-1.5 border-t border-rose-500/70 flex items-center justify-between text-[10px] text-rose-100">
                                <span class="flex items-center gap-1 font-bold text-amber-200">
                                    <i class="fa-solid fa-triangle-exclamation text-amber-300"></i> ${
                                        is24hError
                                            ? 'Janela 24h Meta Expirada'
                                            : (isMediaSizeError ? 'Vídeo excede limite de 16 MB da Meta' : 'Falha na entrega Meta')
                                    }
                                </span>
                                <span class="font-mono text-[9px] text-rose-200/90" title="${fullTime}">${createdTime}</span>
                            </div>
                            ${is24hError ? '<div class="text-[9.5px] text-amber-100 mt-1 font-semibold bg-rose-800/80 p-1.5 rounded-lg flex items-center gap-1.5"><i class="fa-solid fa-clipboard-list text-amber-300"></i> Dispare um Template Meta para retomar o contato</div>' : ''}
                            ${isMediaSizeError ? '<div class="text-[9.5px] text-amber-100 mt-1 font-semibold bg-rose-800/80 p-1.5 rounded-lg flex items-center gap-1.5"><i class="fa-solid fa-file-circle-exclamation text-amber-300"></i> Limite da Meta WhatsApp Cloud API é 16 MB. Comprima o vídeo para enviá-lo pelo WhatsApp.</div>' : ''}
                        `
                        : `<div class="text-[9px] ${isTemplateLog ? 'text-teal-200/80' : 'text-emerald-100/80'} text-right mt-1 font-mono" title="${fullTime}">${createdTime}</div>`;

                    html += `
                        <div class="flex justify-end my-1.5">
                            <div class="max-w-sm ${bubbleBg} rounded-2xl rounded-tr-none px-4 py-2.5 text-xs">
                                <div class="text-[10px] font-bold ${isTemplateLog ? 'text-teal-100' : 'text-emerald-100'} mb-0.5 text-right flex items-center justify-end gap-1">
                                    <span>${isTemplateLog ? '✨ Template Oficial WhatsApp' : `👤 ${CA.escapeHtml(senderName)}`}</span>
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
                                <div class="text-[9px] text-slate-400 text-right mt-1 font-mono" title="${fullTime}">${createdTime}</div>
                            </div>
                        </div>
                    `;
                }
            });

            if (!html) {
                html = '<div class="text-center text-slate-400 text-xs py-8">Nenhuma mensagem registrada nesta conversa.</div>';
            }

            // Preserva posição do scroll antes de atualizar o DOM
            const currentConvKey = CA.state.activeConversation ? `${CA.state.activeConversation.account_id}_${CA.state.activeConversation.id}` : null;
            const isFirstLoadForThisConv = (CA.state.lastScrolledConvKey !== currentConvKey);
            const isNearBottom = (messagesContainer.scrollHeight - messagesContainer.scrollTop - messagesContainer.clientHeight) < 140;
            const prevScrollTop = messagesContainer.scrollTop;
            const prevScrollHeight = messagesContainer.scrollHeight;

            // Preserva áudio em reprodução caso ocorra atualização em tempo real
            const activeAudio = Array.from(messagesContainer.querySelectorAll('audio.ca-audio-element')).find(a => !a.paused && !a.ended);
            let restoreAudioState = null;
            if (activeAudio) {
                const player = activeAudio.closest('.ca-audio-player');
                const audioSrc = player ? player.getAttribute('data-audio-src') : null;
                if (audioSrc) {
                    restoreAudioState = {
                        src: audioSrc,
                        time: activeAudio.currentTime,
                        rate: activeAudio.playbackRate
                    };
                }
            }

            messagesContainer.innerHTML = html;

            if (restoreAudioState) {
                const newPlayer = Array.from(messagesContainer.querySelectorAll('.ca-audio-player')).find(p => p.getAttribute('data-audio-src') === restoreAudioState.src);
                if (newPlayer) {
                    const newAudio = newPlayer.querySelector('audio.ca-audio-element');
                    if (newAudio) {
                        newAudio.currentTime = restoreAudioState.time;
                        newAudio.playbackRate = restoreAudioState.rate;
                        newAudio.play().catch(() => {});
                    }
                }
            } else if (isFirstLoadForThisConv || isNearBottom || this._forceScrollToBottom) {
                // Ao abrir a conversa pela primeira vez, ao enviar mensagem ou se já estiver no rodapé, rola para o final
                messagesContainer.scrollTop = messagesContainer.scrollHeight;
                this._forceScrollToBottom = false;
            } else {
                // Se o usuário subiu a barra de rolagem para ler mensagens do topo, preserva a posição exata
                const heightDiff = messagesContainer.scrollHeight - prevScrollHeight;
                messagesContainer.scrollTop = prevScrollTop + (heightDiff > 0 ? heightDiff : 0);
            }

            if (currentConvKey) {
                CA.state.lastScrolledConvKey = currentConvKey;
            }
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
            if (!CA.state.activeConversation || this._isSending) return;

            const messageInput = document.getElementById('chat-message-input');
            const btnSendMessage = document.getElementById('btn-send-message');
            const activeAssigneeBadge = document.getElementById('active-assignee-badge');
            if (!messageInput) return;

            this.expandQuickRepliesInInput();
            const content = messageInput.value.trim();
            const filesToSend = [...this.stagedFiles];
            const wasPrivateNote = CA.state.isPrivateNote;

            if (!content && filesToSend.length === 0) return;

            // Validação preventiva de vídeos > 16 MB para mensagens públicas (WhatsApp Meta)
            if (!wasPrivateNote) {
                const overlimitVideo = filesToSend.find(f => {
                    const isVid = (f.type && f.type.startsWith('video/')) || /\.(mp4|webm|mov|3gp|avi|mkv)$/i.test(f.name);
                    return isVid && f.size > (16 * 1024 * 1024);
                });
                if (overlimitVideo) {
                    const vidSizeMb = (Math.round((overlimitVideo.size / (1024 * 1024)) * 10) / 10);
                    if (typeof showConfirm === 'function') {
                        const prosseguir = await showConfirm(
                            `O vídeo "${overlimitVideo.name}" possui ${vidSizeMb} MB, excedendo o limite de 16 MB imposto pela Meta WhatsApp Cloud API. A Meta rejeitará a entrega deste vídeo ao cliente.\n\nRecomendamos comprimir o vídeo para menos de 16 MB antes do envio.\n\nDeseja tentar enviar mesmo assim?`,
                            '⚠️ Vídeo Excede Limite da Meta (16 MB)'
                        );
                        if (!prosseguir) {
                            return;
                        }
                    }
                }
            }

            this._isSending = true;
            if (btnSendMessage) {
                btnSendMessage.disabled = true;
                btnSendMessage.classList.add('opacity-70', 'cursor-wait');
                btnSendMessage.innerHTML = '<i class="fa-solid fa-spinner fa-spin text-sm"></i>';
            }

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

                if (data && data.status === 'success') {
                    if (isTransferShortcut) {
                        if (typeof showToast === 'function') {
                            showToast('Transferência Solicitada', 'Atendimento transferido para o novo setor.', 'success');
                        }
                        CA.conversations.showDashboardView();
                        await CA.conversations.loadConversations();
                    } else {
                        this._forceScrollToBottom = true;
                        await this.loadMessages(CA.state.activeConversation.account_id, CA.state.activeConversation.id, true, true);
                    }
                } else {
                    // Restaura o texto, anexos e o modo caso haja erro na requisição
                    messageInput.value = content;
                    if (filesToSend && filesToSend.length > 0) {
                        this.addFiles(filesToSend);
                    }
                    if (wasPrivateNote) {
                        this.setComposerMode(true);
                    }
                    if (typeof showToast === 'function') {
                        showToast('Aviso de Envio', data?.detail || 'Serviço de mensagens indisponível no momento.', 'warning');
                    }
                }
            } catch (err) {
                console.error('Erro ao enviar resposta:', err);
                // Restaura o texto, anexos e modo caso haja exceção
                messageInput.value = content;
                if (filesToSend && filesToSend.length > 0) {
                    this.addFiles(filesToSend);
                }
                if (wasPrivateNote) {
                    this.setComposerMode(true);
                }
                if (typeof showToast === 'function') {
                    showToast('Instabilidade de Rede', 'Oscilação temporária de conexão ao enviar a mensagem. Sua mensagem foi mantida intacta.', 'error');
                }
            } finally {
                this._isSending = false;
                if (btnSendMessage) {
                    btnSendMessage.disabled = false;
                    btnSendMessage.classList.remove('opacity-70', 'cursor-wait');
                    btnSendMessage.innerHTML = '<i class="fa-solid fa-paper-plane text-sm"></i>';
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
                    messageInput.placeholder = '⚠️ Janela de 24h fechada. Aguardando o cliente responder ou dispare um Template Meta acima...';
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
            if (CA.raiox) return await CA.raiox.loadClientRaioX(phone);
        },

        renderClientRaioX(data, currentPhone) {
            if (CA.raiox) return CA.raiox.renderClientRaioX(data, currentPhone);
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

        _isSyncing: false,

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
                        await this.carregarMensagens(accId, convId, false);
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

})(window.CentralAtendimento);
