/**
 * Funções de simulação, cálculo de composição de créditos e mini-resumos.
 */

function sincronizarMiniResumoSimplificado() {
  const fatVal = parseFloat(document.getElementById('f-receita-bruta')?.value) || 0;
  const insVal = parseFloat(document.getElementById('f-compras-insumos')?.value) || 0;
  const folhaVal = parseFloat(document.getElementById('f-folha-salarios')?.value) || 0;
  const b2bVal = parseFloat(document.getElementById('f-perc-vendas-b2b')?.value) || 0;

  const simpFat = document.getElementById('simp-fat-total');
  const simpIns = document.getElementById('simp-insumos');
  const simpFolha = document.getElementById('simp-folha');
  const simpB2b = document.getElementById('simp-b2b');
  const badgePronto = document.getElementById('badge-simplificado-pronto');

  if (simpFat) simpFat.textContent = formatarBRL(fatVal);
  if (simpIns) simpIns.textContent = formatarBRL(insVal);
  if (simpFolha) simpFolha.textContent = formatarBRL(folhaVal);
  if (simpB2b) simpB2b.textContent = formatarPercentual(b2bVal);

  if (badgePronto) {
    if (fatVal > 0) {
      badgePronto.className = 'text-xs px-2.5 py-1 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold self-start sm:self-auto';
      badgePronto.innerHTML = '<i class="fa-solid fa-circle-check text-emerald-400 mr-1"></i> Dados prontos para parecer';
    } else {
      badgePronto.className = 'text-xs px-2.5 py-1 rounded-full bg-slate-800 text-slate-400 border border-slate-700 font-semibold self-start sm:self-auto';
      badgePronto.innerHTML = '<i class="fa-solid fa-clock mr-1"></i> Aguardando relatórios';
    }
  }
}

