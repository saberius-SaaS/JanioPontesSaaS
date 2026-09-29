/**
 * Central de Atendimento — Módulo de Stream & Polling Engine (stream.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.stream = {
        isPollingBusy: false,

        startPolling() {
            if (CA.state.pollingTimer) {
                clearInterval(CA.state.pollingTimer);
            }
            CA.state.pollingTimer = setInterval(async () => {
                if (this.isPollingBusy) return;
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
            }, 4000);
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
