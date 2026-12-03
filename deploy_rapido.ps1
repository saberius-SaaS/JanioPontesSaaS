$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$SSD_DIR = "C:\Projetos\JanioPontesSaaS"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "DEPLOY RAPIDO VIA SSD LOCAL" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# 1. Garante que as alteracoes do Google Drive estejam no GitHub
$gitStatus = git status --porcelain
if ($gitStatus) {
    Write-Host "`n[1/3] Enviando alteracoes locais para o GitHub..." -ForegroundColor Yellow
    git add .
    git commit -m "update: Sync pre-deploy - $(Get-Date -Format 'dd/MM/yyyy HH:mm:ss')"
    git push origin main
} else {
    Write-Host "`n[1/3] Workspace limpo, prosseguindo..." -ForegroundColor Green
}

# 2. Atualiza o clone em SSD local
Write-Host "`n[2/3] Sincronizando pasta local em SSD ($SSD_DIR)..." -ForegroundColor Yellow
if (-not (Test-Path $SSD_DIR)) {
    $repoUrl = (git remote get-url origin).Trim()
    New-Item -ItemType Directory -Path (Split-Path $SSD_DIR) -Force | Out-Null
    git clone $repoUrl $SSD_DIR
}

Push-Location $SSD_DIR
try {
    git pull origin main --rebase
    if (-not (Test-Path ".\venv\Scripts\activate.ps1")) {
        Write-Host "`nCriando venv no SSD local (primeira execucao)..." -ForegroundColor Yellow
        python -m venv venv
        .\venv\Scripts\pip install --upgrade pip
        .\venv\Scripts\pip install -r requirements.txt
    }
    Write-Host "`n[3/3] Executando deploy.ps1 no SSD local..." -ForegroundColor Yellow
    .\deploy.ps1
} finally {
    Pop-Location
}
