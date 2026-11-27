/**
 * Funções de renderização visual dos resultados da simulação e progressão da transição (2026-2033).
 */

// Função para selecionar e inspecionar um ano específico da progressividade
function selecionarAnoTransicao(ano) {
  if (!ultimoResultadoSimulacao) return;
  anoTransicaoAtivo = ano;
  const data = ultimoResultadoSimulacao;
  const cronograma = data.cronograma_transicao || [];
  const itemAno = cronograma.find(c => c.ano === ano);

  // 1. Atualizar Badge de Ano Ativo
  const badgeAno = document.getElementById('badge-ano-ativo');
  if (badgeAno) {
    badgeAno.textContent = ano === 2033 ? '2033 (Pleno)' : `Ano ${ano}`;
    badgeAno.className = ano === 2033 
      ? 'px-2.5 py-1 rounded-lg text-xs font-bold bg-indigo-950 text-indigo-300 border border-indigo-700'
      : 'px-2.5 py-1 rounded-lg text-xs font-bold bg-amber-950 text-amber-300 border border-amber-700';
  }

  // 2. Atualizar Card 3 (Nova Carga / Desembolso do Ano)
  const tagReforma = document.getElementById('tag-ano-card-reforma');
  const tituloReforma = document.getElementById('res-titulo-reforma');
  const valorReforma = document.getElementById('res-valor-reforma');
  const aliqReforma = document.getElementById('res-aliq-reforma');
  const descReforma = document.getElementById('res-desc-reforma');

  if (ano === 2033 || !itemAno) {
    if (tagReforma) tagReforma.textContent = '2033 (Pleno)';
    if (tituloReforma) tituloReforma.textContent = 'Nova Carga Tributária (2033)';
    if (valorReforma) valorReforma.textContent = formatarBRL(data.carga_nova_anual);
    if (aliqReforma) aliqReforma.textContent = formatarPercentual(data.aliquota_efetiva_reforma);
    if (descReforma) descReforma.textContent = 'IBS + CBS após créditos amplos (Regime Definitivo)';
  } else {
    const valAno = itemAno.valor_estimado_tributo ?? itemAno.total_recolher ?? 0;
    const fatTotal = data.resumo?.faturamento_anual || data.dados_entrada?.faturamento_servicos || 1;
    const aliqAno = (valAno / fatTotal) * 100;

    if (tagReforma) tagReforma.textContent = `Ano ${ano}`;
    if (tituloReforma) tituloReforma.textContent = `Desembolso Projetado (${ano})`;
    if (valorReforma) valorReforma.textContent = formatarBRL(valAno);
    if (aliqReforma) aliqReforma.textContent = formatarPercentual(aliqAno);
    if (descReforma) descReforma.textContent = `${itemAno.fase || itemAno.descricao || 'Fase de Transição'} (CBS ${formatarPercentual(itemAno.aliquota_cbs_percentual)} | IBS ${formatarPercentual(itemAno.aliquota_ibs_percentual)})`;
  }

  // 3. Atualizar Card 4 (Impacto Financeiro no Ano Selecionado)
  const tagImpacto = document.getElementById('tag-ano-card-impacto');
  const tituloImpacto = document.getElementById('res-titulo-impacto');
  const cardImpacto = document.getElementById('card-box-impacto');
  const resVariacao = document.getElementById('res-valor-variacao');
  const resStatus = document.getElementById('res-status-impacto');
  const resPercVariacao = document.getElementById('res-percentual-variacao');

  let variacaoValor = data.variacao_nominal_anual;
  let variacaoPerc = data.variacao_percentual;

  if (ano !== 2033 && itemAno) {
    const valAno = itemAno.valor_estimado_tributo ?? itemAno.total_recolher ?? 0;
    variacaoValor = itemAno.delta_nominal ?? (valAno - (data.carga_atual_anual || 0));
    variacaoPerc = itemAno.variacao_percentual ?? ((variacaoValor / (data.carga_atual_anual || 1)) * 100);
    if (tagImpacto) tagImpacto.textContent = `vs. Atual (${ano})`;
    if (tituloImpacto) tituloImpacto.textContent = `Impacto no Fluxo de Caixa (${ano})`;
  } else {
    if (tagImpacto) tagImpacto.textContent = 'vs. Atual (2033)';
    if (tituloImpacto) tituloImpacto.textContent = 'Impacto Financeiro Anual (2033)';
  }

  if (variacaoValor > 0) {
    if (resVariacao) {
      resVariacao.textContent = `+ ${formatarBRL(variacaoValor)}`;
      resVariacao.className = 'text-xl font-black text-rose-400';
    }
    if (resStatus) {
      resStatus.textContent = `Aumento de Carga em ${ano}`;
      resStatus.className = 'mt-2 text-xs font-semibold text-rose-300';
    }
    if (cardImpacto) {
      cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-rose-500/40 rounded-2xl shadow-md transition-all';
    }
  } else if (variacaoValor < 0) {
    if (resVariacao) {
      resVariacao.textContent = `- ${formatarBRL(Math.abs(variacaoValor))}`;
      resVariacao.className = 'text-xl font-black text-emerald-400';
    }
    if (resStatus) {
      resStatus.textContent = `Economia Tributária em ${ano}`;
      resStatus.className = 'mt-2 text-xs font-semibold text-emerald-300';
    }
    if (cardImpacto) {
      cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-emerald-500/40 rounded-2xl shadow-md transition-all';
    }
  } else {
    if (resVariacao) {
      resVariacao.textContent = formatarBRL(0);
      resVariacao.className = 'text-xl font-black text-slate-300';
    }
    if (resStatus) {
      resStatus.textContent = `Carga Neutra em ${ano}`;
      resStatus.className = 'mt-2 text-xs font-semibold text-slate-300';
    }
    if (cardImpacto) {
      cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-slate-700 rounded-2xl shadow-md transition-all';
    }
  }
  if (resPercVariacao) {
    resPercVariacao.textContent = `Variação: ${formatarPercentual(variacaoPerc)}`;
  }

  // 4. Atualizar destaque visual nos mini-cards da grade
  document.querySelectorAll('.card-ano-progressao').forEach(c => {
    const anoCard = parseInt(c.dataset.ano);
    if (anoCard === ano) {
      c.className = 'card-ano-progressao p-2.5 rounded-xl border text-center transition-all cursor-pointer ring-2 ring-indigo-400 bg-indigo-950/70 border-indigo-500 shadow-lg';
    } else {
      c.className = 'card-ano-progressao p-2.5 rounded-xl border border-slate-800 bg-slate-900/80 hover:bg-slate-800/60 hover:border-slate-700 text-center transition-all cursor-pointer';
    }
  });
}

