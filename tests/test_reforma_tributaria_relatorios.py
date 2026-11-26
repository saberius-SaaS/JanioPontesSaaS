"""
Testes unitários e de integração para ingestão de relatórios (Domínio, Jettax, A10)
na Reforma Tributária.
Totalmente isolado de rede externa (100% mocks de I/O e Storage) e com execução < 0.50s por teste.
"""
import io
import pytest
import uuid
from unittest.mock import AsyncMock, patch

from app.models.tenant import Tenant
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.reforma_tributaria import ClienteDossieReforma
from app.services.reforma_tributaria.report_checklist import ReportChecklistService, CATALOGO_RELATORIOS
from app.services.reforma_tributaria.report_ingestion_service import ReportIngestionService, parse_float_br


@pytest.fixture
def ambiente_relatorios(db):
    """Cria tenant, admin e cliente para os testes de ingestão de relatórios."""
    sufixo = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        razao_social=f"Escritório Auditoria {sufixo}",
        cnpj=f"{uuid.uuid4().int % 100000000:08d}000199",
        ativo=True
    )
    db.add(tenant)
    db.commit()

    admin = Usuario(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        nome="Analista Tributário",
        email=f"analista_{sufixo}@auditoria.com",
        nivel="ADMIN",
        ativo=True
    )
    db.add(admin)

    cliente_simples = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Comércio Varejista do Sul LTDA",
        cnpj="11222333000144",
        regime="SIMPLES NACIONAL",
        status="ATIVO"
    )
    cliente_presumido = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Engenharia e Projetos Alfa SA",
        cnpj="44555666000188",
        regime="LUCRO PRESUMIDO",
        status="ATIVO"
    )
    cliente_real = Cliente(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        cliente="Indústria Metalúrgica Beta LTDA",
        cnpj="77888999000100",
        regime="LUCRO REAL",
        status="ATIVO"
    )
    db.add_all([cliente_simples, cliente_presumido, cliente_real])
    db.commit()

    return {
        "tenant": tenant,
        "admin": admin,
        "cliente_simples": cliente_simples,
        "cliente_presumido": cliente_presumido,
        "cliente_real": cliente_real
    }


# ==================== TESTES UNITÁRIOS: CHECKLIST ====================

def test_checklist_por_regime_tributario():
    """Garante que o checklist solicita os relatórios adequados a cada regime tributário e atividade econômica."""
    # Simples Nacional (Serviços): 4 relatórios (PGDAS, Balancete, Serviços e Folha)
    chk_simples = ReportChecklistService.obter_checklist("SIMPLES NACIONAL", tipo_atividade="SERVICOS")
    ids_simples = [item["id"] for item in chk_simples]
    assert len(ids_simples) == 4
    assert ids_simples == ["PGDAS_EXTRATO", "DOMINIO_BALANCETE", "DOMINIO_SERVICOS", "DOMINIO_FOLHA"]

    # Lucro Presumido (Serviços): 3 relatórios (Balancete Completo, Serviços Prestados e Folha)
    chk_presumido = ReportChecklistService.obter_checklist("LUCRO PRESUMIDO", tipo_atividade="SERVICOS")
    ids_presumido = [item["id"] for item in chk_presumido]
    assert len(ids_presumido) == 3
    assert ids_presumido == ["DOMINIO_BALANCETE", "DOMINIO_SERVICOS", "DOMINIO_FOLHA"]

    # Lucro Real (Serviços): 3 relatórios (Balancete Completo, Serviços Prestados e Folha)
    chk_real = ReportChecklistService.obter_checklist("LUCRO REAL", tipo_atividade="SERVICOS")
    ids_real = [item["id"] for item in chk_real]
    assert len(ids_real) == 3
    assert ids_real == ["DOMINIO_BALANCETE", "DOMINIO_SERVICOS", "DOMINIO_FOLHA"]

    # Indústria (Lucro Presumido): 4 relatórios (Balancete, Saídas de Produtos, Entradas de Insumos e Folha)
    chk_ind_presumido = ReportChecklistService.obter_checklist("LUCRO PRESUMIDO", tipo_atividade="INDUSTRIA")
    ids_ind_presumido = [item["id"] for item in chk_ind_presumido]
    assert len(ids_ind_presumido) == 4
    assert ids_ind_presumido == ["DOMINIO_BALANCETE", "DOMINIO_SAIDAS", "DOMINIO_ENTRADAS", "DOMINIO_FOLHA"]

    # Atividade Mista (Indústria/Comércio + Serviços no Lucro Presumido): 5 relatórios
    chk_misto = ReportChecklistService.obter_checklist("LUCRO PRESUMIDO", tipo_atividade="MISTO")
    ids_misto = [item["id"] for item in chk_misto]
    assert len(ids_misto) == 5
    assert ids_misto == ["DOMINIO_BALANCETE", "DOMINIO_SAIDAS", "DOMINIO_SERVICOS", "DOMINIO_ENTRADAS", "DOMINIO_FOLHA"]


def test_validar_status_envio_checklist():
    """Valida o cálculo de progresso e detecção de faltantes no checklist."""
    checklist = ReportChecklistService.obter_checklist("LUCRO PRESUMIDO", tipo_atividade="SERVICOS")
    enviados_parcial = [
        {"tipo_relatorio": "DOMINIO_BALANCETE", "nome_arquivo": "balancete_2024.pdf", "enviado_em": "19/10/2026"}
    ]

    status = ReportChecklistService.validar_status_envio(checklist, enviados_parcial)
    assert status["total_obrigatorios"] == 3
    assert status["total_obrigatorios_enviados"] == 1
    assert status["checklist_completo"] is False
    assert status["percentual_conclusao"] == 33.3
    assert len(status["obrigatorios_faltantes"]) == 2

    # Agora simula 100% dos obrigatórios enviados (Balancete, Serviços e Folha)
    enviados_completo = [
        {"tipo_relatorio": "DOMINIO_BALANCETE", "nome_arquivo": "balancete.pdf"},
        {"tipo_relatorio": "DOMINIO_SERVICOS", "nome_arquivo": "servicos.pdf"},
        {"tipo_relatorio": "DOMINIO_FOLHA", "nome_arquivo": "resumo_folha.pdf"}
    ]
    status_completo = ReportChecklistService.validar_status_envio(checklist, enviados_completo)
    assert status_completo["checklist_completo"] is True
    assert status_completo["percentual_conclusao"] == 100.0
    assert len(status_completo["obrigatorios_faltantes"]) == 0


# ==================== TESTES UNITÁRIOS: PARSERS E EXTRAÇÃO ====================

