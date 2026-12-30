"""
Testes unitários síncronos da Prévia Validada DCTFWeb / EFD-Reinf / Folha (Fase D).
Zero requisições HTTP reais e execução < 0.50s por teste.
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.services.dominio.dctfweb_previa_service import montar_previa_dctfweb


def _fake_db(vinculo, resumos, apuracoes, folhas, tarefas):
    db = MagicMock()
    res_vinculo = MagicMock()
    res_vinculo.scalar_one_or_none.return_value = vinculo

    res_list = []
    for data in (resumos, apuracoes, folhas, tarefas):
        r = MagicMock()
        r.scalars.return_value.all.return_value = data
        res_list.append(r)

    db.execute.side_effect = [res_vinculo, *res_list] if vinculo is not None else [res_vinculo, res_list[3]]
    return db


def test_dctfweb_previa_pronto_sem_divergencias():
    tenant_id = uuid4()
    cliente_id = uuid4()
    vinculo = SimpleNamespace(codi_emp=10)
    resumos = [SimpleNamespace(retencoes=Decimal("150.00"))]
    apuracoes = [SimpleNamespace(tributo="INSS", valor_apurado=Decimal("1200.00"))]
    folhas = [
        SimpleNamespace(
            qtd_ativos=3,
            qtd_admissoes=1,
            qtd_rescisoes=0,
            qtd_ferias=0,
            possui_prolabore=False,
            total_proventos=Decimal("8000.00"),
            base_inss=Decimal("8000.00"),
            valor_inss=Decimal("1200.00"),
            base_fgts=Decimal("8000.00"),
            valor_fgts=Decimal("640.00"),
        )
    ]
    tarefas = [
        SimpleNamespace(
            departamento="FISCAL",
            obrigacao_obj=SimpleNamespace(nome="EFD-Reinf / DCTFWeb"),
            notas_validacao=None,
        ),
        SimpleNamespace(
            departamento="PESSOAL",
            obrigacao_obj=SimpleNamespace(nome="Folha Mensal"),
            notas_validacao=None,
        ),
    ]
    db = _fake_db(vinculo, resumos, apuracoes, folhas, tarefas)

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "PRONTO"
    assert resultado["possui_dados"] is True
    assert resultado["divergencias"] == []
    assert resultado["memoria"]["retencoes_servicos"] == 150.0
    assert resultado["memoria"]["inss_folha"] == 1200.0
    assert resultado["memoria"]["inss_guia"] == 1200.0
    assert resultado["memoria"]["eventos_dp"] == 1


def test_dctfweb_previa_detecta_divergencias():
    tenant_id = uuid4()
    cliente_id = uuid4()
    vinculo = SimpleNamespace(codi_emp=20)
    resumos = [SimpleNamespace(retencoes=Decimal("500.00"))]
    apuracoes = [SimpleNamespace(tributo="INSS", valor_apurado=Decimal("1000.00"))]
    folhas = [
        SimpleNamespace(
            qtd_ativos=2,
            qtd_admissoes=1,
            qtd_rescisoes=1,
            qtd_ferias=0,
            possui_prolabore=True,
            total_proventos=Decimal("6000.00"),
            base_inss=Decimal("6000.00"),
            valor_inss=Decimal("1250.00"),
            base_fgts=Decimal("6000.00"),
            valor_fgts=Decimal("480.00"),
        )
    ]
    db = _fake_db(vinculo, resumos, apuracoes, folhas, [])

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in resultado["divergencias"]}
    assert codigos == {
        "REINF_RETENCAO_SEM_OBRIGACAO",
        "DCTFWEB_BATIMENTO_INSS",
        "DP_EVENTO_SEM_TAREFA",
    }
    assert resultado["memoria"]["diferenca_inss"] == 250.0


def test_dctfweb_previa_sem_dados():
    tenant_id = uuid4()
    cliente_id = uuid4()
    db = _fake_db(None, [], [], [], [])

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "SEM_DADOS"
    assert resultado["possui_dados"] is False
    assert resultado["divergencias"] == []


def test_dctfweb_previa_guia_inss_sem_folha_alerta_pendencia():
    tenant_id = uuid4()
    cliente_id = uuid4()
    vinculo = SimpleNamespace(codi_emp=99)
    resumos = [SimpleNamespace(retencoes=Decimal("3383.07"))]
    apuracoes = [SimpleNamespace(tributo="INSS", valor_apurado=Decimal("1475.60"))]
    tarefas = [
        SimpleNamespace(
            departamento="FISCAL",
            obrigacao_obj=SimpleNamespace(nome="EFD-Reinf / DCTFWeb"),
            notas_validacao=None,
        ),
    ]
    db = _fake_db(vinculo, resumos, apuracoes, [], tarefas)

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in resultado["divergencias"]}
    assert "DCTFWEB_FOLHA_NAO_COLETADA" in codigos
    assert resultado["memoria"]["inss_folha"] == 0.0
    assert resultado["memoria"]["inss_guia"] == 1475.60


def test_dctfweb_previa_nao_duplica_retencoes_entre_cfps():
    tenant_id = uuid4()
    cliente_id = uuid4()
    vinculo = SimpleNamespace(codi_emp=99)
    resumos = [
        SimpleNamespace(retencoes=Decimal("3383.07")),
        SimpleNamespace(retencoes=Decimal("3383.07")),
        SimpleNamespace(retencoes=Decimal("3383.07")),
    ]
    apuracoes = [SimpleNamespace(tributo="INSS", valor_apurado=Decimal("1475.60"))]
    folhas = [
        SimpleNamespace(
            qtd_ativos=50,
            qtd_admissoes=0,
            qtd_rescisoes=0,
            qtd_ferias=0,
            possui_prolabore=False,
            total_proventos=Decimal("100000.00"),
            base_inss=Decimal("100000.00"),
            valor_inss=Decimal("1475.60"),
            base_fgts=Decimal("100000.00"),
            valor_fgts=Decimal("8000.00"),
        )
    ]
    tarefas = [
        SimpleNamespace(
            departamento="FISCAL",
            obrigacao_obj=SimpleNamespace(nome="EFD-Reinf / DCTFWeb"),
            notas_validacao=None,
        ),
    ]
    db = _fake_db(vinculo, resumos, apuracoes, folhas, tarefas)

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "PRONTO"
    assert resultado["memoria"]["retencoes_servicos"] == 3383.07


def test_dctfweb_previa_separa_inss_retido_de_inss_folha():
    tenant_id = uuid4()
    cliente_id = uuid4()
    vinculo = SimpleNamespace(codi_emp=21)
    resumos = [SimpleNamespace(retencoes=Decimal("3383.07"))]
    apuracoes = [SimpleNamespace(tributo="INSS-RET", valor_apurado=Decimal("1475.60"))]
    folhas = [
        SimpleNamespace(
            qtd_ativos=240,
            qtd_admissoes=13,
            qtd_rescisoes=9,
            qtd_ferias=24,
            possui_prolabore=False,
            total_proventos=Decimal("2768990.97"),
            base_inss=Decimal("0.00"),
            valor_inss=Decimal("268300.47"),
            base_fgts=Decimal("0.00"),
            valor_fgts=Decimal("0.00"),
        )
    ]
    tarefas = [
        SimpleNamespace(
            departamento="FISCAL",
            obrigacao_obj=SimpleNamespace(nome="EFD-Reinf / DCTFWeb"),
            notas_validacao=None,
        ),
        SimpleNamespace(
            departamento="PESSOAL",
            obrigacao_obj=SimpleNamespace(nome="Folha Mensal"),
            notas_validacao=None,
        ),
    ]
    db = _fake_db(vinculo, resumos, apuracoes, folhas, tarefas)

    resultado = montar_previa_dctfweb(db, tenant_id, cliente_id, "2026-11")

    assert resultado["status"] == "PENDENCIA"
    codigos = {d["codigo"] for d in resultado["divergencias"]}
    assert "DCTFWEB_GUIA_NAO_COLETADA" in codigos
    assert resultado["memoria"]["inss_folha"] == 268300.47
    assert resultado["memoria"]["inss_guia"] == 0.0
    assert resultado["memoria"]["inss_retido"] == 1475.60
    assert resultado["memoria"]["diferenca_inss"] == 0.0
