$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$ADMIN_ACCOUNT = "janiopontes@janiopontes.com.br"
$GCP_PROJECT = "jp-saas-producao"
$CLOUDRUN_SVC = "jp-saas-app"
$CLOUDRUN_REGION = "us-east1"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "INICIANDO DEPLOY RAPIDO - Janio Pontes SaaS" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

# ─────────────────────────────────────────
# [1/5] Ambiente Python
# ─────────────────────────────────────────
Write-Host "`n[1/5] Verificando ambiente Python..." -ForegroundColor Yellow
if (Test-Path ".\venv\Scripts\activate.ps1") {
    . .\venv\Scripts\activate.ps1
}
else {
    Write-Host "Ambiente virtual nao encontrado. Execute 'python -m venv venv' primeiro." -ForegroundColor Red
    exit 1
}

# ─────────────────────────────────────────
# [2/5] Testes automatizados e Governanca
# ─────────────────────────────────────────
Write-Host "`n[2/5] Rodando auditoria de governanca e testes..." -ForegroundColor Yellow

# 1. Auditoria de tamanho de modulos (Anti-Monolito com baseline)
python .agents/scripts/audit_module_sizes.py --check
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nVIOLACAO ARQUITETURAL DETECTADA! Deploy cancelado para proteger producao." -ForegroundColor Red
    Write-Host "Verifique os arquivos acima que excederam o teto de 500 linhas ou sofreram inchaco." -ForegroundColor Red
    exit 1
}

# 2. Bateria de testes automatizados
Remove-Item test.db -ErrorAction SilentlyContinue
pytest tests/ -q --tb=short
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nTESTES FALHARAM! Deploy cancelado para proteger producao." -ForegroundColor Red
    Write-Host "Corrija os erros acima antes de tentar novamente." -ForegroundColor Red
    exit 1
}
Write-Host "Bateria de testes e governanca arquitetural aprovadas com sucesso!" -ForegroundColor Green

# ─────────────────────────────────────────
# [3/5] Git commit e push
# ─────────────────────────────────────────
Write-Host "`n[3/5] Salvando alteracoes no Git..." -ForegroundColor Yellow
$commitMessage = "update: Deploy automatico via script - $(Get-Date -Format 'dd/MM/yyyy HH:mm:ss')"
git add .
$gitStatus = git status --porcelain
if ($gitStatus) {
    git commit -m "$commitMessage"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Falha no git commit. Abortando deploy." -ForegroundColor Red
        exit 1
    }
    git push origin main
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Falha no git push origin main. Abortando deploy." -ForegroundColor Red
        exit 1
    }
    Write-Host "Codigo enviado ao GitHub!" -ForegroundColor Green
}
else {
    Write-Host "Nenhuma alteracao para commitar. Continuando..." -ForegroundColor Yellow
}

# ─────────────────────────────────────────
# [4/5] Autenticacao no GCP
# ─────────────────────────────────────────
Write-Host "`n[4/5] Verificando autenticacao no Google Cloud..." -ForegroundColor Yellow

$currentAccount = (gcloud config get-value account 2>$null).Trim()
$authValid = $true

if ($currentAccount -eq $ADMIN_ACCOUNT) {
    $null = gcloud auth print-access-token 2>$null
    if ($LASTEXITCODE -ne 0) {
        $authValid = $false
        Write-Host "Token de autenticacao expirado ou invalido." -ForegroundColor Yellow
    }
} else {
    $authValid = $false
}

if (-not $authValid) {
    Write-Host "Conta atual: $currentAccount" -ForegroundColor Yellow
    Write-Host "Necessario autenticar como $ADMIN_ACCOUNT" -ForegroundColor Yellow
    Write-Host "O browser sera aberto para login. Faca login com $ADMIN_ACCOUNT" -ForegroundColor Cyan
    gcloud auth login $ADMIN_ACCOUNT --update-adc
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Falha na autenticacao. Abortando deploy." -ForegroundColor Red
        exit 1
    }
}
else {
    Write-Host "Ja autenticado como $ADMIN_ACCOUNT." -ForegroundColor Green
}

gcloud config set project $GCP_PROJECT --quiet
Write-Host "Projeto GCP configurado: $GCP_PROJECT" -ForegroundColor Green

# ─────────────────────────────────────────
# [5/5] Deploy no Cloud Run
# ─────────────────────────────────────────
Write-Host "`n[5/5] Publicando no Google Cloud Run..." -ForegroundColor Yellow

