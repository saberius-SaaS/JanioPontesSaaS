"""
Testes Unitários do Núcleo Matemático e Tributário do Módulo MEI.
Valida:
  - Cálculo de limites proporcionais (meses de abertura)
  - Termômetro e faixas de risco (REGULAR, ATENCAO, EXCESSO_LEVE, EXCESSO_GRAVE)
  - Análise preditiva de faturamento anual
  - Cálculo da Parcela Isenta do IRPF do Titular (Art. 14 LC 123/06)
  - Motor de auto-classificação inteligente de extratos bancários
Regras P0: 100% síncronos (def test_...), zero rede real, execução rápida (< 500ms).
"""
import datetime
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock, AsyncMock
import pytest

from app.models.mei import MeiParametroFiscal, MeiRegraClassificacao, MeiControleAnual
from app.services.mei.parametro_service import MeiParametroService
from app.services.mei.faturamento_service import MeiFaturamentoService
from app.services.mei.irpf_service import MeiIrpfService
from app.services.mei.classificacao_service import MeiClassificacaoService


def test_calculo_proporcionalidade_abertura():
    """Valida o cálculo do teto proporcional conforme o mês de abertura."""
    param = MeiParametroFiscal(
        ano_calendario=2026,
        teto_anual=Decimal("81000.00"),
        teto_mensal_proporcional=Decimal("6750.00")
    )

    # 1. Empresa aberta no ano anterior (12 meses completos)
    limite, meses = MeiParametroService.calcular_limite_proporcional(
        parametro=param,
        data_abertura=datetime.date(2025, 5, 10),
        ano_calendario=2026
    )
    assert meses == 12
    assert limite == Decimal("81000.00")

    # 2. Empresa aberta em Setembro de 2026 (4 meses: set, out, nov, dez)
    limite, meses = MeiParametroService.calcular_limite_proporcional(
        parametro=param,
        data_abertura=datetime.date(2026, 9, 15),
        ano_calendario=2026
    )
    assert meses == 4
    assert limite == Decimal("27000.00")

    # 3. Empresa aberta em Dezembro de 2026 (1 mês)
    limite, meses = MeiParametroService.calcular_limite_proporcional(
        parametro=param,
        data_abertura=datetime.date(2026, 12, 1),
        ano_calendario=2026
    )
    assert meses == 1
    assert limite == Decimal("6750.00")

    # 4. Empresa aberta em Janeiro de 2026 (12 meses)
    limite, meses = MeiParametroService.calcular_limite_proporcional(
        parametro=param,
        data_abertura=datetime.date(2026, 1, 5),
        ano_calendario=2026
    )
    assert meses == 12
    assert limite == Decimal("81000.00")


def test_faixas_de_risco_termometro():
    """Valida as 4 faixas de risco tributário do MEI."""
    limite = Decimal("81000.00")

    # 1. Faixa Normal / Segura (< 80%)
    pct, status = MeiFaturamentoService.calcular_status_limite(
        faturamento_acumulado=Decimal("50000.00"),
        limite_anual=limite
    )
    assert pct == Decimal("61.73")
    assert status == "REGULAR"

    # 2. Faixa Atenção (80% a 100%)
    pct, status = MeiFaturamentoService.calcular_status_limite(
        faturamento_acumulado=Decimal("68000.00"),
        limite_anual=limite
    )
    assert pct == Decimal("83.95")
    assert status == "ATENCAO"

    # 3. Faixa Excesso Leve (100.01% a 120% / até R$ 97.200,00)
    pct, status = MeiFaturamentoService.calcular_status_limite(
        faturamento_acumulado=Decimal("85000.00"),
        limite_anual=limite
    )
    assert pct == Decimal("104.94")
    assert status == "EXCESSO_LEVE"

    # 4. Faixa Excesso Grave (> 120% / acima de R$ 97.200,00)
    pct, status = MeiFaturamentoService.calcular_status_limite(
        faturamento_acumulado=Decimal("98000.00"),
        limite_anual=limite
    )
    assert pct == Decimal("120.99")
    assert status == "EXCESSO_GRAVE"


