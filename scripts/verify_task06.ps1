param(
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [switch]$LiveChat,
    [string]$ExistingConversationId
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$python = 'C:\Users\Lenovo\anaconda3\envs\ro-ai-rag\python.exe'
$project = Split-Path -Parent $PSScriptRoot
Push-Location $project
try {
    & $python -m pytest -q -p no:cacheprovider tests/test_task06_integration.py
    if ($LASTEXITCODE -ne 0) { throw 'FAIL isolated integration tests' }
    Write-Host 'PASS isolated integration tests'

    $health = Invoke-WebRequest -UseBasicParsing -Uri "$BaseUrl/api/health"
    if ($health.StatusCode -ne 200) { throw 'FAIL backend health' }
    Write-Host 'PASS backend health'

    $preflight = Invoke-WebRequest -UseBasicParsing -Method Options -Uri "$BaseUrl/api/documents" -Headers @{
        Origin = 'http://localhost:5173'
        'Access-Control-Request-Method' = 'GET'
        'Access-Control-Request-Headers' = 'authorization'
    }
    if ($preflight.StatusCode -ne 200 -or $preflight.Headers['Access-Control-Allow-Origin'] -ne 'http://localhost:5173') {
        throw 'FAIL frontend CORS preflight'
    }
    Write-Host 'PASS frontend CORS preflight'

    if ($LiveChat) {
        & "$PSScriptRoot/verify_task05_live.ps1" -BaseUrl $BaseUrl -ExistingConversationId $ExistingConversationId
        if ($LASTEXITCODE -ne 0) { throw 'FAIL live chat checks' }
    }
} catch {
    Write-Host "FAIL $($_.Exception.Message)"
    exit 1
} finally {
    Pop-Location
}
