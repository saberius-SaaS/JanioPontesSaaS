"""
Testes Unitários Automatizados - Dicionário da Triagem (IA) e Governança por Equipe
Rigor: Zero chamadas HTTP reais, 100% síncronos (def test_...), < 500ms por teste.
"""
from datetime import datetime
import uuid
import pytest
from unittest.mock import MagicMock, patch

from app.models.tenant import Tenant
from app.models.usuario import Usuario
from app.models.equipe import Equipe, UsuarioEquipe
from app.models.ai_triage_keyword import AiTriageKeyword
from app.services.central_atendimento.ai_triage_dictionary_service import (
    ai_triage_dictionary_service,
    DEPARTAMENTOS_VALIDOS
)
from app.services.central_atendimento.ai_triage_service import ai_triage_service


@pytest.fixture(autouse=True)
def mock_gemini_default():
    """Garante que por padrão nos testes unitários o Gemini externo não realize I/O."""
    with patch.object(ai_triage_service, "_get_gemini_model", return_value=None):
        yield


def test_governanca_permissao_por_departamento(db):
    """Valida a matriz de permissões estrita por departamento e perfil."""
    tenant_id = uuid.uuid4()

    # 1. Usuário com Equipe FISCAL
    eq_fiscal = Equipe(id=uuid.uuid4(), tenant_id=tenant_id, nome="Fiscal", departamento="FISCAL")
    user_fiscal = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Fernanda Fiscal",
        email="fernanda@teste.com",
        nivel="PADRAO"
    )
    user_fiscal.equipes = [UsuarioEquipe(id=uuid.uuid4(), tenant_id=tenant_id, usuario_id=user_fiscal.id, equipe=eq_fiscal)]

    assert ai_triage_dictionary_service.validar_permissao_usuario(user_fiscal, "FISCAL") is True
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_fiscal, "CONTABIL") is False
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_fiscal, "PESSOAL") is False
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_fiscal, "SOCIETARIO") is False
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_fiscal, "DIRETORIA") is False

    # 2. Usuário com Equipe PESSOAL
    eq_pessoal = Equipe(id=uuid.uuid4(), tenant_id=tenant_id, nome="Departamento Pessoal", departamento="PESSOAL")
    user_pessoal = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Silvia DP",
        email="silvia@teste.com",
        nivel="PADRAO"
    )
    user_pessoal.equipes = [UsuarioEquipe(id=uuid.uuid4(), tenant_id=tenant_id, usuario_id=user_pessoal.id, equipe=eq_pessoal)]

    assert ai_triage_dictionary_service.validar_permissao_usuario(user_pessoal, "PESSOAL") is True
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_pessoal, "FISCAL") is False
    assert ai_triage_dictionary_service.validar_permissao_usuario(user_pessoal, "CONTABIL") is False

    # 3. Usuário ADMIN / MASTER (Acesso total)
    user_admin = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Janio Pontes",
        email="janio@teste.com",
        nivel="ADMIN"
    )
    for dep in DEPARTAMENTOS_VALIDOS:
        assert ai_triage_dictionary_service.validar_permissao_usuario(user_admin, dep) is True


