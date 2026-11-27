/**
 * Funções de upload, reprocessamento e remoção de relatórios contábeis.
 */

function fazerUploadPorSistema(sistema) {
  sistemaOrigemUpload = sistema;
  tipoRelatorioForcadoUpload = null;
  document.getElementById('input-multi-relatorios').click();
}

function fazerUploadDireto(tipoForcado) {
  tipoRelatorioForcadoUpload = tipoForcado;
  sistemaOrigemUpload = null;
  document.getElementById('input-multi-relatorios').click();
}

async function aoSelecionarArquivosMulti(inputElement) {
  const clienteId = document.getElementById('f-cliente-id').value;
  if (!clienteId) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Selecione uma empresa antes de anexar relatórios.', 'warning');
    }
    inputElement.value = '';
    return;
  }

  const files = inputElement.files;
  if (!files || files.length === 0) return;

  const formData = new FormData();
  for (let i = 0; i < files.length; i++) {
    formData.append('arquivos', files[i]);
  }
  // Se houver apenas 1 arquivo e tipo específico forçado, envia; se forem múltiplos, cada um será classificado individualmente
  if (files.length === 1 && tipoRelatorioForcadoUpload) {
    formData.append('tipo_relatorio', tipoRelatorioForcadoUpload);
  }
  if (sistemaOrigemUpload) {
    formData.append('sistema_origem', sistemaOrigemUpload);
  }
  tipoRelatorioForcadoUpload = null;
  sistemaOrigemUpload = null;

  const btnAnexar = document.getElementById('btn-anexar-relatorios');
  const textoOriginal = btnAnexar ? btnAnexar.innerHTML : '';
  if (btnAnexar) {
    btnAnexar.disabled = true;
    btnAnexar.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Processando e Extraindo...';
  }

  try {
    const res = await fetch(`/reforma-tributaria/cliente/${clienteId}/upload-relatorios`, {
      method: 'POST',
      body: formData
    });

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || 'Falha ao enviar relatórios');
    }

    const data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Relatórios Processados', data.mensagem, 'success');
    }

    if (typeof carregarChecklistRelatorios === 'function') {
      await carregarChecklistRelatorios(clienteId);
    }

    if (data.proposta_conferencia) {
      const propDados = data.proposta_conferencia.dados_consolidados || {};
      if (propDados.faturamento_anual_total) {
        document.getElementById('f-receita-bruta').value = propDados.faturamento_anual_total;
      }
      if (propDados.despesas_folha_salarios) {
        document.getElementById('f-folha-salarios').value = propDados.despesas_folha_salarios;
      }
      if (propDados.compras_insumos_com_credito) {
        document.getElementById('f-compras-insumos').value = propDados.compras_insumos_com_credito;
      }
      if (propDados.aliquota_efetiva_consumo_atual) {
        document.getElementById('f-aliquota-atual').value = propDados.aliquota_efetiva_consumo_atual;
      } else if (propDados.aliquota_das_atual) {
        document.getElementById('f-aliquota-atual').value = propDados.aliquota_das_atual;
      } else if (propDados.aliquota_iss_atual) {
        document.getElementById('f-aliquota-atual').value = propDados.aliquota_iss_atual;
      }
      if (propDados.percentual_b2b !== undefined) {
        document.getElementById('f-perc-vendas-b2b').value = propDados.percentual_b2b;
        document.getElementById('f-perc-vendas-b2c').value = Math.max(0, 100 - propDados.percentual_b2b);
      }
      if (propDados.percentual_compras_simples !== undefined) {
        document.getElementById('f-perc-fornecedores-simples').value = propDados.percentual_compras_simples;
      }
      if (typeof abrirModalConferencia === 'function') {
        abrirModalConferencia(data.proposta_conferencia);
      }
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro no Upload', err.message, 'error');
    }
  } finally {
    if (btnAnexar) {
      btnAnexar.disabled = false;
      btnAnexar.innerHTML = textoOriginal;
    }
    inputElement.value = '';
  }
}

async function reprocessarRelatoriosCliente() {
  const clienteId = document.getElementById('f-cliente-id').value;
  if (!clienteId) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Selecione uma empresa antes de reprocessar relatórios.', 'warning');
    }
    return;
  }

  const btn = document.getElementById('btn-reprocessar-relatorios');
  const textoOrig = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin text-emerald-400"></i> Reprocessando...';
  }

  try {
    const res = await fetch(`/reforma-tributaria/cliente/${clienteId}/reprocessar-relatorios`, {
      method: 'POST'
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Falha ao reprocessar relatórios.');
    }

    const data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Relatórios Reprocessados', data.mensagem, 'success');
    }
    if (typeof carregarChecklistRelatorios === 'function') {
      await carregarChecklistRelatorios(clienteId);
    }

    if (data.proposta_conferencia) {
      const propDados = data.proposta_conferencia.dados_consolidados || {};
      const setVal = (id, val) => {
        const el = document.getElementById(id);
        if (el && val !== undefined && val !== null) el.value = val;
      };
      setVal('f-receita-bruta', propDados.faturamento_anual_total);
      setVal('f-folha-salarios', propDados.despesas_folha_salarios);
      setVal('f-compras-insumos', propDados.compras_insumos_com_credito);
      setVal('f-aliquota-atual', propDados.aliquota_efetiva_consumo_atual || propDados.aliquota_das_atual || propDados.aliquota_iss_atual);
      if (propDados.percentual_b2b !== undefined) {
        setVal('f-perc-vendas-b2b', propDados.percentual_b2b);
        setVal('f-perc-vendas-b2c', Math.max(0, 100 - propDados.percentual_b2b));
      }
      if (propDados.percentual_compras_simples !== undefined) {
        setVal('f-perc-fornecedores-simples', propDados.percentual_compras_simples);
      }
      if (typeof abrirModalConferencia === 'function') {
        abrirModalConferencia(data.proposta_conferencia);
      }
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro ao Reprocessar', err.message, 'error');
    }
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = textoOrig;
    }
  }
}

async function removerRelatorioAnexado(relatorioId) {
  const clienteId = document.getElementById('f-cliente-id').value;
  if (!clienteId || !relatorioId) return;

  const confirma = await showConfirm(
    'Deseja realmente remover este relatório do dossiê do cliente? Os dados extraídos associados a ele serão recalculados.',
    'Excluir Relatório'
  );
  if (!confirma) return;

  try {
    const res = await fetch(`/reforma-tributaria/cliente/${clienteId}/relatorios/${relatorioId}`, {
      method: 'DELETE'
    });
    if (!res.ok) throw new Error('Falha ao excluir relatório');
    const data = await res.json();
    if (typeof showToast === 'function') {
      showToast('Relatório Removido', data.mensagem, 'info');
    }
    if (typeof carregarChecklistRelatorios === 'function') {
      await carregarChecklistRelatorios(clienteId);
    }
    if (data.proposta_conferencia) {
      ultimaPropostaExtracao = data.proposta_conferencia;
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', err.message, 'error');
    }
  }
}
