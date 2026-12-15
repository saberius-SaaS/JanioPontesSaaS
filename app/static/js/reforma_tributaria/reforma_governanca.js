/**
 * Funções de governança tributária: dossiê contínuo, snapshots imutáveis, homologação e sincronização normativa.
 */

// Salvar no Dossiê Contínuo
async function salvarDossieContinuo() {
  const clienteId = document.getElementById('f-cliente-id').value;
  if (!clienteId) {
    if (typeof showToast === 'function') {
      showToast('Aviso', 'Selecione um cliente primeiro.', 'warning');
    }
    return;
  }

  const regimeAtual = document.getElementById('f-regime-atual').value || document.getElementById('select-regime-empresa').value || 'SIMPLES NACIONAL';
  const cnaeAtual = document.getElementById('f-cnae').value || '';
  const setorAtual = clienteAtualSelecionado?.cliente?.setor_sugerido || 'GERAL';
  const receita = parseFloat(document.getElementById('f-receita-bruta').value) || 0;
  const folha = parseFloat(document.getElementById('f-folha-salarios').value) || 0;
  const insumos = parseFloat(document.getElementById('f-compras-insumos').value) || 0;
  const aliq = parseFloat(document.getElementById('f-aliquota-atual').value) || 0;
  const b2b = parseFloat(document.getElementById('f-perc-vendas-b2b').value) || 0;
  const simples = parseFloat(document.getElementById('f-perc-fornecedores-simples').value) || 0;
  const mei = parseFloat(document.getElementById('f-perc-fornecedores-mei').value) || 0;
  const totalBalancete = parseFloat(document.getElementById('f-total-despesas-balancete')?.value) || 0;
  const outrasDespesas = parseFloat(document.getElementById('f-outras-despesas-sem-credito')?.value) || 0;

  const payload = {
    cliente_id: clienteId,
    regime_apurado: regimeAtual,
    setor_atuacao: setorAtual,
    cnae_principal: cnaeAtual,
    faturamento_anual_total: receita,
    faturamento_servicos: receita,
    faturamento_produtos: 0.0,
    despesas_folha_salarios: folha,
    compras_insumos_com_credito: insumos,
    total_despesas_balancete: totalBalancete,
    outras_despesas_operacionais: outrasDespesas,
    aliquota_iss_atual: aliq,
    percentual_b2b: b2b,
    percentual_b2c: Math.max(0, 100 - b2b),
    percentual_compras_simples: simples,
    percentual_compras_mei_sem_credito: mei,
    dados_complementares: {
      notas_tecnicas: "Dossiê salvo pelo usuário contábil para continuidade de equipe."
    }
  };

  const btn = document.getElementById('btn-salvar-dossie');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Salvando...';
  }

  try {
    const res = await fetch('/reforma-tributaria/salvar-dossie', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const erroData = await res.json().catch(() => ({}));
      throw new Error(erroData.detail || 'Falha ao salvar dossiê');
    }
    if (typeof showToast === 'function') {
      showToast('Dossiê Salvo', 'Dados consolidados com sucesso. Próximos usuários continuarão daqui.', 'success');
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<i class="fa-solid fa-floppy-disk"></i> Salvar no Dossiê Contínuo';
    }
  }
}