def test_projecao_anual_faturamento():
    """Valida a análise preditiva do ritmo de faturamento."""
    limite = Decimal("81000.00")

    # Faturou R$ 42.000 em 6 meses (média 7.000/mês). Projeção = 84.000 (ultrapassa)
    resultado = MeiFaturamentoService.calcular_projecao_anual(
        faturamento_acumulado=Decimal("42000.00"),
        mes_referencia=6,
        limite_vigente=limite
    )
    assert resultado["media_mensal"] == Decimal("7000.00")
    assert resultado["projecao_anual"] == Decimal("84000.00")
    assert resultado["ultrapassa_limite"] is True
    assert resultado["valor_excedente_projetado"] == Decimal("3000.00")
    assert resultado["mes_estimado_estouro"] == 12


def test_calculo_irpf_titular_servicos():
    """Valida a memória de cálculo de IRPF para prestador de serviços (32%)."""
    # Receita: 60k | Despesas: 10k | Lucro: 50k
    res = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=Decimal("60000.00"),
        despesas_comprovadas=Decimal("10000.00"),
        tipo_atividade="SERVICO"
    )

    assert res["lucro_efetivo"] == Decimal("50000.00")
    assert res["aliquota_presuncao_pct"] == Decimal("32.00")

    # Cenário Presumido (sem contabilidade regular)
    # Parcela Isenta = 60.000 * 32% = 19.200,00
    assert res["cenario_presumido"]["parcela_isenta"] == Decimal("19200.00")
    # Rendimento Tributável = 50.000 - 19.200 = 30.800,00
    assert res["cenario_presumido"]["rendimento_tributavel"] == Decimal("30800.00")

    # Cenário com Contabilidade Regular (SaaS JP)
    assert res["cenario_contabil"]["parcela_isenta"] == Decimal("50000.00")
    assert res["cenario_contabil"]["rendimento_tributavel"] == Decimal("0.00")
    assert res["economia_rendimento_protegido"] == Decimal("30800.00")


def test_calculo_irpf_titular_comercio():
    """Valida a memória de cálculo de IRPF para comércio/indústria (8%)."""
    # Receita: 50k | Despesas: 20k | Lucro: 30k
    res = MeiIrpfService.calcular_demonstrativo_irpf(
        receita_bruta_anual=Decimal("50000.00"),
        despesas_comprovadas=Decimal("20000.00"),
        tipo_atividade="COMERCIO"
    )

    assert res["lucro_efetivo"] == Decimal("30000.00")
    assert res["aliquota_presuncao_pct"] == Decimal("8.00")
    # Parcela Isenta Presumida = 50.000 * 8% = 4.000,00
    assert res["cenario_presumido"]["parcela_isenta"] == Decimal("4000.00")
    # Rendimento Tributável = 30.000 - 4.000 = 26.000,00
    assert res["cenario_presumido"]["rendimento_tributavel"] == Decimal("26000.00")


