"""
Testes automatizados para a Central de Comunicação Interna e Alinhamentos.
Validação de regras de negócio, threads, ciência confirmada, RBAC e contagem de pendências.
"""
import pytest
from fastapi import HTTPException

from app import models
from app.models.comunicacao_interna import (
    ComunicacaoInterna,
    PrioridadeComunicacao,
    StatusComunicacao,
    PapelParticipante
)
from app.schemas.comunicacao_interna import ComunicacaoCreate
from app.services.comunicacao_service import (
    criar_comunicacao,
    registrar_resposta,
    marcar_como_lido,
    registrar_ciencia,
    alterar_status_comunicacao,
    remover_participante,
    contar_pendencias_usuario,
    usuario_tem_acesso_comunicacao
)


def test_criacao_comunicacao_e_participantes(db):
    """Testa abertura de tópico com criador, destinatário e cópia de ciência."""
    tenant = models.Tenant(razao_social="Escritório Teste Comunicação")
    db.add(tenant)
    db.flush()

    u_criador = models.Usuario(tenant_id=tenant.id, email="dp@teste.com", nome="Operador DP", nivel="USER")
    u_fiscal = models.Usuario(tenant_id=tenant.id, email="fiscal@teste.com", nome="Operador Fiscal", nivel="USER")
    u_diretoria = models.Usuario(tenant_id=tenant.id, email="diretoria@teste.com", nome="Diretor Carlos", nivel="ADMIN")
    
    db.add_all([u_criador, u_fiscal, u_diretoria])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Enquadramento de Novo Colaborador no Anexo III",
        conteudo="Solicitamos conferência da alíquota aplicável ao cliente X para emissão de folha.",
        departamento_origem="PESSOAL",
        prioridade=PrioridadeComunicacao.NORMAL,
        destinatarios_ids=[u_fiscal.id],
        copias_ids=[u_diretoria.id]
    )

    comunicacao = criar_comunicacao(db, tenant.id, u_criador, dados)

    assert comunicacao.codigo.startswith("COM-")
    assert comunicacao.status == StatusComunicacao.ABERTO
    assert len(comunicacao.mensagens) == 1
    assert comunicacao.mensagens[0].conteudo.startswith("Solicitamos conferência")
    assert len(comunicacao.participantes) == 3

    # Valida status do criador (já nasce com ciência)
    part_criador = next(p for p in comunicacao.participantes if p.usuario_id == u_criador.id)
    assert part_criador.papel == PapelParticipante.CRIADOR
    assert part_criador.lido is True
    assert part_criador.ciente is True

    # Valida status do destinatário (nasce pendente)
    part_dest = next(p for p in comunicacao.participantes if p.usuario_id == u_fiscal.id)
    assert part_dest.papel == PapelParticipante.DESTINATARIO_PRINCIPAL
    assert part_dest.lido is False
    assert part_dest.ciente is False

    # Valida status da cópia (nasce pendente)
    part_copia = next(p for p in comunicacao.participantes if p.usuario_id == u_diretoria.id)
    assert part_copia.papel == PapelParticipante.COPIA_CIENCIA
    assert part_copia.ciente is False


def test_fluxo_leitura_e_confirmacao_ciencia(db):
    """Testa marcação de leitura e carimbo formal de ciência."""
    tenant = models.Tenant(razao_social="Escritório Teste Ciência")
    db.add(tenant)
    db.flush()

    u_autor = models.Usuario(tenant_id=tenant.id, email="autor@teste.com", nome="Autor", nivel="USER")
    u_dest = models.Usuario(tenant_id=tenant.id, email="dest@teste.com", nome="Destinatario", nivel="USER")
    db.add_all([u_autor, u_dest])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Aviso de Alteração de Regime",
        conteudo="Favor atentar para o regime tributário atualizado.",
        departamento_origem="FISCAL",
        destinatarios_ids=[u_dest.id]
    )
    com = criar_comunicacao(db, tenant.id, u_autor, dados)

    # 1. Leitura pelo destinatário
    assert marcar_como_lido(db, tenant.id, com.id, u_dest.id) is True
    part_dest = next(p for p in com.participantes if p.usuario_id == u_dest.id)
    assert part_dest.lido is True
    assert part_dest.lido_em is not None
    assert part_dest.ciente is False

    # 2. Confirmação de Ciência formal
    assert registrar_ciencia(db, tenant.id, com.id, u_dest.id) is True
    assert part_dest.ciente is True
    assert part_dest.ciente_em is not None


