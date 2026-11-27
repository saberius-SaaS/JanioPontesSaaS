/**
 * Funções de seleção de cliente, preenchimento de dossiê e adaptação cadastral.
 */

// Alteração manual do Regime para testes / simulação comparativa
function aoMudarRegimeManual(novoRegime) {
  const regNorm = normalizarRegimeTexto(novoRegime);
  document.getElementById('f-regime-atual').value = regNorm;
  
  const badge = document.getElementById('badge-regime-origem');
  if (badge) {
    badge.textContent = 'Simulação Ativa';
    badge.className = 'text-[9px] px-1.5 py-0.2 rounded bg-amber-950 text-amber-300 border border-amber-700 font-mono';
  }
  
  configurarCamposPorRegime(regNorm);
  if (typeof showToast === 'function') {
    showToast('Regime Atualizado', `Formulário adaptado para o regime: ${regNorm}`, 'info');
  }
}

// Ao selecionar cliente na lista suspensa
async function aoSelecionarCliente(clienteId) {
  if (!clienteId) {
    document.getElementById('secao-formulario-dados').classList.add('hidden');
    document.getElementById('secao-resultados').classList.add('hidden');
    document.getElementById('card-dados-empresa').classList.add('hidden');
    return;
  }

  const select = document.getElementById('select-cliente');
  const opt = select.options[select.selectedIndex];
  let cnpj = opt.getAttribute('data-cnpj') || '';
  let regime = opt.getAttribute('data-regime') || '';
  let razao = opt.getAttribute('data-razao') || opt.textContent.split('(')[0].trim();

  // Exibir card de dados cadastrais imediatos a partir do option selecionado
  document.getElementById('disp-empresa-nome').textContent = razao;
  document.getElementById('disp-empresa-nome').title = razao;
  document.getElementById('disp-empresa-cnpj').textContent = cnpj || 'CNPJ não informado no cadastro';

  const badgeOrigem = document.getElementById('badge-regime-origem');
  if (badgeOrigem) {
    badgeOrigem.textContent = 'Cadastrado';
    badgeOrigem.className = 'text-[9px] px-1.5 py-0.2 rounded bg-indigo-950 text-indigo-300 border border-indigo-700 font-mono';
  }

  if (regime) {
    const regNorm = normalizarRegimeTexto(regime);
    document.getElementById('select-regime-empresa').value = regNorm;
    document.getElementById('f-regime-atual').value = regNorm;
    configurarCamposPorRegime(regNorm);
  }

  document.getElementById('f-cliente-id').value = clienteId;
  document.getElementById('card-dados-empresa').classList.remove('hidden');

  // Buscar Dossiê contínuo e dados completos via API
  const statusBox = document.getElementById('box-dossie-status');
  statusBox.innerHTML = '<span class="text-slate-400"><i class="fa-solid fa-spinner fa-spin mr-1"></i> Carregando dados cadastrais...</span>';

  try {
    const res = await fetch(`/reforma-tributaria/cliente/${clienteId}`);
    if (res.ok) {
      const data = await res.json();
      clienteAtualSelecionado = data;

      // 1. Atualizar com dados cadastrais reais da API
      if (data.cliente) {
        if (data.cliente.cnpj) {
          cnpj = data.cliente.cnpj;
          document.getElementById('disp-empresa-cnpj').textContent = cnpj;
        }
        if (data.cliente.razao_social) {
          document.getElementById('disp-empresa-nome').textContent = data.cliente.razao_social;
          document.getElementById('disp-empresa-nome').title = data.cliente.razao_social;
        }
        if (data.cliente.regime) {
          regime = data.cliente.regime;
          const regNorm = normalizarRegimeTexto(regime);
          document.getElementById('select-regime-empresa').value = regNorm;
          document.getElementById('f-regime-atual').value = regNorm;
          configurarCamposPorRegime(regNorm);
        }

        // 2. Atualizar Enquadramento Setorial & CNAE obtido via Receita Federal
        atualizarExibicaoCnaeESetor(data.cliente);
      }

      // 3. Se houver Dossiê Permanente ativo gravado pela equipe
      if (data.dossie) {
        statusBox.innerHTML = `<span class="text-emerald-400 font-semibold"><i class="fa-solid fa-folder-open mr-1"></i> Dossiê Ativo (Salvo por ${data.dossie.atualizado_por || 'Equipe'})</span>`;
        if (data.dossie.regime_apurado) {
          const regDossie = normalizarRegimeTexto(data.dossie.regime_apurado);
          document.getElementById('select-regime-empresa').value = regDossie;
          document.getElementById('f-regime-atual').value = regDossie;
          configurarCamposPorRegime(regDossie);
        }
        preencherFormularioComDossie(data.dossie);
        if (typeof showToast === 'function') {
          showToast('Dossiê Carregado', 'Histórico e dados contínuos do cliente carregados.', 'info');
        }
      } else {
        statusBox.innerHTML = `<span class="text-amber-400 font-semibold"><i class="fa-solid fa-sparkles mr-1"></i> Novo Diagnóstico</span>`;
        // Limpar campos numéricos para nova análise limpa
        document.getElementById('f-receita-bruta').value = '';
        document.getElementById('f-folha-salarios').value = '';
        document.getElementById('f-compras-insumos').value = '';
        const elTotBal = document.getElementById('f-total-despesas-balancete');
        if (elTotBal) elTotBal.value = '';
        const elOutrasDesp = document.getElementById('f-outras-despesas-sem-credito');
        if (elOutrasDesp) elOutrasDesp.value = '';
        const regAtual = document.getElementById('f-regime-atual').value;
        document.getElementById('f-aliquota-atual').value = regAtual.includes('SIMPLES') ? '8.5' : '14.25';
      }
    }
  } catch (err) {
    console.error('Erro ao buscar dossiê:', err);
    statusBox.innerHTML = `<span class="text-slate-400">Novo Diagnóstico</span>`;
  }

  // Carrega a central de relatórios e checklist inteligente do regime do cliente
  if (typeof carregarChecklistRelatorios === 'function') {
    await carregarChecklistRelatorios(clienteId);
  }

  document.getElementById('secao-formulario-dados').classList.remove('hidden');
}

