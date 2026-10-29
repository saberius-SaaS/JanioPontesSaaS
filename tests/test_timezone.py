"""
Testes unitários para o módulo de timezone de Brasília (app.core.timezone).
Garante a conversão precisa de horários UTC para BRT (UTC-3), inclusive para datetimes ingênuos ou com fuso.
Execução síncrona, estritamente < 0.10s.
"""
from datetime import datetime, timezone, timedelta
from app.core.timezone import BRT, agora_br, hoje_br, para_brasilia, formatar_brasilia


def test_agora_br_fuso_correto():
    """Garante que agora_br retorna um datetime no timezone BRT (UTC-3)."""
    now = agora_br()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(hours=-3)


def test_hoje_br_retorna_date():
    """Garante que hoje_br retorna o objeto date coerente."""
    dt_hoje = hoje_br()
    assert dt_hoje == agora_br().date()


def test_para_brasilia_com_utc_aware():
    """Converte datetime UTC explícito (ex: 17:54 UTC) para Brasília (14:54 BRT)."""
    dt_utc = datetime(2026, 10, 29, 17, 54, 0, tzinfo=timezone.utc)
    dt_br = para_brasilia(dt_utc)
    assert dt_br.hour == 14
    assert dt_br.minute == 54
    assert dt_br.utcoffset() == timedelta(hours=-3)


def test_para_brasilia_com_naive_utc():
    """
    Datetime ingênuo vindo do banco/Cloud Run em UTC (ex: 17:54)
    deve ser interpretado como UTC e convertido para 14:54 BRT.
    """
    dt_naive = datetime(2026, 10, 29, 17, 54, 0)
    dt_br = para_brasilia(dt_naive)
    assert dt_br.hour == 14
    assert dt_br.minute == 54
    assert dt_br.utcoffset() == timedelta(hours=-3)


def test_para_brasilia_com_string_iso():
    """Converte string ISO para datetime BRT."""
    iso_str = "2026-10-29T17:54:00Z"
    dt_br = para_brasilia(iso_str)
    assert dt_br.hour == 14
    assert dt_br.minute == 54


def test_para_brasilia_nulo():
    """Garante retorno None quando o datetime for None ou inválido."""
    assert para_brasilia(None) is None
    assert para_brasilia("data-invalida") is None


def test_formatar_brasilia():
    """Garante formatação correta em string padrão brasileiro."""
    dt_utc = datetime(2026, 10, 29, 17, 54, 0, tzinfo=timezone.utc)
    assert formatar_brasilia(dt_utc) == "29/10/2026 14:54"
    assert formatar_brasilia(dt_utc, "%d/%m/%Y às %H:%M") == "29/10/2026 às 14:54"
    assert formatar_brasilia(None) == "-"
