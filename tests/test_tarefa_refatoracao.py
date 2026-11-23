import asyncio
import datetime
from uuid import uuid4
from unittest.mock import MagicMock, patch, AsyncMock
import pytest

from app.services.tarefa_notificacao_service import (
    gerar_protocolo,
    obter_email_cliente,
    registrar_protocolo,
    simular_roteamento_destinatario
)
from app.services.tarefa_service import (
    verificar_entrega_atrasada,
    aplicar_filtros_permissao_usuario,
    executar_baixa_admin,
    executar_finalizacao_tarefa,
    criar_tarefa_avulsa_db
)
from app.services.justificativa_service import (
    obter_dados_revisoes,
    executar_aprovacao_revisao,
    executar_rejeicao_revisao
)
import app.routers.tarefa as tarefa_router_facade


def test_gerar_protocolo_format():
    """Garante que a geracao de protocolo segue a mascara PRT-YYYYMMDD-XXXX."""
    prot = gerar_protocolo()
    assert prot.startswith("PRT-")
    partes = prot.split("-")
    assert len(partes) == 3
    assert len(partes[1]) == 8  # YYYYMMDD
    assert len(partes[2]) == 6


def test_obter_email_cliente_roteamento():
    """Testa roteamento por departamento e regras customizadas com mocks."""
    db = MagicMock()
    tenant_id = "tenant-123"
    
    mock_cliente = MagicMock()
    mock_cliente.email = "geral@cliente.com"
    mock_cliente.email_fiscal = "fiscal@cliente.com"
    mock_cliente.email_contabil = "contabil@cliente.com"
    mock_cliente.regras_roteamento = '{"DEFIS": "especial@cliente.com"}'
    
    db.query.return_value.filter.return_value.first.return_value = mock_cliente
    
    # 1. Regra customizada para obrigacao
    email_custom = obter_email_cliente(db, tenant_id, "Empresa X", departamento="FISCAL", obrigacao="DEFIS")
    assert email_custom == "especial@cliente.com"
    
    # 2. Roteamento por departamento quando nao ha regra customizada
    email_fiscal = obter_email_cliente(db, tenant_id, "Empresa X", departamento="FISCAL", obrigacao="DAS")
    assert email_fiscal == "fiscal@cliente.com"
    
    # 3. Fallback geral
    email_geral = obter_email_cliente(db, tenant_id, "Empresa X", departamento=None, obrigacao=None)
    assert email_geral == "geral@cliente.com"


def test_simular_roteamento_destinatario():
    """Valida a simulacao de destinatario e identificacao da origem do roteamento."""
    db = MagicMock()
    mock_cliente = MagicMock()
    mock_cliente.cliente = "Cliente Teste"
    mock_cliente.email = "geral@teste.com"
    mock_cliente.email_pessoal = "dp@teste.com"
    mock_cliente.regras_roteamento = "{}"
    db.query.return_value.filter.return_value.first.return_value = mock_cliente
    
    res = simular_roteamento_destinatario(db, "tenant-1", "Cliente Teste", departamento="PESSOAL")
    assert res["origem"] == "departamental"
    assert res["email_destino"] == "dp@teste.com"


def test_verificar_entrega_atrasada():
    """Testa deteccao de atraso e isencao temporaria do depto contabil ate 31/08/2026."""
    hoje_pre = datetime.date(2026, 7, 15)
    ontem_pre = hoje_pre - datetime.timedelta(days=1)
    amanha_pre = hoje_pre + datetime.timedelta(days=1)
    
    tarefa_em_dia = MagicMock(vencimento=amanha_pre, departamento="FISCAL")
    assert verificar_entrega_atrasada(tarefa_em_dia, data_referencia=hoje_pre) is False
    
    tarefa_atrasada_fiscal = MagicMock(vencimento=ontem_pre, departamento="FISCAL")
    assert verificar_entrega_atrasada(tarefa_atrasada_fiscal, data_referencia=hoje_pre) is True
    
    # Depto contabil antes de 31/08/2026 tem isencao temporaria
    tarefa_contabil_isenta = MagicMock(vencimento=ontem_pre, departamento="CONTÁBIL")
    assert verificar_entrega_atrasada(tarefa_contabil_isenta, data_referencia=hoje_pre) is False

    # Apos 31/08/2026 (ex: setembro/2026), contabil passa a computar atraso normalmente
    hoje_pos = datetime.date(2026, 9, 1)
    ontem_pos = hoje_pos - datetime.timedelta(days=1)
    tarefa_contabil_pos = MagicMock(vencimento=ontem_pos, departamento="CONTÁBIL")
    assert verificar_entrega_atrasada(tarefa_contabil_pos, data_referencia=hoje_pos) is True