// Congelar Snapshot / Parecer Técnico
async function congelarSnapshotParecer() {
  if (!ultimoResultadoSimulacao) {
    if (typeof showToast === 'function') {
      showToast('Aviso', 'Execute o cálculo primeiro antes de congelar o parecer.', 'warning');
    }
    return;
  }

  const clienteId = document.getElementById('f-cliente-id').value;
  const select = document.getElementById('select-cliente');
  const nomeCliente = select.options[select.selectedIndex].textContent.split('(')[0].trim();

  const confirma = await showConfirm(
    `Deseja congelar um Parecer Técnico oficial para "${nomeCliente}"? Será gerada uma versão histórica imutável.`,
    'Congelar Parecer Técnico'
  );
  if (!confirma) return;

  const regimeAtual = document.getElementById('f-regime-atual').value || ultimoResultadoSimulacao.resumo?.regime || 'SIMPLES NACIONAL';
  const cenarioAtual = document.getElementById('select-cenario')?.value || ultimoResultadoSimulacao.resumo?.cenario || 'BASE';

  const payload = {
    cliente_id: clienteId,
    titulo: `Parecer de Impacto Tributário - ${new Date().toLocaleDateString('pt-BR')}`,
    regime_apurado: regimeAtual,
    cenario_aplicado: cenarioAtual,
    dados_entrada_snapshot: {
      regime: regimeAtual,
      cnae: document.getElementById('f-cnae')?.value || '',
      setor: clienteAtualSelecionado?.cliente?.setor_sugerido || '',
      receita_bruta_anual: document.getElementById('f-receita-bruta').value,
      despesas_folha_salarios: document.getElementById('f-folha-salarios').value,
      compras_insumos_com_credito: document.getElementById('f-compras-insumos').value,
      aliquota_efetiva_atual: document.getElementById('f-aliquota-atual').value,
      percentual_b2b: document.getElementById('f-perc-vendas-b2b').value,
      percentual_compras_simples: document.getElementById('f-perc-fornecedores-simples').value,
      percentual_compras_mei_sem_credito: document.getElementById('f-perc-fornecedores-mei').value
    },
    resultado_consolidado: ultimoResultadoSimulacao,
    cronograma_transicao: ultimoResultadoSimulacao.cronograma_transicao || [],
    memoria_calculo: ultimoResultadoSimulacao.memoria_calculo || ultimoResultadoSimulacao.memorial_auditavel?.passos || [],
    indicadores_credito: ultimoResultadoSimulacao.indicadores_credito || null,
    decisao_simples: ultimoResultadoSimulacao.decisao_simples || null,
    status_aprovacao: 'RASCUNHO'
  };

  const btn = document.getElementById('btn-congelar-snapshot');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Congelando Parecer...';
  }

  try {
    const res = await fetch('/reforma-tributaria/salvar-snapshot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Falha ao congelar snapshot');
    }
    const data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Parecer Congelado', `Versão v${data.versao} criada e gravada no histórico.`, 'success');
    }
    setTimeout(() => window.location.reload(), 1200);
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<i class="fa-solid fa-stamp"></i> Congelar Parecer Técnico (Snapshot)';
    }
  }
}

let _ultimaPropostaNormativa = null;

function recalcularTotalModalSync() {
  const cbs = parseFloat(document.getElementById('sync-input-cbs')?.value) || 0;
  const ibs = parseFloat(document.getElementById('sync-input-ibs')?.value) || 0;
  const totalEl = document.getElementById('sync-preview-total');
  if (totalEl) totalEl.textContent = `${(cbs + ibs).toFixed(2)}%`;
}

function fecharModalSyncNormas() {
  const modal = document.getElementById('modal-sync-normas');
  if (modal) modal.classList.add('hidden');
}

// Sincronizar Normas Oficiais (Passo 1: consulta IA/Senado e abre revisão para o contador)
async function sincronizarNormasOficiais() {
  const btn = document.getElementById('btn-sync-normas');
  const original = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Consultando normas...';
  }

  try {
    const res = await fetch('/reforma-tributaria/consultar-normas-ia');
    if (!res.ok) throw new Error('Falha ao consultar atualizações normativas');
    const data = await res.json();
    const atuais = data.parametros_atuais || {};
    const prop = data.proposta || {};
    _ultimaPropostaNormativa = prop;

    document.getElementById('sync-modal-titulo-norma').textContent = prop.titulo || 'Atualização Normativa';
    document.getElementById('sync-modal-fonte').textContent = `${prop.fonte_normativa || ''} (Versão ${prop.versao || ''})`;
    const badgeOrigem = document.getElementById('sync-modal-badge-origem');
    if (badgeOrigem) {
      badgeOrigem.textContent = prop.origem_busca === 'IA_LEGISLATIVA'
        ? `IA + Senado (${prop.materias_senado_encontradas || 0} PRS)`
        : 'Pacote Oficial Local';
    }

    document.getElementById('sync-input-cbs').value = Number(prop.aliquota_cbs ?? 10.5).toFixed(2);
    document.getElementById('sync-input-ibs').value = Number(prop.aliquota_ibs ?? 17.7).toFixed(2);
    document.getElementById('sync-input-otimista').value = Number(prop.aliquota_otimista ?? 26.5).toFixed(2);
    document.getElementById('sync-input-estressado').value = Number(prop.aliquota_estressada ?? 29.5).toFixed(2);

    document.getElementById('sync-atual-cbs').textContent = `Atual: ${Number(atuais.aliquota_cbs ?? 0).toFixed(2)}%`;
    document.getElementById('sync-atual-ibs').textContent = `Atual: ${Number(atuais.aliquota_ibs ?? 0).toFixed(2)}%`;
    document.getElementById('sync-atual-otimista').textContent = `Atual: ${Number(atuais.aliquota_otimista ?? 0).toFixed(2)}%`;
    document.getElementById('sync-atual-estressado').textContent = `Atual: ${Number(atuais.aliquota_estressada ?? 0).toFixed(2)}%`;

    const lista = document.getElementById('sync-modal-resumo-lista');
    if (lista) {
      lista.innerHTML = '';
      (prop.resumo_alteracoes || []).forEach(item => {
        const li = document.createElement('li');
        li.textContent = item;
        lista.appendChild(li);
      });
    }

    recalcularTotalModalSync();
    document.getElementById('modal-sync-normas')?.classList.remove('hidden');
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  }
}