def test_replicas_na_thread(db):
    """Testa inclusão de respostas sequenciais no fio da comunicação."""
    tenant = models.Tenant(razao_social="Escritório Teste Thread")
    db.add(tenant)
    db.flush()

    u_autor = models.Usuario(tenant_id=tenant.id, email="autor_t@teste.com", nome="Autor T", nivel="USER")
    u_dest = models.Usuario(tenant_id=tenant.id, email="dest_t@teste.com", nome="Destinatario T", nivel="USER")
    db.add_all([u_autor, u_dest])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Dúvida sobre Fator R",
        conteudo="Qual folha base devemos considerar?",
        departamento_origem="CONTABIL",
        destinatarios_ids=[u_dest.id]
    )
    com = criar_comunicacao(db, tenant.id, u_autor, dados)

    # Destinatário responde
    nova_msg = registrar_resposta(
        db=db,
        tenant_id=tenant.id,
        comunicacao_id=com.id,
        usuario_atual=u_dest,
        conteudo="Pode considerar a competência anterior fechada em R$ 15.000,00."
    )

    assert nova_msg is not None
    assert nova_msg.usuario_id == u_dest.id
    assert len(com.mensagens) == 2

    # Verifica que ao responder, o participante recebe ciência e leitura automaticamente
    part_dest = next(p for p in com.participantes if p.usuario_id == u_dest.id)
    assert part_dest.lido is True
    assert part_dest.ciente is True
    assert part_dest.ciente_em is not None


def test_controle_acesso_rbac(db):
    """Testa visibilidade restrita a participantes e irrestrita a Admins."""
    tenant = models.Tenant(razao_social="Escritório Teste RBAC")
    db.add(tenant)
    db.flush()

    u_autor = models.Usuario(tenant_id=tenant.id, email="autor_r@teste.com", nome="Autor R", nivel="USER")
    u_dest = models.Usuario(tenant_id=tenant.id, email="dest_r@teste.com", nome="Destinatario R", nivel="USER")
    u_terceiro = models.Usuario(tenant_id=tenant.id, email="terceiro@teste.com", nome="Terceiro", nivel="USER")
    u_admin = models.Usuario(tenant_id=tenant.id, email="admin_r@teste.com", nome="Admin Geral", nivel="ADMIN")
    db.add_all([u_autor, u_dest, u_terceiro, u_admin])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Assunto Restrito",
        conteudo="Informação interna restrita ao DP e Fiscal.",
        departamento_origem="PESSOAL",
        destinatarios_ids=[u_dest.id]
    )
    com = criar_comunicacao(db, tenant.id, u_autor, dados)

    # Participantes e criador têm acesso
    assert usuario_tem_acesso_comunicacao(com, u_autor) is True
    assert usuario_tem_acesso_comunicacao(com, u_dest) is True

    # Terceiro desvinculado NÃO tem acesso
    assert usuario_tem_acesso_comunicacao(com, u_terceiro) is False

    # Admin tem acesso irrestrito
    assert usuario_tem_acesso_comunicacao(com, u_admin) is True


def test_contagem_pendencias_alerta_topo(db):
    """Testa contagem de pendências de leitura/ciência para o banner do sistema."""
    tenant = models.Tenant(razao_social="Escritório Teste Banner")
    db.add(tenant)
    db.flush()

    u_autor = models.Usuario(tenant_id=tenant.id, email="autor_b@teste.com", nome="Autor B", nivel="USER")
    u_dest = models.Usuario(tenant_id=tenant.id, email="dest_b@teste.com", nome="Destinatario B", nivel="USER")
    db.add_all([u_autor, u_dest])
    db.commit()

    # Inicialmente 0 pendências
    assert contar_pendencias_usuario(db, tenant.id, u_dest.id) == 0

    # Criação da comunicação -> gera 1 pendência para u_dest
    dados = ComunicacaoCreate(
        titulo="Urgente: Assinatura de Contrato",
        conteudo="Contrato assinado em anexo para ciência.",
        departamento_origem="SOCIETARIO",
        prioridade=PrioridadeComunicacao.URGENTE,
        destinatarios_ids=[u_dest.id]
    )
    com = criar_comunicacao(db, tenant.id, u_autor, dados)

    assert contar_pendencias_usuario(db, tenant.id, u_dest.id) == 1

    # Quando destinatário registra ciência -> pendências voltam a 0
    registrar_ciencia(db, tenant.id, com.id, u_dest.id)
    assert contar_pendencias_usuario(db, tenant.id, u_dest.id) == 0


