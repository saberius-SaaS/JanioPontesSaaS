<#
.SYNOPSIS
  Configura e executa o JP Domínio Sync Agent em operação contínua (Marco 4).
.DESCRIPTION
  Armazena credenciais com criptografia Windows DPAPI em %LOCALAPPDATA%\JanioPontesSaaS\
  (fora do repositório Git) e executa `agent_dominio.windows_service --interval 60`
  com prioridade BELOW_NORMAL.
#>
param(
    [switch]$Configure,
    [switch]$Run,
    [switch]$InstallTask,
    [switch]$Continuous,
    [string]$PythonExe = "python",
    [string]$AgentDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$SybaseHost = "192.168.0.3",
    [string]$AtTime = "02:00",
    [int]$Interval = 60
)

$ErrorActionPreference = "Stop"
$CredDir = Join-Path $env:LOCALAPPDATA "JanioPontesSaaS"
$SybaseCredPath = Join-Path $CredDir "dominio_sybase_cred.xml"
$CloudCredPath = Join-Path $CredDir "dominio_cloud_cred.xml"

if (-not (Test-Path $CredDir)) {
    New-Item -ItemType Directory -Path $CredDir -Force | Out-Null
}

if ($Configure) {
    Write-Host "=== Configuração Segura DPAPI (JP Domínio Sync Agent) ===" -ForegroundColor Cyan
    if (-not (Test-Path $SybaseCredPath)) {
        $sybCred = Get-Credential -UserName "INTEGRA_SAAS" -Message "Senha do usuário read-only Sybase (INTEGRA_SAAS)"
        $sybCred | Export-Clixml -Path $SybaseCredPath
        Write-Host "Credencial Sybase salva em $SybaseCredPath" -ForegroundColor Green
    } else {
        Write-Host "Credencial Sybase já existe em $SybaseCredPath (mantida)." -ForegroundColor Yellow
    }

    $agentId = Read-Host "Informe o DOMINIO_AGENT_ID (UUID gerado no /dominio-hub)"
    $hmacRaw = Read-Host "Informe o DOMINIO_AGENT_HMAC_SECRET (ou Enter para buscar do Secret Manager)" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($hmacRaw)
    try {
        $hmacPlain = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
    if ([string]::IsNullOrWhiteSpace($hmacPlain)) {
        Write-Host "Buscando DOMINIO_AGENT_HMAC_SECRET no Google Secret Manager (jp-saas-producao)..." -ForegroundColor Cyan
        $hmacPlain = (gcloud secrets versions access latest --secret=DOMINIO_AGENT_HMAC_SECRET --project=jp-saas-producao).Trim()
        if ([string]::IsNullOrWhiteSpace($hmacPlain)) {
            throw "Não foi possível obter DOMINIO_AGENT_HMAC_SECRET do Secret Manager."
        }
        $hmacRaw = ConvertTo-SecureString $hmacPlain -AsPlainText -Force
    }
    $cloudCred = New-Object System.Management.Automation.PSCredential($agentId.Trim(), $hmacRaw)
    $cloudCred | Export-Clixml -Path $CloudCredPath
    Write-Host "Credencial Cloud/HMAC salva com criptografia DPAPI em $CloudCredPath (sem exibir na tela)." -ForegroundColor Green
    exit 0
}

if ($InstallTask) {
    $resolvedPy = (Get-Command $PythonExe -ErrorAction Stop).Source
    $scriptPath = $PSCommandPath
    $argList = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`" -Run -PythonExe `"$resolvedPy`" -AgentDir `"$AgentDir`" -SybaseHost `"$SybaseHost`" -Interval $Interval"

    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $argList -WorkingDirectory $AgentDir
    if ($Continuous) {
        $trigger = New-ScheduledTaskTrigger -AtStartup
        $timeLimit = [TimeSpan]::Zero
    } else {
        $trigger = New-ScheduledTaskTrigger -Daily -At $AtTime
        $timeLimit = New-TimeSpan -Hours 5
    }
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 2) `
        -ExecutionTimeLimit $timeLimit

    Register-ScheduledTask -TaskName "JP_Dominio_Sync_Agent" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
    if ($Continuous) {
        Write-Host "Tarefa Agendada 'JP_Dominio_Sync_Agent' registrada em modo contínuo (início no boot, sem limite de execução)." -ForegroundColor Green
    } else {
        Write-Host "Tarefa Agendada 'JP_Dominio_Sync_Agent' registrada para rodar diariamente às $AtTime (janela de 5h)." -ForegroundColor Green
    }
    exit 0
}

if ($Run) {
    if (-not (Test-Path $SybaseCredPath) -or -not (Test-Path $CloudCredPath)) {
        throw "Credenciais DPAPI não encontradas em $CredDir. Execute primeiro com -Configure."
    }
    $sybCred = Import-Clixml -Path $SybaseCredPath
    $cloudCred = Import-Clixml -Path $CloudCredPath

    $env:SYBASE_HOST = $SybaseHost
    $env:SYBASE_UID = $sybCred.UserName
    $env:SYBASE_PWD = $sybCred.GetNetworkCredential().Password
    $env:DOMINIO_AGENT_ID = $cloudCred.UserName
    $env:DOMINIO_AGENT_HMAC_SECRET = $cloudCred.GetNetworkCredential().Password
    $env:JP_SAAS_BASE_URL = "https://app.janiopontes.com.br"

    Set-Location $AgentDir
    & $PythonExe -m agent_dominio.windows_service --interval $Interval
    exit $LASTEXITCODE
}

Write-Host "Uso: .\scripts\dominio_service_setup.ps1 [-Configure | -InstallTask | -Run]" -ForegroundColor Yellow