$ENV_VARS = @(
    "ENVIRONMENT=production",
    "DB_USER=app_user",
    "DB_NAME=postgres",
    "DB_HOST=/cloudsql/jp-saas-producao:us-east1:jpsaas-db-us",
    "EMAIL_MODE=production",
    "EMAIL_INTERCEPT_ADDRESS=janiopontes@janiopontes.com.br",
    "GMAIL_DELEGATED_USER=janiopontes@janiopontes.com.br",
    "GMAIL_SENDER_ADDRESS=sac@janiopontes.com.br",
    "STORAGE_MODE=production",
    "GCS_BUCKET_NAME=janio-pontes-saas-docs-us",
    "GOOGLE_CLIENT_ID=471313311249-sda2g2e9m40l6ui02m1vut9i3glgu40m.apps.googleusercontent.com",
    "CHATWOOT_BASE_URL=https://chat.janiopontes.com.br",
    "CHATWOOT_ACCOUNT_ID=1",
    "CHATWOOT_INBOX_ID=1",
    "CHATWOOT_WEB_TOKEN=VD2dxy7b93oDV3ZFvfg28LtK",
    "CHATWOOT_API_TOKEN=9S8RDe522bi2dHkcyT3s497Z",
    "CHATWOOT_PLATFORM_TOKEN=xEhyJ3pCwcp892yQRwmVsVC3",
    "CHATWOOT_ACCOUNT_DIRETORIA=2",
    "CHATWOOT_ACCOUNT_SOCIETARIO=3",
    "CHATWOOT_ACCOUNT_PESSOAL=4",
    "CHATWOOT_ACCOUNT_FISCAL=5",
    "CHATWOOT_ACCOUNT_CONTABIL=6",
    "CHATWOOT_INBOX_DIRETORIA=13",
    "CHATWOOT_INBOX_SOCIETARIO=14",
    "CHATWOOT_INBOX_PESSOAL=15",
    "CHATWOOT_INBOX_FISCAL=16",
    "CHATWOOT_INBOX_CONTABIL=17",
    "DB_POOL_SIZE=2",
    "DB_MAX_OVERFLOW=4",
    "SCHEDULER_API_KEY=jp-saas-cron-key-8a7b6c5d4e3f",
    "GEMINI_API_KEY=AIzaSyAmkzw65azGYXFuZZuZE1StZfEQ3x728GI",
    "GEMINI_MODEL=gemini-3.8-flash",
    "AI_TRIAGE_ENABLED=true",
    "AI_TRIAGE_WHITELIST_ONLY=false",
    "ADMIN_PHONES=+5534999721001;+5534999301703",
    "EXPEDIENTE_INICIO=08:00",
    "EXPEDIENTE_FIM=17:00",
    "EXPEDIENTE_MANHA_INICIO=08:00",
    "EXPEDIENTE_MANHA_FIM=12:00",
    "EXPEDIENTE_TARDE_INICIO=13:00",
    "EXPEDIENTE_TARDE_FIM=17:00",
    "OMIE_APP_KEY=1493817839514",
    "OMIE_APP_SECRET=37f1fe5d1627f68d83dea2fb195fe55d",
    "DOMINIO_AUTONOMOUS_MUTATIONS=false"
) -join ","

$IMAGE_URI = "us-east1-docker.pkg.dev/${GCP_PROJECT}/cloud-run-source-deploy/${CLOUDRUN_SVC}:latest"

Write-Host "1. Enviando codigo e construindo imagem via Cloud Build com cache (High-CPU 8 vCPUs)..." -ForegroundColor Yellow
gcloud builds submit --config cloudbuild.yaml --substitutions "_IMAGE_URI=$IMAGE_URI" --region $CLOUDRUN_REGION .
if ($LASTEXITCODE -ne 0) {
    Write-Host "Falha no Cloud Build. Deploy cancelado." -ForegroundColor Red
    exit 1
}

Write-Host "`n2. Criando e ativando nova revisao no Cloud Run..." -ForegroundColor Yellow
gcloud run deploy ${CLOUDRUN_SVC} `
    --image $IMAGE_URI `
    --region $CLOUDRUN_REGION `
    --allow-unauthenticated `
    --max-instances=5 `
    --memory=1Gi `
    --timeout=300 `
    --set-env-vars="$ENV_VARS" `
    --set-secrets="DB_PASSWORD=JPSAAS_DB_PASSWORD:latest,SECRET_KEY=JPSAAS_SECRET_KEY:latest,GOOGLE_CLIENT_SECRET=JPSAAS_GOOGLE_CLIENT_SECRET:latest,/secrets/credentials.json=JPSAAS_GCP_CREDENTIALS:latest,DOMINIO_AGENT_HMAC_SECRET=DOMINIO_AGENT_HMAC_SECRET:latest" `
    --add-cloudsql-instances="jp-saas-producao:us-east1:jpsaas-db-us" `
    --cpu-boost `
    --quiet

if ($LASTEXITCODE -eq 0) {
    $url = (gcloud run services describe ${CLOUDRUN_SVC} --region $CLOUDRUN_REGION --format="value(status.url)" 2>$null)
    Write-Host "`n==========================================" -ForegroundColor Green
    Write-Host "DEPLOY CONCLUIDO COM SUCESSO!"             -ForegroundColor Green
    Write-Host "URL: $url"                                 -ForegroundColor Green
    Write-Host "==========================================" -ForegroundColor Green

    # Executa a limpeza do Artifact Registry em segundo plano (background job) para nao bloquear a conclusao
    if (Test-Path ".\scripts\cleanup_artifact_registry.ps1") {
        Write-Host "`nIniciando limpeza do Artifact Registry em background..." -ForegroundColor Gray
        Start-Job -ScriptBlock {
            param($proj, $reg, $svc, $scriptPath)
            & $scriptPath -Project $proj -Region $reg -Service $svc
        } -ArgumentList $GCP_PROJECT, $CLOUDRUN_REGION, $CLOUDRUN_SVC, (Resolve-Path ".\scripts\cleanup_artifact_registry.ps1").Path | Out-Null
    }

    if (Test-Path ".\scripts\sync_to_drive.ps1") {
        Write-Host "Iniciando espelho para Google Drive em background..." -ForegroundColor Gray
        Start-Job -ScriptBlock {
            param($scriptPath)
            & $scriptPath
        } -ArgumentList (Resolve-Path ".\scripts\sync_to_drive.ps1").Path | Out-Null
    }
}
else {
    Write-Host "`nErro durante o deploy no Cloud Run." -ForegroundColor Red
    exit 1
}