def test_auto_classificacao_extratos():
    """Valida a identificação inteligente de extratos via dicionário nativo e regras aprendidas."""
    # 1. Guia DAS
    res_das = MeiClassificacaoService.classificar_transacao(
        descricao="PAGAMENTO GUIA DAS SIMPLES NACIONAL 10/2026",
        valor=Decimal("75.00"),
        tipo_bancario="DEBITO"
    )
    assert res_das["tipo"] == "SAIDA"
    assert res_das["natureza_saida"] == "TRIBUTO_DAS"
    assert res_das["confianca"] == "ALTA"

    # 2. Despesa Bancária / Tarifa
    res_tarifa = MeiClassificacaoService.classificar_transacao(
        descricao="TARIFA PIX ENVIADO CONTA PJ",
        valor=Decimal("1.50"),
        tipo_bancario="DEBITO"
    )
    assert res_tarifa["tipo"] == "SAIDA"
    assert res_tarifa["natureza_saida"] == "DESPESA_OPERACIONAL"

    # 3. Posto de Combustível
    res_posto = MeiClassificacaoService.classificar_transacao(
        descricao="COMPRA CARTAO AUTO POSTO IPIRANGA LTDA",
        valor=Decimal("150.00"),
        tipo_bancario="DEBITO"
    )
    assert res_posto["tipo"] == "SAIDA"
    assert res_posto["natureza_saida"] == "DESPESA_OPERACIONAL"
    assert "Combustível" in res_posto["categoria"]

    # 4. Recebimento Maquininha Stone
    res_stone = MeiClassificacaoService.classificar_transacao(
        descricao="RECEBIMENTO PIX STONE PAGAMENTOS CRED",
        valor=Decimal("450.00"),
        tipo_bancario="CREDITO"
    )
    assert res_stone["tipo"] == "ENTRADA"
    assert res_stone["origem_receita"] == "SERVICO_SEM_NF"

    # 5. Regra Aprendida Customizada com Prioridade Máxima
    regra_custom = MeiRegraClassificacao(
        padrao_texto="FORNECEDOR BETA",
        tipo="SAIDA",
        natureza_saida="COMPRA_MERCADORIA",
        categoria="Matéria-Prima",
        prioridade=100,
        ativo=True
    )
    res_custom = MeiClassificacaoService.classificar_transacao(
        descricao="TED TRANSF PARA FORNECEDOR BETA PECAS",
        valor=Decimal("1200.00"),
        tipo_bancario="DEBITO",
        regras_customizadas=[regra_custom]
    )
    assert res_custom["tipo"] == "SAIDA"
    assert res_custom["natureza_saida"] == "COMPRA_MERCADORIA"
    assert res_custom["categoria"] == "Matéria-Prima"
    assert res_custom["regra_origem"] == "REQUISITO_APRENDIDO"


def test_gestao_mei_rota_protegida():
    """Valida que a rota /gestao-mei está devidamente registrada e exige autenticação."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/gestao-mei", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "/login"


def test_geracao_relatorio_cgsn_pdf():
    """Valida a emissão do PDF oficial do Relatório Mensal CGSN nº 140/2018."""
    from app.services.mei.relatorio_cgsn_pdf import MeiRelatorioCgsnPdfService

    totais = {
        "comercio_sem_nf": Decimal("1500.00"),
        "comercio_com_nf": Decimal("2500.00"),
        "industria_sem_nf": Decimal("0.00"),
        "industria_com_nf": Decimal("0.00"),
        "servico_sem_nf": Decimal("3000.00"),
        "servico_com_nf": Decimal("4000.00")
    }

    pdf_bytes = MeiRelatorioCgsnPdfService.gerar_pdf(
        razao_social="Oficina Auto Peças e Serviços MEI",
        cnpj="12.345.678/0001-90",
        competencia_formatada="Outubro de 2026",
        totais_quadrantes=totais,
        cidade="Uberaba - MG",
        data_emissao_str="13/11/2026"
    )

    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 1000
    # Verifica assinatura mágica de arquivo PDF
    assert pdf_bytes.startswith(b"%PDF")


def test_portal_meu_mei_rota_protegida():
    """Valida que a rota do portal do cliente /portal/meu-mei exige login e redireciona."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    response = client.get("/portal/meu-mei", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/portal/login"