async function gerarParecerModoSimplificado() {
  const fatVal = parseFloat(document.getElementById('f-receita-bruta')?.value) || 0;
  if (fatVal <= 0) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Anexe os relatórios obrigatórios da empresa para apurar os dados fiscais antes de gerar o parecer.', 'warning');
    }
    return;
  }

  // Executa o cálculo determinístico oficial
  await executarSimulacao();

  // Rola suavemente até os resultados e botão de download do PDF
  const secaoResultados = document.getElementById('secao-resultados');
  if (secaoResultados) {
    secaoResultados.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

// Recalcular e Balancear Composição de Custos e Fornecedores (Total: 100%)
function recalcularComposicaoCreditos(origem) {
  const folhaInput = document.getElementById('f-perc-folha-custo');
  const simplesInput = document.getElementById('f-perc-fornecedores-simples');
  const meiInput = document.getElementById('f-perc-fornecedores-mei');
  const integralInput = document.getElementById('f-perc-credito-integral');

  if (!folhaInput || !simplesInput || !meiInput || !integralInput) return;

  const folhaVal = parseFloat(document.getElementById('f-folha-salarios')?.value) || 0;
  const insumosVal = parseFloat(document.getElementById('f-compras-insumos')?.value) || 0;
  const custoTotal = folhaVal + insumosVal;

  // 1. Proporção da Folha sobre o Custo Operacional Total (informativo para análise de risco)
  if (custoTotal > 0) {
    const folhaCalculada = Math.round((folhaVal / custoTotal) * 1000) / 10;
    folhaInput.value = folhaCalculada;
  } else {
    folhaInput.value = 0;
  }

  let folhaPct = parseFloat(folhaInput.value) || 0;
  let simplesPct = parseFloat(simplesInput.value) || 0;
  let meiPct = parseFloat(meiInput.value) || 0;

  if (folhaPct > 100) { folhaPct = 100; folhaInput.value = 100; }
  if (folhaPct < 0) { folhaPct = 0; folhaInput.value = 0; }
  if (simplesPct < 0) { simplesPct = 0; simplesInput.value = 0; }
  if (meiPct < 0) { meiPct = 0; meiInput.value = 0; }

  // 2. Mix de Insumos: Simples + MEI <= 100% das aquisições com crédito
  if (simplesPct + meiPct > 100) {
    const excesso = (simplesPct + meiPct) - 100;
    if (origem === 'simples') {
      meiPct = Math.max(0, Math.round((meiPct - excesso) * 10) / 10);
      meiInput.value = meiPct;
    } else {
      simplesPct = Math.max(0, Math.round((simplesPct - excesso) * 10) / 10);
      simplesInput.value = simplesPct;
    }
  }

  // 3. Complemento automático para fechar exatamente 100% dos insumos (Regime Normal / Crédito Pleno)
  const integralPct = Math.max(0, Math.round((100 - simplesPct - meiPct) * 10) / 10);
  integralInput.value = integralPct;

  // Atualiza a barra segmentada visualmente
  const barFolha = document.getElementById('bar-folha');
  const barMei = document.getElementById('bar-mei');
  const barSimples = document.getElementById('bar-simples');
  const barIntegral = document.getElementById('bar-integral');
  const badgeTotal = document.getElementById('badge-total-creditos');

  if (barFolha) barFolha.style.width = `${Math.min(100, folhaPct)}%`;
  if (barMei) barMei.style.width = `${meiPct}%`;
  if (barSimples) barSimples.style.width = `${simplesPct}%`;
  if (barIntegral) barIntegral.style.width = `${integralPct}%`;

  const totalInsumos = Math.round((meiPct + simplesPct + integralPct) * 10) / 10;
  if (badgeTotal) {
    badgeTotal.textContent = `Mix Insumos: ${totalInsumos.toFixed(0)}%`;
    badgeTotal.className = 'text-xs px-2.5 py-0.5 rounded-full font-bold font-mono bg-emerald-950 text-emerald-300 border border-emerald-700';
  }
}

// Recalcular dinamicamente outras despesas operacionais sem crédito (Total Balancete - Insumos - Folha)
function recalcularOutrosCustosReforma() {
  const totBalanceteEl = document.getElementById('f-total-despesas-balancete');
  const insumosEl = document.getElementById('f-compras-insumos');
  const folhaEl = document.getElementById('f-folha-salarios');
  const outrasEl = document.getElementById('f-outras-despesas-sem-credito');

  if (!totBalanceteEl || !insumosEl || !folhaEl || !outrasEl) return;

  const totBalancete = parseFloat(totBalanceteEl.value) || 0;
  const insumos = parseFloat(insumosEl.value) || 0;
  const folha = parseFloat(folhaEl.value) || 0;

  if (totBalancete > 0) {
    const diff = Math.max(0, Math.round((totBalancete - insumos - folha) * 100) / 100);
    outrasEl.value = diff.toFixed(2);
  }
}

function onOutrasDespesasManualChange() {
  const totBalanceteEl = document.getElementById('f-total-despesas-balancete');
  const insumosEl = document.getElementById('f-compras-insumos');
  const folhaEl = document.getElementById('f-folha-salarios');
  const outrasEl = document.getElementById('f-outras-despesas-sem-credito');

  if (!totBalanceteEl || !insumosEl || !folhaEl || !outrasEl) return;

  const insumos = parseFloat(insumosEl.value) || 0;
  const folha = parseFloat(folhaEl.value) || 0;
  const outras = parseFloat(outrasEl.value) || 0;
  const totBalancete = parseFloat(totBalanceteEl.value) || 0;

  if (totBalancete <= 0 && outras > 0) {
    totBalanceteEl.value = (insumos + folha + outras).toFixed(2);
  }
}

// Conectar listeners de eventos para recálculo automático em tempo real
function inicializarListenersSimulacao() {
  document.getElementById('f-receita-bruta')?.addEventListener('input', () => sincronizarMiniResumoSimplificado());
  document.getElementById('f-folha-salarios')?.addEventListener('input', () => {
    recalcularComposicaoCreditos('valores_reais');
    recalcularOutrosCustosReforma();
    sincronizarMiniResumoSimplificado();
  });
  document.getElementById('f-compras-insumos')?.addEventListener('input', () => {
    recalcularComposicaoCreditos('valores_reais');
    recalcularOutrosCustosReforma();
    sincronizarMiniResumoSimplificado();
  });
  document.getElementById('f-total-despesas-balancete')?.addEventListener('input', () => {
    recalcularOutrosCustosReforma();
  });
  document.getElementById('f-outras-despesas-sem-credito')?.addEventListener('input', () => {
    onOutrasDespesasManualChange();
  });
  document.getElementById('f-perc-folha-custo')?.addEventListener('input', () => recalcularComposicaoCreditos('folha'));
  document.getElementById('f-perc-fornecedores-simples')?.addEventListener('input', () => recalcularComposicaoCreditos('simples'));
  document.getElementById('f-perc-fornecedores-mei')?.addEventListener('input', () => recalcularComposicaoCreditos('mei'));

  // Atualizar percentual B2C automaticamente
  document.getElementById('f-perc-vendas-b2b')?.addEventListener('input', function(e) {
    let b2b = parseFloat(e.target.value) || 0;
    if (b2b > 100) { b2b = 100; e.target.value = 100; }
    if (b2b < 0) { b2b = 0; e.target.value = 0; }
    const b2c = Math.round((100 - b2b) * 100) / 100;
    document.getElementById('f-perc-vendas-b2c').value = b2c;
    sincronizarMiniResumoSimplificado();
  });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', inicializarListenersSimulacao);
} else {
  inicializarListenersSimulacao();
}

// Executar Simulação via Motor da API
async function executarSimulacao() {
  const clienteId = document.getElementById('f-cliente-id').value;
  const cnae = document.getElementById('f-cnae').value;
  const regime = document.getElementById('f-regime-atual').value || 'SIMPLES NACIONAL';
  const receita = parseFloat(document.getElementById('f-receita-bruta').value) || 0;
  const folha = parseFloat(document.getElementById('f-folha-salarios').value) || 0;
  const insumos = parseFloat(document.getElementById('f-compras-insumos').value) || 0;
  const aliqAtual = parseFloat(document.getElementById('f-aliquota-atual').value) || 0;
  const b2b = parseFloat(document.getElementById('f-perc-vendas-b2b').value) || 50;

  const fornecedoresSimples = parseFloat(document.getElementById('f-perc-fornecedores-simples').value) || 0;
  const fornecedoresMei = parseFloat(document.getElementById('f-perc-fornecedores-mei').value) || 0;
  const totalBalancete = parseFloat(document.getElementById('f-total-despesas-balancete')?.value) || 0;
  const outrasDespesas = parseFloat(document.getElementById('f-outras-despesas-sem-credito')?.value) || 0;

  if (receita <= 0) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Informe uma Receita Bruta maior que zero.', 'warning');
    }
    return;
  }

  const payload = {
    cliente_id: clienteId,
    cnae: cnae,
    setor_chave: clienteAtualSelecionado?.cliente?.setor_sugerido || 'GERAL',
    regime: regime,
    regime_atual: regime,
    receita_bruta_anual: receita,
    faturamento_servicos: receita,
    faturamento_produtos: 0.0,
    despesas_folha_salarios: folha,
    folha_salarios_anual: folha,
    compras_insumos_com_credito: insumos,
    compras_insumos_anual: insumos,
    total_despesas_balancete: totalBalancete,
    outras_despesas_operacionais: outrasDespesas,
    aliquota_das_atual: aliqAtual,
    aliquota_iss_atual: aliqAtual,
    aliquota_efetiva_atual: aliqAtual,
    percentual_b2b: b2b,
    percentual_vendas_b2b: b2b,
    percentual_compras_simples: fornecedoresSimples,
    percentual_fornecedores_simples: fornecedoresSimples,
    percentual_compras_mei_sem_credito: fornecedoresMei,
    percentual_fornecedores_mei: fornecedoresMei
  };

  const btn = document.getElementById('btn-calcular');
  const originalHtml = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Processando Cálculo...';
  }

  try {
    const res = await fetch('/reforma-tributaria/simular', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const erro = await res.json();
      throw new Error(erro.detail || 'Falha ao processar simulação');
    }

    const data = await res.json();
    ultimoResultadoSimulacao = data;
    if (typeof renderizarResultados === 'function') {
      renderizarResultados(data);
    }
    if (typeof showToast === 'function') {
      showToast('Sucesso', 'Cálculo de impacto concluído com memorial auditável.', 'success');
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = originalHtml;
    }
  }
}
