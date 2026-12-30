<#
.SYNOPSIS
    Быстрая установка kompas-mcp на Windows в локальное .venv и авто-диагностика КОМПАС-3D.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "=== Установка kompas-mcp ===" -ForegroundColor Cyan

# 1. Проверка Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Error "Python 3.10+ не найден в PATH. Установите Python 3.10–3.12 (64-bit) и повторите."
    exit 1
}

# 2. Создание .venv
if (-not (Test-Path "$RepoRoot\.venv")) {
    Write-Host "Создаю виртуальное окружение .venv..."
    python -m venv "$RepoRoot\.venv"
}

$VenvPython = "$RepoRoot\.venv\Scripts\python.exe"
$VenvPip = "$RepoRoot\.venv\Scripts\pip.exe"

Write-Host "Обновляю pip и ставлю kompas-mcp с поддержкой Windows COM (pywin32)..."
& $VenvPython -m pip install --upgrade pip | Out-Null
& $VenvPip install -e ".[windows]"

Write-Host "`n=== Запускаю диагностику окружения (kompas-doctor) ===" -ForegroundColor Cyan
& $VenvPython -m kompas_mcp.doctor --workspace $RepoRoot

Write-Host "`nГотово! Профиль сохранён в .kompas-agent\env-profile.json" -ForegroundColor Green
Write-Host "Для подключения к MCP-клиенту используй python: $VenvPython" -ForegroundColor Yellow
Write-Host "Примеры конфигов лежат в: $RepoRoot\examples\mcp-configs\" -ForegroundColor Yellow
