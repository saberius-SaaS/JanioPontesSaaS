let _auditoriaOfxAtual = null;

function _fmtBrl(v) {
    if (v === null || v === undefined) return "N/D";
    return Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function fecharModalAuditoriaOfx() {
    document.getElementById("modal-auditoria-ofx").classList.add("hidden");
    _auditoriaOfxAtual = null;
}

async function executarAuditoriaOfx() {
    const contaId = document.getElementById("ofx-conta").value;
    const arquivoInput = document.getElementById("ofx-arquivo");
    const arquivo = arquivoInput && arquivoInput.files ? arquivoInput.files[0] : null;

    if (!contaId) {
        showToast("Atenção", "Selecione a conta bancária primeiro.", "warning");
        return;
    }
    if (!arquivo || !arquivo.name.toLowerCase().endsWith(".ofx")) {
        showToast("Atenção", "Selecione um arquivo .OFX válido para auditar.", "warning");
        return;
    }

    const fd = new FormData();
    fd.append("conta_id", contaId);
    fd.append("arquivo", arquivo);

    let resp;
    try {
        resp = await fetch("/api/financeiro/gerencial/conciliacao/auditar-ofx", {
            method: "POST",
            body: fd,
        });
    } catch (e) {
        showToast("Erro", `Falha de rede ao auditar OFX: ${e.message || e}`, "error");
        return;
    }

    let data = null;
    try {
        const raw = await resp.text();
        data = raw ? JSON.parse(raw) : null;
    } catch (e) {
        showToast("Erro", `Resposta inválida do servidor (HTTP ${resp.status}).`, "error");
        return;
    }

    if (!resp.ok) {
        showToast("Erro", (data && data.detail) || `Falha ao auditar OFX (HTTP ${resp.status}).`, "error");
        return;
    }

    try {
        _auditoriaOfxAtual = data;
        renderizarModalAuditoriaOfx(data);
        document.getElementById("modal-auditoria-ofx").classList.remove("hidden");
    } catch (e) {
        showToast("Erro", `Erro ao exibir auditoria OFX: ${e.message || e}`, "error");
    }
}

function renderizarModalAuditoriaOfx(d) {
    const sub = document.getElementById("auditoria-ofx-subtitulo");
    sub.textContent = `${d.conta.nome} | Período: ${d.periodo.dt_inicio || "-"} a ${d.periodo.dt_fim || "-"} (Saldo ref.: ${d.periodo.dt_asof || "-"})`;

    const diff = d.saldos.diferenca;
    const diffClass = diff === null ? "text-slate-600" : (Math.abs(diff) < 0.01 ? "text-emerald-700" : "text-rose-700");

    let html = "";
    if (d.aviso_conta) {
        html += `<div class="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-800">${d.aviso_conta}</div>`;
    }

    html += `
        <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div class="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div class="text-slate-500">Saldo OFX (Extrato)</div>
                <div class="text-sm font-bold text-slate-800 mt-0.5">${_fmtBrl(d.saldos.saldo_ofx_ledger)}</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div class="text-slate-500">Saldo SaaS (na data)</div>
                <div class="text-sm font-bold text-slate-800 mt-0.5">${_fmtBrl(d.saldos.saldo_saas_na_data)}</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div class="text-slate-500">Diferença (OFX - SaaS)</div>
                <div class="text-sm font-bold ${diffClass} mt-0.5">${_fmtBrl(diff)}</div>
            </div>
            <div class="p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div class="text-slate-500">Conciliados / OFX / SaaS</div>
                <div class="text-sm font-bold text-slate-800 mt-0.5">${d.resumo.conciliados} / ${d.resumo.total_ofx} / ${d.resumo.total_saas}</div>
            </div>
        </div>
    `;

    // Faltantes no SaaS
    html += `<div><h4 class="font-semibold text-slate-800 mb-2">1. Faltantes no SaaS (${d.faltantes.length}) — Marque para importar</h4>`;
    if (d.faltantes.length === 0) {
        html += `<p class="text-slate-400">Nenhum lançamento faltante.</p>`;
    } else {
        html += `<div class="border border-slate-200 rounded-lg overflow-hidden"><table class="w-full text-left"><thead class="bg-slate-50 text-slate-600"><tr><th class="p-2 w-8"></th><th class="p-2">Data</th><th class="p-2">Tipo</th><th class="p-2">Valor</th><th class="p-2">Descrição OFX</th></tr></thead><tbody class="divide-y divide-slate-100">`;
        d.faltantes.forEach((f, idx) => {
            html += `<tr><td class="p-2"><input type="checkbox" class="aud-faltante-chk rounded border-slate-300" data-idx="${idx}" checked></td><td class="p-2">${f.data}</td><td class="p-2">${f.tipo}</td><td class="p-2 font-medium">${_fmtBrl(f.valor)}</td><td class="p-2">${f.descricao}</td></tr>`;
        });
        html += `</tbody></table></div>`;
    }
    html += `</div>`;

    // Excedentes no SaaS
    html += `<div><h4 class="font-semibold text-slate-800 mb-2">2. Excedentes no SaaS (${d.excedentes.length}) — Marque para excluir ou edite</h4>`;
    if (d.excedentes.length === 0) {
        html += `<p class="text-slate-400">Nenhum lançamento excedente no período.</p>`;
    } else {
        html += `<div class="border border-slate-200 rounded-lg overflow-hidden"><table class="w-full text-left"><thead class="bg-slate-50 text-slate-600"><tr><th class="p-2 w-8">Excl.</th><th class="p-2">Data</th><th class="p-2">Tipo</th><th class="p-2">Valor</th><th class="p-2">Descrição SaaS</th></tr></thead><tbody class="divide-y divide-slate-100">`;
        d.excedentes.forEach((e) => {
            html += `<tr>
                <td class="p-2"><input type="checkbox" class="aud-excluir-chk rounded border-slate-300" value="${e.id}"></td>
                <td class="p-2"><input type="date" class="aud-edit-data px-1.5 py-0.5 border border-slate-200 rounded" data-id="${e.id}" value="${e.data_competencia}"></td>
                <td class="p-2">${e.tipo}</td>
                <td class="p-2"><input type="number" step="0.01" class="aud-edit-valor w-24 px-1.5 py-0.5 border border-slate-200 rounded" data-id="${e.id}" value="${e.valor}"></td>
                <td class="p-2"><input type="text" class="aud-edit-desc w-full px-1.5 py-0.5 border border-slate-200 rounded" data-id="${e.id}" value="${(e.descricao || "").replace(/"/g, "&quot;")}"></td>
            </tr>`;
        });
        html += `</tbody></table></div>`;
    }
    html += `</div>`;

    // Divergentes
    if (d.divergentes.length > 0) {
        html += `<div><h4 class="font-semibold text-slate-800 mb-2">3. Divergências de Data (${d.divergentes.length}) — Marque para alinhar data do SaaS com o OFX</h4>`;
        html += `<div class="border border-slate-200 rounded-lg overflow-hidden"><table class="w-full text-left"><thead class="bg-slate-50 text-slate-600"><tr><th class="p-2 w-8"></th><th class="p-2">Motivo</th><th class="p-2">Data OFX</th><th class="p-2">Data SaaS</th><th class="p-2">Valor</th><th class="p-2">Descrição</th></tr></thead><tbody class="divide-y divide-slate-100">`;
        d.divergentes.forEach((dv, idx) => {
            html += `<tr><td class="p-2"><input type="checkbox" class="aud-div-chk rounded border-slate-300" data-idx="${idx}" checked></td><td class="p-2 text-amber-700">${dv.motivo}</td><td class="p-2">${dv.ofx.data}</td><td class="p-2">${dv.saas.data_competencia}</td><td class="p-2">${_fmtBrl(dv.ofx.valor)}</td><td class="p-2">${dv.saas.descricao}</td></tr>`;
        });
        html += `</tbody></table></div></div>`;
    }

    document.getElementById("auditoria-ofx-conteudo").innerHTML = html;
}

async function aplicarAuditoriaOfx() {
    if (!_auditoriaOfxAtual) return;
    const confirmar = await showConfirm("Deseja aplicar os ajustes selecionados na conta bancária?", "Confirmar Reconciliação OFX");
    if (!confirmar) return;

    const importar_faltantes = [];
    document.querySelectorAll(".aud-faltante-chk:checked").forEach((chk) => {
        const idx = Number(chk.dataset.idx);
        importar_faltantes.push(_auditoriaOfxAtual.faltantes[idx]);
    });

    const excluir_ids = [];
    document.querySelectorAll(".aud-excluir-chk:checked").forEach((chk) => {
        excluir_ids.push(chk.value);
    });

    const editar_itens = [];
    (_auditoriaOfxAtual.excedentes || []).forEach((orig) => {
        if (excluir_ids.includes(orig.id)) return;
        const dtEl = document.querySelector(`.aud-edit-data[data-id="${orig.id}"]`);
        const valEl = document.querySelector(`.aud-edit-valor[data-id="${orig.id}"]`);
        const descEl = document.querySelector(`.aud-edit-desc[data-id="${orig.id}"]`);
        if (!dtEl || !valEl || !descEl) return;
        const novoDt = dtEl.value;
        const novoVal = Number(valEl.value);
        const novaDesc = descEl.value;
        if (novoDt !== orig.data_competencia || Math.abs(novoVal - orig.valor) > 0.001 || novaDesc !== orig.descricao) {
            editar_itens.push({ id: orig.id, data_competencia: novoDt, valor: novoVal, descricao: novaDesc });
        }
    });

    document.querySelectorAll(".aud-div-chk:checked").forEach((chk) => {
        const dv = _auditoriaOfxAtual.divergentes[Number(chk.dataset.idx)];
        editar_itens.push({ id: dv.saas.id, data_competencia: dv.ofx.data });
    });

    let ajuste_saldo = null;
    if (document.getElementById("auditoria-ofx-ajustar-saldo").checked && _auditoriaOfxAtual.saldos.diferenca) {
        ajuste_saldo = {
            valor_diferenca: _auditoriaOfxAtual.saldos.diferenca,
            data: _auditoriaOfxAtual.periodo.dt_asof || _auditoriaOfxAtual.periodo.dt_fim,
            descricao: "Ajuste de conciliação OFX",
        };
    }

    try {
        const resp = await fetch("/api/financeiro/gerencial/conciliacao/auditar-ofx/aplicar", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                conta_id: _auditoriaOfxAtual.conta.id,
                importar_faltantes,
                excluir_ids,
                editar_itens,
                ajuste_saldo,
            }),
        });
        const res = await resp.json();
        if (!resp.ok) {
            showToast("Erro", res.detail || "Falha ao aplicar ajustes.", "error");
            return;
        }
        showToast("Sucesso", `Importados: ${res.importados} | Excluídos: ${res.excluidos} | Editados: ${res.editados}`, "success");
        fecharModalAuditoriaOfx();
        if (typeof carregarContas === "function") carregarContas();
        if (typeof carregarMovimentacoes === "function") carregarMovimentacoes();
    } catch (e) {
        showToast("Erro", "Erro de comunicação ao aplicar ajustes.", "error");
    }
}
