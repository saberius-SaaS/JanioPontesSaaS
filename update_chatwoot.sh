#!/bin/bash

# Verificar se a versão foi passada como argumento
if [ -z "$1" ]; then
  echo "❌ Erro: Nenhuma versão fornecida."
  echo "👉 Uso correto: ./update_chatwoot.sh v4.16.2"
  exit 1
fi

VERSION=$1
DIR="/home/janiopontes"

echo "🚀 Iniciando atualização do Chatwoot para a versão $VERSION..."

sudo bash -c "
  set -e # Falha o script imediatamente se qualquer comando der erro
  cd $DIR || exit 1
  
  echo '📦 Fazendo backup do arquivo docker-compose...'
  cp docker-compose.yaml docker-compose.yaml.bak

  echo '📝 Atualizando a versão no docker-compose.yaml...'
  sed -i 's@chatwoot/chatwoot:[a-zA-Z0-9.-]*@chatwoot/chatwoot:'\"$VERSION\"'@g' docker-compose.yaml
  
  echo '🧹 Limpando o cache do Docker para liberar espaço no disco...'
  docker system prune -af
  
  echo '⬇️  Baixando a nova imagem Docker...'
  docker-compose pull
  
  echo '🔄 Rodando migrações do banco de dados (isso pode demorar um pouco)...'
  docker-compose run --rm rails bundle exec rails db:migrate
  
  echo '▶️  Reiniciando os containers do Chatwoot...'
  docker-compose up -d
"

echo "✅ Atualização para $VERSION concluída com sucesso!"