function aoTrocarCnaeAtividade(novoCnae) {
  if (!novoCnae) return;
  document.getElementById('f-cnae').value = novoCnae;
  if (typeof showToast === 'function') {
    showToast('CNAE Ajustado', `Simulação passará a considerar a atividade: ${novoCnae}`, 'info');
  }
}

function preencherFormularioComDossie(dossie) {
  const receita = dossie.faturamento_anual_total || dossie.faturamento_anual;
  if (receita) document.getElementById('f-receita-bruta').value = receita;

  const folha = dossie.despesas_folha_salarios || dossie.folha_anual;
  if (folha) document.getElementById('f-folha-salarios').value = folha;

  const insumos = dossie.compras_insumos_com_credito || dossie.compras_insumos_anual;
  if (insumos) document.getElementById('f-compras-insumos').value = insumos;

  const totalBalancete = dossie.total_despesas_balancete || dossie.dados_complementares?.total_despesas_balancete;
  if (totalBalancete !== undefined && totalBalancete !== null) {
    const elTotBal = document.getElementById('f-total-despesas-balancete');
    if (elTotBal) elTotBal.value = totalBalancete;
  }

  const outrasDespesas = dossie.outras_despesas_operacionais || dossie.dados_complementares?.outras_despesas_operacionais;
  if (outrasDespesas !== undefined && outrasDespesas !== null) {
    const elOutras = document.getElementById('f-outras-despesas-sem-credito');
    if (elOutras) elOutras.value = outrasDespesas;
  }

  const aliq = dossie.aliquota_efetiva_consumo_atual || (dossie.faturamento_produtos > 0 && (!dossie.faturamento_servicos || dossie.faturamento_servicos === 0) ? dossie.aliquota_icms_media_atual : null) || dossie.aliquota_das_atual || dossie.aliquota_iss_atual || dossie.aliquota_efetiva_atual;
  if (aliq) document.getElementById('f-aliquota-atual').value = aliq;

  const b2b = dossie.percentual_b2b !== undefined ? dossie.percentual_b2b : dossie.percentual_vendas_b2b;
  if (b2b !== undefined && b2b !== null) {
    document.getElementById('f-perc-vendas-b2b').value = b2b;
    document.getElementById('f-perc-vendas-b2c').value = Math.max(0, 100 - b2b);
  }

  const comprasSimples = dossie.percentual_compras_simples !== undefined ? dossie.percentual_compras_simples : dossie.percentual_fornecedores_simples;
  if (comprasSimples !== undefined && comprasSimples !== null) {
    document.getElementById('f-perc-fornecedores-simples').value = comprasSimples;
  }

  const comprasMei = dossie.percentual_compras_mei_sem_credito !== undefined ? dossie.percentual_compras_mei_sem_credito : (dossie.percentual_fornecedores_mei || 0);
  if (comprasMei !== undefined && comprasMei !== null) {
    document.getElementById('f-perc-fornecedores-mei').value = comprasMei;
  }

  // Recalcula composição 100% de créditos e reconciliação com custos do balancete
  if (typeof recalcularComposicaoCreditos === 'function') {
    recalcularComposicaoCreditos('valores_reais');
  }
  if (typeof recalcularOutrosCustosReforma === 'function') {
    recalcularOutrosCustosReforma();
  }
  if (typeof sincronizarMiniResumoSimplificado === 'function') {
    sincronizarMiniResumoSimplificado();
  }
}