def test_parse_float_br():
    """Valida conversão de formatos numéricos monetários brasileiros."""
    assert parse_float_br("R$ 1.250.340,50") == 1250340.50
    assert parse_float_br("500.000,00") == 500000.00
    assert parse_float_br("15.5%") == 15.5
    assert parse_float_br("(10.000,00)") == -10000.00
    assert parse_float_br("") == 0.0
    assert parse_float_br(None) == 0.0


def test_identificar_tipo_relatorio_heuristica():
    """Garante classificação correta a partir de termos e cabeçalhos dos sistemas."""
    texto_dominio = "DOMINIO SISTEMAS - RESUMO DA FOLHA DE PAGAMENTO - COMPETÊNCIA: 01/2024 a 12/2024 - Total da Folha: R$ 350.000,00"
    tipo, sist = ReportIngestionService.identificar_tipo_relatorio(texto_dominio, "relatorio.txt")
    assert tipo == "DOMINIO_FOLHA"
    assert sist == "DOMINIO"

    texto_jettax = "JETTAX FISCAL - RELATÓRIO DE ENTRADAS ANALÍTICAS POR CFOP - Total Geral das Entradas: R$ 1.200.000,00"
    tipo, sist = ReportIngestionService.identificar_tipo_relatorio(texto_jettax, "entradas.csv")
    assert tipo == "JETTAX_ENTRADAS"
    assert sist == "JETTAX"

    texto_a10 = "A10 TRIBUTÁRIO - RELATÓRIO DE VENDAS E FATURAMENTO POR CLIENTE - Total Faturado: R$ 4.500.000,00"
    tipo, sist = ReportIngestionService.identificar_tipo_relatorio(texto_a10, "vendas.txt")
    assert tipo == "A10_FATURAMENTO"
    assert sist == "A10"


def test_extracao_csv_jettax():
    """Valida extração direta de um arquivo CSV de Entradas do Jettax."""
    conteudo_csv = (
        "Sistema;Jettax Fiscal\n"
        "Relatorio;Entradas Analiticas\n"
        "Periodo;01/01/2024 a 31/12/2024\n"
        "Total Geral das Entradas;R$ 850.000,00\n"
        "Fornecedores Simples;R$ 255.000,00\n"
    ).encode("utf-8")

    resultado = ReportIngestionService.processar_relatorio(conteudo_csv, "jettax_entradas.csv")
    assert resultado["sucesso"] is True
    assert resultado["tipo_relatorio"] == "JETTAX_ENTRADAS"
    assert resultado["periodo_detectado"] == "01/01/2024 a 31/12/2024"
    assert resultado["dados_extraidos"]["compras_insumos_com_credito"] == 850000.00
    assert resultado["dados_extraidos"]["percentual_compras_simples"] == 30.00


def test_consolidacao_relatorios_com_e_sem_divergencia_temporal():
    """Garante que a consolidação une os dados e detecta divergências de período entre arquivos."""
    rel1 = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_FOLHA",
        "periodo_detectado": "01/2024 a 12/2024",
        "dados_extraidos": {"despesas_folha_salarios": 200000.0}
    }
    rel2_mesmo_periodo = {
        "sucesso": True,
        "tipo_relatorio": "A10_FATURAMENTO",
        "periodo_detectado": "01/2024 a 12/2024",
        "dados_extraidos": {"faturamento_anual_total": 1000000.0, "percentual_b2b": 70.0}
    }

    cons1 = ReportIngestionService.consolidar_relatorios([rel1, rel2_mesmo_periodo])
    assert cons1["dados_consolidados"]["faturamento_anual_total"] == 1000000.0
    assert cons1["dados_consolidados"]["despesas_folha_salarios"] == 200000.0
    assert cons1["dados_consolidados"]["percentual_b2b"] == 70.0
    assert len(cons1["avisos_inconsistencia"]) == 0

    # Agora simula período conflitante (ex: 2024 vs 2025)
    rel3_periodo_divergente = {
        "sucesso": True,
        "tipo_relatorio": "JETTAX_ENTRADAS",
        "periodo_detectado": "01/2025 a 06/2025",
        "dados_extraidos": {"compras_insumos_com_credito": 400000.0}
    }
    cons2 = ReportIngestionService.consolidar_relatorios([rel1, rel3_periodo_divergente])
    assert len(cons2["avisos_inconsistencia"]) > 0
    assert "Divergência de competência temporal detectada" in cons2["avisos_inconsistencia"][0]


# ==================== TESTES DE INTEGRAÇÃO DE ROTAS (FASTAPI) ====================

def test_endpoint_get_checklist_cliente(client, db, ambiente_relatorios):
    """Testa endpoint GET /reforma-tributaria/cliente/{cliente_id}/checklist-relatorios."""
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_presumido"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    res = client.get(f"/reforma-tributaria/cliente/{cliente.id}/checklist-relatorios")
    assert res.status_code == 200
    data = res.json()
    assert data["cliente_id"] == str(cliente.id)
    assert data["regime"] == "LUCRO PRESUMIDO"
    # Padrão Serviços: 3 obrigatórios (DOMINIO_BALANCETE, DOMINIO_SERVICOS e DOMINIO_FOLHA)
    assert data["total_obrigatorios"] == 3
    assert data["checklist_completo"] is False
    assert len(data["checklist"]) >= 3

    # Testa sobreposição dinâmica via parâmetro de atividade (Indústria no Lucro Presumido)
    res_ind = client.get(f"/reforma-tributaria/cliente/{cliente.id}/checklist-relatorios?atividade=INDUSTRIA")
    assert res_ind.status_code == 200
    data_ind = res_ind.json()
    assert data_ind["tipo_atividade"] == "INDUSTRIA"
    assert data_ind["total_obrigatorios"] == 4
    ids_ind = [item["id"] for item in data_ind["checklist"]]
    assert ids_ind == ["DOMINIO_BALANCETE", "DOMINIO_SAIDAS", "DOMINIO_ENTRADAS", "DOMINIO_FOLHA"]


def test_endpoint_upload_relatorios_com_mock_storage(client, db, ambiente_relatorios):
    """Testa upload de arquivos múltiplos com mock do Storage (Zero chamadas reais de rede)."""
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_presumido"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    csv_fake = (
        "DOMINIO SISTEMAS\n"
        "RESUMO DA FOLHA DE PAGAMENTO\n"
        "Periodo: 01/01/2024 a 31/12/2024\n"
        "Total Geral da Folha: R$ 380.000,00\n"
    ).encode("utf-8")

    files = [
        ("arquivos", ("folha_2024.csv", io.BytesIO(csv_fake), "text/csv"))
    ]

    with patch("app.core.storage_service.storage_service.upload_file", new_callable=AsyncMock) as mock_upload:
        mock_upload.return_value = "https://storage.googleapis.com/janio-pontes-saas-docs-us/reforma/folha_mock.csv"

        res = client.post(
            f"/reforma-tributaria/cliente/{cliente.id}/upload-relatorios",
            files=files
        )

        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "SUCESSO"
        assert len(data["novos_processados"]) == 1
        assert data["novos_processados"][0]["tipo_relatorio"] == "DOMINIO_FOLHA"
        assert data["proposta_conferencia"]["dados_consolidados"]["despesas_folha_salarios"] == 380000.0