def test_alertas_service_triagem():
    """Valida a lógica de triagem preventiva de alertas nos limites de 80% e 100%."""
    from unittest.mock import MagicMock
    from app.services.mei.alertas_service import MeiAlertasService
    from app.models.cliente import Cliente
    from app.models.mei import MeiControleAnual

    cli_atencao = Cliente(
        id=uuid.uuid4(),
        cliente="Oficina Alfa MEI",
        cnpj="11.111.111/0001-11",
        telefone="34999990001",
        email="alfa@teste.com",
        status="ATIVO"
    )
    ctrl_atencao = MeiControleAnual(
        cliente_id=cli_atencao.id,
        faturamento_acumulado=Decimal("68000.00"),
        limite_faturamento_anual=Decimal("81000.00"),
        percentual_atingido=Decimal("83.95"),
        status_limite="ATENCAO"
    )
    ctrl_atencao.cliente = cli_atencao

    cli_excesso = Cliente(
        id=uuid.uuid4(),
        cliente="Mecânica Beta MEI",
        cnpj="22.222.222/0001-22",
        telefone="34999990002",
        email="beta@teste.com",
        status="ATIVO"
    )
    ctrl_excesso = MeiControleAnual(
        cliente_id=cli_excesso.id,
        faturamento_acumulado=Decimal("85000.00"),
        limite_faturamento_anual=Decimal("81000.00"),
        percentual_atingido=Decimal("104.94"),
        status_limite="EXCESSO_LEVE"
    )
    ctrl_excesso.cliente = cli_excesso

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_filter = MagicMock()
    mock_filter.all.return_value = [ctrl_atencao, ctrl_excesso]
    mock_query.filter.return_value = mock_filter
    mock_db.query.return_value = mock_query

    resultado = MeiAlertasService.verificar_e_gerar_alertas_carteira(
        db=mock_db,
        tenant_id=uuid.uuid4(),
        ano_calendario=2026
    )

    assert resultado["total_analisados"] == 2
    assert resultado["total_alertas_80"] == 1
    assert resultado["total_alertas_100"] == 1
    assert resultado["clientes_atencao"][0]["razao_social"] == "Oficina Alfa MEI"
    assert resultado["clientes_criticos"][0]["razao_social"] == "Mecânica Beta MEI"
    assert "83.95%" in resultado["clientes_atencao"][0]["mensagem_sugerida"]


def test_painel_gestao_mei_renderizacao_html():
    """Valida a renderização real do template gestao_mei/index.html (garante compatibilidade com Starlette)."""
    from fastapi.testclient import TestClient
    from unittest.mock import patch, MagicMock
    from app.main import app
    from app import models
    from app.models.usuario import Usuario

    mock_user = Usuario(
        id=uuid.uuid4(),
        nome="Janio Admin",
        email="janio@teste.com",
        tenant_id=uuid.uuid4(),
        nivel="ADMIN",
        ativo=True
    )

    mock_cli = models.Cliente(
        id=uuid.uuid4(),
        cliente="Oficina Alfa MEI",
        regime="SIMPLES - MEI",
        status="ATIVO",
        tenant_id=mock_user.tenant_id
    )

    mock_ctrl = MeiControleAnual(
        id=uuid.uuid4(),
        tenant_id=mock_user.tenant_id,
        cliente_id=mock_cli.id,
        ano_calendario=2026,
        limite_faturamento_anual=Decimal("81000.00"),
        faturamento_acumulado=Decimal("50000.00"),
        percentual_atingido=Decimal("61.73"),
        status_limite="REGULAR"
    )
    mock_ctrl.cliente = mock_cli

    with patch("app.routers.gestao_mei.get_user_from_cookie", return_value=mock_user):
        with patch("app.routers.gestao_mei.get_db") as mock_get_db:
            with patch("app.services.mei.faturamento_service.MeiFaturamentoService.obter_ou_inicializar_controle", return_value=mock_ctrl):
                mock_session = MagicMock()
                mock_query = MagicMock()
                mock_filter = MagicMock()
                mock_filter.all.return_value = [mock_cli]
                mock_filter.count.return_value = 0
                mock_query.filter.return_value = mock_filter
                mock_session.query.return_value = mock_query
                mock_get_db.return_value = mock_session

                from app.database import get_db
                app.dependency_overrides[get_db] = lambda: mock_session

                try:
                    client = TestClient(app)
                    response = client.get("/gestao-mei")
                    assert response.status_code == 200
                    assert "Gestão MEI" in response.text
                    assert "Oficina Alfa MEI" in response.text
                    assert "Restam R$" in response.text
                finally:
                    app.dependency_overrides.clear()


