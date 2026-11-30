$ErrorActionPreference = "Stop"

$Root = "D:\Panel_Designer"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Backup = Join-Path $Root "backups\master_build_$Stamp"
$Log = Join-Path $Root "logs\master_build_$Stamp.log"

Start-Transcript -Path $Log -Force | Out-Null

function Write-Step($Message) {
    Write-Host "`n========== $Message ==========" -ForegroundColor Cyan
}

function Run-Python($Arguments) {
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Python command failed: $Arguments"
    }
}

try {
    Write-Step "1. ENVIRONMENT CHECK"

    if (-not (Test-Path $Python)) {
        throw "Project virtual environment not found: $Python"
    }

    Write-Host "Python:"
    & $Python --version

    Write-Host "Project: $Root"

    Write-Step "2. BACKUP EXISTING PROJECT"

    New-Item -ItemType Directory -Force -Path $Backup | Out-Null

    $Folders = @(
        "backend", "engineering_core", "connection_engine",
        "drawing_engine", "component_library", "knowledge_base",
        "frontend", "tests", "panel_templates", "scripts",
        "documentation", "validation_engine"
    )

    foreach ($Folder in $Folders) {
        $Source = Join-Path $Root $Folder
        if (Test-Path $Source) {
            Copy-Item $Source -Destination $Backup -Recurse -Force
            Write-Host "Backed up: $Folder"
        }
    }

    foreach ($File in @("main.py", "requirements.txt", "pyproject.toml")) {
        $Source = Join-Path $Root $File
        if (Test-Path $Source) {
            Copy-Item $Source -Destination $Backup -Force
        }
    }

    Write-Step "3. CHECK EXISTING PROJECT MODULES"

    $RequiredFiles = @(
        "backend\main.py",
        "backend\api\routes\health.py",
        "backend\api\routes\design.py",
        "backend\api\routes\connections.py",
        "backend\api\routes\engineering_ai.py",
        "backend\ai\ollama_client.py",
        "backend\ai\rag\pdf_importer.py",
        "backend\ai\rag\retriever.py",
        "backend\ai\rag\engineering_rag.py",
        "backend\api\schemas\panel_models.py",
        "connection_engine\topology\graph.py"
    )

    $Missing = @()

    foreach ($File in $RequiredFiles) {
        if (Test-Path (Join-Path $Root $File)) {
            Write-Host "[FOUND] $File" -ForegroundColor Green
        }
        else {
            Write-Host "[MISSING] $File" -ForegroundColor Yellow
            $Missing += $File
        }
    }

    Write-Step "4. PYTHON SYNTAX VALIDATION"

    $CompileFiles = @(
        "backend\main.py",
        "backend\ai\ollama_client.py",
        "backend\ai\rag\pdf_importer.py",
        "backend\ai\rag\retriever.py",
        "backend\ai\rag\engineering_rag.py",
        "backend\api\routes\health.py",
        "backend\api\routes\design.py",
        "backend\api\routes\connections.py",
        "backend\api\routes\engineering_ai.py",
        "backend\api\schemas\panel_models.py",
        "connection_engine\topology\graph.py"
    )

    $Existing = @(
        foreach ($File in $CompileFiles) {
            $Full = Join-Path $Root $File
            if (Test-Path $Full) { $Full }
        }
    )

    if ($Existing.Count -gt 0) {
        Run-Python (@("-m", "py_compile") + $Existing)
        Write-Host "Syntax validation passed." -ForegroundColor Green
    }

    Write-Step "5. DEPENDENCY CHECK"

    $Packages = @(
        "fastapi", "uvicorn", "pydantic", "ollama",
        "pandas", "scipy", "ezdxf", "reportlab",
        "openpyxl", "pymupdf", "chromadb"
    )

    foreach ($Package in $Packages) {
        & $Python -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('$Package') else 1)"
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[READY] $Package" -ForegroundColor Green
        }
        else {
            Write-Host "[MISSING] $Package" -ForegroundColor Yellow
        }
    }

    Write-Step "6. LOCAL AI CHECK"

    $Ollama = Get-Command ollama -ErrorAction SilentlyContinue

    if ($Ollama) {
        ollama list
    }
    else {
        Write-Warning "Ollama CLI not found in PATH."
    }

    try {
        $Health = Invoke-RestMethod `
            -Uri "http://127.0.0.1:11434/api/tags" `
            -TimeoutSec 5
        Write-Host "Ollama API is reachable." -ForegroundColor Green
    }
    catch {
        Write-Warning "Ollama server is not reachable. Start Ollama before testing AI."
    }

    Write-Step "7. KNOWLEDGE BASE IMPORT"

    $Importer = Join-Path $Root "backend\ai\rag\pdf_importer.py"

    if (Test-Path $Importer) {
        Run-Python @($Importer, "--all")
        Run-Python @($Importer, "--stats")
    }
    else {
        Write-Warning "PDF importer is missing. Skipping knowledge import."
    }

    Write-Step "8. BACKEND IMPORT CHECK"

    & $Python -c "import sys; sys.path.insert(0, r'$Root'); import backend.main; print('BACKEND IMPORT SUCCESSFUL')"

    if ($LASTEXITCODE -ne 0) {
        throw "Backend import check failed."
    }

    Write-Step "9. TEST DISCOVERY"

    $TestFolder = Join-Path $Root "tests"

    $TestFiles = @(Get-ChildItem $TestFolder -Recurse -Filter "test_*.py" -ErrorAction SilentlyContinue)

    if ($TestFiles.Count -gt 0) {
        Run-Python @("-m", "pytest", $TestFolder, "-q")
    }
    else {
        Write-Warning "No pytest test files found. No test results can be claimed."
    }

    Write-Step "10. BUILD REPORT"

    $Report = @"
AI PANEL DESIGNER - MASTER BUILD REPORT
Date: $(Get-Date)
Project: $Root
Backup: $Backup

Missing required files:
$($Missing -join "`r`n")

Python syntax checks: completed for existing listed files.
Backend import check: passed.
PDF import: attempted if importer exists.
Tests: $($TestFiles.Count) test files discovered.

IMPORTANT:
This report does not certify electrical safety, standards compliance,
protection coordination, manufacturing readiness, or engineering accuracy.
Those require validated calculations, source data, and qualified review.
"@

    $ReportPath = Join-Path $Root "documentation\MASTER_BUILD_REPORT_$Stamp.txt"
    Set-Content -Path $ReportPath -Value $Report -Encoding UTF8

    Write-Host $Report
    Write-Host "`nREPORT: $ReportPath" -ForegroundColor Green
    Write-Host "BACKUP: $Backup" -ForegroundColor Green
}
catch {
    Write-Host "`nMASTER BUILD STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    throw
}
finally {
    Stop-Transcript | Out-Null
}
