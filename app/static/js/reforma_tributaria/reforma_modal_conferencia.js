/**
 * Funções de controle e validação do Modal de Conferência Prévia dos relatórios extraídos.
 */

function abrirModalConferencia(proposta = null) {
  try {
    const modal = document.getElementById('modal-conferencia-previa');
    if (!modal) return;

    if (modal.parentElement !== document.body) {
      document.body.appendChild(modal);
    }

    const clienteSelect = document.getElementById('select-cliente');
    const clienteId = (clienteSelect && clienteSelect.value) ? clienteSelect.value : (window.clienteAtualSelecionado ? window.clienteAtualSelecionado.cliente?.id : null);

    if (!clienteId) {
      if (typeof showToast === 'function') {
        showToast('Atenção', 'Selecione primeiro uma empresa da carteira para conferir os dados.', 'warning');
      }
      return;
    }

    if (proposta) {
      ultimaPropostaExtracao = proposta;
    } else if (!ultimaPropostaExtracao && clienteAtualSelecionado && clienteAtualSelecionado.dossie) {
      const d = clienteAtualSelecionado.dossie;
      const isFabril = (d.faturamento_produtos > 0 || (clienteAtualSelecionado.cliente && clienteAtualSelecionado.cliente.setor_sugerido === 'INDUSTRIA')) && (!d.faturamento_servicos || d.faturamento_servicos === 0);
      const aliqConsumo = d.aliquota_efetiva_consumo_atual || (isFabril ? (d.aliquota_icms_media_atual || 9.87) : (d.aliquota_iss_atual || 5));
      ultimaPropostaExtracao = {
        dados_consolidados: {
          faturamento_anual_total: d.faturamento_anual_total || 0,
          faturamento_servicos: d.faturamento_servicos || 0,
          faturamento_produtos: d.faturamento_produtos || 0,
          despesas_folha_salarios: d.despesas_folha_salarios || 0,
          compras_insumos_com_credito: d.compras_insumos_com_credito || 0,
          percentual_b2b: d.percentual_b2b || 50,
          percentual_compras_simples: d.percentual_compras_simples || 30,
          aliquota_iss_atual: isFabril ? 0.0 : (d.aliquota_iss_atual || 5),
          aliquota_icms_media_atual: d.aliquota_icms_media_atual || 18,
          aliquota_efetiva_consumo_atual: aliqConsumo,
          origem_aliquota: isFabril ? 'BALANCETE_ICMS' : 'DOSSIE'
        },
        competencia_base: d.competencia_base || 'LTM - Últimos 12 Meses',
        avisos_inconsistencia: [],
        campos_pendentes: [],
        total_processados: (d.relatorios_anexados || []).length
      };
    }

    const prop = ultimaPropostaExtracao || {
      dados_consolidados: {},
      competencia_base: 'LTM - Últimos 12 Meses',
      avisos_inconsistencia: [],
      campos_pendentes: [],
      total_processados: 0
    };

    const dados = prop.dados_consolidados || {};

    const bannerAlerta = document.getElementById('banner-alerta-divergencia');
    const textoAlerta = document.getElementById('texto-alerta-divergencia');
    if (bannerAlerta && textoAlerta) {
      if (prop.avisos_inconsistencia && prop.avisos_inconsistencia.length > 0) {
        bannerAlerta.classList.remove('hidden');
        textoAlerta.textContent = prop.avisos_inconsistencia.join(' ');
      } else {
        bannerAlerta.classList.add('hidden');
      }
    }

    const elComp = document.getElementById('conf-competencia-base');
    if (elComp) elComp.value = prop.competencia_base || 'LTM - Últimos 12 Meses';

    const elStatus = document.getElementById('conf-status-coleta');
    if (elStatus) elStatus.innerHTML = `<i class="fa-solid fa-check-circle mr-1.5"></i> ${prop.total_processados || 0} relatório(s) lido(s) com sucesso`;

    const getNumVal = (id) => {
      const el = document.getElementById(id);
      return el ? (parseFloat(el.value) || 0) : 0;
    };

    const fatTotal = dados.faturamento_anual_total || getNumVal('f-receita-bruta');
    const elFat = document.getElementById('conf-fat-total');
    if (elFat) elFat.value = fatTotal ? fatTotal.toFixed(2) : '0.00';
    const elDispFat = document.getElementById('disp-ext-fat-total');
    if (elDispFat) elDispFat.textContent = fatTotal ? `R$ ${fatTotal.toLocaleString('pt-BR', {minimumFractionDigits: 2})}` : 'R$ 0,00';

    const folha = dados.despesas_folha_salarios || getNumVal('f-folha-salarios');
    const elFolha = document.getElementById('conf-folha');
    if (elFolha) elFolha.value = folha ? folha.toFixed(2) : '0.00';
    const elDispFolha = document.getElementById('disp-ext-folha');
    if (elDispFolha) elDispFolha.textContent = folha ? `R$ ${folha.toLocaleString('pt-BR', {minimumFractionDigits: 2})}` : 'R$ 0,00';

    const insumos = dados.compras_insumos_com_credito || getNumVal('f-compras-insumos');
    const elInsumos = document.getElementById('conf-insumos');
    if (elInsumos) elInsumos.value = insumos ? insumos.toFixed(2) : '0.00';
    const elDispInsumos = document.getElementById('disp-ext-insumos');
    if (elDispInsumos) elDispInsumos.textContent = insumos ? `R$ ${insumos.toLocaleString('pt-BR', {minimumFractionDigits: 2})}` : 'R$ 0,00';

    const totBalancete = dados.total_despesas_balancete || dados.despesas_operacionais || getNumVal('f-total-despesas-balancete');
    const elTotBalancete = document.getElementById('conf-total-despesas-balancete');
    if (elTotBalancete) elTotBalancete.value = totBalancete ? totBalancete.toFixed(2) : '0.00';
    const elDispTotBal = document.getElementById('disp-ext-total-balancete');
    if (elDispTotBal) elDispTotBal.textContent = totBalancete ? `R$ ${totBalancete.toLocaleString('pt-BR', {minimumFractionDigits: 2})}` : 'R$ 0,00';

    const outrasDesp = dados.outras_despesas_operacionais || (totBalancete > 0 ? Math.max(0, totBalancete - (insumos + folha)) : getNumVal('f-outras-despesas-sem-credito'));
    const elOutrasDesp = document.getElementById('conf-outras-despesas');
    if (elOutrasDesp) elOutrasDesp.value = outrasDesp ? outrasDesp.toFixed(2) : '0.00';
    const elDispOutras = document.getElementById('disp-ext-outras-despesas');
    if (elDispOutras) elDispOutras.textContent = outrasDesp ? `R$ ${outrasDesp.toLocaleString('pt-BR', {minimumFractionDigits: 2})}` : 'R$ 0,00';

    const b2b = dados.percentual_b2b !== undefined ? dados.percentual_b2b : (getNumVal('f-perc-vendas-b2b') || 50);
    const elB2b = document.getElementById('conf-b2b');
    if (elB2b) elB2b.value = b2b;
    const elDispB2b = document.getElementById('disp-ext-b2b');
    if (elDispB2b) elDispB2b.textContent = `${b2b}%`;

    const comprasSimples = (dados.percentual_compras_simples !== undefined && dados.percentual_compras_simples !== null)
      ? dados.percentual_compras_simples 
      : (!isNaN(getNumVal('f-perc-fornecedores-simples')) ? getNumVal('f-perc-fornecedores-simples') : 30);
    const elComprasSimples = document.getElementById('conf-compras-simples');
    if (elComprasSimples) elComprasSimples.value = comprasSimples;
    const elDispSimples = document.getElementById('disp-ext-simples');
    if (elDispSimples) elDispSimples.textContent = `${comprasSimples}%`;

    const comprasMei = dados.percentual_compras_mei_sem_credito !== undefined ? dados.percentual_compras_mei_sem_credito : getNumVal('f-perc-fornecedores-mei');
    const elComprasMei = document.getElementById('conf-compras-mei');
    if (elComprasMei) elComprasMei.value = comprasMei;
    const elDispMei = document.getElementById('disp-ext-mei');
    if (elDispMei) elDispMei.textContent = `${comprasMei}%`;

    const aliqAtual = dados.aliquota_efetiva_consumo_atual || dados.aliquota_das_atual || (dados.faturamento_produtos > 0 && (!dados.faturamento_servicos || dados.faturamento_servicos === 0) ? dados.aliquota_icms_media_atual : null) || dados.aliquota_iss_atual || (getNumVal('f-aliquota-atual') || 8.5);
    const elAliqAtual = document.getElementById('conf-aliq-atual');
    if (elAliqAtual) elAliqAtual.value = aliqAtual;
    const elDispAliq = document.getElementById('disp-ext-aliq');
    if (elDispAliq) elDispAliq.textContent = `${aliqAtual}%`;

    const tagAliq = document.getElementById('tag-origem-aliq');
    if (tagAliq) {
      if (dados.origem_aliquota === 'BALANCETE_ICMS' || dados.origem_aliquota === 'BALANCETE_ICMS_ISS' || (dados.icms_total_apurado || dados.iss_total_apurado)) {
        tagAliq.className = 'px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800 text-[10px] font-mono';
        tagAliq.textContent = dados.origem_aliquota === 'BALANCETE_ICMS' ? 'Balancete (ICMS)' : 'Balancete (ICMS/ISS)';
      } else if (dados.origem_aliquota === 'DOMINIO_SAIDAS_ICMS') {
        tagAliq.className = 'px-2 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800 text-[10px] font-mono';
        tagAliq.textContent = 'Saídas (ICMS)';
      } else if (dados.das_total_apurado || dados.aliquota_das_atual) {
        tagAliq.className = 'px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800 text-[10px] font-mono';
        tagAliq.textContent = 'Balancete (DAS)';
      } else {
        tagAliq.className = 'px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700 text-[10px] font-mono';
        tagAliq.textContent = 'Referência';
      }
    }

    modal.classList.remove('hidden');
  } catch (err) {
    console.error('Erro ao abrir modal de conferência prévia:', err);
    if (typeof showToast === 'function') {
      showToast('Erro', 'Não foi possível abrir o modal de conferência dos dados.', 'error');
    }
  }
}

