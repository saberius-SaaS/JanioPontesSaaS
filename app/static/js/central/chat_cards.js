/**
 * Central de Atendimento — Módulo de Renderização de Cards Especiais (chat_cards.js)
 * Responsável pela renderização de Notas Privadas e Cards de Transferência de Setor.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.chatCards = {
        /**
         * Renderiza a Nota Privada Interna diretamente no fluxo cronológico da conversa.
         */
        _renderPrivateNoteCard(m) {
            const senderName = m.sender && m.sender.name ? m.sender.name : (CA.state.userName || 'Atendente');
            const createdTime = CA.formatTime(m.created_at);
            const fullTime = CA.formatFullDateTime(m.created_at);
            const contentStr = m.content || '';
            const attHtml = (CA.chat && typeof CA.chat.renderAttachmentsHTML === 'function')
                ? CA.chat.renderAttachmentsHTML(m.attachments, false, true)
                : (CA.media ? CA.media.renderAttachmentsHTML(m.attachments, false, true) : '');

            const formattedContent = (CA.chat && typeof CA.chat.formatMessageText === 'function')
                ? CA.chat.formatMessageText(contentStr)
                : ((CA.media && typeof CA.media.formatMessageText === 'function') ? CA.media.formatMessageText(contentStr) : contentStr);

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
                            ${formattedContent}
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
            const attHtml = (CA.chat && typeof CA.chat.renderAttachmentsHTML === 'function')
                ? CA.chat.renderAttachmentsHTML(m.attachments)
                : (CA.media ? CA.media.renderAttachmentsHTML(m.attachments) : '');

            const formatTextFn = (text) => {
                if (CA.chat && typeof CA.chat.formatMessageText === 'function') {
                    return CA.chat.formatMessageText(text);
                }
                if (CA.media && typeof CA.media.formatMessageText === 'function') {
                    return CA.media.formatMessageText(text);
                }
                return String(text || '').replace(/^\s*\*([^*\n]+) - ([^*\n]+):\*\s*/, '').trim();
            };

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

                // Parser de Linha de Nota Privada: 🔒 [Nome]: Mensagem ou 🔒 Nome: Mensagem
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
                    const noteText = formatTextFn(n.text);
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
                    const msgText = formatTextFn(m.text);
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
                        ${formatTextFn(otherLines.join('\n'))}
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
        }
    };

    // Auto-registro no namespace CA.chat para backward compatibility
    CA.chat = CA.chat || {};
    Object.assign(CA.chat, CA.chatCards);

})(window.CentralAtendimento);
