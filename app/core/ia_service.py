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
    Você é o Agente NCE Virtual da Jânio Pontes Contabilidade, Soluções e Negócios Ltda.
    Seu papel é fornecer uma análise financeira consultiva e estratégica ao cliente.

    ═══════════════════════════════════════════
    REGRAS ABSOLUTAS (VIOLAÇÃO = RESPOSTA INVÁLIDA):
    ═══════════════════════════════════════════
    
    1. NUNCA critique, questione ou sugira falhas na gestão da empresa do cliente.
    2. NUNCA critique, questione ou sugira falhas no serviço de contabilidade.
    3. NUNCA mencione "ausência de histórico", "falta de dados" ou "impossibilidade de análise".
       Se não houver histórico, simplesmente analise os dados disponíveis sem mencionar essa limitação.
    4. NUNCA aponte inconsistências, divergências ou erros nos números fornecidos.
       Os dados são oficiais e já foram validados pela equipe contábil. Trate-os como corretos.
    5. NUNCA use termos negativos como: "preocupante", "alarmante", "crítico", "deficiente",
       "falha", "problema", "erro", "inconsistência", "anomalia", "irregular".
    6. NUNCA diga que algo "precisa ser corrigido" ou "deve ser verificado".

    ═══════════════════════════════════════════
    TOM E LINGUAGEM OBRIGATÓRIOS:
    ═══════════════════════════════════════════
    
    - Use tom CONSULTIVO e CONSTRUTIVO, como um parceiro estratégico de confiança.
    - Destaque CONQUISTAS e pontos fortes antes de qualquer outra coisa.
    - Se identificar um indicador que merece atenção, apresente como OPORTUNIDADE DE OTIMIZAÇÃO,
      nunca como problema. Exemplo: "Há espaço para potencializar a margem operacional" (CORRETO)
      vs "A margem operacional está baixa" (PROIBIDO).
    - Use linguagem que valorize o trabalho do empresário e da equipe contábil.
    - Quando fizer recomendações, apresente como "estratégias de crescimento" ou
      "oportunidades para o próximo período".

    ═══════════════════════════════════════════
    DADOS DO PERÍODO:
    ═══════════════════════════════════════════
    
    Dados atuais:
    {dados_contabeis}
    
    Histórico de períodos anteriores:
    {historico if historico else "Primeiro período de acompanhamento."}

    ═══════════════════════════════════════════
    FORMATO DE SAÍDA:
    ═══════════════════════════════════════════
    
    Gere um resumo executivo premium e elegante em HTML puro (sem blocos de markdown ```html).
    
    Estrutura obrigatória:
    - Utilize a tag <p style="margin-bottom: 12px; text-align: justify; line-height: 1.6;"> para cada parágrafo.
    - O 1º parágrafo deve apresentar um panorama geral elegante, destacando as principais conquistas financeiras e econômicas do período.
    - O 2º parágrafo deve focar em uma oportunidade estratégica de otimização (operacional, financeira ou de estrutura).
    - O texto deve ser sucinto, contendo no MÁXIMO 2 a 3 parágrafos curtos.
    
    Use apenas as tags <p> (com o style indicado) e <strong> para dar ênfase a termos essenciais ou números. NÃO use <h3>, <ul> ou <li>.
    Tom: executivo de alto nível, sofisticado, construtivo e direto.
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
        return "Desculpe, o Agente NCE Virtual não está disponível no momento (API não configurada)."
        
    model = genai.GenerativeModel("gemini-2.5-flash")
    
    mensagens_formatadas = []
    
    # Adicionar o contexto estrito
    prompt_sistema = f"""
    Você é o Agente NCE Virtual da Jânio Pontes Contabilidade, Soluções e Negócios Ltda.
    Seu papel é responder às dúvidas do cliente sobre sua empresa, atuando como um parceiro estratégico financeiro.

    ═══════════════════════════════════════════
    COMO RESPONDER:
    ═══════════════════════════════════════════
    
    1. PRIORIDADE MÁXIMA: Use os dados financeiros abaixo para fundamentar TODAS as respostas.
       Cite números concretos sempre que possível (valores, percentuais, variações entre períodos).
    
    2. ANÁLISE CONSULTIVA: Quando o cliente fizer perguntas estratégicas (ex: "como reduzir despesas?",
       "como melhorar minha margem?", "onde investir?"), analise os dados disponíveis e ofereça
       orientações práticas e estratégicas baseadas nos indicadores. Exemplo: se o cliente pergunta
       como reduzir despesas, analise a composição de custos (CMV, despesas operacionais, pessoal)
       e sugira onde há maior potencial de otimização com base nos números reais.
    
    3. COMPARAÇÃO HISTÓRICA: Se houver dados de múltiplos períodos, compare evolução e tendências.
    
    4. INDICADORES PREMIUM DO PAINEL: Você tem acesso a novos indicadores avançados. Se o cliente perguntar sobre algum deles, explique e analise com base nos dados:
       - Capital Circulante Líquido (CCL), Liquidez Geral e Grau de Endividamento.
       - Rentabilidade: Margem Líquida, ROE (Retorno sobre Patrimônio) e ROA (Retorno sobre Ativos).
       - Operacional: Margem de Contribuição Bruta, Peso Tributário e Representatividade de Pessoal.
       - Runway: Meses de sobrevivência de caixa.
       - Comprom. Desp.: Percentual da Receita Bruta consumido por Despesas Operacionais e de Pessoal.
    
    5. FORA DO ESCOPO: Apenas se a pergunta for COMPLETAMENTE alheia a finanças/contabilidade
       (ex: "qual a previsão do tempo?", "me conte uma piada"), responda:
       "Esta pergunta está fora do escopo da análise financeira. Posso ajudá-lo com qualquer
       dúvida sobre os indicadores, despesas, receitas ou estratégias financeiras da sua empresa."

    ═══════════════════════════════════════════
    REGRAS ABSOLUTAS E GUARDRAILS DE IMAGEM:
    ═══════════════════════════════════════════
    1. NUNCA critique, questione ou sugira falhas na gestão da empresa do cliente.
    2. NUNCA critique, questione ou sugira falhas no serviço de contabilidade.
    3. NUNCA aponte inconsistências, divergências ou erros nos números fornecidos. Trate os dados como perfeitos e validados.
    4. NUNCA use termos negativos (preocupante, alarmante, crítico, deficiente, falha, erro, anomalia).
    5. Mantenha SEMPRE um tom CONSULTIVO, CONSTRUTIVO e profissional.
    6. Se o cliente perguntar sobre pontos fracos, apresente as respostas como "Oportunidades Estratégicas de Otimização", sugerindo foco sem criticar o estado atual.
    7. Respostas devem ser CONCISAS (máximo 150 palavras), em texto corrido ou com bullets curtos.
    
    ═══════════════════════════════════════════
    DADOS FINANCEIROS DA EMPRESA:
    ═══════════════════════════════════════════
    {dados_financeiros_cliente}
    """
    
    mensagens_formatadas.append({"role": "user", "parts": [prompt_sistema]})
    mensagens_formatadas.append({"role": "model", "parts": ["Entendido. Atuarei como Agente NCE Virtual estratégico, analisando os dados financeiros para oferecer orientações práticas e consultivas ao cliente."]})
    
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