def test_executar_baixa_admin():
    """Valida baixa administrativa direta com criacao de protocolo e historico."""
    db = MagicMock()
    user_admin = MagicMock(nivel="ADMIN", tenant_id="tenant-1", nome="Gestor")
    
    mock_tarefa = MagicMock()
    mock_tarefa.id = str(uuid4())
    mock_tarefa.tenant_id = "tenant-1"
    mock_tarefa.mes_ano = "05/2026"
    mock_tarefa.cliente = "Empresa A"
    mock_tarefa.cliente_id = 1
    mock_tarefa.obrigacao = "PGDAS"
    mock_tarefa.obrigacao_id = 10
    mock_tarefa.vencimento = datetime.date.today()
    mock_tarefa.departamento = "FISCAL"
    mock_tarefa.id_controle = "CTR-123"
    mock_tarefa.vencimento_legal = datetime.date.today()
    
    db.query.return_value.filter.return_value.first.return_value = mock_tarefa
    db.query.return_value.filter.return_value.all.return_value = [] # sem workflows
    
    res = executar_baixa_admin(db, user_admin, mock_tarefa.id)
    assert res["success"] is True
    assert mock_tarefa.status == "ENTREGUE"
    assert db.commit.called


def test_executar_finalizacao_tarefa_sem_revisao():
    """Valida finalizacao de tarefa com envio simulado e gravacao de historico."""
    db = MagicMock()
    user = MagicMock(nivel="USER", tenant_id="tenant-1", nome="Operador", email="op@saas.local")
    
    mock_tarefa = MagicMock()
    mock_tarefa.id = str(uuid4())
    mock_tarefa.tenant_id = "tenant-1"
    mock_tarefa.acao = "ENVIAR"
    mock_tarefa.cliente = "Empresa Z"
    mock_tarefa.cliente_id = 2
    mock_tarefa.obrigacao = "DCTF"
    mock_tarefa.obrigacao_id = 5
    mock_tarefa.departamento = "FISCAL"
    mock_tarefa.mes_ano = "05/2026"
    mock_tarefa.vencimento = datetime.date.today()
    mock_tarefa.id_controle = "CTR-999"
    mock_tarefa.vencimento_legal = datetime.date.today()
    
    # Regra nao exige revisao
    mock_regra = MagicMock(revisao="N", exige_comprovante=False)
    
    def mock_query(model):
        m = MagicMock()
        if model.__name__ == "Tarefa":
            m.filter.return_value.first.return_value = mock_tarefa
        elif model.__name__ == "RegraObrigacao":
            m.filter.return_value.first.return_value = mock_regra
        elif model.__name__ == "Cliente":
            m.filter.return_value.first.return_value = MagicMock(email="z@empresa.com", canal_entrega="EMAIL", chaves_acesso=None)
        elif model.__name__ == "Workflow":
            m.filter.return_value.all.return_value = []
        return m
        
    db.query.side_effect = mock_query
    
    with patch("app.services.tarefa.actions.storage_service.upload_file", new_callable=AsyncMock) as mock_upload:
        mock_upload.return_value = "https://storage.googleapis.com/bucket/doc.pdf"
        with patch("app.services.tarefa.actions.notificar_cliente_canal", new_callable=AsyncMock) as mock_notif:
            mock_arquivo = MagicMock()
            mock_arquivo.filename = "doc.pdf"
            mock_arquivo.read = MagicMock()
            
            res = asyncio.run(executar_finalizacao_tarefa(
                db, user, mock_tarefa.id,
                form_data={"justificativa": "Entrega realizada"},
                lista_arquivos=[mock_arquivo]
            ))
            
            assert res["success"] is True
            assert res["status"] == "ENTREGUE"
            assert mock_tarefa.status == "ENTREGUE"
            assert mock_notif.called
            assert db.commit.called