def test_endpoint_confirmar_extracao_e_remover_relatorio(client, db, ambiente_relatorios):
    """Testa salvar números validados na conferência prévia e excluir anexo do dossiê."""
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_real"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Cria dossiê com um anexo prévio
    rel_id = str(uuid.uuid4())
    dossie = ClienteDossieReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        regime_apurado="LUCRO REAL",
        relatorios_anexados=[{
            "id": rel_id,
            "tipo_relatorio": "DOMINIO_DRE",
            "nome_arquivo": "dre_analitica_2024.pdf",
            "storage_path": "https://storage.googleapis.com/mock.pdf"
        }]
    )
    db.add(dossie)
    db.commit()

    # Confirma extração
    payload_conf = {
        "competencia_base": "2024 Completo",
        "faturamento_anual_total": 5200000.0,
        "faturamento_servicos": 1200000.0,
        "faturamento_produtos": 4000000.0,
        "percentual_b2b": 85.0,
        "percentual_b2c": 15.0,
        "compras_insumos_com_credito": 2100000.0,
        "despesas_folha_salarios": 950000.0,
        "percentual_compras_simples": 20.0,
        "aliquota_iss_atual": 5.0,
        "aliquota_icms_media_atual": 18.0
    }

    res_conf = client.post(
        f"/reforma-tributaria/cliente/{cliente.id}/confirmar-extracao",
        json=payload_conf
    )
    assert res_conf.status_code == 200
    db.refresh(dossie)
    assert float(dossie.faturamento_anual_total) == 5200000.0
    assert float(dossie.despesas_folha_salarios) == 950000.0
    assert dossie.competencia_base == "2024 Completo"

    # Remove anexo
    res_del = client.delete(f"/reforma-tributaria/cliente/{cliente.id}/relatorios/{rel_id}")
    assert res_del.status_code == 200
    db.refresh(dossie)
    assert len(dossie.relatorios_anexados) == 0


def test_upload_multi_arquivos_dominio_simultaneos(client, db, ambiente_relatorios):
    """
    Garante que o envio simultâneo de 3 arquivos do Sistema Domínio (Folha, Balancete e DRE)
    em uma única requisição processa, classifica e persiste os 3 documentos sem que um sobrescreva o outro.
    """
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_real"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    csv_folha = (
        "DOMINIO SISTEMAS\n"
        "RESUMO DA FOLHA DE PAGAMENTO\n"
        "Periodo: 01/01/2024 a 31/12/2024\n"
        "Total Geral da Folha: R$ 450.000,00\n"
    ).encode("utf-8")

    csv_dre = (
        "DOMINIO SISTEMAS\n"
        "DEMONSTRAÇÃO DO RESULTADO DO EXERCÍCIO (DRE)\n"
        "Periodo: 01/01/2024 a 31/12/2024\n"
        "Receita Operacional Bruta: R$ 3.200.000,00\n"
        "Prestação de Serviços: R$ 1.200.000,00\n"
        "Venda de Mercadorias: R$ 2.000.000,00\n"
    ).encode("utf-8")

    csv_balancete = (
        "DOMINIO SISTEMAS\n"
        "BALANCETE DE VERIFICAÇÃO ANALÍTICO\n"
        "Periodo: 01/01/2024 a 31/12/2024\n"
        "Total de Custos e Despesas: R$ 1.100.000,00\n"
    ).encode("utf-8")

    files = [
        ("arquivos", ("folha_anual.csv", io.BytesIO(csv_folha), "text/csv")),
        ("arquivos", ("dre_analitica.csv", io.BytesIO(csv_dre), "text/csv")),
        ("arquivos", ("balancete_verificacao.csv", io.BytesIO(csv_balancete), "text/csv")),
    ]

    with patch("app.core.storage_service.storage_service.upload_file", new_callable=AsyncMock) as mock_upload:
        mock_upload.side_effect = lambda f, cliente_nome=None: f"https://storage.googleapis.com/janio-pontes-saas-docs-us/reforma/{f.filename}"

        res = client.post(
            f"/reforma-tributaria/cliente/{cliente.id}/upload-relatorios",
            files=files,
            data={"sistema_origem": "DOMINIO"}
        )

        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "SUCESSO"
        # 1. Os 3 arquivos devem estar na lista de novos processados
        assert len(data["novos_processados"]) == 3
        # 2. Total anexados no dossiê deve ser 3
        assert data["total_anexados"] == 3

        tipos_processados = {item["tipo_relatorio"] for item in data["novos_processados"]}
        assert "DOMINIO_FOLHA" in tipos_processados
        assert "DOMINIO_DRE" in tipos_processados
        assert "DOMINIO_BALANCETE" in tipos_processados

        # 3. Todos os campos extraídos devem estar consolidados
        consolidado = data["proposta_conferencia"]["dados_consolidados"]
        assert consolidado["despesas_folha_salarios"] == 450000.0
        assert consolidado["faturamento_anual_total"] == 3200000.0
        assert consolidado["faturamento_servicos"] == 1200000.0
        assert consolidado["faturamento_produtos"] == 2000000.0
        assert consolidado["compras_insumos_com_credito"] == 1100000.0


def test_upload_multi_arquivos_jettax_e_a10(client, db, ambiente_relatorios):
    """Garante suporte a múltiplos envios no Jettax e no A10 sem perda de arquivos."""
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_presumido"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    csv_jettax_entradas = (
        "JETTAX FISCAL\n"
        "ENTRADAS ANALITICAS POR CFOP\n"
        "Total Geral das Entradas: R$ 800.000,00\n"
        "Fornecedores Simples: R$ 240.000,00\n"
    ).encode("utf-8")

    csv_jettax_apuracao = (
        "JETTAX FISCAL\n"
        "RESUMO ANUAL DE APURACAO\n"
        "Aliquota Media ISS: 4.5 %\n"
        "Aliquota Media ICMS: 17.5 %\n"
    ).encode("utf-8")

    files = [
        ("arquivos", ("jettax_entradas.csv", io.BytesIO(csv_jettax_entradas), "text/csv")),
        ("arquivos", ("jettax_apuracao.csv", io.BytesIO(csv_jettax_apuracao), "text/csv")),
    ]

    with patch("app.core.storage_service.storage_service.upload_file", new_callable=AsyncMock) as mock_upload:
        mock_upload.side_effect = lambda f, cliente_nome=None: f"https://storage.googleapis.com/janio-pontes-saas-docs-us/reforma/{f.filename}"

        res = client.post(
            f"/reforma-tributaria/cliente/{cliente.id}/upload-relatorios",
            files=files,
            data={"sistema_origem": "JETTAX"}
        )

        assert res.status_code == 200
        data = res.json()
        assert len(data["novos_processados"]) == 2
        assert data["total_anexados"] == 2

        tipos = {item["tipo_relatorio"] for item in data["novos_processados"]}
        assert "JETTAX_ENTRADAS" in tipos
        assert "JETTAX_APURACAO" in tipos


