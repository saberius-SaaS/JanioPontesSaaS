"""
Testes unitários e de integração do Marco 2 (Calibração, Fato Gerador e Evidência Read-Only).
100% síncronos, zero chamadas HTTP/Sybase reais, < 0.50s por teste.
"""
import uuid
from datetime import date

import pytest

from app.models.cliente import Cliente
from app.models.dominio import DominioEmpresaVinculo
from app.models.obrigacao import Obrigacao
from app.models.tarefa import Tarefa
from app.models.tenant import Tenant
from app.services.dominio import (
    aprovar_calibracao_cliente,
    calibrar_sinais_competencia,
    listar_divergencias_cadastrais,
    processar_fatos_geradores,
    registrar_apuracoes_fiscais,
    verificar_evidencias_read_only,
)


def test_divergencias_cadastrais_calibracao_e_trava_manual(db):
    tenant = Tenant(razao_social="Marco2 Teste", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    c1 = Cliente(
        tenant_id=tenant.id,
        cliente="Cliente Destravado",
        cnpj="11111111000111",
        status="ATIVO",
        regime="SIMPLES",
        perfis_ativos="SEM_MOVIMENTO",
    )
    c2 = Cliente(
        tenant_id=tenant.id,
        cliente="Cliente Travado",
        cnpj="22222222000122",
        status="ATIVO",
        regime="LUCRO PRESUMIDO",
        perfis_ativos="VIP",
    )
    db.add_all([c1, c2])
    db.flush()

    v1 = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c1.id,
        codi_emp=10,
        cnpj="11111111000111",
        situacao_dominio="A",
        regime_dominio="LUCRO PRESUMIDO",
        bloquear_sobrescrita_manual=False,
    )
    v2 = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=c2.id,
        codi_emp=20,
        cnpj="22222222000122",
        situacao_dominio="I",
        regime_dominio="SIMPLES",
        bloquear_sobrescrita_manual=True,
    )
    db.add_all([v1, v2])
    db.commit()

    diffs = listar_divergencias_cadastrais(db, tenant.id)
    assert len(diffs) == 2

    # Aprovar calibração em cliente destravado funciona
    c1_upd = aprovar_calibracao_cliente(db, tenant_id=tenant.id, vinculo_id=v1.id)
    assert c1_upd.regime == "LUCRO PRESUMIDO"

    # Aprovar calibração em cliente travado deve falhar
    with pytest.raises(ValueError, match="trava manual"):
        aprovar_calibracao_cliente(db, tenant_id=tenant.id, vinculo_id=v2.id)

    # Sinais de competência (Q03) atualizam perfis_ativos apenas no destravado
    res_sinais = calibrar_sinais_competencia(
        db,
        tenant.id,
        [
            {"codi_emp": 10, "qtd_entradas": 3, "qtd_saidas": 10, "qtd_servicos": 0, "qtd_folha": 5},
            {"codi_emp": 20, "qtd_entradas": 0, "qtd_saidas": 0, "qtd_servicos": 0, "qtd_folha": 0},
        ],
    )
    db.commit()
    db.refresh(c1)
    db.refresh(c2)

    assert res_sinais["calibrados"] == 1
    assert res_sinais["ignorados_trava"] == 1
    assert "COM_MOVIMENTO" in c1.perfis_ativos
    assert "FOLHA_ATIVA" in c1.perfis_ativos
    assert "SEM_MOVIMENTO" not in c1.perfis_ativos
    assert c2.perfis_ativos == "VIP"


def test_fatos_geradores_idempotentes_e_evidencia_read_only(db):
    tenant = Tenant(razao_social="Marco2 Fatos", cnpj=f"{uuid.uuid4().int % 10**14:014d}")
    db.add(tenant)
    db.flush()

    cliente = Cliente(tenant_id=tenant.id, cliente="Empresa Eventos", cnpj="33333333000133", status="ATIVO")
    db.add(cliente)
    db.flush()

    vinculo = DominioEmpresaVinculo(
        tenant_id=tenant.id,
        cliente_id=cliente.id,
        codi_emp=303,
        cnpj="33333333000133",
    )
    ob_icms = Obrigacao(tenant_id=tenant.id, nome="ICMS-ST Mensal", departamento="FISCAL", status="ATIVO")
    db.add_all([vinculo, ob_icms])
    db.commit()

    # 1) Em Shadow Mode padrão (dry_run=None), NÃO cria tarefas nem obrigações em produção
    r_shadow = processar_fatos_geradores(
        db,
        tenant_id=tenant.id,
        mes_ano="12/2026",
        eventos=[{"codi_emp": 303, "fato_codigo": "APURACAO_ICMS_ST"}],
    )
    assert r_shadow["shadow_mode"] is True
    assert r_shadow["criadas"] == 0
    assert r_shadow["simuladas"] == 1

    # 2) Com dry_run=False explícito, cria tarefa determinística sem duplicar em reexecução
    r1 = processar_fatos_geradores(
        db,
        tenant_id=tenant.id,
        mes_ano="12/2026",
        eventos=[
            {"codi_emp": 303, "fato_codigo": "APURACAO_ICMS_ST"},
            {"codi_emp": 303, "fato_codigo": "RETENCAO_SERVICO"},
        ],
        vencimento_padrao=date(2026, 12, 20),
        dry_run=False,
    )
    assert r1["criadas"] == 2
    assert r1["ja_existentes"] == 0

    r2 = processar_fatos_geradores(
        db,
        tenant_id=tenant.id,
        mes_ano="12/2026",
        eventos=[{"codi_emp": 303, "fato_codigo": "APURACAO_ICMS_ST"}],
        dry_run=False,
    )
    assert r2["criadas"] == 0
    assert r2["ja_existentes"] == 1

    # 2) Evidência Read-Only via Tripla Chave
    gravados = registrar_apuracoes_fiscais(
        db,
        tenant.id,
        "12/2026",
        [{"codi_emp": 303, "tributo": "ICMS-ST", "valor_apurado": 1540.50}],
    )
    db.commit()
    assert gravados == 1

    evidencias = verificar_evidencias_read_only(db, tenant.id, "12/2026")
    assert len(evidencias) == 1
    assert evidencias[0]["badge"] == "Apurado no Domínio"
    assert evidencias[0]["valor_apurado"] == 1540.50
    # Tarefa permanece PENDENTE (Somente indicador visual no Marco 2)
    t = db.query(Tarefa).filter_by(tenant_id=tenant.id, obrigacao_id=ob_icms.id).first()
    assert t.status == "PENDENTE"


def test_acesso_hub_dominio_exclusivo_admin(client):
    from app.api.deps import require_login
    from app.main import app
    from app.models.usuario import Usuario

    original_override = app.dependency_overrides.get(require_login)
    try:
        for nivel in ("GERENTE", "MASTER", "COLABORADOR"):
            app.dependency_overrides[require_login] = lambda n=nivel: Usuario(
                id=uuid.uuid4(),
                tenant_id=uuid.uuid4(),
                email=f"{n.lower()}@janiopontes.com.br",
                nome=f"User {n}",
                ativo=True,
                nivel=n,
            )
            r_html = client.get("/dominio-hub", follow_redirects=False)
            assert r_html.status_code == 303

            r_api = client.post("/api/v1/dominio/hub/agentes", json={"nome": "Agente X"})
            assert r_api.status_code == 403

            r_ev = client.get("/api/v1/dominio/hub/evidencias?mes_ano=12/2026")
            assert r_ev.status_code == 403
    finally:
        if original_override is not None:
            app.dependency_overrides[require_login] = original_override
