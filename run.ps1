# Inter Past Papers Bot - ek click setup + run
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Write-Host "`n=== Inter Past Papers Bot ===" -ForegroundColor Cyan

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python nahi mila. python.org se install karein (Add to PATH tick karke)." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path ".venv")) {
    Write-Host "Virtual environment ban raha hai..." -ForegroundColor Yellow
    python -m venv .venv
}
Write-Host "Selenium install/check ho raha hai..." -ForegroundColor Yellow
& .\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt

New-Item -ItemType Directory -Force -Path "Downloads" | Out-Null
Write-Host "Server start ho raha hai: http://localhost:8000  (band karne ke liye Ctrl+C)" -ForegroundColor Green
& .\.venv\Scripts\python.exe app.py
