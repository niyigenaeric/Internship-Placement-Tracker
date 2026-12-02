<#
.SYNOPSIS
  One-command local setup for Windows PowerShell.

.EXAMPLE
  .\scripts\setup.ps1              # Supabase/PostgreSQL (fill in .env first)
  .\scripts\setup.ps1 -UseSqlite   # use the local db.sqlite3 database
  .\scripts\setup.ps1 -SkipTests
#>
param(
    [switch]$UseSqlite,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
Set-Location -Path (Split-Path -Parent $PSScriptRoot)

function Step($message) { Write-Host "`n==> $message" -ForegroundColor Cyan }

Step "Creating virtual environment"
if (-not (Test-Path ".venv")) { python -m venv .venv }
$py = Join-Path (Get-Location) ".venv\Scripts\python.exe"

Step "Installing requirements"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt

Step "Preparing .env"
$envPath = Join-Path (Get-Location) ".env"
if (-not (Test-Path $envPath)) {
    Copy-Item ".env.example" $envPath
    Write-Host ".env created from .env.example"
}
$envText = [System.IO.File]::ReadAllText($envPath)
$placeholder = "replace-this-with-a-generated-secret-key"
if ($envText.Contains($placeholder)) {
    $key = (& $py -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())").Trim()
    # Quote the key so characters such as # or $ are read literally.
    $envText = $envText.Replace($placeholder, "'" + $key + "'")
    Write-Host "Generated a new DJANGO_SECRET_KEY"
}
if ($UseSqlite -and $envText.Contains("DB_ENGINE=postgresql")) {
    $envText = $envText.Replace("DB_ENGINE=postgresql", "DB_ENGINE=sqlite")
    Write-Host "Using the local SQLite database at db.sqlite3"
}
# Write without a byte order mark, which would corrupt the first variable name.
[System.IO.File]::WriteAllText($envPath, $envText, (New-Object System.Text.UTF8Encoding($false)))

Step "Checking the project"
& $py manage.py check

Step "Applying migrations to the configured database"
& $py manage.py migrate

if (-not $SkipTests) {
    Step "Running tests (always on a temporary SQLite database, never on Supabase)"
    $previous = $env:DB_ENGINE
    $env:DB_ENGINE = "sqlite"
    try { & $py manage.py test } finally { $env:DB_ENGINE = $previous }
}

Write-Host "`nSetup finished." -ForegroundColor Green
Write-Host "Create an administrator:  .\.venv\Scripts\python.exe manage.py createsuperuser"
Write-Host "Start the site:           .\.venv\Scripts\python.exe manage.py runserver"
