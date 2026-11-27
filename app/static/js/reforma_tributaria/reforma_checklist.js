/**
 * Funções de gestão do checklist inteligente de relatórios e documentação contábil.
 */

async function carregarChecklistRelatorios(clienteId, atividadeSelecionada = null) {
  if (!clienteId) return;
  const badgeStatus = document.getElementById('badge-checklist-status');
  if (badgeStatus) badgeStatus.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Verificando...';

  try {
    const ativParam = atividadeSelecionada || atividadeForcadaChecklist;
    const isSimp = (typeof modoOperacaoAtivo !== 'undefined' && modoOperacaoAtivo === 'rapido');
    let url = `/reforma-tributaria/cliente/${clienteId}/checklist-relatorios?simplificado=${isSimp}`;
    if (ativParam) {
      url += `&atividade=${encodeURIComponent(ativParam)}`;
    }

    const res = await fetch(url);
    if (!res.ok) throw new Error('Falha ao carregar checklist');
    const data = await res.json();
    checklistAtual = data;

    // Sincroniza o dropdown de perfil se não estiver forçado manualmente
    const selectAtiv = document.getElementById('select-perfil-atividade');
    if (selectAtiv && !atividadeForcadaChecklist && data.tipo_atividade) {
      selectAtiv.value = data.tipo_atividade;
    }

    if (badgeStatus) {
      if (data.checklist_completo) {
        badgeStatus.className = 'text-[11px] px-2.5 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold';
        badgeStatus.innerHTML = `<i class="fa-solid fa-circle-check text-emerald-400 mr-1"></i> 100% dos relatórios obrigatórios enviados`;
      } else {
        badgeStatus.className = 'text-[11px] px-2.5 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
        badgeStatus.innerHTML = `<i class="fa-solid fa-clock mr-1"></i> ${data.total_obrigatorios_enviados} de ${data.total_obrigatorios} obrigatórios enviados (${data.percentual_conclusao}%)`;
      }
    }

    atualizarCardsSistemas(data.checklist);
    renderizarArquivosAnexados(data.relatorios_enviados || []);
    renderizarChecklistDinamico(data);
    if (typeof sincronizarMiniResumoSimplificado === 'function') {
      sincronizarMiniResumoSimplificado();
    }
  } catch (err) {
    console.error('Erro no checklist:', err);
    if (badgeStatus) badgeStatus.textContent = 'Checklist pronto para anexos';
  }
}

