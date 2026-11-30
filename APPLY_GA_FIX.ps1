$ErrorActionPreference = 'Stop'
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$Target = 'D:\Panel_Designer'
if (!(Test-Path (Join-Path $Target 'backend\main.py'))) { throw "Project not found at $Target" }
$Backup = Join-Path $Target ('GA_Backup_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
$Files = @('backend\main.py','backend\api\routes\ga_design.py','drawing_engine\dynamic_ga.py','frontend\index.html','tests\master_build\test_dynamic_ga.py')
foreach ($rel in $Files) {
  $dst = Join-Path $Target $rel
  $src = Join-Path $Source $rel
  if (!(Test-Path $src)) { throw "Patch file missing: $rel" }
  if (Test-Path $dst) {
    $backupDst = Join-Path $Backup $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $backupDst -Parent) | Out-Null
    Copy-Item $dst $backupDst -Force
  }
}
foreach ($rel in $Files) {
  $dst = Join-Path $Target $rel
  New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
  Copy-Item (Join-Path $Source $rel) $dst -Force
}
Write-Host "Backup: $Backup" -ForegroundColor Green
$Py = Join-Path $Target '.venv\Scripts\python.exe'
if (!(Test-Path $Py)) { throw 'Python virtual environment missing; files applied, but tests not run.' }
Push-Location $Target
try {
  & $Py -m compileall -q backend drawing_engine
  if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed' }
  & $Py -m pytest -q tests
  if ($LASTEXITCODE -ne 0) { throw 'Tests failed; review errors before using the app' }
  Write-Host 'Tests passed. Starting server...' -ForegroundColor Green
  & $Py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
} finally { Pop-Location }
