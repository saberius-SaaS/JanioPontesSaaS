param(
    [Parameter(Mandatory=$true)]
    [string]$Version
)

$InstanceName = "chatwoot-server-us"
$Zone = "us-east1-c"

Write-Host "Iniciando atualizacao do Chatwoot no Google Cloud para a versao $Version..." -ForegroundColor Cyan

# 1. Copiar o script atualizado para o servidor
Write-Host "Copiando script de atualizacao para o servidor..."
gcloud compute scp .\update_chatwoot.sh "janiopontes@${InstanceName}:/home/janiopontes/update_chatwoot.sh" --zone=$Zone

if ($LASTEXITCODE -ne 0) {
    Write-Host "Erro ao copiar o script para o servidor." -ForegroundColor Red
    exit 1
}

# 2. Executar o script no servidor remotamente
Write-Host "Executando script de atualizacao remotamente..."
$RemoteCmd = "chmod +x /home/janiopontes/update_chatwoot.sh; /home/janiopontes/update_chatwoot.sh $Version"
gcloud compute ssh "janiopontes@${InstanceName}" --zone=$Zone --command=$RemoteCmd

if ($LASTEXITCODE -eq 0) {
    Write-Host "Processo finalizado com sucesso!" -ForegroundColor Green
} else {
    Write-Host "Ocorreu um erro durante a execucao remota." -ForegroundColor Yellow
}
