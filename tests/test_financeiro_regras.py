"""Testes unitários síncronos e mockados para Regras de Classificação Automática."""
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.services.financeiro.regras_classificacao_service import (
    aplicar_regras_em_pendentes,
    encontrar_plano_por_regra,
    extrair_palavra_chave_regra,
    sugerir_classificacao_por_historico,
)


def test_encontrar_plano_por_regra_respeita_tipo_e_prioridade():
    plano_tarifa = uuid.uuid4()
    plano_cemig = uuid.uuid4()
    regras = [
        SimpleNamespace(texto_contem="TARIFA", tipo_movimento="saida", plano_conta_id=plano_tarifa),
        SimpleNamespace(texto_contem="CEMIG", tipo_movimento=None, plano_conta_id=plano_cemig),
    ]

    assert encontrar_plano_por_regra(regras, "DEBITO TARIFA BANCARIA ITAU", "saida") == plano_tarifa
    assert encontrar_plano_por_regra(regras, "ESTORNO TARIFA", "entrada") is None
    assert encontrar_plano_por_regra(regras, "PAGAMENTO CEMIG DISTRIBUICAO", "saida") == plano_cemig


def test_encontrar_plano_ignora_acentos_e_extrai_keyword():
    plano_cartao = uuid.uuid4()
    regras = [SimpleNamespace(texto_contem="CARTAO CREDITO", tipo_movimento="saida", plano_conta_id=plano_cartao)]
    assert encontrar_plano_por_regra(regras, "PAGAMENTO  CARTÃO   CRÉDITO", "saida") == plano_cartao
    assert extrair_palavra_chave_regra("PIX ENVIADO CEMIG ENERGIA") == "CEMIG ENERGIA"


def test_sugerir_classificacao_por_historico_recomenda_conta():
    mov_pend = SimpleNamespace(id=uuid.uuid4(), descricao="PIX CEMIG ENERGIA MG", tipo="saida")
    plano_energia = uuid.uuid4()
    db_mock = MagicMock()
    db_mock.query.return_value.join.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
        ("PAGAMENTO CEMIG ENERGIA", "saida", plano_energia, "3.1.05", "Energia Elétrica"),
    ]

    sugs = sugerir_classificacao_por_historico(db=db_mock, tenant_id=uuid.uuid4(), pendentes=[mov_pend])
    assert mov_pend.id in sugs
    assert sugs[mov_pend.id]["plano_conta_id"] == str(plano_energia)


def test_aplicar_regras_em_pendentes_classifica_movimentacoes():
    plano_vivo = uuid.uuid4()
    regra = SimpleNamespace(texto_contem="VIVO", tipo_movimento="saida", plano_conta_id=plano_vivo)
    mov1 = SimpleNamespace(descricao="DEBITO AUTOMATICO VIVO FIXO", tipo="saida", plano_conta_id=None, conciliado=False)
    mov2 = SimpleNamespace(descricao="PIX CLIENTE XYZ", tipo="entrada", plano_conta_id=None, conciliado=False)

    db_mock = MagicMock()
    db_mock.query.return_value.filter.return_value.order_by.return_value.all.return_value = [regra]
    db_mock.query.return_value.filter.return_value.all.return_value = [mov1, mov2]

    atualizadas = aplicar_regras_em_pendentes(db=db_mock, tenant_id=uuid.uuid4())
    assert atualizadas == 1
    assert mov1.plano_conta_id == plano_vivo
    assert mov1.conciliado is True
    assert mov2.plano_conta_id is None
    db_mock.commit.assert_called_once()