function renderizarChecklistDinamico(data) {
  if (!data || !data.checklist) return;

  const regime = data.regime || 'SIMPLES NACIONAL';
  const isSimples = regime.includes('SIMPLES') || regime.includes('MEI');

  const tagRegime = document.getElementById('tag-regime-checklist');
  const tituloChecklist = document.getElementById('titulo-checklist-solicitados');
  const subtituloChecklist = document.getElementById('subtitulo-checklist-solicitados');
  const gridItens = document.getElementById('grid-itens-checklist-solicitados');
  const listaOpcionais = document.getElementById('lista-relatorios-opcionais');
  const qtdOpcionais = document.getElementById('qtd-opcionais');

  if (tagRegime) tagRegime.textContent = regime;
  const tipoAtiv = data.tipo_atividade || '';
  const ativLabel = tipoAtiv === 'INDUSTRIA' ? 'Indústria' : (tipoAtiv === 'COMERCIO' ? 'Comércio' : (tipoAtiv === 'MISTO' ? 'Atividade Mista (Indústria/Serviços)' : 'Prestador de Serviços'));
  if (tituloChecklist) {
    tituloChecklist.textContent = isSimples 
      ? `Relatórios Solicitados pelo Sistema: Simples Nacional • ${ativLabel}` 
      : `Relatórios Solicitados pelo Sistema: ${regime} • ${ativLabel}`;
  }
  if (subtituloChecklist) {
    subtituloChecklist.textContent = tipoAtiv === 'INDUSTRIA'
      ? 'Para indústrias, o sistema requer o Balancete, Relatório de Saídas (faturamento de produtos e B2B/B2C), Relatório de Entradas (insumos com crédito de IBS/CBS) e o Resumo Mensal da Folha.'
      : (tipoAtiv === 'MISTO' 
        ? 'Para empresas com atividade mista, o sistema requer Saídas de mercadorias, Serviços prestados, Entradas de insumos, Folha e Balancete.'
        : 'Envie os relatórios contábeis e fiscais solicitados para alimentar automaticamente o Dossiê da Reforma Tributária.');
  }

  // Divide entre obrigatórios e opcionais
  const obrigatorios = data.checklist.filter(it => it.obrigatorio);
  const opcionais = data.checklist.filter(it => !it.obrigatorio);

  if (gridItens) {
    gridItens.innerHTML = obrigatorios.map((item, idx) => {
      let icon = 'fa-file-lines text-sky-400';
      if (item.id === 'PGDAS_EXTRATO') icon = 'fa-file-invoice-dollar text-amber-400';
      else if (item.id === 'DOMINIO_BALANCETE') icon = 'fa-scale-balanced text-indigo-400';
      else if (item.id === 'DOMINIO_SAIDAS') icon = 'fa-truck-ramp-box text-emerald-400';
      else if (item.id === 'DOMINIO_ENTRADAS' || item.id === 'JETTAX_ENTRADAS') icon = 'fa-boxes-packing text-cyan-400';
      else if (item.id === 'DOMINIO_FOLHA') icon = 'fa-people-group text-violet-400';
      else if (item.id === 'FATURAMENTO_DESTINATARIOS' || item.id === 'A10_FATURAMENTO' || item.id === 'DOMINIO_SERVICOS') icon = 'fa-users-between-lines text-teal-400';
      else if (item.id === 'DOMINIO_DRE') icon = 'fa-chart-pie text-cyan-400';

      const enviado = item.enviado;
      return `
        <div class="p-3.5 rounded-xl bg-slate-800/80 border ${enviado ? 'border-emerald-600/50 bg-emerald-950/10' : 'border-slate-700 hover:border-slate-600'} flex flex-col justify-between transition-all shadow-sm">
          <div>
            <div class="flex items-start justify-between gap-2 mb-2">
              <div class="flex items-center gap-2">
                <div class="w-7 h-7 rounded-lg bg-slate-900 border border-slate-700 flex items-center justify-center shrink-0">
                  <i class="fa-solid ${icon} text-xs"></i>
                </div>
                <h5 class="text-xs font-bold text-white leading-tight">
                  ${idx + 1}. ${item.titulo}
                </h5>
              </div>
            </div>
            <p class="text-[11px] text-slate-300 leading-snug line-clamp-2 mb-2">
              ${item.descricao}
            </p>
            <div class="text-[10px] text-slate-400 flex items-center gap-1 mb-2.5">
              <i class="fa-solid fa-folder-tree text-slate-500"></i>
              <span class="truncate">${item.caminho_exportacao || item.sistema}</span>
            </div>
          </div>
          <div class="pt-2 border-t border-slate-700/60 flex items-center justify-between">
            ${enviado ? `
              <span class="text-[10px] font-semibold text-emerald-300 bg-emerald-950/80 border border-emerald-700/60 px-2 py-0.5 rounded-full flex items-center gap-1 truncate max-w-[170px]" title="${item.arquivo_nome || 'Arquivo anexado'}">
                <i class="fa-solid fa-check text-emerald-400 shrink-0"></i>
                <span class="truncate">${item.arquivo_nome || 'Anexado'}</span>
              </span>
              <button type="button" onclick="fazerUploadDireto('${item.id}')" class="text-[11px] text-slate-400 hover:text-white flex items-center gap-1 font-medium transition-colors" title="Substituir ou enviar nova versão">
                <i class="fa-solid fa-arrow-rotate-right text-[10px]"></i> Trocar
              </button>
            ` : `
              <span class="text-[10px] font-semibold text-amber-300 bg-amber-950/80 border border-amber-700/60 px-2 py-0.5 rounded-full flex items-center gap-1">
                <i class="fa-solid fa-clock text-amber-400"></i> Obrigatório
              </span>
              <button type="button" onclick="fazerUploadDireto('${item.id}')" class="px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 border border-indigo-400/30 text-white text-[11px] font-semibold flex items-center gap-1 shadow-sm transition-colors">
                <i class="fa-solid fa-cloud-arrow-up text-[10px]"></i> Anexar
              </button>
            `}
          </div>
        </div>
      `;
    }).join('');
  }

  if (qtdOpcionais) qtdOpcionais.textContent = opcionais.length;
  const containerOpcionais = document.getElementById('container-relatorios-opcionais');
  if (containerOpcionais) {
    if (opcionais.length === 0) {
      containerOpcionais.classList.add('hidden');
    } else {
      containerOpcionais.classList.remove('hidden');
    }
  }
  if (listaOpcionais) {
    if (opcionais.length === 0) {
      listaOpcionais.innerHTML = '<p class="text-xs text-slate-400 col-span-2">Nenhum relatório opcional cadastrado.</p>';
    } else {
      listaOpcionais.innerHTML = opcionais.map(item => {
        const enviado = item.enviado;
        return `
          <div class="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between text-xs">
            <div class="truncate mr-2">
              <span class="font-medium text-slate-200 block truncate text-[11px]">${item.titulo}</span>
              <span class="text-[10px] text-slate-400 block truncate">${item.motivo_recomendado || item.descricao}</span>
            </div>
            <div class="flex items-center gap-2 shrink-0">
              ${enviado ? `
                <span class="text-[10px] font-semibold text-emerald-300 bg-emerald-950/80 border border-emerald-700/60 px-2 py-0.5 rounded-full flex items-center gap-1">
                  <i class="fa-solid fa-check text-emerald-400"></i> Anexado
                </span>
              ` : `
                <button type="button" onclick="fazerUploadDireto('${item.id}')" class="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 text-[10px] font-semibold flex items-center gap-1 transition-colors">
                  <i class="fa-solid fa-cloud-arrow-up"></i> Anexar Opcional
                </button>
              `}
            </div>
          </div>
        `;
      }).join('');
    }
  }
}

