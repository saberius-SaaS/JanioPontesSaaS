/**
 * Central de Atendimento — Módulo de Renderização de Mídias e Formatação de Texto (media.js)
 * Suporte nativo a áudios (.oga, .opus, .ogg, .mp3, .m4a, .wav) com player interativo direto no chat.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    let _globalAudioEventsAttached = false;

    function formatTime(sec) {
        if (!sec || !isFinite(sec) || isNaN(sec) || sec < 0) return '0:00';
        const m = Math.floor(sec / 60);
        const s = Math.floor(sec % 60);
        return `${m}:${s < 10 ? '0' : ''}${s}`;
    }

    function initGlobalAudioEvents() {
        if (_globalAudioEventsAttached) return;
        _globalAudioEventsAttached = true;

        // Delegação de cliques para botões do player de áudio
        document.addEventListener('click', function(e) {
            // 1. Play / Pause
            const playBtn = e.target.closest('.ca-audio-play-btn');
            if (playBtn) {
                e.preventDefault();
                e.stopPropagation();
                const player = playBtn.closest('.ca-audio-player');
                if (!player) return;
                const audio = player.querySelector('audio.ca-audio-element');
                if (!audio) return;

                if (audio.paused || audio.ended) {
                    // Pausa todos os outros áudios para não tocar simultaneamente
                    document.querySelectorAll('audio.ca-audio-element').forEach(otherAudio => {
                        if (otherAudio !== audio && !otherAudio.paused) {
                            otherAudio.pause();
                        }
                    });

                    const playPromise = audio.play();
                    if (playPromise !== undefined) {
                        playPromise.catch(err => {
                            console.warn('Erro ao reproduzir áudio diretamente:', err);
                            const errMsg = player.querySelector('.ca-audio-error-msg');
                            if (errMsg) errMsg.classList.remove('hidden');
                        });
                    }
                } else {
                    audio.pause();
                }
                return;
            }

            // 2. Velocidade de Reprodução (1x -> 1.5x -> 2x)
            const speedBtn = e.target.closest('.ca-audio-speed-btn');
            if (speedBtn) {
                e.preventDefault();
                e.stopPropagation();
                const player = speedBtn.closest('.ca-audio-player');
                if (!player) return;
                const audio = player.querySelector('audio.ca-audio-element');
                if (!audio) return;

                const speeds = [1, 1.5, 2];
                let currentSpeed = parseFloat(audio.playbackRate) || 1;
                let nextIdx = speeds.indexOf(currentSpeed) + 1;
                if (nextIdx >= speeds.length || nextIdx < 0) nextIdx = 0;
                const nextSpeed = speeds[nextIdx];

                audio.playbackRate = nextSpeed;
                speedBtn.textContent = `${nextSpeed}x`;
                return;
            }

            // 3. Barra de Progresso / Seek
            const track = e.target.closest('.ca-audio-track');
            if (track) {
                e.preventDefault();
                e.stopPropagation();
                const player = track.closest('.ca-audio-player');
                if (!player) return;
                const audio = player.querySelector('audio.ca-audio-element');
                if (!audio) return;

                const rect = track.getBoundingClientRect();
                const clickX = e.clientX - rect.left;
                const percentage = Math.max(0, Math.min(1, clickX / rect.width));

                if (isFinite(audio.duration) && audio.duration > 0) {
                    audio.currentTime = percentage * audio.duration;
                }
                return;
            }
        });

        // Captura de eventos HTML5 Media (fase de captura)
        document.addEventListener('play', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const player = e.target.closest('.ca-audio-player');
                if (!player) return;
                const playBtn = player.querySelector('.ca-audio-play-btn');
                if (playBtn) {
                    playBtn.innerHTML = '<i class="fa-solid fa-pause text-xs"></i>';
                    playBtn.title = 'Pausar áudio';
                }
                // Pausa outros áudios
                document.querySelectorAll('audio.ca-audio-element').forEach(other => {
                    if (other !== e.target && !other.paused) {
                        other.pause();
                    }
                });
            }
        }, true);

        document.addEventListener('pause', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const player = e.target.closest('.ca-audio-player');
                if (!player) return;
                const playBtn = player.querySelector('.ca-audio-play-btn');
                if (playBtn) {
                    playBtn.innerHTML = '<i class="fa-solid fa-play ml-0.5 text-xs"></i>';
                    playBtn.title = 'Reproduzir áudio';
                }
            }
        }, true);

        document.addEventListener('ended', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const player = e.target.closest('.ca-audio-player');
                if (!player) return;
                const playBtn = player.querySelector('.ca-audio-play-btn');
                if (playBtn) {
                    playBtn.innerHTML = '<i class="fa-solid fa-play ml-0.5 text-xs"></i>';
                    playBtn.title = 'Reproduzir áudio';
                }
                const progress = player.querySelector('.ca-audio-progress');
                if (progress) progress.style.width = '0%';
                const curTime = player.querySelector('.ca-audio-cur-time');
                if (curTime) curTime.textContent = '0:00';
            }
        }, true);

        document.addEventListener('timeupdate', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const audio = e.target;
                const player = audio.closest('.ca-audio-player');
                if (!player) return;

                const curTimeEl = player.querySelector('.ca-audio-cur-time');
                const durEl = player.querySelector('.ca-audio-duration');
                const progressEl = player.querySelector('.ca-audio-progress');

                if (curTimeEl) {
                    curTimeEl.textContent = formatTime(audio.currentTime);
                }

                if (durEl && isFinite(audio.duration) && audio.duration > 0) {
                    durEl.textContent = formatTime(audio.duration);
                }

                if (progressEl && isFinite(audio.duration) && audio.duration > 0) {
                    const pct = (audio.currentTime / audio.duration) * 100;
                    progressEl.style.width = `${Math.min(100, Math.max(0, pct))}%`;
                }
            }
        }, true);

        document.addEventListener('loadedmetadata', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const audio = e.target;
                const player = audio.closest('.ca-audio-player');
                if (!player) return;

                const durEl = player.querySelector('.ca-audio-duration');
                if (durEl && isFinite(audio.duration) && audio.duration > 0) {
                    durEl.textContent = formatTime(audio.duration);
                }
            }
        }, true);

        document.addEventListener('error', function(e) {
            if (e.target && e.target.matches && e.target.matches('audio.ca-audio-element')) {
                const player = e.target.closest('.ca-audio-player');
                if (!player) return;
                const errMsg = player.querySelector('.ca-audio-error-msg');
                if (errMsg) errMsg.classList.remove('hidden');
            }
        }, true);
    }

    // Inicializa captura global de eventos do player
    initGlobalAudioEvents();

    CA.media = {
        renderAttachmentsHTML(attachments, isOutgoing = false, isPrivate = false) {
            if (!attachments || !Array.isArray(attachments) || attachments.length === 0) return '';
            let html = '<div class="mt-2 space-y-1.5 border-t border-slate-200/50 pt-1.5">';
            const chatwootBase = 'https://chat.janiopontes.com.br';

            const AUDIO_EXTS = ['mp3', 'ogg', 'oga', 'opus', 'm4a', 'aac', 'wav', 'amr', 'weba', 'flac', 'wma', 'caf'];
            const IMAGE_EXTS = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg', 'ico'];
            const VIDEO_EXTS = ['mp4', 'webm', 'mov', 'avi', '3gp', 'mkv'];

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

                // 0. Identificação de Contato Compartilhado nativo da Meta WhatsApp Cloud API
                const isContact = fileType === 'contact' || fileType === 'contacts';
                if (isContact) {
                    const cMeta = att.meta || {};
                    let cName = `${cMeta.firstName || cMeta.first_name || ''} ${cMeta.lastName || cMeta.last_name || ''}`.trim();
                    const cPhone = att.fallback_title || '';
                    if (!cName) cName = att.file_name || 'Contato';
                    html += CA.media.buildContactCardHTML(cName, cPhone, '', '');
                    return;
                }

                // 1. Identificação precisa de áudio (WhatsApp PTT .oga/.opus, .ogg, .mp3, etc.)
                const isAudio = fileType === 'audio' || fileType === 'voice' || fileType.startsWith('audio/') ||
                                AUDIO_EXTS.includes(ext) ||
                                /\.(mp3|ogg|oga|opus|m4a|aac|wav|amr|weba|flac|wma|caf)(\?.*)?$/i.test(fileUrl) ||
                                /(?:voice_message|audioclip|recording|gravacao)/i.test(fileUrl);

                // 2. Identificação de imagem (somente se não for áudio)
                const isImage = !isAudio && (
                                fileType === 'image' || fileType.startsWith('image/') ||
                                IMAGE_EXTS.includes(ext) ||
                                /\.(png|jpe?g|gif|webp|bmp|svg)(\?.*)?$/i.test(fileUrl)
                );

                // 3. Identificação de vídeo
                const isVideo = !isAudio && !isImage && (
                                fileType === 'video' || fileType.startsWith('video/') ||
                                VIDEO_EXTS.includes(ext) ||
                                /\.(mp4|webm|mov)(\?.*)?$/i.test(fileUrl)
                );

                if (isAudio) {
                    html += `
                        <div class="ca-audio-player my-1.5 p-2 sm:p-2.5 rounded-xl border flex flex-col gap-1.5 select-none transition-shadow ${
                            isOutgoing 
                                ? 'bg-emerald-700/60 border-emerald-500/40 text-white' 
                                : (isPrivate 
                                    ? 'bg-amber-100/90 border-amber-300 text-amber-950' 
                                    : 'bg-slate-50 border-slate-200 text-slate-800 shadow-2xs')
                        }" data-audio-src="${fileUrl}">
                            <div class="flex items-center gap-2.5">
                                <!-- Play / Pause -->
                                <button type="button" class="ca-audio-play-btn w-9 h-9 rounded-full flex items-center justify-center shrink-0 transition-transform active:scale-95 shadow-xs cursor-pointer ${
                                    isOutgoing 
                                        ? 'bg-white text-emerald-700 hover:bg-emerald-50' 
                                        : (isPrivate 
                                            ? 'bg-amber-600 text-white hover:bg-amber-700' 
                                            : 'bg-indigo-600 text-white hover:bg-indigo-700')
                                }" title="Reproduzir áudio" aria-label="Reproduzir áudio">
                                    <i class="fa-solid fa-play ml-0.5 text-xs"></i>
                                </button>

                                <!-- Barra de Progresso / Faixa -->
                                <div class="flex-1 flex flex-col justify-center gap-1 min-w-0">
                                    <div class="ca-audio-track relative w-full h-2 rounded-full cursor-pointer overflow-hidden ${
                                        isOutgoing 
                                            ? 'bg-emerald-900/40 hover:bg-emerald-900/60' 
                                            : (isPrivate 
                                                ? 'bg-amber-200 hover:bg-amber-300' 
                                                : 'bg-slate-200 hover:bg-slate-300')
                                    }" title="Avançar ou voltar áudio">
                                        <div class="ca-audio-progress absolute left-0 top-0 bottom-0 rounded-full pointer-events-none transition-all duration-75 ${
                                            isOutgoing 
                                                ? 'bg-white' 
                                                : (isPrivate 
                                                    ? 'bg-amber-700' 
                                                    : 'bg-indigo-600')
                                        }" style="width: 0%;"></div>
                                    </div>
                                    <div class="flex items-center justify-between text-[10px] font-mono leading-none ${
                                        isOutgoing 
                                            ? 'text-emerald-100' 
                                            : (isPrivate 
                                                ? 'text-amber-800' 
                                                : 'text-slate-500')
                                    }">
                                        <span class="ca-audio-cur-time font-semibold">0:00</span>
                                        <span class="ca-audio-duration">--:--</span>
                                    </div>
                                </div>

                                <!-- Multiplicador de Velocidade -->
                                <button type="button" class="ca-audio-speed-btn px-2 py-0.5 rounded-md text-[10.5px] font-bold shrink-0 transition active:scale-95 cursor-pointer ${
                                    isOutgoing 
                                        ? 'bg-emerald-800/60 hover:bg-emerald-800 text-white border border-emerald-400/30' 
                                        : (isPrivate 
                                            ? 'bg-amber-200/90 hover:bg-amber-300 text-amber-900 border border-amber-300' 
                                            : 'bg-slate-200/80 hover:bg-slate-300 text-slate-700 border border-slate-300/80')
                                }" title="Velocidade de reprodução">1x</button>

                                <!-- Download Direto Opcional -->
                                <a href="${fileUrl}" target="_blank" download rel="noopener noreferrer" class="ca-audio-download-btn w-6 h-6 rounded flex items-center justify-center shrink-0 transition cursor-pointer ${
                                    isOutgoing 
                                        ? 'text-emerald-200 hover:text-white' 
                                        : (isPrivate 
                                            ? 'text-amber-700 hover:text-amber-950' 
                                            : 'text-slate-400 hover:text-indigo-600')
                                }" title="Baixar arquivo de áudio">
                                    <i class="fa-solid fa-download text-[11px]"></i>
                                </a>
                            </div>

                            <!-- Elemento de áudio nativo com múltiplos codecs -->
                            <audio class="ca-audio-element hidden" preload="metadata" playsinline>
                                <source src="${fileUrl}" type="audio/ogg; codecs=opus">
                                <source src="${fileUrl}" type="audio/ogg">
                                <source src="${fileUrl}" type="audio/mp4">
                                <source src="${fileUrl}" type="audio/mpeg">
                                <source src="${fileUrl}">
                            </audio>

                            <!-- Aviso caso o formato não seja suportado diretamente -->
                            <div class="ca-audio-error-msg hidden text-[10px] text-amber-600 font-medium pt-1 border-t border-amber-200 flex items-center justify-between">
                                <span>⚠️ Formato não reproduzível no navegador</span>
                                <a href="${fileUrl}" target="_blank" download class="underline font-bold text-indigo-600">Baixar arquivo</a>
                            </div>
                        </div>
                    `;
                } else if (isImage) {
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
                } else if (isVideo) {
                    const sizeMb = att.file_size ? (Math.round((att.file_size / (1024 * 1024)) * 10) / 10) + ' MB' : (att.file_size ? Math.round(att.file_size / 1024) + ' KB' : '');
                    let realName = att.file_name || '';
                    if (!realName || realName === 'Documento' || realName === 'Vídeo') {
                        try {
                            const cleanPath = (fileUrl || '').split('?')[0].replace(/\/+$/, '');
                            const seg = cleanPath.split('/').pop();
                            if (seg && seg.includes('.') && seg.length < 120) {
                                realName = decodeURIComponent(seg);
                            }
                        } catch (e) {}
                    }
                    if (!realName) {
                        realName = ext ? `Vídeo.${ext}` : 'Vídeo WhatsApp';
                    }
                    const safeName = CA.escapeHtml(realName);

                    html += `
                        <div class="my-1 max-w-xs overflow-hidden rounded-xl border border-slate-200/90 shadow-2xs bg-slate-900 text-white">
                            <video controls playsinline preload="metadata" class="max-h-56 w-full rounded-t-xl bg-black" src="${fileUrl}" onerror="this.classList.add('hidden'); this.nextElementSibling.classList.remove('hidden');">
                                Seu navegador não suporta a tag de vídeo.
                            </video>
                            <div class="hidden p-3 bg-slate-800 text-center text-xs text-amber-300">
                                <p class="font-semibold mb-1">⚠️ Vídeo não reproduzível no navegador</p>
                                <p class="text-[10px] text-slate-300">O formato ou codec deste vídeo não é suportado nativamente pelo navegador.</p>
                            </div>
                            <div class="p-2 bg-slate-800/95 border-t border-slate-700/80 flex items-center justify-between text-[10.5px]">
                                <div class="min-w-0 pr-2">
                                    <span class="font-medium text-slate-200 block truncate" title="${safeName}">🎬 ${safeName}</span>
                                    ${sizeMb ? `<span class="text-[9px] text-slate-400 font-mono">${sizeMb}</span>` : ''}
                                </div>
                                <div class="flex items-center gap-1.5 shrink-0">
                                    <a href="${fileUrl}" target="_blank" rel="noopener noreferrer" class="px-2 py-0.5 rounded bg-slate-700 hover:bg-slate-600 text-slate-200 text-[10px] font-semibold transition" title="Abrir vídeo em nova aba">
                                        <i class="fa-solid fa-arrow-up-right-from-square"></i>
                                    </a>
                                    <a href="${fileUrl}" target="_blank" download="${safeName}" class="px-2 py-0.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-[10px] font-bold transition flex items-center gap-1" title="Baixar vídeo">
                                        <i class="fa-solid fa-download"></i> Baixar
                                    </a>
                                </div>
                            </div>
                        </div>
                    `;
                } else {
                    const sizeStr = att.file_size ? `${Math.round(att.file_size / 1024)} KB` : '';
                    let realName = att.file_name || '';
                    if (!realName || realName === 'Documento') {
                        try {
                            const cleanPath = (fileUrl || '').split('?')[0].replace(/\/+$/, '');
                            const seg = cleanPath.split('/').pop();
                            if (seg && seg.includes('.') && seg.length < 120) {
                                realName = decodeURIComponent(seg);
                            }
                        } catch (e) {}
                    }
                    if (!realName || realName === 'Documento') {
                        realName = ext ? `Arquivo.${ext}` : 'Documento';
                    }

                    const safeName = CA.escapeHtml(realName);
                    html += `
                        <a href="${fileUrl}" target="_blank" download="${safeName}" rel="noopener noreferrer" class="flex items-center gap-2 p-2.5 bg-slate-100/90 hover:bg-slate-200 text-slate-800 rounded-xl my-1 border border-slate-200/80 transition text-xs group" title="${safeName}">
                            <i class="fa-solid fa-file-arrow-down text-base text-indigo-600 shrink-0"></i>
                            <span class="truncate font-semibold flex-1">${safeName}</span>
                            ${sizeStr ? `<span class="text-[10px] text-indigo-600 font-bold group-hover:underline flex items-center gap-1 shrink-0">${sizeStr} <i class="fa-solid fa-download text-[9px]"></i></span>` : `<span class="text-[10px] text-indigo-600 font-bold group-hover:underline flex items-center gap-1 shrink-0"><i class="fa-solid fa-download text-[9px]"></i></span>`}
                        </a>
                    `;
                }
            });
            html += '</div>';
            return html;
        },

        buildContactCardHTML(contactName, contactPhone, contactEmail = '', contactCompany = '') {
            const cleanPhone = (contactPhone || '').replace(/\D/g, '');
            const waLink = cleanPhone ? `https://wa.me/${cleanPhone}` : '';
            const telLink = cleanPhone ? `tel:+${cleanPhone}` : '';

            return `
                <div class="my-1.5 p-3 rounded-xl border border-indigo-200/90 bg-indigo-50/80 text-slate-800 shadow-2xs max-w-sm">
                    <div class="flex items-center gap-2 mb-2 pb-2 border-b border-indigo-200/60">
                        <div class="w-8 h-8 rounded-full bg-indigo-600 text-white flex items-center justify-center font-bold text-sm shrink-0 shadow-2xs">
                            <i class="fa-solid fa-address-card text-xs"></i>
                        </div>
                        <div class="min-w-0 flex-1">
                            <span class="text-[9.5px] font-extrabold uppercase tracking-wide text-indigo-700">Contato Compartilhado</span>
                            <h4 class="text-xs font-bold text-slate-800 truncate">${CA.escapeHtml(contactName || 'Contato')}</h4>
                        </div>
                    </div>
                    <div class="space-y-1.5 text-xs">
                        ${contactPhone ? `
                            <div class="flex items-center justify-between gap-2 py-0.5">
                                <span class="text-slate-700 flex items-center gap-1.5 font-medium">
                                    <i class="fa-solid fa-phone text-[10px] text-indigo-500"></i> ${CA.escapeHtml(contactPhone)}
                                </span>
                                <div class="flex items-center gap-1 shrink-0">
                                    ${waLink ? `<a href="${waLink}" target="_blank" rel="noopener noreferrer" class="px-2 py-0.5 rounded bg-emerald-600 hover:bg-emerald-700 text-white text-[10px] font-bold flex items-center gap-1 transition" title="Conversar no WhatsApp"><i class="fa-brands fa-whatsapp text-xs"></i> WhatsApp</a>` : ''}
                                    ${telLink ? `<a href="${telLink}" class="p-1 rounded bg-slate-200 hover:bg-slate-300 text-slate-700 text-[10px] transition" title="Ligar"><i class="fa-solid fa-phone text-xs"></i></a>` : ''}
                                </div>
                            </div>
                        ` : ''}
                        ${contactEmail ? `
                            <div class="text-[11px] text-slate-600 flex items-center gap-1.5 py-0.5">
                                <i class="fa-solid fa-envelope text-[10px] text-indigo-500"></i>
                                <a href="mailto:${CA.escapeHtml(contactEmail)}" class="underline font-semibold text-indigo-600 hover:text-indigo-800 truncate">${CA.escapeHtml(contactEmail)}</a>
                            </div>
                        ` : ''}
                        ${contactCompany ? `
                            <div class="text-[11px] text-slate-600 flex items-center gap-1.5 py-0.5">
                                <i class="fa-solid fa-building text-[10px] text-indigo-500"></i>
                                <span class="font-medium truncate">${CA.escapeHtml(contactCompany)}</span>
                            </div>
                        ` : ''}
                    </div>
                </div>
            `;
        },

        formatMessageText(text) {
            if (!text) return '';
            let cleaned = text
                .replace(/^\s*\*([^*\n]+) - ([^*\n]+):\*\s*/, '')
                .replace(/📎\s*\[(?:Arquivo\s*\/\s*Foto|Áudio|Audio|Anexo)\s*enviad[ao]\s*pelo\s*cliente\]:?/gi, '')
                .replace(/🔗\s*https?:\/\/[^\s<>"]+/gi, '')
                .replace(/\[https?:\/\/[^\]]+\]\(https?:\/\/[^\)]+\)/gi, '')
                .trim();
            if (!cleaned) return '';


            // Card Especial para Contato Compartilhado via WhatsApp
            if (cleaned.includes('👤 [Contato Compartilhado]')) {
                const lines = cleaned.split('\n').map(l => l.trim()).filter(Boolean);
                let contactName = '';
                let contactPhone = '';
                let contactEmail = '';
                let contactCompany = '';

                lines.forEach(l => {
                    if (l.startsWith('Nome:')) contactName = l.replace(/^Nome:\s*/, '').trim();
                    else if (l.startsWith('Telefone:')) contactPhone = l.replace(/^Telefone:\s*/, '').trim();
                    else if (l.startsWith('E-mail:')) contactEmail = l.replace(/^E-mail:\s*/, '').trim();
                    else if (l.startsWith('Empresa:')) contactCompany = l.replace(/^Empresa:\s*/, '').trim();
                });

                if (contactName || contactPhone) {
                    return this.buildContactCardHTML(contactName, contactPhone, contactEmail, contactCompany);
                }
            }

            const escaped = CA.escapeHtml(cleaned);
            return escaped.replace(/(https?:\/\/[^\s<>"]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer" class="underline font-bold hover:text-indigo-800 break-all">$1</a>');
        }
    };

})(window.CentralAtendimento);
