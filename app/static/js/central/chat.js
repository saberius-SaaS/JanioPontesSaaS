/**
 * Central de Atendimento — Facade Coordenador de Chat (chat.js)
 * Agrega e expõe a API unificada do chat (chatCards, chatMessages, chatComposer, chatAgents)
 * garantindo compatibilidade retroativa total de 100% sob o namespace window.CentralAtendimento.chat.
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    // Inicializa o namespace principal CA.chat
    CA.chat = CA.chat || {};

    // 1. Incorpora métodos de Cards Especiais (Transferência de Setor e Notas Privadas)
    if (CA.chatCards) {
        Object.assign(CA.chat, CA.chatCards);
    }

    // 2. Incorpora métodos de Mensagens e Linha do Tempo
    if (CA.chatMessages) {
        Object.assign(CA.chat, CA.chatMessages);
    }

    // 3. Incorpora métodos do Composer, Anexos e Envio
    if (CA.chatComposer) {
        Object.assign(CA.chat, CA.chatComposer);
    }

    // 4. Incorpora métodos de Agentes, Status e Sincronização
    if (CA.chatAgents) {
        Object.assign(CA.chat, CA.chatAgents);
    }

    // 5. Delegadores e Helpers de Compatibilidade Retroativa
    CA.chat.loadClientRaioX = function(phone) {
        if (CA.raiox && typeof CA.raiox.loadClientRaioX === 'function') {
            return CA.raiox.loadClientRaioX(phone);
        }
    };

    CA.chat.renderClientRaioX = function(data, currentPhone) {
        if (CA.raiox && typeof CA.raiox.renderClientRaioX === 'function') {
            return CA.raiox.renderClientRaioX(data, currentPhone);
        }
    };

    // Alias retrocompatível para sincronização pós-execução
    CA.chat.carregarMensagens = function(accId, convId, isSilent) {
        if (typeof CA.chat.loadMessages === 'function') {
            return CA.chat.loadMessages(accId, convId, isSilent);
        }
    };

})(window.CentralAtendimento);
