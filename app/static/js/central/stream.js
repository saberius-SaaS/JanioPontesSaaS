/**
 * Central de Atendimento — Módulo de Stream & Polling Engine (stream.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.stream = {
        isPollingBusy: false,
        visibilityHandlerAttached: false,

        startPolling() {
            if (CA.state.pollingTimer) {
                clearInterval(CA.state.pollingTimer);
            }

            const pollAction = async () => {
                // Se a aba estiver em segundo plano ou se já houver requisição em andamento, pula
                if (document.hidden || this.isPollingBusy) return;
                this.isPollingBusy = true;
                try {
                    if (CA.conversations) {
                        await CA.conversations.loadConversations(true); // isSilent = true
                    }
                    if (CA.state.activeConversation && CA.chat) {
                        await CA.chat.loadMessages(
                            CA.state.activeConversation.account_id,
                            CA.state.activeConversation.id,
                            true // isSilent
                        );
                    }
                } catch (err) {
                    console.error('Erro durante o polling:', err);
                } finally {
                    this.isPollingBusy = false;
                }
            };

            // Polling com intervalo balanceado de 6 segundos
            CA.state.pollingTimer = setInterval(pollAction, 6000);

            // Quando o usuário volta para a aba, dispara uma sincronização imediata
            if (!this.visibilityHandlerAttached) {
                document.addEventListener('visibilitychange', () => {
                    if (!document.hidden && CA.state.pollingTimer) {
                        pollAction();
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
            this.isPollingBusy = false;
        }
    };

})(window.CentralAtendimento);