def test_extracao_dre_formato_pdf_dominio_real():
    """Valida extração com o padrão exato da Domínio Sistemas (valor na mesma linha antes do rótulo)."""
    texto_dre_real = (
        "JANIO PONTES CONTABILIDADE, SOLUCOES E NEGOCIOS LTDA\n"
        "DEMONSTRAÇÃO DO RESULTADO DO EXERCÍCIO EM 30/09/2026\n"
        "1.972.536,65TOTAL RECEITA BRUTA\n"
        "SERVICOS PRESTADOS\n"
        "1.972.536,651.972.536,65SERVICOS PRESTADOS A PRAZO\n"
        "DEDUÇÕES DA RECEITA BRUTA\n"
        "(1.863,00)(-) ISSQN\n"
        "(176.636,70)(174.773,70)(-) SIMPLES NACIONAL\n"
        "(504.634,04)CUSTO\n"
        "DESPESAS COM PESSOAL\n"
        "(61.811,98)SALÁRIOS E ORDENADOS\n"
    )

    tipo, sist = ReportIngestionService.identificar_tipo_relatorio(texto_dre_real, "D. R. E..pdf")
    assert tipo == "DOMINIO_DRE"
    assert sist == "DOMINIO"

    dados = ReportIngestionService._extrair_dados_dre(texto_dre_real)
    assert dados["faturamento_anual_total"] == 1972536.65
    assert dados["faturamento_servicos"] == 1972536.65
    assert dados["compras_insumos_com_credito"] == 504634.04
    assert dados["despesas_folha_salarios"] == 61811.98
    assert dados["aliquota_iss_atual"] == 8.95  # 176.636,70 / 1.972.536,65 * 100


def test_endpoint_reprocessar_relatorios(client, db, ambiente_relatorios):
    """Testa endpoint POST /reforma-tributaria/cliente/{cliente_id}/reprocessar-relatorios com mock HTTP."""
    admin = ambiente_relatorios["admin"]
    cliente = ambiente_relatorios["cliente_simples"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Cria dossiê prévio com um relatório anexado
    dossie = ClienteDossieReforma(
        tenant_id=admin.tenant_id,
        cliente_id=cliente.id,
        regime_apurado="SIMPLES NACIONAL",
        relatorios_anexados=[
            {
                "id": str(uuid.uuid4()),
                "tipo_relatorio": "DOMINIO_DRE",
                "sistema_origem": "DOMINIO",
                "nome_arquivo": "D. R. E..pdf",
                "storage_path": "https://storage.googleapis.com/janio-pontes-saas-docs-us/reforma/dre.pdf",
                "periodo_detectado": None,
                "dados_extraidos": {},
                "sucesso": True
            }
        ]
    )
    db.add(dossie)
    db.commit()

    conteudo_mock = (
        "JANIO PONTES CONTABILIDADE\n"
        "DEMONSTRAÇÃO DO RESULTADO DO EXERCÍCIO EM 30/09/2026\n"
        "1.972.536,65TOTAL RECEITA BRUTA\n"
        "(504.634,04)CUSTO\n"
    ).encode("utf-8")

    from unittest.mock import MagicMock
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = conteudo_mock
    mock_client = AsyncMock()
    mock_client.get.return_value = mock_resp
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("httpx.AsyncClient", return_value=mock_client), \
         patch("app.core.storage_service.storage_service.download_file_bytes", return_value=conteudo_mock):
        res = client.post(f"/reforma-tributaria/cliente/{cliente.id}/reprocessar-relatorios")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "SUCESSO"
        assert data["proposta_conferencia"]["dados_consolidados"]["faturamento_anual_total"] == 1972536.65
        assert data["proposta_conferencia"]["dados_consolidados"]["compras_insumos_com_credito"] == 504634.04


def test_extracao_balancete_ignora_deducoes_e_captura_receita_credora():
    """Garante que contas de deduções com saldo 'D' são ignoradas e a receita credora 'C' é extraída."""
    texto_balancete_hospital = (
        "HOSPITAL SAO MARCOS DE UBERABA\n"
        "BALANCETE DE VERIFICAÇÃO DE 01/08/2025 A 30/09/2026\n"
        "3 - RECEITAS\n"
        "3.1 - RECEITAS OPERACIONAIS\n"
        "3.1.1 - RECEITA BRUTA\n"
        "3.1.1.01 - RECEITA DE PRESTAÇÃO DE SERVIÇOS HOSPITALARES ...... 41.467.159,79C\n"
        "3.1.2 - (-) DEDUÇÕES DA RECEITA BRUTA .......................... 2.350.733,55D\n"
        "3.1.2.01 - (-) PIS SOBRE O FATURAMENTO ........................... 350.000,00D\n"
        "3.1.2.02 - (-) COFINS SOBRE O FATURAMENTO ...................... 1.200.000,00D\n"
        "4 - CUSTOS DOS SERVIÇOS PRESTADOS .............................. 19.386.512,09D\n"
        "5 - DESPESAS COM PESSOAL ....................................... 16.457.287,47D\n"
    )

    dados = ReportIngestionService._extrair_dados_balancete(texto_balancete_hospital)
    assert dados["faturamento_anual_total"] == 41467159.79
    assert dados["faturamento_servicos"] == 41467159.79
    assert dados["compras_insumos_com_credito"] == 19386512.09
    assert dados["despesas_folha_salarios"] == 16457287.47


def test_simulacao_lucro_real_sensibilidade_creditos_e_saldo_credor():
    """Valida que no Lucro Real o imposto não zera indevidamente e reage a alterações nos créditos."""
    from app.services.reforma_tributaria.engine import ReformaTributariaEngine

    # 1. Caso Hospital São Marcos com faturamento real
    res_30 = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=41467159.79,
        compras_insumos_com_credito=19386512.09,
        despesas_folha_salarios=16457287.47,
        percentual_compras_simples=30.0,
        setor_chave="SAUDE",
        aliquota_iss_atual=5.0,
        aliquota_padrao_reforma=26.50
    )

    resumo_30 = res_30["resumo"]
    # Imposto líquido deve ser em torno de 508 mil (não zerado!)
    assert resumo_30["tributo_futuro_anual"] > 500000.0
    assert resumo_30["tem_saldo_credor"] is False

    # 2. Alteração no quadro de créditos: fornecedores 100% Simples (crédito menor -> imposto maior)
    res_100 = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=41467159.79,
        compras_insumos_com_credito=19386512.09,
        despesas_folha_salarios=16457287.47,
        percentual_compras_simples=100.0,
        setor_chave="SAUDE",
        aliquota_iss_atual=5.0,
        aliquota_padrao_reforma=26.50
    )
    # Com menos créditos do Simples, o imposto a pagar deve aumentar
    assert res_100["resumo"]["tributo_futuro_anual"] > resumo_30["tributo_futuro_anual"]

    # 3. Caso em que créditos superam débitos: deve gerar saldo_credor_acumulado
    res_superavit = ReformaTributariaEngine.calcular_diagnostico_completo(
        regime="LUCRO REAL",
        faturamento_servicos=1000000.0,  # 1M
        compras_insumos_com_credito=2000000.0,  # 2M (crédito superior ao débito)
        percentual_compras_simples=0.0,
        aliquota_padrao_reforma=26.50
    )
    assert res_superavit["resumo"]["tributo_futuro_anual"] == 0.0
    assert res_superavit["resumo"]["tem_saldo_credor"] is True
    assert res_superavit["resumo"]["saldo_credor_acumulado"] > 0.0