// Passo 2: confirma e grava os valores revisados no banco
async function confirmarAplicacaoNormas() {
  const cbs = parseFloat(document.getElementById('sync-input-cbs')?.value);
  const ibs = parseFloat(document.getElementById('sync-input-ibs')?.value);
  const otimista = parseFloat(document.getElementById('sync-input-otimista')?.value);
  const estressado = parseFloat(document.getElementById('sync-input-estressado')?.value);

  if (isNaN(cbs) || isNaN(ibs) || cbs <= 0 || ibs <= 0) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Informe alíquotas válidas para CBS e IBS.', 'warning');
    }
    return;
  }

  const btn = document.getElementById('btn-confirmar-sync-normas');
  const original = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Aplicando...';
  }

  try {
    const res = await fetch('/reforma-tributaria/sincronizar-normas', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        aliquota_cbs: cbs,
        aliquota_ibs: ibs,
        aliquota_otimista: isNaN(otimista) ? 26.5 : otimista,
        aliquota_estressada: isNaN(estressado) ? 29.5 : estressado,
        versao: _ultimaPropostaNormativa?.versao,
        titulo: _ultimaPropostaNormativa?.titulo,
        resumo_alteracoes: _ultimaPropostaNormativa?.resumo_alteracoes
      })
    });

    if (!res.ok) throw new Error('Falha ao aplicar normas');
    const data = await res.json();
    fecharModalSyncNormas();

    if (typeof showToast === 'function') {
      showToast('Normas Atualizadas', `Base normativa ${data.versao} aplicada (CBS ${data.aliquota_cbs}% + IBS ${data.aliquota_ibs}%). Clientes impactados: ${data.clientes_impactados_total}.`, 'success');
    }
    const bVersao = document.getElementById('badge-versao-norma');
    if (bVersao) bVersao.textContent = data.versao;
    const bIva = document.getElementById('badge-iva-padrao');
    if (bIva) bIva.textContent = `${data.aliquota_iva_padrao}%`;
    const bCbsIbs = document.getElementById('badge-cbs-ibs');
    if (bCbsIbs && data.aliquota_cbs !== undefined && data.aliquota_ibs !== undefined) {
      bCbsIbs.textContent = `(CBS ${data.aliquota_cbs}% + IBS ${data.aliquota_ibs}%)`;
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  }
}

// Toggle Portal do Cliente
async function togglePortalCliente(simulacaoId) {
  try {
    const res = await fetch(`/reforma-tributaria/simulacao/${simulacaoId}/toggle-portal`, { method: 'POST' });
    if (!res.ok) throw new Error('Falha ao alterar status no portal');
    const data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Portal Atualizado', `Parecer agora está ${data.liberado_portal ? 'VISÍVEL' : 'OCULTO'} para o cliente.`, 'info');
    }
    setTimeout(() => window.location.reload(), 800);
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  }
}

// Homologar Parecer Técnico
async function homologarParecer(simulacaoId) {
  const confirma = await showConfirm(
    'Deseja assinar e homologar tecnicamente este parecer como Responsável Técnico do escritório?',
    'Homologar Parecer'
  );
  if (!confirma) return;

  try {
    const res = await fetch(`/reforma-tributaria/simulacao/${simulacaoId}/homologar`, { method: 'POST' });
    if (!res.ok) throw new Error('Falha ao homologar parecer');
    if (typeof showToast === 'function') {
      showToast('Parecer Homologado', 'Parecer certificado e assinado digitalmente.', 'success');
    }
    setTimeout(() => window.location.reload(), 800);
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  }
}

// Excluir Parecer Técnico Não Homologado
async function excluirParecer(simulacaoId, titulo, versao) {
  const confirma = await showConfirm(
    `Deseja realmente excluir o parecer "${titulo || 'Diagnóstico'}" (v${versao})? Esta ação não poderá ser desfeita.`,
    'Excluir Parecer'
  );
  if (!confirma) return;

  try {
    const res = await fetch(`/reforma-tributaria/simulacao/${simulacaoId}`, { method: 'DELETE' });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Falha ao excluir parecer');
    }
    if (typeof showToast === 'function') {
      showToast('Parecer Excluído', 'O parecer foi removido com sucesso.', 'success');
    }
    setTimeout(() => window.location.reload(), 800);
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  }
}

// Carregar Snapshot existente na tela
async function carregarSnapshotNaTela(simulacaoId) {
  if (typeof showToast === 'function') {
    showToast('Carregando...', 'Buscando dados da versão arquivada.', 'info');
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
