/**
 * Estado Global compartilhado do Módulo da Reforma Tributária.
 * Mantido no escopo window para garantir compatibilidade retroativa com Vanilla JS.
 */
var ultimoResultadoSimulacao = null;
var clienteAtualSelecionado = null;
var modoOperacaoAtivo = 'rapido';
var anoTransicaoAtivo = 2033;
var checklistAtual = null;
var ultimaPropostaExtracao = null;
var tipoRelatorioForcadoUpload = null;
var atividadeForcadaChecklist = null;
var sistemaOrigemUpload = null;

// Inicialização automática ao carregar a página
window.addEventListener('DOMContentLoaded', () => {
  if (typeof recalcularComposicaoCreditos === 'function') {
    recalcularComposicaoCreditos('init');
  }
});