def test_ficha_cliente_mei_renderizacao_html():
    """Valida a renderização real da Ficha Individual do Cliente (gestao_mei/ficha_cliente.html)."""
    from fastapi.testclient import TestClient
    from unittest.mock import patch, MagicMock
    from app.main import app
    from app import models
    from app.models.usuario import Usuario

    mock_user = Usuario(
        id=uuid.uuid4(),
        nome="Janio Admin",
        email="janio@teste.com",
        tenant_id=uuid.uuid4(),
        nivel="ADMIN",
        ativo=True
    )

    mock_cli = models.Cliente(
        id=uuid.uuid4(),
        cliente="Oficina Alfa MEI",
        regime="SIMPLES - MEI",
        cnpj="11.222.333/0001-44",
        status="ATIVO",
        tenant_id=mock_user.tenant_id
    )

    mock_ctrl = MeiControleAnual(
        id=uuid.uuid4(),
        tenant_id=mock_user.tenant_id,
        cliente_id=mock_cli.id,
        ano_calendario=2026,
        limite_faturamento_anual=Decimal("81000.00"),
        faturamento_acumulado=Decimal("45000.00"),
        despesas_acumuladas=Decimal("12000.00"),
        lucro_contabil_acumulado=Decimal("33000.00"),
        percentual_atingido=Decimal("55.56"),
        meses_ativos=12,
        status_limite="REGULAR"
    )
    mock_ctrl.cliente = mock_cli

    with patch("app.routers.gestao_mei.get_user_from_cookie", return_value=mock_user):
        with patch("app.routers.gestao_mei.get_db") as mock_get_db:
            with patch("app.services.mei.faturamento_service.MeiFaturamentoService.obter_ou_inicializar_controle", return_value=mock_ctrl), \
                 patch("app.services.mei.faturamento_service.MeiFaturamentoService.recalcular_controle", return_value=mock_ctrl):
                mock_session = MagicMock()
                mock_query = MagicMock()
                mock_filter = MagicMock()
                mock_filter.first.return_value = mock_cli
                mock_filter.all.return_value = []
                mock_query.filter.return_value = mock_filter
                mock_session.query.return_value = mock_query
                mock_get_db.return_value = mock_session

                from app.database import get_db
                app.dependency_overrides[get_db] = lambda: mock_session

                try:
                    client = TestClient(app)
                    response = client.get(f"/gestao-mei/cliente/{mock_cli.id}")
                    assert response.status_code == 200
                    assert "Oficina Alfa MEI" in response.text
                    assert "Livro Caixa" in response.text
                    assert "Art. 14 LC 123/2006" in response.text
                finally:
                    app.dependency_overrides.clear()


def test_obter_ou_inicializar_controle_com_data_abertura_receita_vs_data_entrada_escritorio():
    """
    Garante que o Limite Vigente é calculado pela data de abertura do CNPJ na Receita Federal,
    e NUNCA pela data de entrada do cliente no escritório de contabilidade.
    """
    import asyncio
    from unittest.mock import MagicMock
    from app.models.cliente import Cliente
    from app.models.mei import MeiParametroFiscal, MeiControleAnual
    from app.services.mei.faturamento_service import MeiFaturamentoService

    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    # Cliente entrou no escritório em Outubro/2026, mas tem CNPJ aberto na Receita desde 2021
    cli = Cliente(
        id=cliente_id,
        tenant_id=tenant_id,
        cliente="Oficina Eletro Peças MEI",
        cnpj="12.345.678/0001-90",
        data_entrada=datetime.date(2026, 10, 1),  # Entrada no escritório
        data_abertura=datetime.date(2021, 5, 10), # Abertura na Receita Federal
        status="ATIVO"
    )

    param = MeiParametroFiscal(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        ano_calendario=2026,
        teto_anual=Decimal("81000.00"),
        teto_mensal_proporcional=Decimal("6750.00"),
        ativo=True
    )

    mock_db = MagicMock()
    # Primeiro retorno para filtro de MeiControleAnual (não existe ainda)
    # Segundo retorno para filtro de Cliente
    mock_query = MagicMock()
    mock_filter = MagicMock()
    mock_filter.first.side_effect = [None, cli]
    mock_query.filter.return_value = mock_filter
    mock_db.query.return_value = mock_query

    with patch("app.services.mei.parametro_service.MeiParametroService.obter_ou_criar_parametros", return_value=param):
        controle = MeiFaturamentoService.obter_ou_inicializar_controle(
            db=mock_db,
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            ano_calendario=2026
        )

    # Como o CNPJ foi aberto em 2021, o MEI tem direito aos 12 meses integrais em 2026 (R$ 81.000,00)
    # e NÃO apenas 3 meses (R$ 20.250,00) da data de entrada no escritório!
    assert controle.meses_ativos == 12
    assert controle.limite_faturamento_anual == Decimal("81000.00")
    assert controle.data_inicio_atividade == datetime.date(2021, 5, 10)


