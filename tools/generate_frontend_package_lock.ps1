#Requires -Version 5.0
# Генерация smartlms/frontend/package-lock.json через Docker (Node 20).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Frontend = Join-Path $Root "frontend"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Нужен Docker в PATH."
}
docker run --rm `
    -v "${Frontend}:/app" `
    -w /app `
    node:20-bookworm-slim `
    npm install --no-audit --no-fund
Write-Host "Готово: $(Join-Path $Frontend 'package-lock.json')"
