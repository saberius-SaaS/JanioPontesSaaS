/**
 * Central de Atendimento — Modal de Disparo Múltiplo (modals_disparo_multiplo.js)
 * Envio em lote via Templates Oficiais da Meta WhatsApp Cloud API.
 */

window.CentralAtendimento = window.CentralAtendimento || {};
window.CentralAtendimento.modals = window.CentralAtendimento.modals || {};

(function(CA) {
    'use strict';

    let _selectedContactIds = new Set();
    let _cachedTemplates = [];
    let _isExecutingDisparo = false;

    Object.assign(CA.modals, {
        async openDisparoMultiploModal() {
            const modal = document.getElementById('modal-disparo-multiplo');
            const areaSelect = document.getElementById('disparo-area-select');
            const progressContainer = document.getElementById('disparo-progress-container');
            const submitBtn = document.getElementById('btn-submit-disparo');
            if (!modal) return;

            // Reset de estado
            _isExecutingDisparo = false;
            if (progressContainer) progressContainer.classList.add('hidden');
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<span>🚀</span> Iniciar Disparo Múltiplo (<span id="btn-disparo-counter">0</span>)';
            }

            // Define área padrão conforme seleção atual da Central
            if (areaSelect) {
                let targetArea = null;
                if (CA.state.currentArea && CA.state.currentArea !== 'ALL') {
                    targetArea = CA.state.currentArea;
                } else if (CA.state.activeConversation && CA.state.activeConversation.area_key) {
                    targetArea = CA.state.activeConversation.area_key;
                } else if (CA.state.userAllowedAreas && CA.state.userAllowedAreas.length > 0) {
                    targetArea = CA.state.userAllowedAreas[0].key;
                }
                if (targetArea) {
                    const matchedOption = Array.from(areaSelect.options).find(opt => opt.value.toUpperCase() === String(targetArea).toUpperCase());
                    if (matchedOption) areaSelect.value = matchedOption.value;
                }
            }

            // Carrega lista de contatos se vazia
            if (!CA.state.contacts || CA.state.contacts.length === 0) {
                if (typeof this.loadContacts === 'function') {
                    await this.loadContacts();
                }
            }

            // Atualiza templates Meta para a área
            await this.updateDisparoTemplates();

            // Renderiza lista de contatos
            this.renderDisparoContactsList();
            this.updateDisparoCounter();

            // Abre o modal
            modal.classList.remove('hidden');
            modal.classList.add('flex');
        },

        closeDisparoMultiploModal() {
            if (_isExecutingDisparo) return; // Impede fechamento acidental durante disparo
            const modal = document.getElementById('modal-disparo-multiplo');
            if (modal) {
                modal.classList.add('hidden');
                modal.classList.remove('flex');
            }
        },

        async updateDisparoTemplates() {
            const areaSelect = document.getElementById('disparo-area-select');
            const templateSelect = document.getElementById('disparo-template-select');
            if (!templateSelect) return;

            const selectedArea = areaSelect ? areaSelect.value : 'FISCAL';
            try {
                const data = await CA.api.fetchTemplates(selectedArea);
                _cachedTemplates = data.templates || [];

                let html = '';
                if (_cachedTemplates.length > 0) {
                    _cachedTemplates.forEach(t => {
                        html += `<option value="${t.name}">${CA.escapeHtml(t.display_name || t.label || t.name)}</option>`;
                    });
                } else {
                    html = '<option value="primeiro_contato">👋 Primeiro Contato / Atualização de Cadastro</option>';
                }
                templateSelect.innerHTML = html;
                this.updateDisparoTemplatePreview();
            } catch (err) {
                console.warn('Erro ao carregar templates para Disparo Múltiplo:', err);
            }
        },

        updateDisparoTemplatePreview() {
            const templateSelect = document.getElementById('disparo-template-select');
            const previewText = document.getElementById('disparo-template-preview-text');
            if (!templateSelect || !previewText) return;

            const selectedName = templateSelect.value;
            const t = _cachedTemplates.find(item => item.name === selectedName);
            if (t && t.body) {
                previewText.innerText = `"${t.body}"`;
            } else if (selectedName === 'primeiro_contato') {
                previewText.innerText = '"Olá, {{1}}! Tudo bem? Aqui é da Janio Pontes Contabilidade. Estamos atualizando nosso WhatsApp para facilitar o atendimento e o envio de documentos. Por favor, responda com um \'OK\' para confirmarmos este número como seu canal oficial de suporte."';
            } else {
                previewText.innerText = `Template: ${selectedName}`;
            }
        },

        renderDisparoContactsList(filterText = '') {
            const container = document.getElementById('disparo-contacts-list');
            if (!container) return;

            const allContacts = CA.state.contacts || [];
            const query = (filterText || '').toLowerCase().trim();

            const filtered = allContacts.filter(c => {
                if (!query) return true;
                const nome = (c.nome || '').toLowerCase();
                const tel = (c.telefone || '').replace(/\D/g, '');
                const empresa = (c.cliente_nome || c.empresa || '').toLowerCase();
                return nome.includes(query) || tel.includes(query) || empresa.includes(query);
            });

            if (filtered.length === 0) {
                container.innerHTML = `
                    <div class="p-6 text-center text-xs text-slate-400">
                        Nenhum contato encontrado${query ? ` para a busca "${CA.escapeHtml(query)}"` : ''}.
                    </div>
                `;
                return;
            }

            let html = '';
            filtered.forEach(c => {
                const isChecked = _selectedContactIds.has(String(c.id));
                const initial = (c.nome || 'C').charAt(0).toUpperCase();
                const telFormatted = c.telefone || 'Sem telefone';
                const empresaInfo = c.cliente_nome ? ` • ${CA.escapeHtml(c.cliente_nome)}` : '';

                html += `
                    <label class="flex items-center gap-3 px-3.5 py-2 hover:bg-slate-100/70 transition cursor-pointer select-none">
                        <input type="checkbox" value="${c.id}" ${isChecked ? 'checked' : ''} onchange="CentralAtendimento.modals.toggleDisparoContact('${c.id}', this.checked)" class="w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500 cursor-pointer" />
                        <div class="w-7 h-7 rounded-full bg-gradient-to-tr from-slate-200 to-slate-300 text-slate-700 flex items-center justify-center font-bold text-xs shrink-0">
                            ${initial}
                        </div>
                        <div class="min-w-0 flex-1">
                            <div class="text-xs font-bold text-slate-800 truncate">${CA.escapeHtml(c.nome)}</div>
                            <div class="text-[10px] text-slate-500 truncate font-mono">${CA.escapeHtml(telFormatted)}${empresaInfo}</div>
                        </div>
                    </label>
                `;
            });

            container.innerHTML = html;
        },

        toggleDisparoContact(contactId, isChecked) {
            const idStr = String(contactId);
            if (isChecked) {
                _selectedContactIds.add(idStr);
            } else {
                _selectedContactIds.delete(idStr);
            }
            this.updateDisparoCounter();
        },

        selectAllDisparoContacts() {
            const allContacts = CA.state.contacts || [];
            const searchInput = document.getElementById('disparo-search-contacts');
            const query = (searchInput ? searchInput.value : '').toLowerCase().trim();

            allContacts.forEach(c => {
                if (!query) {
                    _selectedContactIds.add(String(c.id));
                } else {
                    const nome = (c.nome || '').toLowerCase();
                    const tel = (c.telefone || '').replace(/\D/g, '');
                    const empresa = (c.cliente_nome || c.empresa || '').toLowerCase();
                    if (nome.includes(query) || tel.includes(query) || empresa.includes(query)) {
                        _selectedContactIds.add(String(c.id));
                    }
                }
            });

            this.renderDisparoContactsList(query);
            this.updateDisparoCounter();
        },

        deselectAllDisparoContacts() {
            _selectedContactIds.clear();
            const searchInput = document.getElementById('disparo-search-contacts');
            const query = searchInput ? searchInput.value : '';
            this.renderDisparoContactsList(query);
            this.updateDisparoCounter();
        },

        updateDisparoCounter() {
            const count = _selectedContactIds.size;
            const badge = document.getElementById('disparo-selected-badge');
            const counter = document.getElementById('btn-disparo-counter');
            const submitBtn = document.getElementById('btn-submit-disparo');

            if (badge) badge.innerText = `${count} ${count === 1 ? 'selecionado' : 'selecionados'}`;
            if (counter) counter.innerText = count;
            if (submitBtn) {
                submitBtn.disabled = (count === 0 || _isExecutingDisparo);
            }
        },

        async handleDisparoSubmit(e) {
            if (e) e.preventDefault();
            if (_isExecutingDisparo || _selectedContactIds.size === 0) return;

            const count = _selectedContactIds.size;
            const confirmed = await showConfirm(
                `Confirma o envio do Template Meta para ${count} ${count === 1 ? 'destinatário' : 'destinatários'}? As conversas serão abertas e associadas ao departamento selecionado.`,
                'Confirmar Disparo Múltiplo'
            );

            if (!confirmed) return;

            const areaSelect = document.getElementById('disparo-area-select');
            const templateSelect = document.getElementById('disparo-template-select');
            const paramInput = document.getElementById('disparo-param-1');
            const submitBtn = document.getElementById('btn-submit-disparo');
            const progressContainer = document.getElementById('disparo-progress-container');
            const progressBar = document.getElementById('disparo-progress-bar');
            const progressCount = document.getElementById('disparo-progress-count');
            const progressStatusText = document.getElementById('disparo-progress-status-text');
            const progressLog = document.getElementById('disparo-progress-log');

            const area = areaSelect ? areaSelect.value : 'FISCAL';
            const templateName = templateSelect ? templateSelect.value : 'primeiro_contato';
            const paramValue = paramInput ? paramInput.value.trim() : '{nome}';

            // Mapeia destinatários
            const allContacts = CA.state.contacts || [];
            const destinatarios = [];
            _selectedContactIds.forEach(idStr => {
                const c = allContacts.find(item => String(item.id) === idStr);
                if (c && c.telefone) {
                    destinatarios.push({
                        contato_id: String(c.id),
                        nome: c.nome || 'Cliente',
                        telefone: c.telefone
                    });
                }
            });

            if (destinatarios.length === 0) {
                if (typeof showToast === 'function') {
                    showToast('Aviso', 'Nenhum contato com telefone válido selecionado.', 'warning');
                }
                return;
            }

            _isExecutingDisparo = true;
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin text-xs"></i> Processando Disparo...';
            }

            if (progressContainer) progressContainer.classList.remove('hidden');
            if (progressBar) progressBar.style.width = '30%';
            if (progressCount) progressCount.innerText = `0 / ${destinatarios.length}`;
            if (progressLog) progressLog.innerHTML = `<div>[${new Date().toLocaleTimeString()}] Iniciando transmissão em lote...</div>`;

            try {
                const payload = {
                    area: area,
                    template_name: templateName,
                    template_params: [paramValue],
                    destinatarios: destinatarios
                };

                const res = await CA.api.executarDisparoMultiplo(payload);

                if (progressBar) progressBar.style.width = '100%';
                if (progressCount) progressCount.innerText = `${res.sucesso || 0} / ${destinatarios.length}`;

                if (res.status === 'success') {
                    let logHtml = '';
                    (res.detalhes || []).forEach(d => {
                        const isOk = d.status === 'enviado';
                        const icon = isOk ? '✅' : '❌';
                        const colorClass = isOk ? 'text-emerald-400' : 'text-rose-400';
                        logHtml += `<div class="${colorClass}">${icon} ${CA.escapeHtml(d.nome)} (${CA.escapeHtml(d.telefone)}): ${isOk ? 'Enviado' : CA.escapeHtml(d.motivo || 'Erro')}</div>`;
                    });
                    if (progressLog) progressLog.innerHTML = logHtml;

                    if (progressStatusText) {
                        progressStatusText.innerHTML = `
                            <span class="text-emerald-400 flex items-center gap-1.5 font-bold">
                                <i class="fa-solid fa-circle-check"></i> Disparo Múltiplo Concluído! (${res.sucesso} enviados, ${res.falha} falhas)
                            </span>
                        `;
                    }

                    if (typeof showToast === 'function') {
                        showToast(
                            'Disparo Múltiplo Concluído',
                            `${res.sucesso} ${res.sucesso === 1 ? 'mensagem enviada' : 'mensagens enviadas'} com sucesso.${res.falha > 0 ? ` (${res.falha} falhas)` : ''}`,
                            res.falha > 0 ? 'warning' : 'success'
                        );
                    }

                    // Atualiza a lista de conversas da Central em background
                    if (CA.conversations && typeof CA.conversations.loadConversations === 'function') {
                        setTimeout(() => CA.conversations.loadConversations(), 1000);
                    }
                } else {
                    if (progressStatusText) {
                        progressStatusText.innerHTML = `<span class="text-rose-400 font-bold">⚠️ Falha: ${CA.escapeHtml(res.detail || 'Erro ao processar')}</span>`;
                    }
                    if (typeof showToast === 'function') {
                        showToast('Erro no Disparo', res.detail || 'Não foi possível completar o disparo.', 'error');
                    }
                }
            } catch (err) {
                console.error('Erro no disparo múltiplo:', err);
                if (progressStatusText) {
                    progressStatusText.innerHTML = `<span class="text-rose-400 font-bold">⚠️ Falha inesperada de comunicação.</span>`;
                }
                if (typeof showToast === 'function') {
                    showToast('Erro', 'Ocorreu um erro ao processar o disparo múltiplo.', 'error');
                }
            } finally {
                _isExecutingDisparo = false;
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.innerHTML = '<span>🚀</span> Disparo Finalizado';
                }
            }
        }
    });

    // Inicialização dos Event Listeners do Modal
    document.addEventListener('DOMContentLoaded', function() {
        const btnOpen = document.getElementById('btn-open-disparo-multiplo');
        const btnClose = document.getElementById('btn-close-disparo-modal');
        const btnCancel = document.getElementById('btn-cancel-disparo');
        const areaSelect = document.getElementById('disparo-area-select');
        const templateSelect = document.getElementById('disparo-template-select');
        const searchInput = document.getElementById('disparo-search-contacts');
        const btnSelectAll = document.getElementById('btn-disparo-select-all');
        const btnDeselectAll = document.getElementById('btn-disparo-deselect-all');
        const formDisparo = document.getElementById('form-disparo-multiplo');

        if (btnOpen) {
            btnOpen.addEventListener('click', () => {
                CA.modals.openDisparoMultiploModal();
            });
        }

        if (btnClose) {
            btnClose.addEventListener('click', () => {
                CA.modals.closeDisparoMultiploModal();
            });
        }

        if (btnCancel) {
            btnCancel.addEventListener('click', () => {
                CA.modals.closeDisparoMultiploModal();
            });
        }

        if (areaSelect) {
            areaSelect.addEventListener('change', () => {
                CA.modals.updateDisparoTemplates();
            });
        }

        if (templateSelect) {
            templateSelect.addEventListener('change', () => {
                CA.modals.updateDisparoTemplatePreview();
            });
        }

        if (searchInput) {
            searchInput.addEventListener('input', (e) => {
                CA.modals.renderDisparoContactsList(e.target.value);
            });
        }

        if (btnSelectAll) {
            btnSelectAll.addEventListener('click', () => {
                CA.modals.selectAllDisparoContacts();
            });
        }

        if (btnDeselectAll) {
            btnDeselectAll.addEventListener('click', () => {
                CA.modals.deselectAllDisparoContacts();
            });
        }

        if (formDisparo) {
            formDisparo.addEventListener('submit', (e) => {
                CA.modals.handleDisparoSubmit(e);
            });
        }
    });

})(window.CentralAtendimento);