def test_executar_aprovacao_e_rejeicao_revisao():
    """Testa ciclo de aprovacao e rejeicao em justificativa_service."""
    db = MagicMock()
    user_admin = MagicMock(nivel="ADMIN", tenant_id="tenant-1", nome="Admin", email="admin@saas.local")
    
    mock_tarefa = MagicMock()
    mock_tarefa.id = str(uuid4())
    mock_tarefa.tenant_id = "tenant-1"
    mock_tarefa.status = "REVISAO"
    mock_tarefa.acao = "ARQUIVAR"
    mock_tarefa.cliente = "Cliente Y"
    mock_tarefa.protocolo = "PRT-1234"
    mock_tarefa.mes_ano = "05/2026"
    mock_tarefa.vencimento = datetime.date.today() - datetime.timedelta(days=2)
    mock_tarefa.id_controle = "CTR-REV"
    
    mock_proto = MagicMock()
    mock_proto.link_arquivo = "https://gcs.com/file.pdf"
    
    def mock_query_rev(model):
        m = MagicMock()
        if model.__name__ == "Tarefa":
            m.filter.return_value.first.return_value = mock_tarefa
        elif model.__name__ == "Protocolo":
            m.filter.return_value.first.return_value = mock_proto
        elif model.__name__ == "Cliente":
            m.filter.return_value.first.return_value = MagicMock(email="y@cliente.com")
        elif model.__name__ == "Workflow":
            m.filter.return_value.all.return_value = []
        return m
        
    db.query.side_effect = mock_query_rev
    
    # 1. Teste de Aprovacao
    res_aprov = asyncio.run(executar_aprovacao_revisao(db, user_admin, mock_tarefa.id, notas_validacao="OK"))
    assert res_aprov.status == "ENTREGUE"
    assert mock_proto.status_envio == "ENVIADO"
    
    # 2. Teste de Rejeicao
    mock_tarefa.status = "REVISAO"
    res_rej = executar_rejeicao_revisao(db, user_admin, mock_tarefa.id, notas_validacao="Revisar anexo")
    assert res_rej.status == "ATRASADO"
    assert res_rej.protocolo is None
    assert mock_proto.status_envio == "REJEITADO"


def test_facade_reexports():
    """Valida que o router tarefa.py reexporta todas as funcoes dos servicos com compatibilidade retroativa."""
    assert hasattr(tarefa_router_facade, "gerar_protocolo")
    assert hasattr(tarefa_router_facade, "obter_email_cliente")
    assert hasattr(tarefa_router_facade, "registrar_protocolo")
    assert hasattr(tarefa_router_facade, "enviar_notificacao_entrega")
    assert hasattr(tarefa_router_facade, "notificar_cliente_canal")
    assert hasattr(tarefa_router_facade, "processar_workflow")
    assert hasattr(tarefa_router_facade, "executar_baixa_admin")
    assert hasattr(tarefa_router_facade, "executar_finalizacao_tarefa")
    assert hasattr(tarefa_router_facade, "obter_dados_revisoes")


def test_aplicar_filtros_permissao_usuario_isolamento_equipes():
    """Valida que colaborador de uma equipe específica (ex: Contábil B) não recebe tarefas de outras equipes (Contábil A/C)."""
    # 1. Admin/Master não sofre restrição
    query_mock = MagicMock()
    user_admin = MagicMock(nivel="ADMIN")
    res_admin = aplicar_filtros_permissao_usuario(query_mock, user_admin)
    assert res_admin == query_mock
    assert not query_mock.filter.called

    # 2. Usuário operacional da equipe 'Contábil B'
    query_operacional = MagicMock()
    equipe_contabil_b = MagicMock()
    equipe_contabil_b.equipe.nome = "Contábil B"
    equipe_contabil_b.equipe.departamento = "CONTABIL"

    user_contabil_b = MagicMock(
        nivel="USER",
        nome="Operador B",
        email="operador_b@saas.com",
        equipes=[equipe_contabil_b]
    )

    aplicar_filtros_permissao_usuario(query_operacional, user_contabil_b)
    assert query_operacional.filter.called