def test_obter_ou_inicializar_controle_proporcional_abertura_no_ano():
    """Garante proporcionalidade correta quando o CNPJ foi aberto no próprio ano corrente."""
    from unittest.mock import MagicMock
    from app.models.cliente import Cliente
    from app.models.mei import MeiParametroFiscal
    from app.services.mei.faturamento_service import MeiFaturamentoService

    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    # CNPJ aberto em Maio/2026 na Receita Federal (maio a dezembro = 8 meses)
    cli = Cliente(
        id=cliente_id,
        tenant_id=tenant_id,
        cliente="Nova Lanchonete MEI",
        cnpj="99.888.777/0001-66",
        data_entrada=datetime.date(2026, 9, 1),   # Entrou no escritório em setembro
        data_abertura=datetime.date(2026, 5, 20), # Aberta na Receita em maio
        status="ATIVO"
    )

    param = MeiParametroFiscal(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        ano_calendario=2026,
        teto_anual=Decimal("81000.00"),
        teto_mensal_proporcional=Decimal("6750.00"),
        ativo=True
    )

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_filter = MagicMock()
    mock_filter.first.side_effect = [None, cli]
    mock_query.filter.return_value = mock_filter
    mock_db.query.return_value = mock_query

    with patch("app.services.mei.parametro_service.MeiParametroService.obter_ou_criar_parametros", return_value=param):
        controle = MeiFaturamentoService.obter_ou_inicializar_controle(
            db=mock_db,
            tenant_id=tenant_id,
            cliente_id=cliente_id,
            ano_calendario=2026
        )

    # 12 - 5 + 1 = 8 meses ativos
    # 8 * 6.750,00 = 54.000,00
    assert controle.meses_ativos == 8
    assert controle.limite_faturamento_anual == Decimal("54000.00")
    assert controle.data_inicio_atividade == datetime.date(2026, 5, 20)


def test_sincronizar_dados_cnpj_receita_federal():
    """Valida o método sincronizar_dados_cnpj mockando chamada à BrasilAPI (zero rede real)."""
    import asyncio
    from unittest.mock import MagicMock, AsyncMock
    from app.models.cliente import Cliente
    from app.models.mei import MeiParametroFiscal, MeiControleAnual
    from app.services.mei.faturamento_service import MeiFaturamentoService
    from app.services.cnpj_service import CNPJService

    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()

    cli = Cliente(
        id=cliente_id,
        tenant_id=tenant_id,
        cliente="Oficina Teste MEI",
        cnpj="33.444.555/0001-66",
        data_abertura=None,  # Inicialmente sem data
        status="ATIVO"
    )

    controle_existente = MeiControleAnual(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        ano_calendario=2026,
        data_inicio_atividade=None,
        meses_ativos=12,
        limite_faturamento_anual=Decimal("81000.00"),
        faturamento_acumulado=Decimal("10000.00"),
        percentual_atingido=Decimal("12.35"),
        status_limite="REGULAR"
    )

    param = MeiParametroFiscal(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        ano_calendario=2026,
        teto_anual=Decimal("81000.00"),
        teto_mensal_proporcional=Decimal("6750.00"),
        ativo=True
    )

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_filter = MagicMock()
    mock_filter.first.return_value = cli
    mock_query.filter.return_value = mock_filter
    mock_db.query.return_value = mock_query

    mock_cnpj_info = {
        "sucesso": True,
        "cnpj": "33444555000166",
        "razao_social": "OFICINA TESTE MEI LTDA",
        "nome_fantasia": "OFICINA TESTE",
        "data_inicio_atividade": "2026-07-01",  # Aberta em Julho/2026
        "cnae_principal": "4520-0/01",
        "opcao_pelo_mei": True
    }

    with patch.object(CNPJService, "consultar_cnpj", new_callable=AsyncMock) as mock_consultar, \
         patch.object(MeiFaturamentoService, "obter_ou_inicializar_controle", return_value=controle_existente), \
         patch("app.services.mei.parametro_service.MeiParametroService.obter_ou_criar_parametros", return_value=param):
        mock_consultar.return_value = mock_cnpj_info

        ctrl_atualizado, dados = asyncio.run(
            MeiFaturamentoService.sincronizar_dados_cnpj(
                db=mock_db,
                tenant_id=tenant_id,
                cliente_id=cliente_id,
                ano_calendario=2026
            )
        )

    # 12 - 7 + 1 = 6 meses ativos
    # 6 * 6.750,00 = 40.500,00
    assert cli.data_abertura == datetime.date(2026, 7, 1)
    assert ctrl_atualizado.meses_ativos == 6
    assert ctrl_atualizado.limite_faturamento_anual == Decimal("40500.00")
    assert ctrl_atualizado.data_inicio_atividade == datetime.date(2026, 7, 1)


