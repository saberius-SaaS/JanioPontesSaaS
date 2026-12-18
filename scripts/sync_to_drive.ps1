$ErrorActionPreference = "Stop"

$Origem  = "C:\Projetos\JanioPontesSaaS"
$Destino = "G:\Meu Drive\JanioPontesSaas"

if (-not (Test-Path $Origem)) {
    Write-Host "Origem local nao encontrada: $Origem" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $Destino)) {
    Write-Host "Google Drive indisponivel no momento ($Destino). Backup adiado." -ForegroundColor Yellow
    exit 0
}

Write-Host "Sincronizando C:\Projetos\JanioPontesSaaS -> Google Drive..." -ForegroundColor Cyan

# /MIR : espelha adicoes, alteracoes e exclusoes no destino
# /FFT : tolerancia de 2s para timestamps (essencial para Google Drive File Stream)
# /XD  : exclui venv, .git e caches pesados para nao travar o Drive
# /XF  : exclui bancos temporarios, bytecode e atalhos nativos do Drive
robocopy $Origem $Destino /MIR /FFT /R:2 /W:2 /NP `
    /XD "venv" ".git" ".pytest_cache" "__pycache__" ".ruff_cache" "node_modules" `
    /XF "test.db" "*.pyc" "Quotas dos modelos.gsheet"

# Robocopy retorna codigos 0..7 para sucesso (8+ indica erro)
if ($LASTEXITCODE -ge 8) {
    Write-Host "Falha no robocopy (ExitCode: $LASTEXITCODE)." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "Espelho no Google Drive atualizado com sucesso!" -ForegroundColor Green
