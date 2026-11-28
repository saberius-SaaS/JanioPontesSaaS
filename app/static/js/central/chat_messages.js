/**
 * Central de Atendimento — Módulo de Mensagens da Timeline (chat_messages.js)
 * Responsável pelo carregamento, formatação, renderização cronológica e scroll do histórico de mensagens.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let lastRenderedMessagesCount = 0;
    let lastRenderedLastMsgId = null;
    let lastRenderedSignature = null;

    CA.chatMessages = {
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
                            if (CA.chat && typeof CA.chat.applyWindowExpiredState === 'function') {
                                CA.chat.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                            }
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
                        if (CA.chat && typeof CA.chat.applyWindowExpiredState === 'function') {
                            CA.chat.applyWindowExpiredState(CA.state.windowExpired, CA.state.isPrivateNote || false);
                        }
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
                    if (!isSilent && CA.chat && typeof CA.chat.verificarSincronizacao === 'function') {
                        CA.chat.verificarSincronizacao(accId, convId);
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
                        const renderTransfer = (CA.chat && typeof CA.chat._renderTransferCard === 'function')
                            ? CA.chat._renderTransferCard.bind(CA.chat)
                            : (CA.chatCards ? CA.chatCards._renderTransferCard.bind(CA.chatCards) : null);
                        if (renderTransfer) html += renderTransfer(m);
                    } else if (this._isHumanPrivateNote(m)) {
                        const renderPrivate = (CA.chat && typeof CA.chat._renderPrivateNoteCard === 'function')
                            ? CA.chat._renderPrivateNoteCard.bind(CA.chat)
                            : (CA.chatCards ? CA.chatCards._renderPrivateNoteCard.bind(CA.chatCards) : null);
                        if (renderPrivate) html += renderPrivate(m);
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

            const forceScroll = (this._forceScrollToBottom || (CA.chat && CA.chat._forceScrollToBottom));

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
            } else if (isFirstLoadForThisConv || isNearBottom || forceScroll) {
                // Ao abrir a conversa pela primeira vez, ao enviar mensagem ou se já estiver no rodapé, rola para o final
                messagesContainer.scrollTop = messagesContainer.scrollHeight;
                this._forceScrollToBottom = false;
                if (CA.chat) CA.chat._forceScrollToBottom = false;
            } else {
                // Se o usuário subiu a barra de rolagem para ler mensagens do topo, preserva a posição exata
                const heightDiff = messagesContainer.scrollHeight - prevScrollHeight;
                messagesContainer.scrollTop = prevScrollTop + (heightDiff > 0 ? heightDiff : 0);
            }

            if (currentConvKey) {
                CA.state.lastScrolledConvKey = currentConvKey;
            }
        }
    };

    // Auto-registro no namespace CA.chat para backward compatibility
    CA.chat = CA.chat || {};
    Object.assign(CA.chat, CA.chatMessages);

})(window.CentralAtendimento);
