/**
 * Central de Atendimento — Módulo de Renderização de Mídias e Formatação de Texto (media.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.media = {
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
        }
    };

})(window.CentralAtendimento);