def test_extracao_folha_multi_competencia_soma_meses():
    """Valida que um relatório de folha com múltiplos meses soma todas as competências e detecta o período de 12 meses."""
    meses = [
        ("10/2025", 848743.79, 212185.95),  # Proventos, Encargos
        ("11/2025", 850000.00, 212500.00),
        ("12/2025", 860000.00, 215000.00),
        ("01/2026", 870000.00, 217500.00),
        ("02/2026", 870000.00, 217500.00),
        ("03/2026", 880000.00, 220000.00),
        ("04/2026", 880000.00, 220000.00),
        ("05/2026", 890000.00, 222500.00),
        ("06/2026", 890000.00, 222500.00),
        ("07/2026", 900000.00, 225000.00),
        ("08/2026", 900000.00, 225000.00),
        ("09/2026", 910000.00, 227500.00),
    ]
    blocos = []
    soma_esperada = 0.0
    for comp, prov, enc in meses:
        soma_esperada += (prov + enc)
        prov_str = f"{prov:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        enc_str = f"{enc:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        bloco = (
            f"DOMINIO SISTEMAS - RESUMO DA FOLHA\n"
            f"Competência: {comp}\n"
            f"Total de Proventos: R$ {prov_str}\n"
            f"Encargos da Empresa: R$ {enc_str}\n"
        )
        blocos.append(bloco)

    texto_folha = "\n--- PÁGINA ---\n".join(blocos)

    periodo = ReportIngestionService.extrair_periodo(texto_folha)
    assert periodo == "10/2025 a 09/2026 (12 meses)"

    dados = ReportIngestionService._extrair_dados_folha(texto_folha)
    assert dados["despesas_folha_salarios"] == round(soma_esperada, 2)


def test_consolidacao_folha_oficial_prevalece_sobre_balancete():
    """Valida que o Resumo Oficial da Folha (DOMINIO_FOLHA) com encargos prevalece sobre subcontas parciais do balancete."""
    balancete = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_BALANCETE",
        "nome_arquivo": "BALANCETE 102025 A 092026.pdf",
        "periodo_detectado": "01/10/2025 - 30/09/2026",
        "dados_extraidos": {
            "faturamento_anual_total": 33281916.33,
            "faturamento_servicos": 33281916.33,
            "compras_insumos_com_credito": 15520194.92,
            "despesas_folha_salarios": 1972536.65  # Apenas salários e ordenados parciais
        }
    }
    folha_oficial = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_FOLHA",
        "nome_arquivo": "Resumo Mensal HSMU 10.2025 A 09.2026.pdf",
        "periodo_detectado": "10/2025 a 09/2026 (12 meses)",
        "dados_extraidos": {
            "despesas_folha_salarios": 2853162.76  # Custo integral: salários + pró-labore + encargos patronais
        }
    }

    # O Resumo Oficial da Folha prevalece sobre o balancete
    proposta = ReportIngestionService.consolidar_relatorios([balancete, folha_oficial])
    dc = proposta["dados_consolidados"]

    assert dc["despesas_folha_salarios"] == 2853162.76  # Folha analítica oficial soberana!
    assert dc["faturamento_anual_total"] == 33281916.33
    assert dc["compras_insumos_com_credito"] == 15520194.92
    assert proposta["competencia_base"] == "01/10/2025 - 30/09/2026"

    # Se a folha oficial não for enviada, o balancete serve de fallback
    proposta_so_balancete = ReportIngestionService.consolidar_relatorios([balancete])
    assert proposta_so_balancete["dados_consolidados"]["despesas_folha_salarios"] == 1972536.65


def test_identificacao_dominio_servicos_prestados():
    """Valida a identificação precisa do relatório de Acompanhamento de Serviços Prestados do Domínio."""
    texto_servicos = """
    CNPJ: 25.431.834/0001-82
    21 - HOSPITAL SAO MARCOS DE UBERABA LTDA
    Período: 01/10/2025 até 30/09/2026
    ACOMPANHAMENTO DE SERVIÇOS
    Código Data Saída Data Emissão Código Espécie Série Nota Cliente AC. UF Valor Contábil Tipo Base Cálculo Alíq. Valor Outras Isentas CNPJ/CPF/CEI/CAEPF
    Total Cliente
    Total Geral
    """
    tipo_rel, sistema = ReportIngestionService.identificar_tipo_relatorio(texto_servicos, "SERVICOS PRESTADOS HSMU _ 01.10.2025 A 30.09.2026.pdf")
    assert tipo_rel == "DOMINIO_SERVICOS"
    assert sistema == "DOMINIO"