def test_adicionar_e_remover_termo_com_permissao(db):
    """Valida adição de termo pela equipe autorizada e bloqueio por PermissionError para áreas não permitidas."""
    tenant_id = uuid.uuid4()
    eq_contabil = Equipe(id=uuid.uuid4(), tenant_id=tenant_id, nome="Contábil", departamento="CONTABIL")
    user_contabil = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Claudia Contabil",
        email="claudia@teste.com",
        nivel="PADRAO"
    )
    user_contabil.equipes = [UsuarioEquipe(id=uuid.uuid4(), tenant_id=tenant_id, usuario_id=user_contabil.id, equipe=eq_contabil)]

    ai_triage_dictionary_service.invalidar_cache(tenant_id)

    # 1. Tenta adicionar no setor Fiscal -> Deve falhar com PermissionError
    with pytest.raises(PermissionError) as exc_info:
        ai_triage_dictionary_service.adicionar_termo(
            db=db,
            departamento="FISCAL",
            termo="imposto de renda retido",
            user=user_contabil
        )
    assert "Acesso negado" in str(exc_info.value)

    # 2. Adiciona no setor Contábil -> Sucesso
    novo = ai_triage_dictionary_service.adicionar_termo(
        db=db,
        departamento="CONTABIL",
        termo="análise de balanço",
        user=user_contabil
    )
    assert novo is not None
    assert novo.termo == "análise de balanço"
    assert novo.departamento == "CONTABIL"
    assert novo.criado_por_nome == "Claudia Contabil"

    # 3. Consulta dicionário via cache
    dic = ai_triage_dictionary_service.obter_dicionario_departamentos(db, tenant_id=tenant_id)
    assert "análise de balanço" in dic["CONTABIL"]

    # 4. Remove o termo com sucesso
    removido = ai_triage_dictionary_service.remover_termo(db, novo.id, user_contabil)
    assert removido is True

    # 5. Verifica que não está mais no cache
    dic_pos = ai_triage_dictionary_service.obter_dicionario_departamentos(db, tenant_id=tenant_id)
    assert "análise de balanço" not in dic_pos["CONTABIL"]


def test_ai_triage_classifica_com_termo_dinamico(db):
    """Valida que termos adicionados dinamicamente no Dicionário são imediatamente reconhecidos pela triagem."""
    tenant_id = uuid.uuid4()
    user_admin = Usuario(id=uuid.uuid4(), tenant_id=tenant_id, nome="Admin", email="admin@teste.com", nivel="ADMIN")

    ai_triage_dictionary_service.invalidar_cache()

    # Adiciona termo exclusivo no Fiscal
    ai_triage_dictionary_service.adicionar_termo(
        db=db,
        departamento="FISCAL",
        termo="termo_dinamico_especifico_fiscal",
        user=user_admin
    )

    # Triagem semântica com o novo termo
    area = ai_triage_service._classificar_semantica_fallback("Gostaria de solicitar termo_dinamico_especifico_fiscal", db=db)
    assert area == "FISCAL"


def test_api_dicionario_endpoints_e_seguranca_403(client, db):
    """Valida os endpoints REST /api/central/dicionario com segurança de permissão."""
    from app.api.deps import get_user_from_cookie

    tenant_id = uuid.uuid4()
    eq_fiscal = Equipe(id=uuid.uuid4(), tenant_id=tenant_id, nome="Fiscal", departamento="FISCAL")
    user_fiscal = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        nome="Lucas Fiscal",
        email="lucas@teste.com",
        nivel="PADRAO"
    )
    user_fiscal.equipes = [UsuarioEquipe(id=uuid.uuid4(), tenant_id=tenant_id, usuario_id=user_fiscal.id, equipe=eq_fiscal)]
    db.add_all([eq_fiscal, user_fiscal])
    db.commit()

    with patch("app.routers.central_atendimento.dictionary._obter_usuario_atual", return_value=user_fiscal):
        # 1. GET /api/central/dicionario -> 200 OK
        resp_get = client.get("/api/central/dicionario")
        assert resp_get.status_code == 200
        data_get = resp_get.json()
        assert "departamentos" in data_get
        assert data_get["permissoes_escrita"]["FISCAL"] is True
        assert data_get["permissoes_escrita"]["CONTABIL"] is False

        # 2. POST /api/central/dicionario tentando criar no CONTABIL -> 403 Forbidden
        resp_post_negado = client.post("/api/central/dicionario", json={
            "departamento": "CONTABIL",
            "termo": "tentativa_nao_autorizada"
        })
        assert resp_post_negado.status_code == 403

        # 3. POST /api/central/dicionario no FISCAL -> 201 Created
        resp_post_ok = client.post("/api/central/dicionario", json={
            "departamento": "FISCAL",
            "termo": "restituicao icms st"
        })
        assert resp_post_ok.status_code == 201
        data_post = resp_post_ok.json()
        assert data_post["sucesso"] is True
        termo_id = data_post["termo"]["id"]

        # 4. DELETE /api/central/dicionario/{id} -> 200 OK
        resp_del = client.delete(f"/api/central/dicionario/{termo_id}")
        assert resp_del.status_code == 200
