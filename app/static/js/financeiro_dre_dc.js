/* Modal de Lançamento Manual Débito / Crédito (DRE Gerencial) */

function abrirModalDreLancamentoDC() {
    const modal = document.getElementById('modal-dre-lancamento-dc');
    if (!modal) return;

    const selDebito = document.getElementById('dre-dc-debito');
    const selCredito = document.getElementById('dre-dc-credito');
    const selBanco = document.getElementById('dre-dc-banco');
    const origPlano = document.getElementById('mov-plano') || document.getElementById('cons-plano');
    const origBanco = document.getElementById('mov-conta') || document.getElementById('fc-conta');

    if (origPlano && selDebito && selCredito) {
        const optsPlano = Array.from(origPlano.options)
            .filter(o => o.value)
            .map(o => `<option value="${o.value}">${o.text}</option>`)
            .join('');
        const placeholder = '<option value="">Selecione a conta...</option>';
        selDebito.innerHTML = placeholder + optsPlano;
        selCredito.innerHTML = placeholder + optsPlano;
    }

    if (origBanco && selBanco) {
        const optsBanco = Array.from(origBanco.options)
            .filter(o => o.value)
            .map(o => `<option value="${o.value}">${o.text}</option>`)
            .join('');
        selBanco.innerHTML = optsBanco || '<option value="">Nenhuma conta bancária</option>';
    }

    const dataEl = document.getElementById('dre-dc-data');
    if (dataEl && !dataEl.value) {
        dataEl.value = new Date().toISOString().slice(0, 10);
    }

    document.getElementById('dre-dc-valor').value = '';
    document.getElementById('dre-dc-desc').value = '';
    modal.classList.remove('hidden');
}

function fecharModalDreLancamentoDC() {
    document.getElementById('modal-dre-lancamento-dc')?.classList.add('hidden');
}

async function salvarDreLancamentoDC(e) {
    e.preventDefault();
    const debitoId = document.getElementById('dre-dc-debito').value;
    const creditoId = document.getElementById('dre-dc-credito').value;
    const bancoId = document.getElementById('dre-dc-banco').value;
    const valor = parseFloat(document.getElementById('dre-dc-valor').value);
    const data = document.getElementById('dre-dc-data').value;
    const descricao = document.getElementById('dre-dc-desc').value.trim();

    if (!debitoId || !creditoId) {
        showToast('Atenção', 'Selecione a conta de débito e a conta de crédito.', 'warning');
        return;
    }
    if (debitoId === creditoId) {
        showToast('Atenção', 'A conta de débito e a conta de crédito devem ser diferentes.', 'warning');
        return;
    }
    if (!valor || valor <= 0) {
        showToast('Atenção', 'Informe um valor maior que zero.', 'warning');
        return;
    }

    const btn = document.getElementById('dre-dc-btn-salvar');
    if (btn) btn.disabled = true;

    try {
        const resp = await fetch('/api/financeiro/gerencial/relatorios/dre-lancamento-dc', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                conta_bancaria_id: bancoId,
                conta_debito_id: debitoId,
                conta_credito_id: creditoId,
                valor,
                data,
                descricao,
            }),
        });
        const body = await resp.json().catch(() => ({}));
        if (!resp.ok) {
            showToast('Erro', body.detail || 'Não foi possível registrar o lançamento.', 'error');
            return;
        }
        showToast('Sucesso', 'Lançamento Débito/Crédito registrado com sucesso.', 'success');
        fecharModalDreLancamentoDC();

        const visao = document.getElementById('dre-visao')?.value;
        if (visao === 'comparativa' && typeof consultarDreComparativa === 'function') {
            consultarDreComparativa();
        } else if (typeof consultarDreDetalhada === 'function' && document.getElementById('dre-inicio')?.value) {
            consultarDreDetalhada();
        }
    } catch (err) {
        showToast('Erro', 'Falha de comunicação ao registrar o lançamento.', 'error');
    } finally {
        if (btn) btn.disabled = false;
    }
}