def test_sanitizar_descricao_ofx():
    """Garante a remoção estrita de resíduos de tags OFX (</MEMO>, </NAME>, etc.)."""
    from app.services.mei.classificacao_service import MeiClassificacaoService

    # 1. Caso relatado: tag </MEMO> no final
    assert MeiClassificacaoService.sanitizar_descricao_ofx("PIX ENVIADO FORNECEDOR ABC</MEMO>") == "PIX ENVIADO FORNECEDOR ABC"
    assert MeiClassificacaoService.sanitizar_descricao_ofx("PAGAMENTO POSTO IPIRANGA</memo>") == "PAGAMENTO POSTO IPIRANGA"
    # 2. Tag <NAME> e tags SGML/XML
    assert MeiClassificacaoService.sanitizar_descricao_ofx("<NAME>RECEBIMENTO CLIENTE</NAME>") == "RECEBIMENTO CLIENTE"
    # 3. Descrição nula ou vazia
    assert MeiClassificacaoService.sanitizar_descricao_ofx(None) == "Lançamento bancário"
    assert MeiClassificacaoService.sanitizar_descricao_ofx("   ") == "Lançamento bancário"


def test_editar_movimentacao_classificacao():
    """Valida a edição de movimentação e criação de regra de auto-aprendizado."""
    from unittest.mock import MagicMock
    from app.models.mei import MeiMovimentacaoCaixa, MeiControleAnual
    from app.services.mei.classificacao_service import MeiClassificacaoService

    tenant_id = uuid.uuid4()
    cliente_id = uuid.uuid4()
    mov_id = uuid.uuid4()

    mov = MeiMovimentacaoCaixa(
        id=mov_id,
        tenant_id=tenant_id,
        cliente_id=cliente_id,
        data_movimento=datetime.date(2026, 10, 15),
        tipo="SAIDA",
        valor=Decimal("150.00"),
        descricao="POSTO SHELL COMBUSTIVEL</MEMO>",
        categoria="Despesas Gerais",  # Classificado inicialmente como despesas gerais
        natureza_saida="DESPESA_OPERACIONAL",
        conciliado=True
    )

    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_filter = MagicMock()
    # Primeiro retorno para MeiMovimentacaoCaixa, segundo para MeiRegraClassificacao (não existe ainda)
    mock_filter.first.side_effect = [mov, None]
    mock_query.filter.return_value = mock_filter
    mock_db.query.return_value = mock_query

    with patch("app.services.mei.faturamento_service.MeiFaturamentoService.recalcular_controle"):
        mov_editada, ano = MeiClassificacaoService.editar_movimentacao(
            db=mock_db,
            tenant_id=tenant_id,
            mov_id=mov_id,
            data_movimento=datetime.date(2026, 10, 15),
            tipo="SAIDA",
            valor=Decimal("150.00"),
            descricao="POSTO SHELL COMBUSTIVEL",
            origem_receita=None,
            natureza_saida="DESPESA_OPERACIONAL",
            categoria="Combustível e Transporte",
            numero_documento="NF-1234",
            lembrar_regra=True
        )

    assert mov_editada.categoria == "Combustível e Transporte"
    assert mov_editada.descricao == "POSTO SHELL COMBUSTIVEL"
    assert mov_editada.numero_documento == "NF-1234"
    assert ano == 2026
    # Verifica que adicionou nova regra aprendida
    assert mock_db.add.called