def test_conclusao_e_reabertura_thread(db):
    """Testa alteração de status por usuários autorizados e bloqueio para não autorizados."""
    tenant = models.Tenant(razao_social="Escritório Teste Status")
    db.add(tenant)
    db.flush()

    u_autor = models.Usuario(tenant_id=tenant.id, email="autor_s@teste.com", nome="Autor S", nivel="USER")
    u_dest = models.Usuario(tenant_id=tenant.id, email="dest_s@teste.com", nome="Destinatario S", nivel="USER")
    db.add_all([u_autor, u_dest])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Alinhamento Concluível",
        conteudo="Mensagem para testar fechamento.",
        departamento_origem="GERAL",
        destinatarios_ids=[u_dest.id]
    )
    com = criar_comunicacao(db, tenant.id, u_autor, dados)

    # Destinatário comum não pode concluir o tópico aberto por outro usuário
    with pytest.raises(HTTPException) as exc_info:
        alterar_status_comunicacao(db, tenant.id, com.id, StatusComunicacao.CONCLUIDO, u_dest)
    assert exc_info.value.status_code == 403

    # Criador pode concluir
    com_concluido = alterar_status_comunicacao(db, tenant.id, com.id, StatusComunicacao.CONCLUIDO, u_autor)
    assert com_concluido.status == StatusComunicacao.CONCLUIDO

    # Criador pode reabrir
    com_reaberto = alterar_status_comunicacao(db, tenant.id, com.id, StatusComunicacao.ABERTO, u_autor)
    assert com_reaberto.status == StatusComunicacao.ABERTO


def test_require_login_injeta_pendencias_comunicacao_ssr(db, monkeypatch):
    """Testa que require_login injeta no request.state a quantidade de comunicações pendentes para SSR."""
    from unittest.mock import MagicMock
    from app.api.deps import require_login

    tenant = models.Tenant(razao_social="Escritório Teste SSR")
    db.add(tenant)
    db.flush()
    user = models.Usuario(tenant_id=tenant.id, email="ssr@teste.com", nome="Usuário SSR", nivel="USER", ativo=True)
    db.add(user)
    db.commit()

    request = MagicMock()
    request.state = MagicMock()

    monkeypatch.setattr("app.api.deps.get_user_from_cookie", lambda req, _db: user)

    res = require_login(request, db)
    assert res.id == user.id
    assert request.state.comunicacoes_pendentes_count == 0


def test_remover_participante_sucesso(db):
    """Testa remoção direta de um participante indevido pelo criador."""
    tenant = models.Tenant(razao_social="Escritório Teste Remoção")
    db.add(tenant)
    db.flush()

    u_criador = models.Usuario(tenant_id=tenant.id, email="criador_rem@teste.com", nome="Criador Rem", nivel="USER")
    u_indevido = models.Usuario(tenant_id=tenant.id, email="indevido@teste.com", nome="Usuário Indevido", nivel="USER")
    u_correto = models.Usuario(tenant_id=tenant.id, email="correto@teste.com", nome="Usuário Correto", nivel="USER")
    db.add_all([u_criador, u_indevido, u_correto])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Alinhamento com Participante Indevido",
        conteudo="Mensagem inicial de teste.",
        departamento_origem="GERAL",
        destinatarios_ids=[u_correto.id],
        copias_ids=[u_indevido.id]
    )
    com = criar_comunicacao(db, tenant.id, u_criador, dados)

    # u_indevido inicialmente tem pendência e tem acesso
    assert contar_pendencias_usuario(db, tenant.id, u_indevido.id) == 1
    assert usuario_tem_acesso_comunicacao(com, u_indevido) is True

    # Criador remove o participante indevido
    sucesso = remover_participante(db, tenant.id, com.id, u_indevido.id, u_criador)
    assert sucesso is True

    # Atualiza instância da comunicação
    db.expire_all()
    com_atualizada = db.query(ComunicacaoInterna).filter(ComunicacaoInterna.id == com.id).first()

    # O participante indevido não está mais na lista e perde o acesso
    participantes_ids = {p.usuario_id for p in com_atualizada.participantes}
    assert u_indevido.id not in participantes_ids
    assert u_correto.id in participantes_ids
    assert u_criador.id in participantes_ids
    assert usuario_tem_acesso_comunicacao(com_atualizada, u_indevido) is False

    # Pendências do usuário indevido são zeradas
    assert contar_pendencias_usuario(db, tenant.id, u_indevido.id) == 0


def test_remover_participante_preserva_mensagens(db):
    """Testa que desvincular participante mantém as respostas existentes na thread para auditoria."""
    tenant = models.Tenant(razao_social="Escritório Teste Preservação")
    db.add(tenant)
    db.flush()

    u_criador = models.Usuario(tenant_id=tenant.id, email="criador_p@teste.com", nome="Criador P", nivel="USER")
    u_membro = models.Usuario(tenant_id=tenant.id, email="membro_p@teste.com", nome="Membro P", nivel="USER")
    u_admin = models.Usuario(tenant_id=tenant.id, email="admin_p@teste.com", nome="Admin P", nivel="ADMIN")
    db.add_all([u_criador, u_membro, u_admin])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Thread Colaborativa",
        conteudo="Início do tópico.",
        departamento_origem="CONTABIL",
        destinatarios_ids=[u_membro.id]
    )
    com = criar_comunicacao(db, tenant.id, u_criador, dados)

    # Membro posta réplica
    registrar_resposta(db, tenant.id, com.id, u_membro, "Postei uma resposta antes de ser removido.")

    # Admin remove o membro
    remover_participante(db, tenant.id, com.id, u_membro.id, u_admin)

    db.expire_all()
    com_atualizada = db.query(ComunicacaoInterna).filter(ComunicacaoInterna.id == com.id).first()

    # Membro foi removido dos participantes
    assert u_membro.id not in {p.usuario_id for p in com_atualizada.participantes}

    # As 2 mensagens continuam no histórico
    assert len(com_atualizada.mensagens) == 2
    msg_membro = next(m for m in com_atualizada.mensagens if m.usuario_id == u_membro.id)
    assert msg_membro.conteudo == "Postei uma resposta antes de ser removido."


