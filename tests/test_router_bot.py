import pytest
from app.services.router_bot import classificar_mensagem_cliente

def test_classificacao_por_palavras_chave():
    # Teste Fiscal
    tag, area = classificar_mensagem_cliente("Preciso emitir uma nota fiscal de serviço")
    assert tag == "transferir_fiscal"
    assert area == "Fiscal"

    # Teste Pessoal / RH
    tag, area = classificar_mensagem_cliente("Por favor me envia a folha de pagamento e o holerite")
    assert tag == "transferir_pessoal"
    assert area == "Pessoal"

    # Teste Societário
    tag, area = classificar_mensagem_cliente("Quero fazer uma alteracao contratual no meu cnpj")
    assert tag == "transferir_societario"
    assert area == "Societário"

    # Teste Contábil
    tag, area = classificar_mensagem_cliente("Preciso do balanço patrimonial e DRE para o banco")
    assert tag == "transferir_contabil"
    assert area == "Contábil"


def test_classificacao_por_numero_do_menu():
    # Opção 1 -> Fiscal
    tag, area = classificar_mensagem_cliente("1")
    assert tag == "transferir_fiscal"
    assert area == "Fiscal"

    # Opção 2 -> Pessoal
    tag, area = classificar_mensagem_cliente("2")
    assert tag == "transferir_pessoal"
    assert area == "Pessoal"

    # Opção 5 -> Diretoria
    tag, area = classificar_mensagem_cliente("5")
    assert tag == "transferir_diretoria"
    assert area == "Diretoria"


def test_mensagem_ambigua_retorna_none():
    tag, area = classificar_mensagem_cliente("Olá, boa tarde!")
    assert tag is None
    assert area is None
