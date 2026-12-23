"""
Testes automatizados para a funcionalidade de Processos Internos e Atuações.
"""
import pytest

from app import models
from app.models.processo_interno import StatusProcesso, PrioridadeProcesso
from app.schemas.processo_interno import ProcessoInternoCreate, ProcessoAtuacaoCreate
from app.services.processo_interno_service import criar_processo_interno, registrar_atuacao


def test_criacao_e_atuacao_processo_interno(db):
    """Testa a abertura de um processo interno e a adição de atuações sucessivas."""
    tenant = models.Tenant(razao_social="Escritório Teste SLA")
    db.add(tenant)
    db.flush()

    usuario_criador = models.Usuario(
        tenant_id=tenant.id,
        email="criador@teste.com",
        nome="João Criador",
        nivel="USER"
    )
    usuario_fiscal = models.Usuario(
        tenant_id=tenant.id,
        email="fiscal@teste.com",
        nome="Maria Fiscal",
        nivel="USER"
    )
    usuario_admin = models.Usuario(
        tenant_id=tenant.id,
        email="admin@teste.com",
        nome="Carlos Admin",
        nivel="ADMIN"
    )
    usuario_terceiro = models.Usuario(
        tenant_id=tenant.id,
        email="terceiro@teste.com",
        nome="Ana Terceira",
        nivel="USER"
    )
    db.add_all([usuario_criador, usuario_fiscal, usuario_admin, usuario_terceiro])
    db.commit()

    # 1. Criação do Processo pelo Criador
    dados_processo = ProcessoInternoCreate(
        titulo="Divergência de Recolhimento DAS",
        descricao="Cliente enviou comprovante de DAS pago, mas consta pendência na Receita Federal.",
        area_atual="Fiscal",
        responsavel_atual_id=usuario_fiscal.id,
        prioridade=PrioridadeProcesso.ALTA
    )

    processo = criar_processo_interno(db, tenant.id, usuario_criador, dados_processo)
    assert processo.codigo.startswith("PROC-")
    assert processo.status == StatusProcesso.ABERTO
    assert len(processo.atuacoes) == 1
    assert processo.atuacoes[0].area_destino == "Fiscal"

    # 2. Atuação do setor Fiscal (Análise + Encaminhamento para Financeiro)
    dados_atuacao_1 = ProcessoAtuacaoCreate(
        descricao="Checado no e-CAC. O pagamento foi para o município errado. Encaminhando ao Financeiro para ajuste.",
        area_destino="Financeiro",
        responsavel_destino_id=None,
        status_novo=StatusProcesso.EM_ANDAMENTO
    )

    registrar_atuacao(db, tenant.id, usuario_fiscal, processo.id, dados_atuacao_1)
    assert processo.area_atual == "Financeiro"
    assert processo.status == StatusProcesso.EM_ANDAMENTO
    assert len(processo.atuacoes) == 2

    # 3. Tentativa de finalização por um usuário não autorizado (não é criador, responsável atual nem admin)
    dados_finalizar = ProcessoAtuacaoCreate(
        descricao="Tentando concluir sem autorização",
        status_novo=StatusProcesso.CONCLUIDO
    )
    with pytest.raises(Exception):
        registrar_atuacao(db, tenant.id, usuario_terceiro, processo.id, dados_finalizar)

    # 4. Finalização válida pelo Responsável Atual (Maria Fiscal)
    dados_conclusao = ProcessoAtuacaoCreate(
        descricao="Ajuste efetuado pelo financeiro e comprovante validado com cliente. Processo concluído.",
        status_novo=StatusProcesso.CONCLUIDO
    )
    registrar_atuacao(db, tenant.id, usuario_fiscal, processo.id, dados_conclusao)
    assert processo.status == StatusProcesso.CONCLUIDO


def test_visibilidade_processo_restrito(db):
    """Testa se processos com visibilidade RESTRITA só são visíveis para envolvidos e Admins."""
    from app.models.processo_interno import VisibilidadeProcesso
    from app.services.processo_interno_service import usuario_tem_acesso_processo

    tenant = models.Tenant(razao_social="Escritório Teste Visibilidade")
    db.add(tenant)
    db.flush()

    user_criador = models.Usuario(tenant_id=tenant.id, email="criador_v@teste.com", nome="Criador Visibilidade", nivel="USER")
    user_responsavel = models.Usuario(tenant_id=tenant.id, email="resp_v@teste.com", nome="Resp Visibilidade", nivel="USER")
    user_outro = models.Usuario(tenant_id=tenant.id, email="outro_v@teste.com", nome="Outro Usuário", nivel="USER")
    user_admin = models.Usuario(tenant_id=tenant.id, email="admin_v@teste.com", nome="Admin Visibilidade", nivel="ADMIN")
    
    db.add_all([user_criador, user_responsavel, user_outro, user_admin])
    db.commit()

    dados_restrito = ProcessoInternoCreate(
        titulo="Processo Confidencial Diretoria",
        descricao="Informações confidenciais restritas",
        area_atual="Diretoria",
        responsavel_atual_id=user_responsavel.id,
        visibilidade=VisibilidadeProcesso.RESTRITO
    )

    processo_restrito = criar_processo_interno(db, tenant.id, user_criador, dados_restrito)

    assert usuario_tem_acesso_processo(processo_restrito, user_criador) is True
    assert usuario_tem_acesso_processo(processo_restrito, user_responsavel) is True
    assert usuario_tem_acesso_processo(processo_restrito, user_admin) is True
    assert usuario_tem_acesso_processo(processo_restrito, user_outro) is False
