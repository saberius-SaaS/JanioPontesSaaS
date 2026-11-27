/**
 * Funções de UI, formatação e alternância de modos visuais da Reforma Tributária.
 */

function alternarModoOperacao(modo) {
  modoOperacaoAtivo = modo;
  const btnRapido = document.getElementById('btn-modo-rapido');
  const btnAvancado = document.getElementById('btn-modo-avancado');
  const cardSimplificado = document.getElementById('card-simplificado-gerar');
  const containerAvancado = document.getElementById('container-parametros-avancados');
  const descModo = document.getElementById('desc-modo-ativo');

  if (modo === 'rapido') {
    if (btnRapido) {
      btnRapido.className = 'px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center gap-2 bg-indigo-600 text-white shadow';
    }
    if (btnAvancado) {
      btnAvancado.className = 'px-3.5 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white transition-all flex items-center gap-2';
    }
    if (cardSimplificado) cardSimplificado.classList.remove('hidden');
    if (containerAvancado) containerAvancado.classList.add('hidden');
    if (descModo) descModo.textContent = 'Modo Simplificado: Selecione a empresa, anexe os relatórios e gere o parecer oficial.';
  } else {
    if (btnRapido) {
      btnRapido.className = 'px-3.5 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white transition-all flex items-center gap-2';
    }
    if (btnAvancado) {
      btnAvancado.className = 'px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center gap-2 bg-indigo-600 text-white shadow';
    }
    if (cardSimplificado) cardSimplificado.classList.add('hidden');
    if (containerAvancado) containerAvancado.classList.remove('hidden');
    if (descModo) descModo.textContent = 'Modo Completo: Acesso livre a todos os parâmetros contábeis manuais, sliders e simulação de cenários.';
  }

  // Recarrega o checklist do cliente com base no modo
  const clienteId = document.getElementById('f-cliente-id')?.value;
  if (clienteId && typeof carregarChecklistRelatorios === 'function') {
    carregarChecklistRelatorios(clienteId);
  }
}