// Renderizar painel de resultados na tela
function renderizarResultados(data) {
  document.getElementById('secao-resultados').classList.remove('hidden');

  // 1. Resumos Principais
  document.getElementById('res-valor-atual').textContent = formatarBRL(data.carga_atual_anual);
  document.getElementById('res-aliq-atual').textContent = formatarPercentual(data.aliquota_efetiva_atual);
  document.getElementById('res-valor-reforma').textContent = formatarBRL(data.carga_nova_anual);
  document.getElementById('res-aliq-reforma').textContent = formatarPercentual(data.aliquota_efetiva_reforma);

  // Alerta de Saldo Credor Acumulado (Cash Refund)
  const boxSaldoCredor = document.getElementById('box-saldo-credor-alerta');
  const resValorSaldoCredor = document.getElementById('res-valor-saldo-credor');
  const temSaldoCredor = data.tem_saldo_credor || (data.saldo_credor_acumulado && data.saldo_credor_acumulado > 0);

  if (boxSaldoCredor) {
    if (temSaldoCredor) {
      boxSaldoCredor.classList.remove('hidden');
      if (resValorSaldoCredor) {
        resValorSaldoCredor.textContent = formatarBRL(data.saldo_credor_acumulado);
      }
    } else {
      boxSaldoCredor.classList.add('hidden');
    }
  }

  const variacaoValor = data.variacao_nominal_anual;
  const variacaoPerc = data.variacao_percentual;
  const cardImpacto = document.getElementById('card-box-impacto');
  const resVariacao = document.getElementById('res-valor-variacao');
  const resStatus = document.getElementById('res-status-impacto');

  if (variacaoValor > 0) {
    resVariacao.textContent = `+ ${formatarBRL(variacaoValor)}`;
    resVariacao.className = 'text-xl font-black text-rose-400';
    resStatus.textContent = 'Aumento de Carga Tributária';
    resStatus.className = 'mt-2 text-xs font-semibold text-rose-300';
    cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-rose-500/40 rounded-2xl shadow-md transition-all';
  } else if (variacaoValor < 0) {
    resVariacao.textContent = `- ${formatarBRL(Math.abs(variacaoValor))}`;
    resVariacao.className = 'text-xl font-black text-emerald-400';
    resStatus.textContent = 'Economia Tributária Anual';
    resStatus.className = 'mt-2 text-xs font-semibold text-emerald-300';
    cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-emerald-500/40 rounded-2xl shadow-md transition-all';
  } else {
    resVariacao.textContent = formatarBRL(0);
    resVariacao.className = 'text-xl font-black text-slate-300';
    resStatus.textContent = 'Carga Neutra';
    resStatus.className = 'mt-2 text-xs font-semibold text-slate-300';
    cardImpacto.className = 'card-premium p-4 bg-slate-900 border border-slate-700 rounded-2xl shadow-md transition-all';
  }
  document.getElementById('res-percentual-variacao').textContent = `Variação: ${formatarPercentual(variacaoPerc)}`;

  // 2. Enquadramento Setorial
  const setor = data.enquadramento_setorial || {};
  const nomeSetor = setor.nome_regra || setor.nome_setor || setor.nome || 'Geral';
  const descSetor = setor.descricao || (setor.percentual_reducao > 0 ? `Benefício setorial constitucional (${nomeSetor})` : 'Regra padrão sem redução');
  const amparo = setor.fundamento_legal || setor.amparo_legal || 'Art. 156-A';
  const chaveSetor = setor.setor || '';

  const badgeSetor = document.getElementById('res-badge-setor');
  if (badgeSetor) {
    badgeSetor.textContent = nomeSetor;
    if (chaveSetor === 'SAUDE') {
      badgeSetor.className = 'px-2.5 py-1 rounded-lg text-xs font-bold bg-emerald-950 text-emerald-300 border border-emerald-600 truncate';
    } else if (chaveSetor === 'EDUCACAO') {
      badgeSetor.className = 'px-2.5 py-1 rounded-lg text-xs font-bold bg-sky-950 text-sky-300 border border-sky-600 truncate';
    } else if (chaveSetor === 'PROFISSAO_REGULAMENTADA') {
      badgeSetor.className = 'px-2.5 py-1 rounded-lg text-xs font-bold bg-amber-950 text-amber-300 border border-amber-600 truncate';
    } else if (chaveSetor === 'IMOBILIARIO') {
      badgeSetor.className = 'px-2.5 py-1 rounded-lg text-xs font-bold bg-indigo-950 text-indigo-300 border border-indigo-600 truncate';
    } else {
      badgeSetor.className = 'px-2.5 py-1 rounded-lg text-xs font-bold bg-slate-800 text-slate-300 border border-slate-700 truncate';
    }
  }

  const descElem = document.getElementById('res-desc-setor');
  if (descElem) descElem.textContent = descSetor;

  const redElem = document.getElementById('res-red-setor');
  if (redElem) {
    const reducaoVal = setor.percentual_reducao ?? 0;
    redElem.textContent = `Redução: ${reducaoVal}% (${amparo})`;
    if (reducaoVal > 0) {
      redElem.className = 'mt-1 text-[11px] text-emerald-300 font-mono font-semibold';
    } else {
      redElem.className = 'mt-1 text-[11px] text-slate-400 font-mono font-semibold';
    }
  }

  // 3. Grade da Progressividade do Impacto (2026 - 2033)
  const gridProgressao = document.getElementById('grid-progressividade-anos');
  if (gridProgressao) {
    gridProgressao.innerHTML = '';
    const cronograma = data.cronograma_transicao || [];
    cronograma.forEach(item => {
      const valorEstimado = item.valor_estimado_tributo ?? item.total_recolher ?? 0;
      const delta = item.delta_nominal ?? (valorEstimado - (data.carga_atual_anual || 0));
      const isAtivo = item.ano === anoTransicaoAtivo;

      const card = document.createElement('div');
      card.dataset.ano = item.ano;
      card.className = `card-ano-progressao p-2.5 rounded-xl border text-center transition-all cursor-pointer ${
        isAtivo 
          ? 'ring-2 ring-indigo-400 bg-indigo-950/70 border-indigo-500 shadow-lg' 
          : 'border-slate-800 bg-slate-900/80 hover:bg-slate-800/60 hover:border-slate-700'
      }`;
      card.onclick = () => selecionarAnoTransicao(item.ano);

      // Rótulo curto da fase
      let faseCurta = 'Fase ' + item.ano;
      if (item.ano === 2026) faseCurta = 'Teste (0,9/0,1%)';
      else if (item.ano === 2027) faseCurta = 'Início CBS (100%)';
      else if (item.ano === 2028) faseCurta = 'CBS Plena';
      else if (item.ano === 2029) faseCurta = 'IBS 10% / -10% Ant';
      else if (item.ano === 2030) faseCurta = 'IBS 20% / -20% Ant';
      else if (item.ano === 2031) faseCurta = 'IBS 30% / -30% Ant';
      else if (item.ano === 2032) faseCurta = 'IBS 40% / -40% Ant';
      else if (item.ano === 2033) faseCurta = 'Regime Pleno';

      const badgeDelta = delta < 0 
        ? `<span class="inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800 truncate max-w-full">- ${formatarBRL(Math.abs(delta))}</span>`
        : (delta > 0 
            ? `<span class="inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-950 text-rose-300 border border-rose-800 truncate max-w-full">+ ${formatarBRL(delta)}</span>`
            : `<span class="inline-block mt-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-800 text-slate-300 border border-slate-700">Neutro</span>`);

      card.innerHTML = `
        <div class="text-xs font-mono font-bold text-white flex items-center justify-center gap-1">
          <span>${item.ano}</span>
          ${item.ano === 2033 ? '<i class="fa-solid fa-flag-checkered text-[10px] text-indigo-400"></i>' : ''}
        </div>
        <div class="text-[9px] text-slate-400 truncate mt-0.5" title="${item.descricao || ''}">${faseCurta}</div>
        <div class="text-xs font-extrabold text-white mt-1.5 truncate">${formatarBRL(valorEstimado)}</div>
        <div class="truncate">${badgeDelta}</div>
      `;
      gridProgressao.appendChild(card);
    });
  }

  // 4. Termômetro de Sensibilidade (Créditos)
  const term = data?.analise_creditos?.termometro_folha_insumos || data?.indicadores_credito?.termometro_folha || {};
  const percInsumos = Number(
    term.intensidade_insumos_percentual ?? 
    term.proporcao_insumos_pct ?? 
    term.proporcao_credito_pleno_pct ?? 
    0
  );
  const nivel = term.nivel_sensibilidade || term.classificacao_risco || 'NEUTRO';
  const explicacao = term.diagnostico_estrategico || term.diagnostico || 'Sem despesas informadas para análise de créditos operacionais.';

  let badgeTexto = 'Neutro';
  let badgeClass = 'bg-slate-800 text-slate-300 border border-slate-700';

  if (nivel === 'ALTO_RISCO') {
    badgeTexto = 'Alto Risco';
    badgeClass = 'bg-rose-950 text-rose-300 border border-rose-800';
  } else if (nivel === 'MEDIO_RISCO' || nivel === 'MODERADO') {
    badgeTexto = 'Risco Moderado';
    badgeClass = 'bg-amber-950 text-amber-300 border border-amber-800';
  } else if (nivel === 'BAIXO_RISCO') {
    badgeTexto = 'Baixo Risco';
    badgeClass = 'bg-emerald-950 text-emerald-300 border border-emerald-800';
  }

  const elBadge = document.getElementById('termometro-badge-nivel');
  if (elBadge) {
    elBadge.textContent = badgeTexto;
    elBadge.className = `px-2.5 py-0.5 rounded-full text-xs font-bold ${badgeClass}`;
  }

  const elExplicacao = document.getElementById('termometro-explicacao');
  if (elExplicacao) {
    elExplicacao.textContent = explicacao;
  }

  const elPerc = document.getElementById('termometro-perc-insumos');
  if (elPerc) {
    elPerc.textContent = formatarPercentual(percInsumos);
  }

  const elProgress = document.getElementById('termometro-progress');
  if (elProgress) {
    const clampedPerc = Math.min(100, Math.max(0, isNaN(percInsumos) ? 0 : percInsumos));
    elProgress.style.width = `${clampedPerc}%`;
  }

  // Break-even
  const be = data.analise_creditos?.ponto_equilibrio || {};
  const isSuperavit = be.status_equilibrio === 'SUPERAVIT' || (be.delta_imposto <= 0);
  const statusBadge = isSuperavit 
    ? `<span class="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-emerald-950/80 text-emerald-400 border border-emerald-500/40">Zona de Conforto (Superávit)</span>`
    : `<span class="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-rose-950/80 text-rose-400 border border-rose-500/40">Zona de Atenção (Déficit)</span>`;

  let detalheBe = '';
  if (isSuperavit) {
    const cobertura = (be.razao_cobertura_pct !== undefined && be.razao_cobertura_pct !== null) ? `${be.razao_cobertura_pct.toFixed(1)}%` : 'acima do piso';
    const margem = (be.margem_seguranca_pct !== undefined && be.margem_seguranca_pct !== null) ? `(+${be.margem_seguranca_pct.toFixed(1)}% de margem de segurança)` : '';
    detalheBe = `A empresa opera com volume de insumos superior ao piso de equilíbrio (cobertura de <strong>${cobertura}</strong> ${margem}), garantindo a redução tributária projetada.`;
  } else {
    detalheBe = `As compras com crédito estão abaixo do piso mínimo de equilíbrio. Reajuste de preços de <strong>${formatarPercentual(be.reajuste_preco_necessario_pct || 0)}</strong> sugerido para preservar a margem líquida.`;
  }

  const breakEvenEl = document.getElementById('break-even-texto');
  if (breakEvenEl) {
    breakEvenEl.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-1.5 mb-1">
        <span class="text-slate-200">Piso mínimo para não aumentar impostos: <strong>${formatarBRL(be.compras_necessarias_break_even || 0)}/ano</strong> (${formatarPercentual(be.percentual_compras_sobre_receita || 0)} da receita).</span>
        ${statusBadge}
      </div>
      <div class="text-slate-300 text-xs">${detalheBe}</div>
    `;
  }

  // 5. Estratégia Simples ou Lucro Real/Presumido
  if (data.decisao_simples) {
    document.getElementById('conteudo-estrategia-simples')?.classList.remove('hidden');
    document.getElementById('conteudo-estrategia-lucro')?.classList.add('hidden');
    const titBloco = document.getElementById('titulo-bloco-estrategia');
    if (titBloco) titBloco.textContent = 'Decisor: Simples Tradicional vs. Misto';

    const ds = data.decisao_simples;
    const explicacao = ds.explicacao || ds.resumo_executivo || 'Análise de regime do Simples Nacional processada com sucesso.';
    const custoTrad = ds.cenario_tradicional?.custo_tributario_total ?? ds.cenario_tradicional?.custo_das_anual ?? 0;
    const custoMisto = ds.cenario_misto?.custo_tributario_total ?? ds.cenario_misto?.custo_total_misto ?? 0;
    const economia = ds.economia_tributaria_direta ?? ds.economia_anual_estimada ?? Math.abs(custoMisto - custoTrad);
    const isMisto = ds.opcao_recomendada === 'MISTO' || ds.recomendacao === 'SIMPLES_MISTO';

    const decSimpEl = document.getElementById('decisao-simples-explicacao');
    if (decSimpEl) decSimpEl.textContent = explicacao;
    const simpTradEl = document.getElementById('simples-custo-tradicional');
    if (simpTradEl) simpTradEl.textContent = formatarBRL(custoTrad);
    const simpMistoEl = document.getElementById('simples-custo-misto');
    if (simpMistoEl) simpMistoEl.textContent = formatarBRL(custoMisto);
    const simpEcoEl = document.getElementById('simples-valor-economia');
    if (simpEcoEl) simpEcoEl.textContent = `${formatarBRL(economia)}/ano`;
    const badgeRecomEl = document.getElementById('badge-estrategia-recomendada');
    if (badgeRecomEl) badgeRecomEl.textContent = `Recomendado: ${isMisto ? 'Simples Misto' : 'Simples Tradicional'}`;

    const notaB2B = document.getElementById('simples-nota-b2b');
    if (notaB2B) {
      if (ds.risco_comercial_b2b > 0) {
        notaB2B.classList.remove('hidden');
        const vLiq = ds.vantagem_liquida_comercial || Math.abs(ds.vantagem_anual_misto || 0);
        notaB2B.innerHTML = `<i class="fa-solid fa-scale-balanced mr-1 text-amber-300"></i> Ponderando pressão comercial B2B (descontos estimados em até <strong>${formatarBRL(ds.risco_comercial_b2b)}/ano</strong>), a vantagem líquida final é de <strong class="text-white">${formatarBRL(vLiq)}/ano</strong>.`;
      } else {
        notaB2B.classList.add('hidden');
      }
    }
  } else {
    document.getElementById('conteudo-estrategia-simples')?.classList.add('hidden');
    document.getElementById('conteudo-estrategia-lucro')?.classList.remove('hidden');
    const titBloco = document.getElementById('titulo-bloco-estrategia');
    if (titBloco) titBloco.textContent = 'Estratégia de Não-Cumulatividade Plena (Lucro Real / Presumido)';
    const estLucroTxt = document.getElementById('estrategia-lucro-texto');
    if (estLucroTxt) estLucroTxt.textContent = 'Aproveitamento integral de créditos de bens e serviços adquiridos. O fornecimento por empresas do Simples gera créditos correspondentes ao imposto recolhido no regime unificado.';
    const lucroTotCred = document.getElementById('lucro-total-creditos');
    if (lucroTotCred) lucroTotCred.textContent = formatarBRL(data.credito_total_anual);
    const lucroDebBrut = document.getElementById('lucro-debito-bruto');
    if (lucroDebBrut) lucroDebBrut.textContent = formatarBRL(data.debito_bruto_anual);
    
    // Imposto líquido ou saldo credor do lucro real
    const rotuloLucro = document.getElementById('lucro-rotulo-resultado');
    const valorLucro = document.getElementById('lucro-valor-resultado');
    if (rotuloLucro && valorLucro) {
      if (temSaldoCredor) {
        rotuloLucro.textContent = 'Saldo Credor a Ressarcir:';
        valorLucro.textContent = formatarBRL(data.saldo_credor_acumulado);
        valorLucro.className = 'text-emerald-400 font-bold';
      } else {
        rotuloLucro.textContent = 'Imposto Líquido Anual:';
        valorLucro.textContent = formatarBRL(data.carga_nova_anual);
        valorLucro.className = 'text-indigo-300 font-bold';
      }
    }
    const badgeRecomEl = document.getElementById('badge-estrategia-recomendada');
    if (badgeRecomEl) badgeRecomEl.textContent = 'Crédito Amplo Ativo';
  }

  // 6. Tabela da Curva de Transição 2026-2033 com Variações
  const tbodyTransicao = document.getElementById('tabela-transicao-corpo');
  if (tbodyTransicao) {
    tbodyTransicao.innerHTML = '';
    (data.cronograma_transicao || []).forEach(item => {
      const tr = document.createElement('tr');
      tr.className = 'hover:bg-slate-800/40 transition-colors';

      let cbs = item.aliquota_cbs_percentual ?? item.aliquota_cbs;
      let ibs = item.aliquota_ibs_percentual ?? item.aliquota_ibs;
      let extincao = item.percentual_extincao_tributos_antigos ?? item.percentual_extincao;
      const valorEstimado = item.valor_estimado_tributo ?? item.total_recolher ?? 0;
      const delta = item.delta_nominal ?? (valorEstimado - (data.carga_atual_anual || 0));
      const variacao = item.variacao_percentual ?? ((delta / (data.carga_atual_anual || 1)) * 100);

      // Fallback defensivo para snapshots históricos gravados anteriormente sem as taxas segregadas
      if (cbs === undefined || ibs === undefined || extincao === undefined) {
        if (item.ano === 2026) { cbs = 0.9; ibs = 0.1; extincao = 0; }
        else if (item.ano === 2027 || item.ano === 2028) { cbs = 8.8; ibs = 0; extincao = 100; }
        else if (item.ano === 2029) { cbs = 8.8; ibs = 1.77; extincao = 10; }
        else if (item.ano === 2030) { cbs = 8.8; ibs = 3.54; extincao = 20; }
        else if (item.ano === 2031) { cbs = 8.8; ibs = 5.31; extincao = 30; }
        else if (item.ano === 2032) { cbs = 8.8; ibs = 7.08; extincao = 40; }
        else if (item.ano === 2033) { cbs = 8.8; ibs = 17.7; extincao = 100; }
        else { cbs = cbs ?? 0; ibs = ibs ?? 0; extincao = extincao ?? 0; }
      }

      const deltaClass = delta < 0 ? 'text-emerald-400' : (delta > 0 ? 'text-rose-400' : 'text-slate-400');
      const deltaSinal = delta < 0 ? '- ' : (delta > 0 ? '+ ' : '');
      const varSinal = variacao < 0 ? '-' : (variacao > 0 ? '+' : '');

      tr.innerHTML = `
        <td class="py-2.5 px-3 font-bold text-white font-mono">${item.ano}</td>
        <td class="py-2.5 px-3 text-slate-300">${item.descricao || item.fase || ''}</td>
        <td class="py-2.5 px-3 font-mono text-sky-400">${formatarPercentual(cbs)}</td>
        <td class="py-2.5 px-3 font-mono text-indigo-400">${formatarPercentual(ibs)}</td>
        <td class="py-2.5 px-3 font-mono text-amber-400">${formatarPercentual(extincao)}</td>
        <td class="py-2.5 px-3 font-mono text-right font-semibold text-white">${formatarBRL(valorEstimado)}</td>
        <td class="py-2.5 px-3 font-mono text-right font-bold ${deltaClass}">${deltaSinal}${formatarBRL(Math.abs(delta))}</td>
        <td class="py-2.5 px-3 font-mono text-right font-bold ${deltaClass}">${varSinal}${formatarPercentual(Math.abs(variacao))}</td>
      `;
      tbodyTransicao.appendChild(tr);
    });
  }

  // 7. Memorial Auditável de 7 Passos
  const containerMemorial = document.getElementById('container-memorial-passos');
  if (containerMemorial) {
    containerMemorial.innerHTML = '';
    const passos = data.memorial_auditavel?.passos || data.memoria_calculo || [];
    passos.forEach((p, index) => {
      const passoNum = p.passo || (index + 1);
      const titulo = p.titulo || p.item || `Passo ${passoNum}`;
      const fundamento = p.fundamento_legal || p.amparo_legal || 'ADCT / EC 132/2023';
      const formula = p.formula || '-';
      const memoria = p.memoria_calculo || p.observacao || '';
      const subtotal = p.subtotal || (typeof p.valor === 'number' ? formatarBRL(p.valor) : (p.valor || '-'));

      const div = document.createElement('div');
      div.className = 'border border-slate-800 rounded-xl overflow-hidden bg-slate-800/40';
      div.innerHTML = `
        <div class="px-4 py-3 bg-slate-800/70 flex items-center justify-between cursor-pointer" onclick="this.nextElementSibling.classList.toggle('hidden')">
          <div class="flex items-center gap-2.5">
            <span class="w-5 h-5 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-400/40 flex items-center justify-center text-[10px] font-bold font-mono">${passoNum}</span>
            <span class="text-xs font-bold text-slate-200">${titulo}</span>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-[10px] text-amber-300 font-mono bg-amber-950/60 px-2 py-0.5 rounded border border-amber-800/40">${fundamento}</span>
            <i class="fa-solid fa-chevron-down text-slate-400 text-xs"></i>
          </div>
        </div>
        <div class="p-4 border-t border-slate-800 text-xs space-y-2 bg-slate-900/60 ${index === 0 ? '' : 'hidden'}">
          <div class="p-2.5 rounded bg-slate-950 font-mono text-[11px] text-sky-300 border border-slate-800">
            <strong>Fórmula:</strong> ${formula}
          </div>
          ${memoria ? `<p class="text-slate-300 leading-relaxed">${memoria}</p>` : ''}
          <div class="text-right text-xs font-bold text-emerald-400 pt-1 border-t border-slate-800/50">
            Subtotal do Passo: ${subtotal}
          </div>
        </div>
      `;
      containerMemorial.appendChild(div);
    });
  }

  // Scroll suave até os resultados
  document.getElementById('secao-resultados')?.scrollIntoView({ behavior: 'smooth' });
}
