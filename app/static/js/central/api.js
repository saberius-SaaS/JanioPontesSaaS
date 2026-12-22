/**
 * Central de Atendimento — Módulo de Cliente API REST (api.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    // SEC-001/SEC-002 prep: redireciona para /login caso a sessão expire em chamadas da Central
    let _redirectingToLogin = false;
    function _handleCentralUnauthorized(res) {
        if (res && res.status === 401 && !_redirectingToLogin) {
            _redirectingToLogin = true;
            if (typeof window.showToast === 'function') {
                window.showToast('Sessão expirada', 'Faça login novamente para continuar na Central.', 'warning');
            }
            setTimeout(() => { window.location.href = '/login'; }, 800);
        }
        return res;
    }

    const _origFetch = window.fetch ? window.fetch.bind(window) : null;
    if (_origFetch && !window.__centralFetchWrapped) {
        window.__centralFetchWrapped = true;
        window.fetch = async function(input, init) {
            const url = typeof input === 'string' ? input : (input && input.url) || '';
            const res = await _origFetch(input, init);
            if (url.includes('/api/central/')) {
                return _handleCentralUnauthorized(res);
            }
            return res;
        };
    }

    CA.api = {
        async fetchConversations(area, statusFilter, query) {
            const params = new URLSearchParams({
                area: area || 'ALL',
                status_filter: statusFilter || 'open',
                query: query || ''
            });
            const res = await fetch(`/api/central/conversas?${params.toString()}`);
            return await res.json();
        },

        _messagesAbortController: null,

        async fetchMessages(accId, convId) {
            if (this._messagesAbortController) {
                try {
                    this._messagesAbortController.abort();
                } catch (_) {}
            }
            this._messagesAbortController = new AbortController();
            const signal = this._messagesAbortController.signal;

            try {
                const res = await fetch(`/api/central/conversas/${accId}/${convId}/mensagens`, { signal });
                if (!res.ok) {
                    return { status: 'error', message: `HTTP ${res.status}`, payload: [] };
                }
                return await res.json();
            } catch (err) {
                if (err.name === 'AbortError') {
                    return { status: 'aborted', message: 'Cancelada por nova seleção', payload: [] };
                }
                throw err;
            }
        },

        async sendMessage(accId, convId, content, isPrivate, files = []) {
            const endpoint = `/api/central/conversas/${accId}/${convId}/responder`;
            let lastErr = null;

            for (let attempt = 1; attempt <= 2; attempt++) {
                try {
                    let res;
                    if (files && files.length > 0) {
                        const formData = new FormData();
                        formData.append('content', content || '');
                        formData.append('is_private', isPrivate ? 'true' : 'false');
                        files.forEach(file => {
                            formData.append('files', file);
                        });
                        res = await fetch(endpoint, {
                            method: 'POST',
                            body: formData
                        });
                    } else {
                        res = await fetch(endpoint, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                content: content,
                                is_private: isPrivate
                            })
                        });
                    }

                    const data = await res.json();
                    if (!res.ok) {
                        if ((res.status === 502 || res.status === 503 || res.status === 504) && attempt < 2) {
                            await new Promise(r => setTimeout(r, 600));
                            continue;
                        }
                        return {
                            status: 'error',
                            detail: data.detail || `Erro no servidor (${res.status})`
                        };
                    }
                    if (window.CentralAtendimento && window.CentralAtendimento.state && window.CentralAtendimento.state.messagesClientCache) {
                        delete window.CentralAtendimento.state.messagesClientCache[`${accId}_${convId}`];
                    }
                    return data;
                } catch (err) {
                    lastErr = err;
                    if (attempt < 2) {
                        await new Promise(r => setTimeout(r, 600));
                        continue;
                    }
                }
            }

            return {
                status: 'error',
                detail: 'Oscilação temporária de rede. Sua mensagem foi preservada para reenvio.'
            };
        },

        async toggleStatus(accId, convId, status) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/status`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status })
            });
            return await res.json();
        },

        async transferArea(accId, convId, targetArea) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/transferir`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ target_area: targetArea })
            });
            return await res.json();
        },

        async fetchAccountAgents(accId) {
            const res = await fetch(`/api/central/agentes/${accId}`);
            return await res.json();
        },

        async assignAgent(accId, convId, agentId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/atribuir-agente`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ agent_id: agentId })
            });
            return await res.json();
        },

        async fetchClientsList() {
            const res = await fetch('/api/central/clientes-lista');
            if (res.ok) {
                return await res.json();
            }
            return await this.fetchClientRaioX('test_list');
        },

        async fetchClientRaioX(phone) {
            const res = await fetch(`/api/central/cliente-info?phone=${encodeURIComponent(phone || '')}`);
            return await res.json();
        },

        async fetchQuickReplies() {
            const res = await fetch('/api/central/respostas-rapidas');
            return await res.json();
        },

        async saveQuickReply(payload, id = null) {
            const url = id ? `/api/central/respostas-rapidas/${id}` : '/api/central/respostas-rapidas';
            const method = id ? 'PUT' : 'POST';
            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async deleteQuickReply(id) {
            const res = await fetch(`/api/central/respostas-rapidas/${id}`, { method: 'DELETE' });
            return await res.json();
        },

        async fetchTemplates(accIdOrArea) {
            const res = await fetch(`/api/central/templates/${accIdOrArea}`);
            return await res.json();
        },

        async fetchContacts() {
            const res = await fetch('/api/central/contatos');
            return await res.json();
        },

        async saveContact(payload, id = null) {
            const url = id ? `/api/central/contatos/${id}` : '/api/central/contatos';
            const method = id ? 'PUT' : 'POST';
            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async deleteContact(id) {
            const res = await fetch(`/api/central/contatos/${id}`, { method: 'DELETE' });
            return await res.json();
        },

        async importChatwootContacts() {
            const res = await fetch('/api/central/contatos/importar-chatwoot', { method: 'POST' });
            return await res.json();
        },

        async fetchWindowStatus(phone = null, contactId = null) {
            const params = new URLSearchParams();
            if (phone) params.append('telefone', phone);
            if (contactId) params.append('contato_id', contactId);
            const res = await fetch(`/api/central/janela-status?${params.toString()}`);
            return await res.json();
        },

        async startOutboundConversation(payload) {
            const res = await fetch('/api/central/iniciar-conversa', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            return await res.json();
        },

        async sendConversationTemplate(accId, convId, payload) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/enviar-template`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (data && data.status === 'success') {
                if (window.CentralAtendimento && window.CentralAtendimento.state && window.CentralAtendimento.state.messagesClientCache) {
                    delete window.CentralAtendimento.state.messagesClientCache[`${accId}_${convId}`];
                }
            }
            return data;
        },

        async cleanExpiredConversations() {
            const res = await fetch('/api/central/conversas/limpar-expiradas', { method: 'POST' });
            return await res.json();
        },

        async fetchConversationDiagnostic(accId, convId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/diagnostico`);
            return await res.json();
        },

        async recoverConversationDiagnostic(accId, convId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/recuperar`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });
            return await res.json();
        },

        async fetchConversationSyncStatus(accId, convId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/sync-status`);
            return await res.json();
        },

        async syncConversationMessages(accId, convId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/sincronizar`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });
            return await res.json();
        },

        async executarDisparoMultiplo(payload) {
            const res = await fetch('/api/central/disparo-multiplo', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (!res.ok) {
                return {
                    status: 'error',
                    detail: data.detail || `Erro no servidor (${res.status})`
                };
            }
            return data;
        },

        async sanitizarConversa(accId, convId) {
            const res = await fetch(`/api/central/conversas/${accId}/${convId}/sanitizar`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });
            const data = await res.json();
            if (!res.ok) {
                return {
                    status: 'error',
                    detail: data.detail || `Erro no servidor (${res.status})`
                };
            }
            return data;
        },

        async sanitizarPorTelefone(telefone, area = null) {
            const res = await fetch('/api/central/conversas/sanitizar-telefone', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ telefone, area })
            });
            const data = await res.json();
            if (!res.ok) {
                return {
                    status: 'error',
                    detail: data.detail || `Erro no servidor (${res.status})`
                };
            }
            return data;
        }
    };

})(window.CentralAtendimento);