def test_remover_participante_travas_seguranca(db):
    """Testa restrições: não remover criador, 403 para usuários sem permissão e 404 para inexistente."""
    from uuid import uuid4

    tenant = models.Tenant(razao_social="Escritório Teste Travas")
    db.add(tenant)
    db.flush()

    u_criador = models.Usuario(tenant_id=tenant.id, email="criador_t@teste.com", nome="Criador T", nivel="USER")
    u_part1 = models.Usuario(tenant_id=tenant.id, email="part1@teste.com", nome="Part 1", nivel="USER")
    u_part2 = models.Usuario(tenant_id=tenant.id, email="part2@teste.com", nome="Part 2", nivel="USER")
    db.add_all([u_criador, u_part1, u_part2])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Teste Travas",
        conteudo="Mensagem.",
        departamento_origem="FISCAL",
        destinatarios_ids=[u_part1.id, u_part2.id]
    )
    com = criar_comunicacao(db, tenant.id, u_criador, dados)

    # 1. Tentativa de remover o criador original -> 400
    with pytest.raises(HTTPException) as exc_criador:
        remover_participante(db, tenant.id, com.id, u_criador.id, u_criador)
    assert exc_criador.value.status_code == 400

    # 2. Usuário comum (não-criador) tenta remover outro participante -> 403
    with pytest.raises(HTTPException) as exc_perm:
        remover_participante(db, tenant.id, com.id, u_part2.id, u_part1)
    assert exc_perm.value.status_code == 403

    # 3. Usuário inexistente na comunicação -> 404
    with pytest.raises(HTTPException) as exc_inexistente:
        remover_participante(db, tenant.id, com.id, uuid4(), u_criador)
    assert exc_inexistente.value.status_code == 404


def test_metricas_leitura_e_ciencia_comunicacao(db):
    """Testa o cálculo das propriedades auxiliares de métricas de leitura e ciência."""
    tenant = models.Tenant(razao_social="Escritório Teste Métricas")
    db.add(tenant)
    db.flush()

    u_criador = models.Usuario(tenant_id=tenant.id, email="criador_m@teste.com", nome="Criador M", nivel="USER")
    u_dest1 = models.Usuario(tenant_id=tenant.id, email="dest1@teste.com", nome="Destinatário 1", nivel="USER")
    u_dest2 = models.Usuario(tenant_id=tenant.id, email="dest2@teste.com", nome="Destinatário 2", nivel="USER")
    db.add_all([u_criador, u_dest1, u_dest2])
    db.commit()

    dados = ComunicacaoCreate(
        titulo="Alinhamento Métricas",
        conteudo="Mensagem com múltiplos participantes.",
        departamento_origem="CONTABIL",
        destinatarios_ids=[u_dest1.id, u_dest2.id]
    )
    com = criar_comunicacao(db, tenant.id, u_criador, dados)

    # Inicialmente: Criador já nasce lido e ciente, destinatários não
    assert com.total_participantes == 3
    assert com.total_lidos == 1
    assert com.total_nao_lidos == 2
    assert com.total_cientes == 1
    assert com.total_pendentes_ciencia == 2

    # Destinatário 1 visualiza
    marcar_como_lido(db, tenant.id, com.id, u_dest1.id)
    assert com.total_lidos == 2
    assert com.total_nao_lidos == 1
    assert com.total_cientes == 1
    assert com.total_pendentes_ciencia == 2

    # Destinatário 1 confirma ciência
    registrar_ciencia(db, tenant.id, com.id, u_dest1.id)
    assert com.total_lidos == 2
    assert com.total_nao_lidos == 1
    assert com.total_cientes == 2
    assert com.total_pendentes_ciencia == 1

    # Destinatário 2 confirma ciência diretamente (marca lido automaticamente)
    registrar_ciencia(db, tenant.id, com.id, u_dest2.id)
    assert com.total_lidos == 3
    assert com.total_nao_lidos == 0
    assert com.total_cientes == 3
    assert com.total_pendentes_ciencia == 0

