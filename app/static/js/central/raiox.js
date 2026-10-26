/**
 * Central de Atendimento — Módulo de Ficha Cadastral e Raio-X do Cliente (raiox.js)
 */

window.CentralAtendimento = window.CentralAtendimento || {};

(function(CA) {
    'use strict';

    CA.raiox = {
        async loadClientRaioX(phone) {
            try {
                const data = await CA.api.fetchClientRaioX(phone);
                this.renderClientRaioX(data, phone);
            } catch (err) {
                console.error('Erro ao carregar Raio-X:', err);
            }
        },

        renderClientRaioX(data, currentPhone) {
            const raioxContainer = document.getElementById('client-raiox-container');
            const raioxBackdrop = document.getElementById('mobile-raiox-backdrop');
            if (!raioxContainer) return;

            const mobileHeaderHtml = `
                <div class="lg:hidden flex items-center justify-between pb-2 mb-2 border-b border-amber-200/50">
                    <span class="text-xs font-bold text-amber-900 flex items-center gap-1.5">
                        <span>📋</span> Ficha / Raio-X do Cliente
                    </span>
                    <button id="btn-close-raiox-mobile" type="button" class="text-slate-400 hover:text-slate-700 p-1 font-bold text-lg">&times;</button>
                </div>
            `;

            if (!data || data.status === 'not_found' || (!data.cliente && !data.contato)) {
                const availableClients = data.clientes_disponiveis || [];
                let clientOptionsHtml = '<option value="">-- Vincular a Cliente Cadastrado --</option>';
                availableClients.forEach(cl => {
                    clientOptionsHtml += `<option value="${cl.id}">${CA.escapeHtml(cl.nome)}</option>`;
                });

                raioxContainer.innerHTML = `
                    ${mobileHeaderHtml}
                    <div class="space-y-4 text-xs">
                        <div class="raiox-card rounded-2xl p-4 text-center shadow-xs">
                            <div class="w-10 h-10 rounded-2xl bg-gradient-to-br from-amber-100 to-amber-50 border border-amber-200/50 text-amber-500 flex items-center justify-center mx-auto mb-2 text-lg font-bold">⚠️</div>
                            <h4 class="font-bold text-amber-900 text-xs">Contato Não Cadastrado</h4>
                            <p class="text-[11px] text-amber-700/70 mt-1 font-mono">${currentPhone || '--'}</p>
                        </div>

                        <div class="raiox-card p-3.5 rounded-xl space-y-3">
                            <span class="text-[10px] font-bold text-amber-600/70 uppercase block tracking-wider">Ações Rápidas de Cadastro:</span>
                            <button id="btn-quick-create-contact" class="w-full py-2 bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-600 hover:to-amber-700 text-white font-bold text-xs rounded-xl shadow-xs transition flex items-center justify-center gap-1.5">
                                <span>➕ Cadastrar Novo Contato</span>
                            </button>
                        </div>
                    </div>
                `;

                const btnClose = document.getElementById('btn-close-raiox-mobile');
                if (btnClose) {
                    btnClose.addEventListener('click', () => {
                        raioxContainer.classList.add('hidden');
                        raioxContainer.classList.remove('flex');
                        if (raioxBackdrop) raioxBackdrop.classList.add('hidden');
                    });
                }

                const btnQuickCreate = document.getElementById('btn-quick-create-contact');
                if (btnQuickCreate) {
                    btnQuickCreate.addEventListener('click', () => {
                        const clientName = CA.state.activeConversation ? CA.state.activeConversation.client_name : '';
                        if (CA.modals) {
                            CA.modals.openContactsModal({
                                nome: clientName,
                                telefone: currentPhone
                            });
                        }
                    });
                }
                return;
            }

            const ct = data.contato;
            const c = data.cliente;

            // Sincronização reativa do nome do cliente no cabeçalho ativo e na lista lateral
            try {
                let resolvedDisplayName = '';
                if (ct && ct.nome) {
                    const empresa = (c && (c.nome_fantasia || c.razao_social)) ? (c.nome_fantasia || c.razao_social) : '';
                    resolvedDisplayName = empresa ? `${ct.nome} (${empresa})` : ct.nome;
                } else if (c && (c.razao_social || c.nome_fantasia)) {
                    resolvedDisplayName = (c.nome_fantasia && c.nome_fantasia !== c.razao_social) ? `${c.razao_social} (${c.nome_fantasia})` : (c.nome_fantasia || c.razao_social);
                }

                if (resolvedDisplayName) {
                    const nameEl = document.getElementById('active-client-name');
                    const avatarEl = document.getElementById('active-client-avatar');
                    if (nameEl) {
                        const curName = (nameEl.innerText || '').trim();
                        if (!curName || curName === 'Cliente WhatsApp' || curName === 'Contato Chatwoot' || curName.startsWith('+') || curName === '--') {
                            nameEl.innerText = resolvedDisplayName;
                            if (avatarEl) avatarEl.innerText = resolvedDisplayName.charAt(0).toUpperCase();
                        }
                    }

                    if (CA.state && CA.state.activeConversation) {
                        CA.state.activeConversation.client_name = resolvedDisplayName;
                        const activeCard = document.querySelector(`.conv-card[data-id="${CA.state.activeConversation.id}"][data-acc="${CA.state.activeConversation.account_id}"] .conv-title`);
                        if (activeCard) {
                            const curCardTitle = (activeCard.innerText || '').trim();
                            if (!curCardTitle || curCardTitle === 'Cliente WhatsApp' || curCardTitle === 'Contato Chatwoot' || curCardTitle.startsWith('+')) {
                                activeCard.innerText = resolvedDisplayName;
                            }
                        }
                    }
                }
            } catch (err) {
                console.warn('[RAIOX] Falha na atualização reativa do cabeçalho:', err);
            }

            let html = `${mobileHeaderHtml}<div class="space-y-4 text-xs">`;

            if (ct) {
                const tipoBadges = {
                    'CLIENTE_VINCULADO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-emerald-100 text-emerald-800 border border-emerald-200">👤 Cliente</span>',
                    'FORNECEDOR': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-indigo-100 text-indigo-800 border border-indigo-200">🏭 Fornecedor</span>',
                    'PARCEIRO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-sky-100 text-sky-800 border border-sky-200">🤝 Parceiro</span>',
                    'ORGAO_PUBLICO': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-amber-100 text-amber-800 border border-amber-200">🏛️ Órgão Público</span>',
                    'PROSPECT': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-purple-100 text-purple-800 border border-purple-200">🎯 Prospect</span>',
                    'OUTROS': '<span class="px-2 py-0.5 text-[9px] font-extrabold rounded-md bg-slate-100 text-slate-700 border border-slate-200">📌 Outros</span>'
                };

                html += `
                    <div class="raiox-card rounded-2xl p-3.5 space-y-2">
                        <div class="flex items-center justify-between border-b border-amber-200/30 pb-2">
                            <div class="flex items-center space-x-2">
                                <div class="w-8 h-8 rounded-xl bg-gradient-to-br from-amber-400 to-amber-500 text-white font-bold text-xs flex items-center justify-center shrink-0 shadow-xs">
                                    ${(ct.nome || 'C').charAt(0).toUpperCase()}
                                </div>
                                <div>
                                    <h4 class="font-bold text-slate-800 text-xs leading-tight">${CA.escapeHtml(ct.nome)}</h4>
                                    <span class="text-[10px] text-amber-600 font-semibold block">${CA.escapeHtml(ct.cargo_funcao)}</span>
                                </div>
                            </div>
                            <button id="btn-edit-current-contact" data-ct-id="${ct.id}" class="text-amber-400 hover:text-amber-600 p-1 transition" title="Editar Contato">✏️</button>
                        </div>
                        <div class="flex items-center justify-between pt-0.5">
                            <span class="text-[10px] text-slate-500 font-mono">${CA.escapeHtml(ct.telefone)}</span>
                            ${tipoBadges[ct.tipo] || tipoBadges['OUTROS']}
                        </div>
                    </div>
                `;
            }

            if (c) {
                html += `
                    <div class="text-center pb-3 border-b border-slate-200">
                        <div class="w-12 h-12 rounded-2xl bg-gradient-to-tr from-amber-400 to-amber-500 text-white font-bold text-base flex items-center justify-center mx-auto mb-2 shadow-md">
                            ${(c.razao_social || 'C').charAt(0).toUpperCase()}
                        </div>
                        <h3 class="font-bold text-slate-800 leading-tight">${CA.escapeHtml(c.razao_social)}</h3>
                        <p class="text-[11px] text-slate-500 mt-0.5 font-medium">${CA.escapeHtml(c.nome_fantasia)}</p>
                        <span class="inline-block mt-2 px-2.5 py-0.5 text-[10px] font-extrabold rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200">
                            ${c.status}
                        </span>
                    </div>

                    <div class="space-y-2.5 raiox-card p-3 rounded-xl">
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">CNPJ / CPF</span>
                            <span class="text-slate-800 font-mono font-bold">${c.cnpj}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">Responsável</span>
                            <span class="text-slate-700 font-medium">${CA.escapeHtml(c.responsavel)}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">E-mail</span>
                            <span class="text-slate-700 truncate block font-medium">${CA.escapeHtml(c.email)}</span>
                        </div>
                        <div>
                            <span class="text-[10px] font-bold text-slate-400 uppercase block">Regime Tributário</span>
                            <span class="px-2 py-0.5 text-[10px] rounded bg-amber-50 text-amber-700 border border-amber-200 inline-block font-semibold mt-0.5">
                                ${c.regime}
                            </span>
                        </div>
                    </div>

                    <div class="pt-2 border-t border-slate-200">
                        <span class="text-[10px] font-bold text-slate-500 uppercase block mb-2">Equipes Responsáveis:</span>
                        <div class="grid grid-cols-2 gap-1.5 text-[11px]">
                            <div class="bg-teal-50/70 p-2 rounded-lg border border-teal-200/80">
                                <span class="text-[9px] text-teal-700 font-bold block">Fiscal</span>
                                <span class="text-slate-800 font-bold">${c.setor_fiscal}</span>
                            </div>
                            <div class="bg-indigo-50/70 p-2 rounded-lg border border-indigo-200/80">
                                <span class="text-[9px] text-indigo-700 font-bold block">Pessoal</span>
                                <span class="text-slate-800 font-bold">${c.setor_pessoal}</span>
                            </div>
                            <div class="bg-emerald-50/70 p-2 rounded-lg border border-emerald-200/80">
                                <span class="text-[9px] text-emerald-700 font-bold block">Contábil</span>
                                <span class="text-slate-800 font-bold">${c.setor_contabil}</span>
                            </div>
                            <div class="bg-amber-50/70 p-2 rounded-lg border border-amber-200/80">
                                <span class="text-[9px] text-amber-700 font-bold block">Societário</span>
                                <span class="text-slate-800 font-bold">${c.setor_societario}</span>
                            </div>
                        </div>
                    </div>

                    <div class="pt-2 border-t border-slate-200 space-y-2">
                        <a href="/clientes?id=${c.id}" target="_blank" class="w-full py-2 bg-gradient-to-r from-amber-50 to-amber-100 hover:from-amber-100 hover:to-amber-200 text-amber-800 text-xs font-bold rounded-xl border border-amber-200/60 transition flex items-center justify-center gap-1 shadow-2xs">
                            <span>🔗 Abrir Ficha no SaaS</span>
                        </a>
                    </div>
                `;
            }

            html += '</div>';
            raioxContainer.innerHTML = html;

            const btnCloseMobile = document.getElementById('btn-close-raiox-mobile');
            if (btnCloseMobile) {
                btnCloseMobile.addEventListener('click', () => {
                    raioxContainer.classList.add('hidden');
                    raioxContainer.classList.remove('flex');
                    if (raioxBackdrop) raioxBackdrop.classList.add('hidden');
                });
            }

            const btnEditCurrentCt = document.getElementById('btn-edit-current-contact');
            if (btnEditCurrentCt && ct && CA.modals) {
                btnEditCurrentCt.addEventListener('click', () => {
                    CA.modals.openContactsModal(ct);
                });
            }
        }
    };

})(window.CentralAtendimento);