function fecharModalConferencia() {
  const modal = document.getElementById('modal-conferencia-previa');
  if (modal) modal.classList.add('hidden');
}

async function confirmarExtracaoModal() {
  const clienteId = document.getElementById('f-cliente-id').value;
  if (!clienteId) return;

  const btn = document.getElementById('btn-confirmar-extracao');
  const textoOrig = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Consolidando Dossiê...';
  }

  const valSimplesRaw = document.getElementById('conf-compras-simples')?.value;
  const parsedSimples = parseFloat(valSimplesRaw);
  const percSimples = !isNaN(parsedSimples) ? Math.min(100, Math.max(0, parsedSimples)) : 30.0;

  const valMeiRaw = document.getElementById('conf-compras-mei')?.value;
  const parsedMei = parseFloat(valMeiRaw);
  const percMei = !isNaN(parsedMei) ? Math.min(100, Math.max(0, parsedMei)) : 0.0;

  const payload = {
    competencia_base: document.getElementById('conf-competencia-base').value,
    faturamento_anual_total: parseFloat(document.getElementById('conf-fat-total').value) || 0,
    faturamento_servicos: parseFloat(document.getElementById('conf-fat-total').value) || 0,
    faturamento_produtos: 0.0,
    percentual_b2b: parseFloat(document.getElementById('conf-b2b').value) || 50,
    percentual_b2c: Math.max(0, 100 - (parseFloat(document.getElementById('conf-b2b').value) || 50)),
    compras_insumos_com_credito: parseFloat(document.getElementById('conf-insumos').value) || 0,
    despesas_folha_salarios: parseFloat(document.getElementById('conf-folha').value) || 0,
    total_despesas_balancete: parseFloat(document.getElementById('conf-total-despesas-balancete')?.value) || 0,
    outras_despesas_operacionais: parseFloat(document.getElementById('conf-outras-despesas')?.value) || 0,
    percentual_compras_simples: percSimples,
    percentual_compras_mei_sem_credito: percMei,
    aliquota_iss_atual: parseFloat(document.getElementById('conf-aliq-atual').value) || 5,
    aliquota_icms_media_atual: 18.0
  };

  try {
    const res = await fetch(`/reforma-tributaria/cliente/${clienteId}/confirmar-extracao`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) throw new Error('Falha ao confirmar extração');
    const data = await res.json();

    document.getElementById('f-receita-bruta').value = payload.faturamento_anual_total;
    document.getElementById('f-folha-salarios').value = payload.despesas_folha_salarios;
    document.getElementById('f-compras-insumos').value = payload.compras_insumos_com_credito;
    if (document.getElementById('f-total-despesas-balancete')) {
      document.getElementById('f-total-despesas-balancete').value = payload.total_despesas_balancete;
    }
    if (document.getElementById('f-outras-despesas-sem-credito')) {
      document.getElementById('f-outras-despesas-sem-credito').value = payload.outras_despesas_operacionais;
    }
    document.getElementById('f-aliquota-atual').value = payload.aliquota_iss_atual;
    document.getElementById('f-perc-vendas-b2b').value = payload.percentual_b2b;
    document.getElementById('f-perc-vendas-b2c').value = payload.percentual_b2c;
    document.getElementById('f-perc-fornecedores-simples').value = payload.percentual_compras_simples;
    document.getElementById('f-perc-fornecedores-mei').value = payload.percentual_compras_mei_sem_credito;

    // Atualiza cache em memória para preservar o valor configurado pelo usuário ao reabrir
    if (!ultimaPropostaExtracao) {
      ultimaPropostaExtracao = { dados_consolidados: {} };
    }
    if (!ultimaPropostaExtracao.dados_consolidados) {
      ultimaPropostaExtracao.dados_consolidados = {};
    }
    ultimaPropostaExtracao.dados_consolidados.percentual_compras_simples = payload.percentual_compras_simples;
    ultimaPropostaExtracao.dados_consolidados.percentual_compras_mei_sem_credito = payload.percentual_compras_mei_sem_credito;
    ultimaPropostaExtracao.dados_consolidados.faturamento_anual_total = payload.faturamento_anual_total;
    ultimaPropostaExtracao.dados_consolidados.despesas_folha_salarios = payload.despesas_folha_salarios;
    ultimaPropostaExtracao.dados_consolidados.compras_insumos_com_credito = payload.compras_insumos_com_credito;
    ultimaPropostaExtracao.dados_consolidados.total_despesas_balancete = payload.total_despesas_balancete;
    ultimaPropostaExtracao.dados_consolidados.outras_despesas_operacionais = payload.outras_despesas_operacionais;
    ultimaPropostaExtracao.dados_consolidados.percentual_b2b = payload.percentual_b2b;
    ultimaPropostaExtracao.dados_consolidados.aliquota_iss_atual = payload.aliquota_iss_atual;

    if (window.clienteAtualSelecionado && window.clienteAtualSelecionado.dossie) {
      window.clienteAtualSelecionado.dossie.percentual_compras_simples = payload.percentual_compras_simples;
      window.clienteAtualSelecionado.dossie.percentual_compras_mei_sem_credito = payload.percentual_compras_mei_sem_credito;
      window.clienteAtualSelecionado.dossie.faturamento_anual_total = payload.faturamento_anual_total;
      window.clienteAtualSelecionado.dossie.despesas_folha_salarios = payload.despesas_folha_salarios;
      window.clienteAtualSelecionado.dossie.compras_insumos_com_credito = payload.compras_insumos_com_credito;
      window.clienteAtualSelecionado.dossie.total_despesas_balancete = payload.total_despesas_balancete;
      window.clienteAtualSelecionado.dossie.outras_despesas_operacionais = payload.outras_despesas_operacionais;
      window.clienteAtualSelecionado.dossie.percentual_b2b = payload.percentual_b2b;
      window.clienteAtualSelecionado.dossie.aliquota_iss_atual = payload.aliquota_iss_atual;
    }

    if (typeof recalcularComposicaoCreditos === 'function') {
      recalcularComposicaoCreditos('simples');
    }
    if (typeof recalcularOutrosCustosReforma === 'function') {
      recalcularOutrosCustosReforma();
    }
    if (typeof sincronizarMiniResumoSimplificado === 'function') {
      sincronizarMiniResumoSimplificado();
    }

    fecharModalConferencia();
    if (typeof showToast === 'function') {
      showToast('Dossiê Atualizado', 'Dados validados com sucesso e aplicados no formulário de apuração.', 'success');
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = textoOrig;
    }
  }
}

function recalcularConferenciaOutrosCustos() {
  const elTotal = document.getElementById('conf-total-despesas-balancete');
  const elInsumos = document.getElementById('conf-insumos');
  const elFolha = document.getElementById('conf-folha');
  const elOutras = document.getElementById('conf-outras-despesas');

  if (!elOutras) return;

  const total = parseFloat(elTotal?.value) || 0;
  const insumos = parseFloat(elInsumos?.value) || 0;
  const folha = parseFloat(elFolha?.value) || 0;

  if (total > 0) {
    const novasOutras = Math.max(0, total - (insumos + folha));
    elOutras.value = novasOutras.toFixed(2);
  }
}

function onConferenciaOutrasDespesasManual() {
  const elTotal = document.getElementById('conf-total-despesas-balancete');
  const elInsumos = document.getElementById('conf-insumos');
  const elFolha = document.getElementById('conf-folha');
  const elOutras = document.getElementById('conf-outras-despesas');

  if (!elTotal) return;

  const outras = parseFloat(elOutras?.value) || 0;
  const insumos = parseFloat(elInsumos?.value) || 0;
  const folha = parseFloat(elFolha?.value) || 0;

  elTotal.value = (insumos + folha + outras).toFixed(2);
}
