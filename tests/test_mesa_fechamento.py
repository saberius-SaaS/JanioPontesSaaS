"""Testes unitários síncronos da Mesa de Fechamento por Regime e Cockpit (Fase A)."""
from decimal import Decimal
from types import SimpleNamespace
import uuid

from app.services.dominio.mesa_fechamento_service import (
    _classificar_semaforo,
    normalizar_regime,
    traduzir_achado_didatico,
)


def test_normalizar_regime_categorias():
    assert normalizar_regime("Simples Nacional") == "SIMPLES"
    assert normalizar_regime("LUCRO PRESUMIDO") == "PRESUMIDO"
    assert normalizar_regime("Lucro Real Anual") == "REAL"
    assert normalizar_regime("MEI - Microempreendedor") == "MEI"
    assert normalizar_regime(None) == "OUTROS"
    assert normalizar_regime("Imune / Isenta") == "OUTROS"


def test_traduzir_achado_didatico_campos_obrigatorios():
    achado = SimpleNamespace(
        id=uuid.uuid4(),
        regra_codigo="LP_LR_CFOP_CST_INCOERENTE",
        severidade="CRITICO",
        status="ABERTO",
        titulo="CFOP e CST incoerentes na saída",
        descricao="Nota emitida com CFOP de venda tributada e CST isento.",
        impacto_financeiro_estimado=Decimal("279.65"),
        explicacao_tecnica_json={
            "departamento": "FISCAL",
            "acao_recomendada": "Ajustar CST no Domínio e aguardar nova coleta.",
        },
    )
    res = traduzir_achado_didatico(achado)
    assert res["o_que_aconteceu"] == "CFOP e CST incoerentes na saída"
    assert res["impacto_rs"] == 279.65
    assert res["o_que_fazer"] == "Ajustar CST no Domínio e aguardar nova coleta."
    assert res["departamento"] == "FISCAL"
    assert res["severidade"] == "CRITICO"


def test_classificar_semaforo_estados():
    critico = SimpleNamespace(severidade="CRITICO")
    atencao = SimpleNamespace(severidade="ATENCAO")

    assert _classificar_semaforo(False, [], possui_coleta=False) == "SEM_VINCULO"
    assert _classificar_semaforo(True, [critico, atencao], possui_coleta=True) == "BLOQUEADO"
    assert _classificar_semaforo(True, [atencao], possui_coleta=True) == "PENDENCIA"
    assert _classificar_semaforo(True, [], possui_coleta=False) == "SEM_COLETA"
    assert _classificar_semaforo(True, [], possui_coleta=True) == "PRONTO"
