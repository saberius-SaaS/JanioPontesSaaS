/**
 * Central de Atendimento — Módulo de Estado e Utilitários (state.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    // ESTADO GLOBAL DA CENTRAL
    CA.state = {
        currentArea: 'ALL',
        currentStatus: 'open',
        searchQuery: '',
        activeConversation: null, // { id, account_id, inbox_id, client_phone, area_key, ... }
        isPrivateNote: false,
        isDashboardView: true,
        userName: 'Atendente',
        userAllowedAreas: [],
        currentConversationsList: [],
        quickReplies: [],
        contacts: [],
        contactsFilterTipo: 'TODOS',
        contactsSearchQuery: '',
        clientsList: [],
        pollingTimer: null
    };

    // MAPAS DE ESTILO E NOME DE DEPARTAMENTOS
    CA.DEPT_STYLE_MAP = {
        'FISCAL': 'bg-teal-100 text-teal-800 border border-teal-200',
        'PESSOAL': 'bg-indigo-100 text-indigo-800 border border-indigo-200',
        'CONTABIL': 'bg-emerald-100 text-emerald-800 border border-emerald-200',
        'SOCIETARIO': 'bg-amber-100 text-amber-800 border border-amber-200',
        'DIRETORIA': 'bg-sky-100 text-sky-800 border border-sky-200'
    };

    CA.DEPT_NAME_MAP = {
        'DIRETORIA': 'Diretoria',
        'SOCIETARIO': 'Societário',
        'PESSOAL': 'Pessoal',
        'FISCAL': 'Fiscal',
        'CONTABIL': 'Contábil'
    };

    // UTILITÁRIOS DE FORMATAÇÃO E SEGURANÇA
    CA.formatFullDateTime = function(timestamp) {
        if (!timestamp) return '';
        const d = new Date(typeof timestamp === 'number' ? (timestamp < 1e11 ? timestamp * 1000 : timestamp) : timestamp);
        if (isNaN(d.getTime())) return '';
        return d.toLocaleString('pt-BR');
    };

    CA.formatTime = function(timestamp) {
        if (!timestamp) return '';
        const d = new Date(typeof timestamp === 'number' ? (timestamp < 1e11 ? timestamp * 1000 : timestamp) : timestamp);
        if (isNaN(d.getTime())) return '';

        const now = new Date();
        const timeStr = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });

        const isSameDay = d.getDate() === now.getDate() &&
                          d.getMonth() === now.getMonth() &&
                          d.getFullYear() === now.getFullYear();

        if (isSameDay) {
            return timeStr;
        }

        const day = String(d.getDate()).padStart(2, '0');
        const month = String(d.getMonth() + 1).padStart(2, '0');

        const isSameYear = d.getFullYear() === now.getFullYear();
        if (isSameYear) {
            return `${day}/${month} ${timeStr}`;
        }

        return `${day}/${month}/${d.getFullYear()} ${timeStr}`;
    };

    CA.formatTimeAgo = function(timestamp) {
        if (!timestamp) return '';
        const date = new Date(typeof timestamp === 'number' ? timestamp * 1000 : timestamp);
        const now = new Date();
        const diffMs = now - date;
        const diffMins = Math.floor(diffMs / 60000);
        if (diffMins < 1) return 'Agora';
        if (diffMins < 60) return `${diffMins}m`;
        const diffHours = Math.floor(diffMins / 60);
        if (diffHours < 24) return `${diffHours}h`;
        return `${Math.floor(diffHours / 24)}d`;
    };

    CA.getConversationWaitMinutes = function(c) {
        if (!c || !c.last_activity_at) return 0;
        // Se a conversa estiver aguardando o cliente (template enviado sem resposta ou atendente já respondeu)
        if (c.is_waiting_customer || c.is_template_waiting) return 0;
        if (c.last_message && c.last_message.includes('[WhatsApp Enviado]')) return 0;

        const date = new Date(typeof c.last_activity_at === 'number' ? c.last_activity_at * 1000 : c.last_activity_at);
        const now = new Date();
        const diffMs = now - date;
        return Math.max(0, Math.floor(diffMs / 60000));
    };

    CA.escapeHtml = function(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    };

    CA.escapeAttr = function(str) {
        if (!str) return '';
        return String(str).replace(/"/g, '&quot;').replace(/'/g, '&#039;');
    };

})(window.CentralAtendimento);
