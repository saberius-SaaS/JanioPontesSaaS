import asyncio
from unittest.mock import patch, MagicMock
from app.core import ia_service


def test_get_genai_sem_api_key():
    with patch("os.getenv", return_value=""):
        genai, api_key = ia_service._get_genai()
        assert genai is None
        assert api_key == ""


def test_gerar_resumo_executivo_sem_api_key():
    with patch("app.core.ia_service._get_genai", return_value=(None, "")):
        resultado = asyncio.run(ia_service.gerar_resumo_executivo({}, []))
        assert "<p>API do Gemini não configurada.</p>" in resultado


def test_gerar_resumo_executivo_sucesso():
    mock_genai = MagicMock()
    mock_model = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "<p>Resumo executivo de teste gerado com sucesso.</p>"
    mock_model.generate_content.return_value = mock_response
    mock_genai.GenerativeModel.return_value = mock_model

    with patch("app.core.ia_service._get_genai", return_value=(mock_genai, "fake-api-key")):
        dados = {"receita_bruta": 100000.0, "lucro_liquido": 25000.0}
        resultado = asyncio.run(ia_service.gerar_resumo_executivo(dados, []))
        
        assert resultado == "<p>Resumo executivo de teste gerado com sucesso.</p>"
        mock_genai.GenerativeModel.assert_called_once()
        args, kwargs = mock_genai.GenerativeModel.call_args
        assert args[0] == "gemini-3.5-flash-lite"
        assert "system_instruction" in kwargs
        mock_model.generate_content.assert_called_once()


def test_responder_cliente_sem_api_key():
    with patch("app.core.ia_service._get_genai", return_value=(None, "")):
        resultado = asyncio.run(ia_service.responder_cliente("Olá", [], {}))
        assert "API não configurada" in resultado


def test_responder_cliente_sucesso():
    mock_genai = MagicMock()
    mock_model = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "Com base no balancete, sua margem foi de 25%."
    mock_model.generate_content.return_value = mock_response
    mock_genai.GenerativeModel.return_value = mock_model

    with patch("app.core.ia_service._get_genai", return_value=(mock_genai, "fake-api-key")):
        historico = [{"role": "user", "conteudo": "Como foi o mês?"}, {"role": "model", "conteudo": "Foi ótimo."}]
        dados = {"receita_bruta": 100000.0}
        
        resultado = asyncio.run(ia_service.responder_cliente("Qual foi a margem?", historico, dados))
        
        assert resultado == "Com base no balancete, sua margem foi de 25%."
        mock_genai.GenerativeModel.assert_called_once()
        args, kwargs = mock_genai.GenerativeModel.call_args
        assert args[0] == "gemini-3.5-flash-lite"
        assert "system_instruction" in kwargs
        mock_model.generate_content.assert_called_once()
        
        # Validar que a estrutura de mensagens não tem turnos artificiais iniciais
        mensagens_enviadas = mock_model.generate_content.call_args[0][0]
        assert len(mensagens_enviadas) == 3
        assert mensagens_enviadas[0] == {"role": "user", "parts": ["Como foi o mês?"]}
        assert mensagens_enviadas[1] == {"role": "model", "parts": ["Foi ótimo."]}
        assert mensagens_enviadas[2] == {"role": "user", "parts": ["Qual foi a margem?"]}
