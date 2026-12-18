param(
    [switch]$Seed,
    [switch]$Check
)

$ErrorActionPreference = "Continue"
$ProjectDir = Split-Path -Parent $PSScriptRoot
$OutDir = Join-Path $ProjectDir "deploy\out"
$Image = "likolens-api:0.5.0"
$SeedFile = "/tmp/demo-device.env"

function Invoke-Step([string]$Title, [scriptblock]$Action) {
    Write-Host "==> $Title" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed: $Title"
    }
}

function Invoke-Optional([scriptblock]$Action) {
    & $Action 2>&1 | Out-Null
    $global:LASTEXITCODE = 0
}

function Get-EnvValue([string]$Key, [string]$Default) {
    $line = Get-Content (Join-Path $ProjectDir ".env") | Where-Object { $_ -match "^$Key=" } | Select-Object -First 1
    if ($line) { return $line.Substring($Key.Length + 1) }
    return $Default
}

Push-Location $ProjectDir
try {
    Invoke-Step "Checking Docker" { docker compose version }
    Invoke-Step "Building application image" { docker build --tag $Image . }
    Invoke-Step "Preparing .env" {
        docker run --rm --volume "${ProjectDir}:/work" $Image python -m scripts.init_env /work/.env.example /work/.env
    }
    Invoke-Step "Starting services" { docker compose up --detach --wait }
    Invoke-Step "Reloading broker certificates, passwords and bridge" { docker compose restart mosquitto }
    Invoke-Step "Waiting for services" { docker compose up --detach --wait }

    New-Item -ItemType Directory -Force $OutDir | Out-Null
    if ($Seed) {
        Invoke-Step "Loading demo data" { docker compose exec -T api python -m scripts.seed --device-env $SeedFile }
        Invoke-Optional { docker compose cp "api:$SeedFile" (Join-Path $OutDir "demo-device.env") }
        Invoke-Optional { docker compose exec -T api rm -f $SeedFile }
    }

    Invoke-Step "Exporting broker CA" { docker compose cp mosquitto:/mosquitto/certs/ca.crt (Join-Path $OutDir "mqtt-ca.crt") }
    Invoke-Optional { docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt (Join-Path $OutDir "https-root.crt") }

    if ($Check) {
        $Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
        if (-not (Test-Path $Python)) { $Python = "python" }
        Invoke-Step "Checking the deployment" { & $Python -m scripts.smoke_test }
    }

    $HostName = Get-EnvValue "PUBLIC_HOST" "localhost"
    $HttpsPort = Get-EnvValue "HTTPS_PORT" "443"
    $MqttsPort = Get-EnvValue "MQTTS_PORT" "8883"
    $Suffix = if ($HttpsPort -eq "443") { "" } else { ":$HttpsPort" }
    Write-Host ""
    Write-Host "LikoLens is running" -ForegroundColor Green
    Write-Host "  API documentation: https://$HostName$Suffix/docs"
    Write-Host "  MQTT over TLS:     ${HostName}:$MqttsPort"
    Write-Host "  Certificates:      $OutDir"
}
finally {
    Pop-Location
}