// Formatação BRL
function formatarBRL(valor) {
  if (isNaN(valor) || valor === null || valor === undefined) return 'R$ 0,00';
  return Number(valor).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function formatarPercentual(valor) {
  if (isNaN(valor) || valor === null || valor === undefined) return '0,00%';
  return Number(valor).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + '%';
}

// Normalização e Padronização de Regimes Tributários
function normalizarRegimeTexto(r) {
  if (!r) return 'SIMPLES NACIONAL';
  const u = String(r).trim().toUpperCase();
  if (u.includes('SIMPLES')) return 'SIMPLES NACIONAL';
  if (u.includes('REAL')) return 'LUCRO REAL';
  if (u.includes('PRESUMIDO')) return 'LUCRO PRESUMIDO';
  if (u.includes('MEI')) return 'MEI';
  return r;
}

// Atualização e renderização do Enquadramento Setorial & CNAE
function atualizarExibicaoCnaeESetor(cliente) {
  const cnaeInput = document.getElementById('f-cnae');
  const dispCnae = document.getElementById('disp-empresa-cnae');
  if (!dispCnae) return;

  const cnae = cliente.cnae || '';
  const cnaeDesc = cliente.cnae_descricao || '';
  const setorSugerido = cliente.setor_sugerido || 'GERAL';
  const regras = cliente.regras_setor || {};
  const reducao = regras.percentual_reducao || 0;
  const cnaesSec = cliente.cnaes_secundarios || [];

  if (cnaeInput) {
    cnaeInput.value = cnae;
  }

  let badgeColor = 'bg-slate-800 text-slate-300 border-slate-700';
  let badgeIcon = 'fa-tag';
  if (setorSugerido === 'SAUDE') {
    badgeColor = 'bg-emerald-950/80 text-emerald-300 border-emerald-600';
    badgeIcon = 'fa-heart-pulse';
  } else if (setorSugerido === 'EDUCACAO') {
    badgeColor = 'bg-sky-950/80 text-sky-300 border-sky-600';
    badgeIcon = 'fa-graduation-cap';
  } else if (setorSugerido === 'PROFISSAO_REGULAMENTADA') {
    badgeColor = 'bg-amber-950/80 text-amber-300 border-amber-600';
    badgeIcon = 'fa-scale-balanced';
  } else if (setorSugerido === 'IMOBILIARIO') {
    badgeColor = 'bg-indigo-950/80 text-indigo-300 border-indigo-600';
    badgeIcon = 'fa-building';
  }

  const reducaoTexto = reducao > 0 ? `(-${reducao.toFixed(0)}%)` : '';
  const nomeSetor = regras.nome || setorSugerido;

  let html = `
    <div class="flex items-center gap-1.5 flex-wrap">
      <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-bold border ${badgeColor}" title="${regras.amparo_legal || ''}">
        <i class="fa-solid ${badgeIcon} text-[10px]"></i>
        <span>${nomeSetor} ${reducaoTexto}</span>
      </span>
      ${cnae ? `<span class="text-[11px] font-mono text-slate-300" title="${cnaeDesc}">CNAE: ${cnae}</span>` : '<span class="text-[11px] text-slate-400">Sem CNAE</span>'}
    </div>
  `;

  if (cnaesSec && cnaesSec.length > 0) {
    html += `
      <div class="mt-1">
        <select onchange="aoTrocarCnaeAtividade(this.value)" class="w-full bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5 text-[10px] text-slate-300 max-w-full truncate focus:outline-none focus:border-indigo-500 cursor-pointer">
          <option value="${cnae}">Principal: ${cnae} - ${cnaeDesc ? cnaeDesc.substring(0, 32) + '...' : 'Atividade Primária'}</option>
          ${cnaesSec.map(sec => `
            <option value="${sec.codigo}">Secundária: ${sec.codigo} - ${sec.descricao ? sec.descricao.substring(0, 32) + '...' : ''} (${sec.setor})</option>
          `).join('')}
        </select>
      </div>
    `;
  }

  dispCnae.innerHTML = html;
}

function configurarCamposPorRegime(regime) {
  const regNorm = normalizarRegimeTexto(regime);
  const isSimples = regNorm.includes('SIMPLES') || regNorm === 'MEI';
  const blocoSimples = document.getElementById('bloco-campos-simples');
  const blocoLucro = document.getElementById('bloco-campos-lucro');
  const badgeModo = document.getElementById('badge-tipo-formulario');

  if (isSimples) {
    if (blocoSimples) blocoSimples.classList.remove('hidden');
    if (blocoLucro) blocoLucro.classList.add('hidden');
    if (badgeModo) {
      badgeModo.textContent = `Modo: ${regNorm}`;
      badgeModo.className = 'text-xs px-2.5 py-1 rounded-lg bg-emerald-950/70 border border-emerald-700 text-emerald-300 font-semibold';
    }
    const aliqInput = document.getElementById('f-aliquota-atual');
    if (aliqInput) aliqInput.placeholder = 'Ex: 9.34';
  } else {
    if (blocoSimples) blocoSimples.classList.add('hidden');
    if (blocoLucro) blocoLucro.classList.remove('hidden');
    if (badgeModo) {
      badgeModo.textContent = `Modo: ${regNorm}`;
      badgeModo.className = 'text-xs px-2.5 py-1 rounded-lg bg-indigo-950/70 border border-indigo-700 text-indigo-300 font-semibold';
    }
    const aliqInput = document.getElementById('f-aliquota-atual');
    if (aliqInput) aliqInput.placeholder = 'Ex: 14.25';
  }
}

function alternarPerfilAtividade(val) {
  atividadeForcadaChecklist = (val === 'AUTO') ? null : val;
  const clienteId = document.getElementById('select-cliente') ? document.getElementById('select-cliente').value : (document.getElementById('cliente-select') ? document.getElementById('cliente-select').value : null);
  if (clienteId && typeof carregarChecklistRelatorios === 'function') {
    carregarChecklistRelatorios(clienteId, atividadeForcadaChecklist);
  }
}
