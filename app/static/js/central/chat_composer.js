/**
 * Central de Atendimento — Módulo do Composer de Mensagens & Anexos (chat_composer.js)
 * Responsável pela entrada de texto, atalhos rápidos (/quick replies),
 * anexos com validação de limite Meta (16 MB), alternância público/privado e envio de mensagens.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.chatComposer = {
        stagedFiles: [],
        _isSending: false,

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

        applyWindowExpiredState(isExpired, isPrivate = false) {
            const banner = document.getElementById('banner-window-expired');
            const messageInput = document.getElementById('chat-message-input');
            const btnSendMessage = document.getElementById('btn-send-message');
            const btnFileSelect = document.getElementById('btn-trigger-file-select');
            const btnQuickPopover = document.getElementById('btn-quick-replies-popover');
            const btnEmojiPicker = document.getElementById('btn-trigger-emoji-picker');
            const btnShareContact = document.getElementById('btn-trigger-share-contact');
            const actionButtons = [btnSendMessage, btnFileSelect, btnQuickPopover, btnEmojiPicker, btnShareContact];

            if (isExpired && !isPrivate) {
                if (banner) banner.classList.remove('hidden');
                if (messageInput) {
                    messageInput.disabled = true;
                    messageInput.placeholder = '⚠️ Janela de 24h fechada. Aguardando o cliente responder ou dispare um Template Meta acima...';
                    messageInput.classList.add('bg-amber-50/50', 'border-amber-300', 'cursor-not-allowed');
                }
                actionButtons.forEach(btn => {
                    if (btn) {
                        btn.disabled = true;
                        btn.classList.add('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                    }
                });
                this.closeComposerPopovers();
            } else {
                if (banner) banner.classList.add('hidden');
                if (messageInput) {
                    messageInput.disabled = false;
                    messageInput.placeholder = isPrivate 
                        ? 'Digite uma NOTA PRIVADA visível apenas para a equipe...' 
                        : 'Digite sua resposta pública para o cliente (WhatsApp)...';
                    messageInput.classList.remove('bg-amber-50/50', 'border-amber-300', 'cursor-not-allowed');
                }
                actionButtons.forEach(btn => {
                    if (btn) {
                        btn.disabled = false;
                        btn.classList.remove('opacity-50', 'cursor-not-allowed', 'pointer-events-none');
                    }
                });
            }
        },

        insertTextAtCursor(text) {
            const input = document.getElementById('chat-message-input');
            if (!input || input.disabled) return;
            const start = input.selectionStart != null ? input.selectionStart : input.value.length;
            const end = input.selectionEnd != null ? input.selectionEnd : input.value.length;
            const before = input.value.substring(0, start);
            const after = input.value.substring(end);
            input.value = before + text + after;
            const newPos = start + text.length;
            input.focus();
            input.setSelectionRange(newPos, newPos);
        },

        closeComposerPopovers() {
            const emojiPop = document.getElementById('emoji-picker-popover');
            const contactPop = document.getElementById('share-contact-popover');
            if (emojiPop) emojiPop.classList.add('hidden');
            if (contactPop) contactPop.classList.add('hidden');
        },

        emojiCategories: {
            rostos: ['😀','😁','😂','🤣','😊','😇','🙂','😉','😍','🥰','😘','😋','😎','🤔','🤗','😐','😮','😴','😅','😢','😭','😡','🤯','🙏','🥳','🤩','😏','😔'],
            gestos: ['👍','👎','👏','🙌','🤝','✌️','🤞','👌','🤙','👋','💪','👆','👇','👈','👉','☝️','🙋','🤦','🤷','👨‍💼','👩‍💼','👥','👤','❤️','💙','💚','🧡','✨'],
            negocios: ['📎','📄','📑','📊','📈','📉','💼','🏢','🏦','💰','💳','🧾','📅','📆','⏰','📞','📱','📧','📩','💬','🔒','🔑','📌','📍','🔗','🗂️','📁','🖥️'],
            simbolos: ['✅','❌','⚠️','ℹ️','❓','❗','⭐','🔥','🎯','🚀','💡','🔔','🎉','🎊','💯','⏳','🔄','➡️','⬅️','⬆️','⬇️','🟢','🟡','🔴','🔵','⚪','🆕','✔️']
        },

        renderEmojiGrid(cat = 'rostos') {
            const grid = document.getElementById('emoji-picker-grid');
            if (!grid) return;
            const list = this.emojiCategories[cat] || this.emojiCategories.rostos;
            grid.innerHTML = list.map(em =>
                `<button type="button" class="btn-pick-emoji hover:bg-amber-50 rounded-lg p-1 transition cursor-pointer leading-none" data-emoji="${em}">${em}</button>`
            ).join('');

            grid.querySelectorAll('.btn-pick-emoji').forEach(btn => {
                btn.addEventListener('click', (ev) => {
                    ev.stopPropagation();
                    this.insertTextAtCursor(btn.dataset.emoji);
                });
            });
        },

        async loadAndRenderShareContacts(searchTerm = '') {
            const listEl = document.getElementById('share-contact-list');
            if (!listEl) return;

            if (!CA.state.contacts || CA.state.contacts.length === 0) {
                listEl.innerHTML = '<div class="text-slate-400 italic text-center py-3">Carregando contatos...</div>';
                try {
                    const data = await CA.api.fetchContacts();
                    if (data && data.status === 'success') {
                        CA.state.contacts = data.contatos || [];
                    }
                } catch (err) {
                    console.error('Erro ao carregar contatos para compartilhamento:', err);
                    listEl.innerHTML = '<div class="text-red-500 text-center py-3">Erro ao carregar contatos.</div>';
                    return;
                }
            }

            const q = (searchTerm || '').trim().toLowerCase();
            let filtered = CA.state.contacts || [];
            if (q) {
                filtered = filtered.filter(c =>
                    (c.nome && c.nome.toLowerCase().includes(q)) ||
                    (c.telefone && c.telefone.toLowerCase().includes(q)) ||
                    (c.cliente_nome && c.cliente_nome.toLowerCase().includes(q)) ||
                    (c.email && c.email.toLowerCase().includes(q))
                );
            }

            if (filtered.length === 0) {
                listEl.innerHTML = '<div class="text-slate-400 italic text-center py-3">Nenhum contato encontrado.</div>';
                return;
            }

            const escape = (s) => (typeof CA.escapeHtml === 'function' ? CA.escapeHtml(s || '') : String(s || ''));
            listEl.innerHTML = filtered.slice(0, 40).map((ct, idx) => `
                <button type="button" class="btn-insert-shared-contact w-full text-left p-2 rounded-xl hover:bg-emerald-50 border border-transparent hover:border-emerald-200 transition flex flex-col gap-0.5" data-contact-idx="${idx}">
                    <span class="font-bold text-slate-800 truncate">${escape(ct.nome)}</span>
                    <span class="text-[10px] text-slate-500 font-mono">${escape(ct.telefone)}${ct.cliente_nome ? ' • ' + escape(ct.cliente_nome) : ''}</span>
                </button>
            `).join('');

            listEl.querySelectorAll('.btn-insert-shared-contact').forEach(btn => {
                btn.addEventListener('click', (ev) => {
                    ev.stopPropagation();
                    const ct = filtered[Number(btn.dataset.contactIdx)];
                    if (!ct) return;
                    const lines = [`📇 *Contato:* ${ct.nome}`];
                    if (ct.telefone) lines.push(`📱 *Telefone:* ${ct.telefone}`);
                    if (ct.email) lines.push(`📧 *E-mail:* ${ct.email}`);
                    if (ct.cargo_funcao) lines.push(`💼 *Cargo:* ${ct.cargo_funcao}`);
                    if (ct.cliente_nome) lines.push(`🏢 *Empresa:* ${ct.cliente_nome}`);
                    this.insertTextAtCursor(lines.join('\n'));
                    this.closeComposerPopovers();
                });
            });
        },

        initComposerExtras() {
            const btnEmoji = document.getElementById('btn-trigger-emoji-picker');
            const emojiPop = document.getElementById('emoji-picker-popover');
            const btnContact = document.getElementById('btn-trigger-share-contact');
            const contactPop = document.getElementById('share-contact-popover');
            const btnCloseContact = document.getElementById('btn-close-share-contact');
            const searchContact = document.getElementById('share-contact-search');

            if (btnEmoji && emojiPop && !btnEmoji.dataset.boundExtras) {
                btnEmoji.dataset.boundExtras = '1';
                this.renderEmojiGrid('rostos');
                btnEmoji.addEventListener('click', (e) => {
                    e.stopPropagation();
                    if (contactPop) contactPop.classList.add('hidden');
                    emojiPop.classList.toggle('hidden');
                });
                emojiPop.querySelectorAll('.emoji-cat-tab').forEach(tab => {
                    tab.addEventListener('click', (e) => {
                        e.stopPropagation();
                        emojiPop.querySelectorAll('.emoji-cat-tab').forEach(t => {
                            t.className = 'emoji-cat-tab px-2 py-1 rounded-lg text-slate-500 hover:bg-slate-100 transition';
                        });
                        tab.className = 'emoji-cat-tab px-2 py-1 rounded-lg bg-amber-100 text-amber-900 font-bold transition';
                        this.renderEmojiGrid(tab.dataset.emojiCat);
                    });
                });
                emojiPop.addEventListener('click', (e) => e.stopPropagation());
            }

            if (btnContact && contactPop && !btnContact.dataset.boundExtras) {
                btnContact.dataset.boundExtras = '1';
                btnContact.addEventListener('click', (e) => {
                    e.stopPropagation();
                    if (emojiPop) emojiPop.classList.add('hidden');
                    const willOpen = contactPop.classList.contains('hidden');
                    contactPop.classList.toggle('hidden');
                    if (willOpen) {
                        if (searchContact) {
                            searchContact.value = '';
                            setTimeout(() => searchContact.focus(), 50);
                        }
                        this.loadAndRenderShareContacts('');
                    }
                });
                if (btnCloseContact) {
                    btnCloseContact.addEventListener('click', (e) => {
                        e.stopPropagation();
                        contactPop.classList.add('hidden');
                    });
                }
                if (searchContact) {
                    searchContact.addEventListener('input', () => {
                        this.loadAndRenderShareContacts(searchContact.value);
                    });
                }
                contactPop.addEventListener('click', (e) => e.stopPropagation());
            }

            if (!this._boundOutsideClick) {
                this._boundOutsideClick = true;
                document.addEventListener('click', () => this.closeComposerPopovers());
                document.addEventListener('keydown', (e) => {
                    if (e.key === 'Escape') this.closeComposerPopovers();
                });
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
                        if (CA.chat) CA.chat._forceScrollToBottom = true;
                        if (CA.chat && typeof CA.chat.loadMessages === 'function') {
                            await CA.chat.loadMessages(CA.state.activeConversation.account_id, CA.state.activeConversation.id, true, true);
                        }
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
        }
    };

    // Auto-registro no namespace CA.chat para backward compatibility
    CA.chat = CA.chat || {};
    Object.assign(CA.chat, CA.chatComposer);

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => CA.chatComposer.initComposerExtras());
    } else {
        CA.chatComposer.initComposerExtras();
    }

})(window.CentralAtendimento);
