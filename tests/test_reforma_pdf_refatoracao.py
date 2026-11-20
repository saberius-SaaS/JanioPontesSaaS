"""
Testes automatizados unitários para validação da refatoração modular do gerador de PDF da Reforma Tributária.
100% isolado, zero chamadas de rede e execução rápida (< 500ms).
"""
import pytest
from datetime import datetime


def _mock_resultado_simulado():
    return {
        "resumo": {
            "faturamento_anual": 2400000.0,
            "tributo_atual_anual": 180000.0,
            "tributo_futuro_anual": 150000.0,
            "variacao_nominal_anual": -30000.0,
            "variacao_percentual_imposto": -16.67,
            "carga_atual_percentual": 7.5,
            "carga_futura_percentual": 6.25,
            "is_simples": False
        },
        "indicadores_credito": {
            "termometro_folha": {
                "custo_total_operacional": 1000000.0,
                "folha_valor": 400000.0,
                "insumos_normal_valor": 400000.0,
                "insumos_simples_valor": 150000.0,
                "insumos_mei_valor": 50000.0,
                "proporcao_credito_pleno_pct": 40.0,
                "proporcao_folha_pct": 40.0,
                "proporcao_sem_credito_pct": 45.0,
                "classificacao_risco": "BAIXO_RISCO",
                "diagnostico": "Perfil equilibrado de créditos."
            },
            "ponto_equilibrio": {
                "status_equilibrio": "SUPERAVIT",
                "compras_necessarias_break_even": 500000.0,
                "percentual_compras_sobre_receita": 20.83,
                "creditos_necessarios_break_even": 132500.0,
                "compras_reais_apuradas": 600000.0,
                "creditos_reais_apurados": 159000.0,
                "razao_cobertura_pct": 120.0,
                "margem_seguranca_pct": 20.0
            },
            "auditoria_fornecedores": {
                "aliquota_media_credito_simples": 4.5,
                "credito_real_apurado": 159000.0
            }
        },
        "decisao_simples": {
            "opcao_recomendada": "MISTO",
            "percentual_b2b": 65.0,
            "resumo_executivo": "Adoção do Simples Misto altamente recomendada para preservar clientes B2B.",
            "cenario_tradicional": {
                "custo_tributario_total": 180000.0,
                "risco_comercial_b2b": 45000.0,
                "custo_efetivo_ponderado": 225000.0
            },
            "cenario_misto": {
                "custo_total_misto": 170000.0,
                "custo_efetivo_ponderado": 170000.0
            }
        },
        "origem_b2b": "DOMINIO_SERVICOS_AUDITADO",
        "cronograma_transicao": [
            {
                "ano": 2026,
                "descricao": "Teste Operacional CBS/IBS",
                "aliquota_cbs_percentual": 0.9,
                "aliquota_ibs_percentual": 0.1,
                "valor_estimado_tributo": 180000.0,
                "delta_nominal": 0.0,
                "variacao_percentual": 0.0
            },
            {
                "ano": 2027,
                "descricao": "Extinção PIS/COFINS e CBS Plena",
                "aliquota_cbs_percentual": 8.8,
                "aliquota_ibs_percentual": 0.1,
                "valor_estimado_tributo": 175000.0,
                "delta_nominal": -5000.0,
                "variacao_percentual": -2.78
            },
            {
                "ano": 2033,
                "descricao": "Vigência Plena IBS/CBS",
                "aliquota_cbs_percentual": 8.8,
                "aliquota_ibs_percentual": 17.7,
                "valor_estimado_tributo": 150000.0,
                "delta_nominal": -30000.0,
                "variacao_percentual": -16.67
            }
        ],
        "memoria_calculo": [
            {
                "passo": 1,
                "titulo": "Receita Bruta Ajustada",
                "fundamento_legal": "Art. 12 Lei Complementar",
                "formula": "R = Faturamento - Devoluções",
                "memoria_calculo": "R$ 2.400.000,00 - R$ 0,00",
                "subtotal": "R$ 2.400.000,00"
            }
        ]
    }


def test_facade_reexport_e_compatibilidade():
    """Valida que o Facade pdf_generator.py reexporta ReformaPdfGenerator mantendo retrocompatibilidade."""
    from app.services.reforma_tributaria.pdf_generator import (
        ReformaPdfGenerator as FacadeGenerator,
        get_pdf_styles,
        format_br
    )
    from app.services.reforma_tributaria.pdf import ReformaPdfGenerator as DirectGenerator

    assert FacadeGenerator is DirectGenerator
    assert callable(get_pdf_styles)
    assert format_br(1234.56) == "R$ 1.234,56"


def test_gerar_parecer_pdf_lucro_presumido_com_homologacao():
    """Gera PDF completo para Lucro Presumido com homologador técnico."""
    from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator

    buffer = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="ENGENHARIA E CONSTRUCAO EXEMPLO LTDA",
        cnpj="12.345.678/0001-90",
        regime_atual="LUCRO PRESUMIDO",
        cnae="7112-0/00",
        versao_parecer=3,
        resultado_apuracao=_mock_resultado_simulado(),
        homologado_por="Janio Pontes - Contador CRC 12345/O",
        homologado_em=datetime(2026, 11, 20, 10, 0),
        setor="ENGENHARIA"
    )

    pdf_bytes = buffer.getvalue()
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 2000
    assert pdf_bytes.startswith(b"%PDF")


def test_gerar_parecer_pdf_simples_nacional_sem_homologacao():
    """Gera PDF completo para Simples Nacional sem homologação prévia (termo padrão)."""
    from app.services.reforma_tributaria.pdf_generator import ReformaPdfGenerator

    dados = _mock_resultado_simulado()
    dados["resumo"]["is_simples"] = True
    dados["resumo"]["das_total_vigente"] = 140000.0

    buffer = ReformaPdfGenerator.gerar_parecer_pdf(
        razao_social="COMERCIO DE UTILIDADES DO VALE LTDA",
        cnpj="98.765.432/0001-11",
        regime_atual="SIMPLES NACIONAL",
        cnae=None,
        versao_parecer=1,
        resultado_apuracao=dados,
        setor=None
    )

    pdf_bytes = buffer.getvalue()
    assert isinstance(pdf_bytes, bytes)
    assert len(pdf_bytes) > 2000
    assert pdf_bytes.startswith(b"%PDF")
