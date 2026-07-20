import os
from typing import Dict, Any, List


def _get_genai():
    """Lazy import do google.generativeai para não quebrar testes quando o pacote não está instalado."""
    import google.generativeai as genai
    from dotenv import load_dotenv
    load_dotenv(override=True)
    
    api_key = os.getenv("GEMINI_API_KEY", "")
    if api_key:
        genai.configure(api_key=api_key)
    return genai, api_key


async def gerar_resumo_executivo(dados_contabeis: Dict[str, Any], historico: List[Dict[str, Any]]) -> str:
    """
    Gera um resumo executivo baseado nos dados contábeis fornecidos (Mês atual + histórico).
    """
    genai, api_key = _get_genai()
    if not api_key:
        return "<p>API do Gemini não configurada.</p>"
        
    model = genai.GenerativeModel("gemini-2.5-flash")
    
    prompt = f"""
    Você é um CFO Virtual especializado em análise de balanços para pequenas e médias empresas.
    Analise os seguintes dados do último mês e o histórico. 
    Seja analítico, direto e factual. NÃO alucine nem adicione dados não fornecidos.
    
    Dados atuais:
    {dados_contabeis}
    
    Histórico:
    {historico}
    
    Gere um resumo em HTML (sem usar markdown) destacando os principais pontos positivos, alertas (se houver) e uma breve recomendação.
    Não use headers <h1> ou <h2>. Use apenas <h3>, <p>, <ul> e <li>.
    """
    
    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1
            )
        )
        return response.text
    except Exception as e:
        return f"<p>Erro ao gerar resumo da IA: {str(e)}</p>"


async def responder_cliente(mensagem: str, historico_chat: List[Dict[str, str]], dados_financeiros_cliente: Dict[str, Any]) -> str:
    """
    Responde às perguntas do cliente baseando-se RIGOROSAMENTE nos dados financeiros fornecidos.
    """
    genai, api_key = _get_genai()
    if not api_key:
        return "Desculpe, o CFO Virtual não está disponível no momento (API não configurada)."
        
    model = genai.GenerativeModel("gemini-2.5-flash")
    
    mensagens_formatadas = []
    
    # Adicionar o contexto estrito
    prompt_sistema = f"""
    Você é o "CFO Virtual", um consultor financeiro. 
    Você DEVE responder EXCLUSIVAMENTE com base nos dados fornecidos abaixo.
    Se a resposta não estiver nos dados, responda EXATAMENTE: 'Não possuo essa informação nos dados contábeis fornecidos para este mês.'
    Não dê conselhos sobre investimentos na bolsa, vida pessoal, ou qualquer outro assunto fora dos dados da empresa.
    
    DADOS DA EMPRESA:
    {dados_financeiros_cliente}
    """
    
    mensagens_formatadas.append({"role": "user", "parts": [prompt_sistema]})
    mensagens_formatadas.append({"role": "model", "parts": ["Entendido. Serei estritamente baseado nos dados e não responderei fora do escopo."]})
    
    for msg in historico_chat:
        role = "user" if msg["role"] == "user" else "model"
        mensagens_formatadas.append({"role": role, "parts": [msg["conteudo"]]})
        
    mensagens_formatadas.append({"role": "user", "parts": [mensagem]})
    
    try:
        response = model.generate_content(
            mensagens_formatadas,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1
            )
        )
        return response.text
    except Exception as e:
        return f"Desculpe, ocorreu um erro ao processar sua solicitação: {str(e)}"