function toggleRelatoriosOpcionais() {
  const lista = document.getElementById('lista-relatorios-opcionais');
  const icone = document.getElementById('icone-toggle-opcionais');
  if (!lista || !icone) return;

  const isHidden = lista.classList.contains('hidden');
  if (isHidden) {
    lista.classList.remove('hidden');
    icone.className = 'fa-solid fa-chevron-down text-[10px]';
  } else {
    lista.classList.add('hidden');
    icone.className = 'fa-solid fa-chevron-right text-[10px]';
  }
}

function copiarSolicitacaoCliente() {
  if (!checklistAtual || !checklistAtual.checklist) {
    if (typeof showToast === 'function') {
      showToast('Atenção', 'Selecione uma empresa primeiro para gerar a solicitação.', 'warning');
    }
    return;
  }

  const clienteNome = checklistAtual.razao_social || 'Empresa';
  const regime = checklistAtual.regime || 'Simples Nacional';
  const obrigatorios = checklistAtual.checklist.filter(it => it.obrigatorio && !it.enviado);

  let texto = `*Solicitação de Relatórios - Diagnóstico da Reforma Tributária (EC 132/2023)*\n\n`;
  texto += `Olá! Para realizarmos a auditoria dos impactos da Reforma Tributária da *${clienteNome}* (${regime}), precisamos dos seguintes relatórios contábeis/fiscais (últimos 12 meses):\n\n`;

  if (obrigatorios.length === 0) {
    texto += `✅ Todos os relatórios obrigatórios já foram enviados! Muito obrigado.\n`;
  } else {
    obrigatorios.forEach((it, idx) => {
      texto += `*${idx + 1}. ${it.titulo}*\n`;
      texto += `   ↳ _Finalidade:_ ${it.descricao}\n`;
      if (it.caminho_exportacao) {
        texto += `   ↳ _Onde emitir:_ ${it.caminho_exportacao}\n`;
      }
      texto += `\n`;
    });
    texto += `Com estes documentos conseguimos apurar com precisão a base de cálculo dos novos tributos (IBS e CBS) e simular a melhor estratégia entre o Simples Tradicional e o Simples Misto.\n\n`;
    texto += `Por gentileza, envie os arquivos em formato PDF ou Excel. Qualquer dúvida, estamos à disposição!`;
  }

  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(texto).then(() => {
      if (typeof showToast === 'function') {
        showToast('Solicitação Copiada!', 'Mensagem copiada para a área de transferência. Cole no WhatsApp do cliente.', 'success');
      }
    }).catch(() => {
      fallbackCopiarTexto(texto);
    });
  } else {
    fallbackCopiarTexto(texto);
  }
}

function fallbackCopiarTexto(texto) {
  const textArea = document.createElement('textarea');
  textArea.value = texto;
  textArea.style.position = 'fixed';
  textArea.style.left = '-9999px';
  document.body.appendChild(textArea);
  textArea.focus();
  textArea.select();
  try {
    document.execCommand('copy');
    if (typeof showToast === 'function') {
      showToast('Solicitação Copiada!', 'Mensagem copiada para a área de transferência.', 'success');
    }
  } catch (err) {
    if (typeof showToast === 'function') {
      showToast('Erro', 'Não foi possível copiar automaticamente para a área de transferência.', 'error');
    }
  }
  document.body.removeChild(textArea);
}

