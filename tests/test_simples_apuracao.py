"""
Testes unitários síncronos do motor de cálculo e auditoria do Simples Nacional (PGDAS-D).
Zero network calls, execução ultra-rápida (< 500ms).
"""
from decimal import Decimal
from uuid import uuid4

from app.schemas.simples_apuracao import (
    SimplesCalculoInput,
    SimplesReceitaAnexoItem,
)
from app.services.dominio.simples import (
    auditar_apuracao_simples,
    calcular_aliquota_efetiva,
    calcular_fator_r,
    obter_faixa_simples,
)


def test_obter_faixa_e_aliquota_efetiva_anexo_i():
    faixa, aliq_nom, pd = obter_faixa_simples("I", Decimal("300000.00"))
    assert faixa == 2
    assert aliq_nom == Decimal("0.0730")
    assert pd == Decimal("5940.00")

    efetiva = calcular_aliquota_efetiva(Decimal("300000.00"), aliq_nom, pd)
    # ((300000 * 0.073) - 5940) / 300000 = 15960 / 300000 = 0.0532
    assert efetiva == Decimal("0.0532")


def test_fator_r_enquadramento_anexo_iii_e_v():
    assert calcular_fator_r(Decimal("28000.00"), Decimal("100000.00")) == Decimal("0.2800")
    assert calcular_fator_r(Decimal("20000.00"), Decimal("0.00")) is None

    # >= 28% -> Anexo III (PRONTO)
    entrada_iii = SimplesCalculoInput(
        cliente_id=uuid4(),
        competencia="2026-12",
        rbt12=Decimal("100000.00"),
        folha_12m=Decimal("30000.00"),
        itens_receita=[SimplesReceitaAnexoItem(anexo="V", receita_mes=Decimal("10000.00"), sujeita_fator_r=True)],
        das_dominio=Decimal("600.00"),
        media_receita_3m=Decimal("9500.00"),
        receita_declarada_cruzada=Decimal("10000.00"),
    )
    res_iii = auditar_apuracao_simples(entrada_iii)
    assert res_iii.anexo_principal == "III"
    assert res_iii.das_calculado == Decimal("600.00")
    assert res_iii.status_sugerido == "PRONTO"

    # < 28% -> Anexo V (PENDENCIA por alerta de Fator R)
    entrada_v = SimplesCalculoInput(
        cliente_id=uuid4(),
        competencia="2026-12",
        rbt12=Decimal("100000.00"),
        folha_12m=Decimal("10000.00"),
        itens_receita=[SimplesReceitaAnexoItem(anexo="III", receita_mes=Decimal("10000.00"), sujeita_fator_r=True)],
    )
    res_v = auditar_apuracao_simples(entrada_v)
    assert res_v.anexo_principal == "V"
    assert res_v.das_calculado == Decimal("1550.00")
    assert res_v.status_sugerido == "PENDENCIA"


def test_travas_bloqueio_das_e_conferencia_cruzada():
    entrada = SimplesCalculoInput(
        cliente_id=uuid4(),
        competencia="2026-12",
        rbt12=Decimal("100000.00"),
        folha_12m=Decimal("0.00"),
        itens_receita=[SimplesReceitaAnexoItem(anexo="I", receita_mes=Decimal("10000.00"))],
        das_dominio=Decimal("405.00"),  # diff R$ 5,00 > R$ 0,05
        receita_declarada_cruzada=Decimal("10005.00"),  # diff R$ 5,00 > R$ 0,02
    )
    res = auditar_apuracao_simples(entrada)
    assert res.das_calculado == Decimal("400.00")
    assert res.status_sugerido == "BLOQUEADO"
    codigos_bloqueio = {t.codigo for t in res.travas if t.severidade == "BLOQUEIO"}
    assert "SIMPLES_CONSISTENCIA_DAS" in codigos_bloqueio
    assert "SIMPLES_CONFERENCIA_CRUZADA" in codigos_bloqueio


def test_trava_movimento_zerado_e_desvio_50():
    zerado = SimplesCalculoInput(
        cliente_id=uuid4(),
        competencia="2026-12",
        rbt12=Decimal("100000.00"),
        folha_12m=Decimal("0.00"),
        itens_receita=[],
    )
    res_z = auditar_apuracao_simples(zerado)
    assert res_z.status_sugerido == "PENDENCIA"
    assert any(t.codigo == "SIMPLES_MOVIMENTO_ZERADO" and not t.aprovada for t in res_z.travas)

    desvio = SimplesCalculoInput(
        cliente_id=uuid4(),
        competencia="2026-12",
        rbt12=Decimal("100000.00"),
        folha_12m=Decimal("0.00"),
        itens_receita=[SimplesReceitaAnexoItem(anexo="I", receita_mes=Decimal("20000.00"))],
        media_receita_3m=Decimal("10000.00"),  # 100% de desvio
    )
    res_d = auditar_apuracao_simples(desvio)
    assert res_d.status_sugerido == "PENDENCIA"
    assert any(t.codigo == "SIMPLES_DESVIO_MEDIA_3M" and not t.aprovada for t in res_d.travas)
