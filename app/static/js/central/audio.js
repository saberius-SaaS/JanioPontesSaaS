/**
 * Central de Atendimento — Módulo de Sinais Sonoros (audio.js)
 * Sintetizador harmônico puro via Web Audio API (Zero downloads de arquivos de áudio externos).
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.audio = {
        ctx: null,
        enabled: true,
        volume: 0.7,
        initialized: false,
        lastOverdueSoundTime: 0,
        OVERDUE_COOLDOWN_MS: 5 * 60 * 1000, // 5 minutos entre lembretes periódicos de inatividade

        init() {
            // Recupera preferência do localStorage (padrão: ativado)
            const savedState = localStorage.getItem('central_audio_enabled');
            if (savedState !== null) {
                this.enabled = (savedState === 'true');
            } else {
                this.enabled = true;
            }

            // Desbloqueia AudioContext na primeira interação do usuário (política de autoplay dos navegadores)
            const unlockHandler = () => {
                this.ensureContext();
                window.removeEventListener('click', unlockHandler);
                window.removeEventListener('keydown', unlockHandler);
                window.removeEventListener('touchstart', unlockHandler);
            };

            window.addEventListener('click', unlockHandler, { once: true });
            window.addEventListener('keydown', unlockHandler, { once: true });
            window.addEventListener('touchstart', unlockHandler, { once: true });

            this.updateUiButton();
        },

        ensureContext() {
            if (!this.ctx) {
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                if (AudioCtx) {
                    this.ctx = new AudioCtx();
                }
            }
            if (this.ctx && this.ctx.state === 'suspended') {
                this.ctx.resume().catch(() => {});
            }
            return this.ctx;
        },

        toggleAudio(forcedState) {
            if (typeof forcedState === 'boolean') {
                this.enabled = forcedState;
            } else {
                this.enabled = !this.enabled;
            }

            localStorage.setItem('central_audio_enabled', String(this.enabled));
            this.ensureContext();
            this.updateUiButton();

            // Se o usuário acabou de ativar, reproduz um chime sutil de confirmação
            if (this.enabled) {
                this.playNewMessage(true);
            }
        },

        updateUiButton() {
            const btn = document.getElementById('btn-toggle-audio');
            if (!btn) return;

            if (this.enabled) {
                btn.innerHTML = '<span>🔊</span> <span class="hidden sm:inline">Som</span>';
                btn.className = 'px-2 sm:px-2.5 py-1 bg-teal-500/20 hover:bg-teal-500/30 text-teal-200 text-[11px] sm:text-xs font-bold rounded-xl border border-teal-400/30 transition flex items-center gap-1 shadow-2xs backdrop-blur-md shrink-0 cursor-pointer';
                btn.title = 'Sons da Central: Ativados (Clique para silenciar)';
            } else {
                btn.innerHTML = '<span>🔇</span> <span class="hidden sm:inline">Mudo</span>';
                btn.className = 'px-2 sm:px-2.5 py-1 bg-rose-500/20 hover:bg-rose-500/30 text-rose-200 text-[11px] sm:text-xs font-bold rounded-xl border border-rose-400/30 transition flex items-center gap-1 shadow-2xs backdrop-blur-md shrink-0 cursor-pointer';
                btn.title = 'Sons da Central: Silenciados (Clique para ativar)';
            }
        },

        /**
         * Sintetiza tons harmônicos sequenciais com envelopes ADSR suaves
         */
        _playSequence(notes, masterGainFactor = 1.0) {
            if (!this.enabled) return;
            const ctx = this.ensureContext();
            if (!ctx) return;
            if (ctx.state === 'suspended') {
                ctx.resume().catch(() => {});
            }

            const now = ctx.currentTime;
            let timeOffset = 0;

            notes.forEach(note => {
                const osc = ctx.createOscillator();
                const gainNode = ctx.createGain();

                osc.type = note.type || 'sine';
                osc.frequency.setValueAtTime(note.freq, now + timeOffset);

                const noteGain = (note.gain || 0.15) * this.volume * masterGainFactor;
                const duration = note.duration || 0.12;

                // Envelope suave: attack rápido e decay natural exponencial
                gainNode.gain.setValueAtTime(0.0001, now + timeOffset);
                gainNode.gain.exponentialRampToValueAtTime(noteGain, now + timeOffset + 0.02);
                gainNode.gain.exponentialRampToValueAtTime(0.0001, now + timeOffset + duration);

                osc.connect(gainNode);
                gainNode.connect(ctx.destination);

                osc.start(now + timeOffset);
                osc.stop(now + timeOffset + duration);

                timeOffset += note.interval || duration;
            });
        },

        /**
         * 1. Nova Mensagem Recebida do Cliente: Chime suave e elegante (Mi -> Lá)
         */
        playNewMessage(force = false) {
            if (!this.enabled && !force) return;
            this._playSequence([
                { freq: 659.25, duration: 0.10, interval: 0.08, type: 'sine', gain: 0.20 }, // E5
                { freq: 880.00, duration: 0.25, interval: 0.25, type: 'sine', gain: 0.25 }  // A5
            ]);
        },

        /**
         * 2. Nova Conversa Iniciada / Fila: Acorde ascendente harmônico (Dó -> Mi -> Sol)
         */
        playNewConversation() {
            if (!this.enabled) return;
            this._playSequence([
                { freq: 523.25, duration: 0.12, interval: 0.09, type: 'triangle', gain: 0.22 }, // C5
                { freq: 659.25, duration: 0.12, interval: 0.09, type: 'triangle', gain: 0.24 }, // E5
                { freq: 783.99, duration: 0.35, interval: 0.35, type: 'sine',     gain: 0.28 }  // G5
            ]);
        },

        /**
         * 3. Lembrete de Inatividade / SLA (>5 min sem resposta)
         */
        playOverdueReminder(force = false) {
            if (!this.enabled && !force) return;

            const now = Date.now();
            if (!force && (now - this.lastOverdueSoundTime) < this.OVERDUE_COOLDOWN_MS) {
                return; // Respeita o cooldown de 5 minutos
            }

            this.lastOverdueSoundTime = now;
            this._playSequence([
                { freq: 739.99, duration: 0.14, interval: 0.12, type: 'sine', gain: 0.22 }, // F#5
                { freq: 587.33, duration: 0.28, interval: 0.28, type: 'sine', gain: 0.25 }  // D5
            ]);
        }
    };

})(window.CentralAtendimento);
