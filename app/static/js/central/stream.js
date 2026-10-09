/**
 * Central de Atendimento — Módulo de Stream & Polling Engine (stream.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.stream = {
        isConversationsBusy: false,
        isMessagesBusy: false,
        visibilityHandlerAttached: false,
        tickCount: 0,

        startPolling() {
            if (CA.state.pollingTimer) {
                clearInterval(CA.state.pollingTimer);
            }

            const pollTick = async () => {
                this.tickCount++;

                // 1. Polling de Mensagens da Conversa Ativa (a cada 2.5s em foreground, ou 15s em background para desonerar o servidor)
                const shouldPollMessages = !document.hidden || (this.tickCount % 6 === 0);
                if (shouldPollMessages && CA.state.activeConversation && CA.chat && !this.isMessagesBusy) {
                    this.isMessagesBusy = true;
                    try {
                        await CA.chat.loadMessages(
                            CA.state.activeConversation.account_id,
                            CA.state.activeConversation.id,
                            true // isSilent
                        );
                    } catch (err) {
                        console.error('Erro no polling de mensagens:', err);
                    } finally {
                        this.isMessagesBusy = false;
                    }
                }

                // 2. Polling da Lista de Conversas (a cada 5.0s em foreground, ou 15s em background)
                const shouldPollConversations = !document.hidden ? (this.tickCount % 2 === 0) : (this.tickCount % 6 === 0);
                if (shouldPollConversations) {
                    if (CA.conversations && !this.isConversationsBusy) {
                        this.isConversationsBusy = true;
                        try {
                            await CA.conversations.loadConversations(true); // isSilent
                        } catch (err) {
                            console.error('Erro no polling de conversas:', err);
                        } finally {
                            this.isConversationsBusy = false;
                        }
                    }
                }
            };

            // Polling rápido a cada 2500ms (2.5 segundos)
            CA.state.pollingTimer = setInterval(pollTick, 2500);

            // Quando o usuário volta para a aba, dispara uma sincronização imediata
            if (!this.visibilityHandlerAttached) {
                document.addEventListener('visibilitychange', () => {
                    if (!document.hidden && CA.state.pollingTimer) {
                        pollTick();
                    }
                });
                this.visibilityHandlerAttached = true;
            }
        },

        stopPolling() {
            if (CA.state.pollingTimer) {
                clearInterval(CA.state.pollingTimer);
                CA.state.pollingTimer = null;
            }
            this.isConversationsBusy = false;
            this.isMessagesBusy = false;
            this.tickCount = 0;
        }
    };

})(window.CentralAtendimento);
