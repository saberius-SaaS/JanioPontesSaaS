"""
Pacote de Modelos SQLAlchemy — JP SaaS
Importa todos os modelos para facilitar o uso e garantir que o Alembic os detecte.
"""
from app.models.base import Base, TenantMixin, gerar_uuid
from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.models.cliente import Cliente
from app.models.regra import RegraObrigacao
from app.models.tarefa import Tarefa, Protocolo, HistoricoTarefa, Solicitacao
from app.models.operacional import Workflow, LogSistema, FrequenciaAcesso, Configuracao
from app.models.perfil import Perfil
from app.models.tipo_tarefa import TipoTarefaAvulsa
from app.models.equipe import Equipe, UsuarioEquipe
from app.models.certificado import CertificadoDigital
from app.models.solicitacao_recorrente import SolicitacaoRecorrente
from app.models.tentativa_login import TentativaLogin
from app.models.documentos_societarios import LicencaLocalizacao, AlvaraSanitario, AVCB, InscricaoMunicipal, DocumentoRepositorioLegal
from app.models.balancete import BalanceteAnalise
from app.models.chat_cfo import SessaoChatCFO, MensagemChatCFO
from app.models.justificativa import TicketJustificativa
from app.models.obrigacao import Obrigacao
from app.models.processo_interno import ProcessoInterno, ProcessoAtuacao, PrioridadeProcesso, StatusProcesso, VisibilidadeProcesso
from app.models.resposta_rapida import RespostaRapida
from app.models.comunicacao_interna import (
    ComunicacaoInterna,
    ComunicacaoParticipante,
    ComunicacaoMensagem,
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante
)
from app.models.reforma_tributaria import (
    ParametrosReforma,
    ClienteDossieReforma,
    SimulacaoReforma
)
from app.models.ai_triage_keyword import AiTriageKeyword
from app.models.mei import (
    MeiParametroFiscal,
    MeiControleAnual,
    MeiMovimentacaoCaixa,
    MeiRelatorioMensal,
    MeiRegraClassificacao
)
from app.models.dominio import (
    DominioAgente,
    DominioComando,
    DominioSyncLote,
    DominioEmpresaVinculo,
    DominioFiscalResumoTributario,
    DominioApuracaoFiscal,
    DominioFolhaResumo,
    DominioContabilSaldo,
    DominioAuditAchado,
    DominioAuditSilenciamento,
)
from app.models.simples_apuracao import ApuracaoSimplesNacional
from app.models.dapi_apuracao import ApuracaoDapi

__all__ = [
    "Base",
    "TenantMixin",
    "gerar_uuid",
    "Tenant",
    "Usuario",
    "Cliente",
    "RegraObrigacao",
    "Tarefa",
    "Protocolo",
    "HistoricoTarefa",
    "Solicitacao",
    "Workflow",
    "LogSistema",
    "FrequenciaAcesso",
    "Configuracao",
    "Perfil",
    "TipoTarefaAvulsa",
    "Equipe",
    "UsuarioEquipe",
    "CertificadoDigital",
    "SolicitacaoRecorrente",
    "TentativaLogin",
    "LicencaLocalizacao",
    "AlvaraSanitario",
    "AVCB",
    "InscricaoMunicipal",
    "DocumentoRepositorioLegal",
    "BalanceteAnalise",
    "SessaoChatCFO",
    "MensagemChatCFO",
    "TicketJustificativa",
    "Obrigacao",
    "ProcessoInterno",
    "ProcessoAtuacao",
    "PrioridadeProcesso",
    "StatusProcesso",
    "VisibilidadeProcesso",
    "RespostaRapida",
    "ComunicacaoInterna",
    "ComunicacaoParticipante",
    "ComunicacaoMensagem",
    "PrioridadeComunicacao",
    "StatusComunicacao",
    "PapelParticipante",
    "ParametrosReforma",
    "ClienteDossieReforma",
    "SimulacaoReforma",
    "AiTriageKeyword",
    "MeiParametroFiscal",
    "MeiControleAnual",
    "MeiMovimentacaoCaixa",
    "MeiRelatorioMensal",
    "MeiRegraClassificacao",
    "DominioAgente",
    "DominioComando",
    "DominioSyncLote",
    "DominioEmpresaVinculo",
    "DominioFiscalResumoTributario",
    "DominioApuracaoFiscal",
    "DominioFolhaResumo",
    "DominioContabilSaldo",
    "DominioAuditAchado",
    "DominioAuditSilenciamento",
    "ApuracaoSimplesNacional",
]


