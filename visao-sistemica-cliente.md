# Visão Sistêmica 360º do Cliente (Panorama)

## Objetivo
Criar uma timeline cronológica unificada para acompanhar todas as ações envolvendo um cliente (tarefas, protocolos, solicitações, societário e histórico de contatos). A visualização ocorrerá em um modal expansível ao clicar na linha do cliente, carregando os últimos 30 dias por padrão e permitindo expandir a busca.

## Fases de Implementação

### Fase 1: Backend - Agregação de Dados
1. Criar novo endpoint `GET /clientes/{cliente_id}/panorama`.
2. O endpoint deve aceitar parâmetros de data (`data_inicio`, `data_fim`). Se não informados, assume os últimos 30 dias.
3. Buscar dados associados ao `cliente_id` nas seguintes tabelas (onde aplicável):
   - `Tarefas` (criadas, concluídas).
   - `Protocolos` (enviados, assinados).
   - `Solicitacoes` (abertas via portal).
   - `Historico` (mensagens de WhatsApp, e-mails).
   - `Societario` (documentos emitidos/vencidos).
4. Padronizar cada registro em um objeto de evento genérico contendo:
   - `tipo` (tarefa, protocolo, etc.)
   - `data` (timestamp do evento)
   - `titulo` (resumo da ação)
   - `detalhe` (informações extras/status)
   - `icone`/`cor` (para estilização na UI)
5. Ordenar todos os eventos de forma cronológica decrescente pela `data`.

### Fase 2: Frontend - Estrutura do Modal
1. Modificar a tabela atual de Clientes (`app/templates/clientes.html`) para permitir clique nas linhas (`onclick`).
2. Criar o esqueleto do modal `panoramaModal` com Tailwind CSS, incluindo:
   - Header com o nome do cliente.
   - Filtro de período (ex: botão "Carregar Histórico Completo" ou inputs de data).
   - Container vazio para renderizar a timeline.
   - Estado de carregamento (spinner).

### Fase 3: Frontend - Integração e Renderização da Timeline
1. Escrever o script JavaScript para capturar o clique, abrir o modal e fazer um `fetch` na rota `/clientes/{cliente_id}/panorama`.
2. Desenhar a interface da Timeline Cronológica Única, percorrendo o JSON de eventos:
   - Exibir linha vertical contínua.
   - Bolinhas/Ícones coloridos dependendo do `tipo` de evento.
   - Cards/textos ao lado descrevendo a ação (`titulo` e `detalhe`) e a data formatada.
3. Implementar o evento de recarregar a timeline quando o usuário optar por expandir a pesquisa (enviando novas datas para o backend).

### Fase 4: Testes e Validação
1. Validar a performance da query (assegurar que a agregação dos 30 dias é rápida).
2. Verificar responsividade do modal em telas menores.
3. Rodar `checklist.py` para garantir que o código segue as diretrizes.