def test_extrair_dados_dominio_servicos_prestados_b2b_b2c():
    """
    Valida a extração estrita de notas individuais descartando linhas de 'Total Cliente',
    apurando faturamento de serviços e mix B2B vs B2C exatos.
    """
    texto_servicos = """
    CNPJ: 25.431.834/0001-82
    21 - HOSPITAL SAO MARCOS DE UBERABA LTDA
    Período: 01/10/2025 até 30/09/2026
    ACOMPANHAMENTO DE SERVIÇOS
    24498 14/01/2026 14/01/2026 10026 392026000000000140 PACIENTE SILVA MG 10.000,00 2,00 200,00 0,00ISS 10.000,00 901 0,00067.023.666-71
    1Total Cliente
    10.000,00 200,00 0,00ISS 10.000,00 0,00

    23494 01/10/2025 01/10/2025 324 392025000000002594 CONVENIO UNIMED MG 90.000,00 2,00 1.800,00 0,00ISS 90.000,00 901 0,0029.309.127/0147-14
    1Total Cliente
    90.000,00 1.800,00 0,00ISS 90.000,00 0,00

    24323 29/12/2025 29/12/2025 12604 39202500000003423 JASON WATKIN EX 1.000,00 2,00 20,00 0,00ISS 1.000,00 901 0,00
    1Total Cliente
    1.000,00 20,00 0,00ISS 1.000,00 0,00

    Total Geral
    1 10.000,00 200,00 0,00ISS 101.000,00 0,00
    """
    dados = ReportIngestionService._extrair_dados_dominio_servicos(texto_servicos)

    # 90k (PJ) + 10k (PF) + 1k (PF Exterior) = 101k
    assert dados["faturamento_servicos"] == 101000.0
    assert dados["total_faturamento_pj"] == 90000.0
    assert dados["total_faturamento_pf"] == 11000.0
    # 90.000 / 101.000 = 89.11%
    assert dados["percentual_b2b"] == 89.11
    assert dados["percentual_b2c"] == 10.89
    assert dados["origem_b2b"] == "DOMINIO_SERVICOS_AUDITADO"


def test_consolidacao_dominio_servicos_define_mix_auditado_e_elimina_alerta():
    """Valida que o relatório DOMINIO_SERVICOS certifica o mix e elimina o alerta de mix preliminar."""
    servicos = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_SERVICOS",
        "nome_arquivo": "SERVICOS PRESTADOS HSMU _ 01.10.2025 A 30.09.2026.pdf",
        "periodo_detectado": "01/10/2025 a 30/09/2026",
        "dados_extraidos": {
            "faturamento_servicos": 33281916.33,
            "faturamento_anual_total": 33281916.33,
            "percentual_b2b": 89.40,
            "percentual_b2c": 10.60,
            "total_faturamento_pj": 30187880.64,
            "total_faturamento_pf": 3578436.49,
            "origem_b2b": "DOMINIO_SERVICOS_AUDITADO"
        }
    }

    proposta = ReportIngestionService.consolidar_relatorios([servicos])
    dc = proposta["dados_consolidados"]

    assert dc["faturamento_servicos"] == 33281916.33
    assert dc["faturamento_anual_total"] == 33281916.33
    assert dc["percentual_b2b"] == 89.40
    assert dc["percentual_b2c"] == 10.60
    assert dc["origem_b2b"] == "DOMINIO_SERVICOS_AUDITADO"

    # Confirma que NÃO há aviso de falta de mix auditado
    avisos = proposta["avisos_inconsistencia"]
    assert not any("não anexado" in a.lower() for a in avisos)


def test_catalogo_e_checklist_contemplam_dominio_servicos():
    """Valida a presença de DOMINIO_SERVICOS no catálogo e checklists de regimes."""
    assert "DOMINIO_SERVICOS" in CATALOGO_RELATORIOS

    checklist_real = ReportChecklistService.obter_checklist("LUCRO REAL")
    ids_real = [r["id"] for r in checklist_real]
    assert "DOMINIO_SERVICOS" in ids_real

    checklist_presumido = ReportChecklistService.obter_checklist("LUCRO PRESUMIDO")
    ids_presumido = [r["id"] for r in checklist_presumido]
    assert "DOMINIO_SERVICOS" in ids_presumido

    checklist_simples = ReportChecklistService.obter_checklist("SIMPLES NACIONAL")
    ids_simples = [r["id"] for r in checklist_simples]
    assert "DOMINIO_SERVICOS" in ids_simples


def test_checklist_simples_nacional_trio_essencial():
    """Valida que o Simples Nacional exige PGDAS, Balancete, Faturamento B2B e Folha."""
    chk = ReportChecklistService.obter_checklist("SIMPLES NACIONAL", tipo_atividade="SERVICOS")
    obrigatorios = [item for item in chk if item["obrigatorio"]]
    assert len(obrigatorios) == 4

    ids_obrig = [item["id"] for item in obrigatorios]
    assert "PGDAS_EXTRATO" in ids_obrig
    assert "DOMINIO_BALANCETE" in ids_obrig
    assert "DOMINIO_SERVICOS" in ids_obrig
    assert "DOMINIO_FOLHA" in ids_obrig

    # Cenário 1: Enviado com Domínio Serviços e Folha
    enviados_dominio = [
        {"tipo_relatorio": "PGDAS_EXTRATO", "nome_arquivo": "pgdas.pdf"},
        {"tipo_relatorio": "DOMINIO_BALANCETE", "nome_arquivo": "balancete.pdf"},
        {"tipo_relatorio": "DOMINIO_SERVICOS", "nome_arquivo": "servicos.pdf"},
        {"tipo_relatorio": "DOMINIO_FOLHA", "nome_arquivo": "resumo_folha.pdf"}
    ]
    status1 = ReportChecklistService.validar_status_envio(chk, enviados_dominio)
    assert status1["checklist_completo"] is True
    assert status1["total_obrigatorios"] == 4
    assert status1["total_obrigatorios_enviados"] == 4
    assert status1["percentual_conclusao"] == 100.0

    # Cenário 2: Enviado com A10 Faturamento (equivalente) e Folha
    enviados_a10 = [
        {"tipo_relatorio": "PGDAS_EXTRATO", "nome_arquivo": "pgdas.pdf"},
        {"tipo_relatorio": "DOMINIO_BALANCETE", "nome_arquivo": "balancete.pdf"},
        {"tipo_relatorio": "A10_FATURAMENTO", "nome_arquivo": "vendas_a10.xlsx"},
        {"tipo_relatorio": "DOMINIO_FOLHA", "nome_arquivo": "resumo_folha.pdf"}
    ]
    status2 = ReportChecklistService.validar_status_envio(chk, enviados_a10)
    assert status2["checklist_completo"] is True
    assert status2["total_obrigatorios_enviados"] == 4


def test_extracao_balancete_simples_nacional_real():
    """Valida que o Balancete Analítico extrai com precisão a conta do Simples Nacional (ex: R$ 113.053,78) e alíquota 9.34%."""
    balancete_simples_texto = """
    DOMINIO SISTEMAS - BALANCETE DE VERIFICAÇÃO ANALÍTICO
    EMPRESA: JANIO PONTES CONTABILIDADE, SOLUÇÕES E NEGÓCIOS LTDA
    PERÍODO: 01/01/2026 A 30/09/2026
    
    3 RECEITAS OPERACIONAIS BRUTAS ................................. 1.210.777,81 C
    3.1 RECEITA DE SERVIÇOS ....................................... 1.210.777,81 C
    
    4 CUSTOS E DESPESAS OPERACIONAIS .............................. 382.824,73 D
    4.1.01.01.0001 (-) SIMPLES NACIONAL 0,00 113.053,78 0,00 ....... 113.053,78 D
    4.1.02.01.0001 DESPESAS COM PESSOAL ............................ 62.044,09 D
    """
    dados = ReportIngestionService._extrair_dados_balancete(balancete_simples_texto)
    assert dados["faturamento_anual_total"] == 1210777.81
    assert dados["das_total_apurado"] == 113053.78
    assert dados["simples_nacional_recolhido"] == 113053.78
    assert dados["aliquota_das_atual"] == 9.34
    assert dados["aliquota_iss_atual"] == 9.34