function atualizarCardsSistemas(itensChecklist) {
  if (!itensChecklist) return;

  // 1. CARDS DEDICADOS AO SIMPLES NACIONAL
  const itemPgdas = itensChecklist.find(it => it.id === 'PGDAS_EXTRATO');
  const pgdasEnviado = !!(itemPgdas && itemPgdas.enviado);
  const badgePgdas = document.getElementById('badge-status-pgdas');
  if (badgePgdas) {
    badgePgdas.className = pgdasEnviado 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
    badgePgdas.innerHTML = pgdasEnviado 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : '<i class="fa-solid fa-circle-exclamation text-amber-400 mr-1"></i> Pendente';
  }

  const itemBalancete = itensChecklist.find(it => it.id === 'DOMINIO_BALANCETE');
  const balEnviado = !!(itemBalancete && itemBalancete.enviado);
  const badgeBal = document.getElementById('badge-status-balancete');
  if (badgeBal) {
    badgeBal.className = balEnviado 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
    badgeBal.innerHTML = balEnviado 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : '<i class="fa-solid fa-circle-exclamation text-amber-400 mr-1"></i> Pendente';
  }

  const itemServ = itensChecklist.find(it => it.id === 'DOMINIO_SERVICOS' || it.id === 'FATURAMENTO_DESTINATARIOS');
  const servEnviado = !!(itemServ && itemServ.enviado);
  const badgeServ = document.getElementById('badge-status-servicos');
  if (badgeServ) {
    badgeServ.className = servEnviado 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
    badgeServ.innerHTML = servEnviado 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : '<i class="fa-solid fa-circle-exclamation text-amber-400 mr-1"></i> Pendente';
  }

  // 2. CARDS PADRONIZADOS DO DOMÍNIO PARA LUCRO PRESUMIDO E REAL
  const badgeDomBal = document.getElementById('badge-status-dominio-balancete');
  if (badgeDomBal) {
    badgeDomBal.className = balEnviado 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
    badgeDomBal.innerHTML = balEnviado 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : '<i class="fa-solid fa-circle-exclamation text-amber-400 mr-1"></i> Pendente';
  }

  const badgeDomServ = document.getElementById('badge-status-dominio-servicos');
  if (badgeDomServ) {
    badgeDomServ.className = servEnviado 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-950 text-amber-300 border border-amber-700 font-semibold';
    badgeDomServ.innerHTML = servEnviado 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : '<i class="fa-solid fa-circle-exclamation text-amber-400 mr-1"></i> Pendente';
  }

  const itemDre = itensChecklist.find(it => it.id === 'DOMINIO_DRE');
  const dreEnviada = !!(itemDre && itemDre.enviado);
  const badgeDomDre = document.getElementById('badge-status-dominio-dre');
  if (badgeDomDre) {
    badgeDomDre.className = dreEnviada 
      ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700 font-semibold' 
      : 'text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400 border border-slate-700 font-semibold';
    badgeDomDre.innerHTML = dreEnviada 
      ? '<i class="fa-solid fa-check text-emerald-400 mr-1"></i> Anexado' 
      : 'Opcional';
  }
}

function renderizarArquivosAnexados(relatorios) {
  const container = document.getElementById('container-arquivos-anexados');
  const lista = document.getElementById('lista-arquivos-anexados');
  const badgeTotal = document.getElementById('badge-total-anexados');

  if (!container || !lista || !badgeTotal) return;

  if (!relatorios || relatorios.length === 0) {
    container.classList.add('hidden');
    lista.innerHTML = '';
    badgeTotal.textContent = '0';
    return;
  }

  container.classList.remove('hidden');
  badgeTotal.textContent = relatorios.length;

  lista.innerHTML = relatorios.map(rel => {
    const isUrl = rel.storage_path && rel.storage_path.startsWith('http');
    return `
      <div class="p-2.5 rounded-xl bg-slate-800/70 border border-slate-700 flex items-center justify-between text-xs hover:border-slate-600 transition-colors shadow-sm">
        <div class="flex items-center gap-2 overflow-hidden mr-2">
          <i class="fa-solid fa-file-pdf text-rose-400 shrink-0 text-sm"></i>
          <div class="truncate">
            <span class="font-semibold text-white block truncate text-[11px]" title="${rel.nome_arquivo}">${rel.nome_arquivo}</span>
            <span class="text-[10px] text-slate-400 block">${rel.sistema_origem || 'Origem'} • ${rel.enviado_em || 'Recente'}</span>
          </div>
        </div>
        <div class="flex items-center gap-1.5 shrink-0">
          ${isUrl ? `
            <a href="${rel.storage_path}" target="_blank" rel="noopener noreferrer" class="p-1 rounded text-slate-400 hover:text-sky-300 hover:bg-slate-700" title="Visualizar documento">
              <i class="fa-solid fa-arrow-up-right-from-square text-xs"></i>
            </a>
          ` : ''}
          <button type="button" onclick="removerRelatorioAnexado('${rel.id}')" class="p-1 rounded text-slate-400 hover:text-rose-400 hover:bg-slate-700" title="Excluir relatório">
            <i class="fa-solid fa-trash-can text-xs"></i>
          </button>
        </div>
      </div>
    `;
  }).join('');
}
