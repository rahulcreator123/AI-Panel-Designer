$ErrorActionPreference = 'Stop'
$Target = 'D:\Panel_Designer'
$Source = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'drawing_engine\dynamic_ga.py'
$Dest = Join-Path $Target 'drawing_engine\dynamic_ga.py'
if (!(Test-Path $Source)) { throw "Patch file missing: $Source" }
if (!(Test-Path $Dest)) { throw "Existing dynamic GA engine missing: $Dest" }
$Backup = "$Dest.backup_$(Get-Date -Format yyyyMMdd_HHmmss)"
Copy-Item $Dest $Backup -Force
if ([IO.Path]::GetFullPath($Source) -ne [IO.Path]::GetFullPath($Dest)) { Copy-Item $Source $Dest -Force }
Write-Host "Updated GA engine. Backup: $Backup" -ForegroundColor Green
$Py = Join-Path $Target '.venv\Scripts\python.exe'
if (Test-Path $Py) {
  Push-Location $Target
  try {
    & $Py -m pytest -q tests
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed. Restore backup if needed.' }
  } finally { Pop-Location }
} else { Write-Warning 'Python venv missing; tests skipped.' }
Write-Host 'Restart Uvicorn and hard-refresh /ui/.' -ForegroundColor Cyan