def test_extracao_dominio_saidas_e_entradas():
    """Valida a extração de Faturamento de Produtos, ICMS destacado e Compras com Crédito nos relatórios Domínio."""
    texto_saidas = """
    DOMINIO SISTEMAS - ACOMPANHAMENTO DE SAÍDAS
    EMPRESA: C A B INDUSTRIAL LTDA
    PERÍODO: 01/01/2024 A 31/12/2024
    
    12.345.678/0001-90 EMPRESA CLIENTE LTDA MG 100.000,00 12.000,00 ICMS
    123.456.789-00 CLIENTE CONSUMIDOR FINAL MG 10.000,00 1.200,00 ICMS
    
    TOTAL GERAL 1.622.753,9116.572.537,95 ICMS 16.572.537,95
    """
    dados_saidas = ReportIngestionService._extrair_dados_dominio_saidas(texto_saidas)
    assert dados_saidas["faturamento_produtos"] == 16572537.95
    assert dados_saidas["aliquota_icms_media_atual"] == 9.79
    assert dados_saidas["percentual_b2b"] == 90.91
    assert dados_saidas["percentual_b2c"] == 9.09

    texto_entradas = """
    DOMINIO SISTEMAS - ACOMPANHAMENTO DE ENTRADAS
    EMPRESA: C A B INDUSTRIAL LTDA
    PERÍODO: 01/01/2024 A 31/12/2024
    
    TOTAL GERAL 15.710,484.994.515,247.430.424,12 ICMS 7.430.424,12
    """
    dados_entradas = ReportIngestionService._extrair_dados_dominio_entradas(texto_entradas)
    assert dados_entradas["compras_insumos_com_credito"] == 7430424.12


def test_consolidacao_empresa_mista_produtos_e_servicos():
    """Valida consolidação de empresa mista com receita simultânea de produtos e prestação de serviços."""
    saidas = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_SAIDAS",
        "nome_arquivo": "saidas_industria.pdf",
        "dados_extraidos": {
            "faturamento_produtos": 10000000.00,
            "percentual_b2b": 90.00,
            "percentual_b2c": 10.00,
            "aliquota_icms_media_atual": 12.00
        }
    }
    servicos = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_SERVICOS",
        "nome_arquivo": "servicos_prestados.pdf",
        "dados_extraidos": {
            "faturamento_servicos": 2000000.00,
            "percentual_b2b": 60.00,
            "percentual_b2c": 40.00
        }
    }
    entradas = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_ENTRADAS",
        "nome_arquivo": "entradas_insumos.pdf",
        "dados_extraidos": {
            "compras_insumos_com_credito": 5000000.00
        }
    }
    folha = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_FOLHA",
        "nome_arquivo": "resumo_folha.pdf",
        "dados_extraidos": {
            "despesas_folha_salarios": 1800000.00
        }
    }

    proposta = ReportIngestionService.consolidar_relatorios([saidas, servicos, entradas, folha])
    dc = proposta["dados_consolidados"]

    # Faturamento total = soma dos produtos (10M) + serviços (2M) = 12M
    assert dc["faturamento_produtos"] == 10000000.00
    assert dc["faturamento_servicos"] == 2000000.00
    assert dc["faturamento_anual_total"] == 12000000.00
    assert dc["compras_insumos_com_credito"] == 5000000.00
    assert dc["despesas_folha_salarios"] == 1800000.00

    # Mix B2B ponderado: (10M * 90% + 2M * 60%) / 12M = (9M + 1.2M) / 12M = 10.2M / 12M = 85.0%
    assert dc["percentual_b2b"] == 85.00
    assert dc["percentual_b2c"] == 15.00
    assert dc["origem_b2b"] == "MISTO_SAIDAS_SERVICOS_AUDITADO"


def test_extracao_balancete_industria_icms():
    """Valida a apuração automática da alíquota efetiva de ICMS em balancete de indústria."""
    texto_balancete_industria = """
    DOMINIO SISTEMAS - BALANCETE ANALÍTICO
    EMPRESA: METALURGICA DO VALE LTDA (LUCRO PRESUMIDO)
    PERÍODO: 01/01/2024 A 31/12/2024
    
    3 RECEITAS OPERACIONAIS ....................................... 5.000.000,00 C
    3.1 RECEITA BRUTA DE VENDAS ................................... 5.000.000,00 C
    
    3.2 DEDUÇÕES DA RECEITA BRUTA .................................   425.000,00 D
    3.2.01.01.0001 (-) ICMS SOBRE VENDAS 0,00 425.000,00 0,00 ......   425.000,00 D
    
    4 CUSTOS E DESPESAS OPERACIONAIS .............................. 3.100.000,00 D
    4.1.01 CUSTO DOS SERVIÇOS PRESTADOS ........................... 1.800.000,00 D
    4.1.02 DESPESAS COM PESSOAL ...................................   650.000,00 D
    """
    dados = ReportIngestionService._extrair_dados_balancete(texto_balancete_industria)
    assert dados["faturamento_anual_total"] == 5000000.00
    assert dados["icms_total_apurado"] == 425000.00
    assert dados["aliquota_icms_media_atual"] == 8.50
    assert dados["aliquota_efetiva_consumo_atual"] == 8.50
    assert dados["aliquota_iss_atual"] == 8.50
    assert dados["origem_aliquota"] == "BALANCETE_ICMS_ISS"

    # Testa consolidação
    rel = {
        "sucesso": True,
        "tipo_relatorio": "DOMINIO_BALANCETE",
        "nome_arquivo": "balancete_metalurgica.pdf",
        "dados_extraidos": dados
    }
    prop = ReportIngestionService.consolidar_relatorios([rel])
    dc = prop["dados_consolidados"]
    assert dc["aliquota_efetiva_consumo_atual"] == 8.50
    assert dc["aliquota_iss_atual"] == 8.50
    assert dc["aliquota_icms_media_atual"] == 8.50
    assert dc["origem_aliquota"] == "BALANCETE_ICMS_ISS"


