param(
    [Parameter(Mandatory = $true)]
    [string]$Ssid,

    [string]$Password = "",

    [Parameter(Mandatory = $true)]
    [string]$BrokerHost,

    [int]$BrokerPort = 1883,
    [string]$DeviceId = "esp32_001",
    [string]$Port = "",
    [switch]$BuildOnly,
    [switch]$Monitor
)

$ErrorActionPreference = "Stop"

function Escape-KconfigString {
    param([string]$Value)
    return $Value.Replace("\", "\\").Replace('"', '\"')
}

if (-not $Password) {
    $securePassword = Read-Host -AsSecureString "Wi-Fi password"
    $passwordBstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    try {
        $Password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordBstr)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordBstr)
    }
}

$repoRoot = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")
Set-Location -LiteralPath $repoRoot

$localDefaults = "build/esp32-mqtt-local.defaults"
$buildDir = "build/esp32-mqtt-idf"
New-Item -ItemType Directory -Force -Path "build" | Out-Null

if (Test-Path -LiteralPath $buildDir) {
    $resolvedBuildDir = Resolve-Path -LiteralPath $buildDir
    if (-not $resolvedBuildDir.Path.StartsWith($repoRoot.Path, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to clean build directory outside repository: $($resolvedBuildDir.Path)"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $buildDir "CMakeCache.txt"))) {
        Write-Host "Removing incomplete ESP-IDF build directory: $buildDir"
        Remove-Item -LiteralPath $resolvedBuildDir.Path -Recurse -Force
    }
}

$configLines = @(
    ('CONFIG_GATEWAY_WIFI_STA_SSID="' + (Escape-KconfigString $Ssid) + '"')
    ('CONFIG_GATEWAY_WIFI_STA_PASSWORD="' + (Escape-KconfigString $Password) + '"')
    ('CONFIG_GATEWAY_MQTT_BROKER_HOST="' + (Escape-KconfigString $BrokerHost) + '"')
    "CONFIG_GATEWAY_MQTT_BROKER_PORT=$BrokerPort"
    ('CONFIG_GATEWAY_MQTT_DEVICE_ID="' + (Escape-KconfigString $DeviceId) + '"')
)
$localDefaultsPath = Join-Path $repoRoot.Path $localDefaults
[System.IO.File]::WriteAllLines($localDefaultsPath, [string[]]$configLines, [System.Text.UTF8Encoding]::new($false))

if (-not (Get-Command idf.py -ErrorAction SilentlyContinue)) {
    $exportCandidates = @()
    if ($env:IDF_PATH) {
        $exportCandidates += (Join-Path $env:IDF_PATH "export.ps1")
    }
    $exportCandidates += "C:\Espressif\esp-idf-v6.0.1\v6.0.1\esp-idf\export.ps1"

    $exportPath = $exportCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if ($exportPath) {
        & $exportPath
    }
}

if (-not (Get-Command idf.py -ErrorAction SilentlyContinue)) {
    throw "idf.py was not found. Open an ESP-IDF PowerShell or install ESP-IDF before running this script."
}

$defaultsArg = "SDKCONFIG_DEFAULTS=sdkconfig.defaults;build/esp32-mqtt-local.defaults"
$idfArgs = @("-B", $buildDir, "-D", $defaultsArg, "set-target", "esp32s3", "build")

if (-not $BuildOnly) {
    if ($Port) {
        $idfArgs += @("-p", $Port)
    }
    $idfArgs += "flash"
    if ($Monitor) {
        $idfArgs += "monitor"
    }
}

Write-Host "Wrote local ESP32 MQTT defaults to $localDefaults"
Write-Host "Broker host: $BrokerHost"
Write-Host "Device ID: $DeviceId"
if ($Port) {
    Write-Host "Flash port: $Port"
}

& idf.py @idfArgs
$idfExitCode = $LASTEXITCODE
if ($idfExitCode -ne 0) {
    Write-Host "idf.py failed with exit code $idfExitCode"
}
exit $idfExitCode