def test_extracao_balancete_misto_icms_e_iss():
    """Valida a apuração automática da alíquota efetiva total somando ICMS e ISSQN em empresa mista."""
    texto_balancete_misto = """
    DOMINIO SISTEMAS - BALANCETE DE VERIFICAÇÃO ANALÍTICO
    EMPRESA: FABRICACAO E MONTAGEM TECNICA LTDA
    PERÍODO: 01/01/2024 A 31/12/2024
    
    3 RECEITAS OPERACIONAIS ....................................... 2.000.000,00 C
    3.1 RECEITAS BRUTAS ........................................... 2.000.000,00 C
    
    3.2 DEDUÇÕES DA RECEITA BRUTA .................................   160.000,00 D
    3.2.01.01.0001 (-) ICMS S/ FATURAMENTO 0,00 120.000,00 0,00 ...   120.000,00 D
    3.2.01.01.0002 (-) ISS SOBRE SERVIÇOS 0,00 40.000,00 0,00 .....    40.000,00 D
    """
    dados = ReportIngestionService._extrair_dados_balancete(texto_balancete_misto)
    assert dados["faturamento_anual_total"] == 2000000.00
    assert dados["icms_total_apurado"] == 120000.00
    assert dados["iss_total_apurado"] == 40000.00
    assert dados["total_impostos_consumo"] == 160000.00
    assert dados["aliquota_icms_media_atual"] == 6.00
    assert dados["aliquota_iss_atual"] == 2.00
    # Alíquota efetiva total = (120k + 40k) / 2M = 160k / 2M = 8.00%
    assert dados["aliquota_efetiva_consumo_atual"] == 8.00
    assert dados["origem_aliquota"] == "BALANCETE_ICMS_ISS"


def test_extracao_balancete_cab_industrial_presumido():
    """Valida a apuração de balancete para indústria no Lucro Presumido (caso C A B Industrial).
    
    Garante que:
    1. Conta de equivalência patrimonial (CONTROLADAS E COLIGADAS) não seja confundida com DAS.
    2. O ICMS da conta 3.1.20.300.02 (-) ICMS seja apurado com precisão (R$ 1.158.426,27).
    3. A alíquota efetiva apurada seja exatamente 9,87% e a origem seja BALANCETE_ICMS.
    """
    texto_balancete_cab = """
    DOMINIO SISTEMAS - BALANCETE DE VERIFICAÇÃO ANALÍTICO
    EMPRESA: C A B INDUSTRIAL LTDA
    PERÍODO: 01/10/2025 A 30/09/2026
    
    1.3.10.100.01 PARTICIPAÇÕES EM CONTROLADAS E COLIGADAS - EQUIV. PATRIM. 226,08 D0,00 226,08 D
    
    3 RECEITAS OPERACIONAIS ....................................... 11.736.076,81 C
    3.1 RECEITAS BRUTAS ........................................... 11.736.076,81 C
    3.1.10.100.01 VENDA DE PRODUTOS DE FABRICACAO PROPRIA ......... 11.736.076,81 C
    
    3.1.2 DEDUÇÕES DA RECEITA BRUTA ...............................  1.158.426,27 D
    3.1.20.300.02 (-) ICMS 0,00 1.158.426,27D0,00 .................  1.158.426,27 D
    """
    dados = ReportIngestionService._extrair_dados_balancete(texto_balancete_cab, regime="LUCRO PRESUMIDO")
    assert dados["faturamento_anual_total"] == 11736076.81
    assert dados["faturamento_produtos"] == 11736076.81
    assert dados["faturamento_servicos"] == 0.0
    assert dados["icms_total_apurado"] == 1158426.27
    assert dados.get("das_total_apurado", 0.0) == 0.0
    assert dados["aliquota_icms_media_atual"] == 9.87
    assert dados["aliquota_efetiva_consumo_atual"] == 9.87
    assert dados["origem_aliquota"] in ["BALANCETE_ICMS", "BALANCETE_ICMS_ISS"]


def test_checklist_simplificado_por_regime():
    """Valida o checklist simplificado essencial (Wizard 3 Etapas).
    - Simples Nacional: 3 documentos essenciais (PGDAS_EXTRATO, DOMINIO_BALANCETE, DOMINIO_SERVICOS).
    - Lucro Presumido / Lucro Real: 2 documentos essenciais (DOMINIO_BALANCETE, DOMINIO_SERVICOS).
    """
    chk_simples = ReportChecklistService.obter_checklist_simplificado("SIMPLES NACIONAL")
    ids_simples = [item["id"] for item in chk_simples]
    assert len(chk_simples) == 3
    assert ids_simples == ["PGDAS_EXTRATO", "DOMINIO_BALANCETE", "DOMINIO_SERVICOS"]
    assert all(item["obrigatorio"] for item in chk_simples)

    chk_presumido = ReportChecklistService.obter_checklist_simplificado("LUCRO PRESUMIDO")
    ids_presumido = [item["id"] for item in chk_presumido]
    assert len(chk_presumido) == 2
    assert ids_presumido == ["DOMINIO_BALANCETE", "DOMINIO_SERVICOS"]
    assert all(item["obrigatorio"] for item in chk_presumido)

    chk_real = ReportChecklistService.obter_checklist_simplificado("LUCRO REAL")
    ids_real = [item["id"] for item in chk_real]
    assert len(chk_real) == 2
    assert ids_real == ["DOMINIO_BALANCETE", "DOMINIO_SERVICOS"]


def test_rota_checklist_relatorios_simplificado(client, ambiente_relatorios, db):
    """Valida o endpoint GET /reforma-tributaria/cliente/{id}/checklist-relatorios?simplificado=true."""
    admin = ambiente_relatorios["admin"]
    cliente_simples = ambiente_relatorios["cliente_simples"]
    cliente_presumido = ambiente_relatorios["cliente_presumido"]
    from app.api.deps import require_login
    client.app.dependency_overrides[require_login] = lambda: admin

    # Simples Nacional com simplificado=true
    resp_sn = client.get(
        f"/reforma-tributaria/cliente/{cliente_simples.id}/checklist-relatorios?simplificado=true"
    )
    assert resp_sn.status_code == 200
    data_sn = resp_sn.json()
    assert data_sn["total_obrigatorios"] == 3
    ids_sn = [it["id"] for it in data_sn["checklist"]]
    assert ids_sn == ["PGDAS_EXTRATO", "DOMINIO_BALANCETE", "DOMINIO_SERVICOS"]

    # Lucro Presumido com simplificado=true
    resp_lp = client.get(
        f"/reforma-tributaria/cliente/{cliente_presumido.id}/checklist-relatorios?simplificado=true"
    )
    assert resp_lp.status_code == 200
    data_lp = resp_lp.json()
    assert data_lp["total_obrigatorios"] == 2
    ids_lp = [it["id"] for it in data_lp["checklist"]]
    assert ids_lp == ["DOMINIO_BALANCETE", "DOMINIO_SERVICOS"]













