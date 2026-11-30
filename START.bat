@echo off
title AI Panel Designer - Launcher
cd /d D:\Panel_Designer

echo ==========================================
echo       AI PANEL DESIGNER - STARTING
echo ==========================================

echo [1/4] Checking Ollama...
where ollama >nul 2>nul
if errorlevel 1 (
    echo ERROR: Ollama is not installed or not in PATH.
    pause
    exit /b 1
)

powershell -NoProfile -Command "try { Invoke-WebRequest 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 -UseBasicParsing | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
    echo Starting Ollama...
    start "Ollama AI Server" cmd /k "ollama serve"
    timeout /t 8 /nobreak >nul
)

echo [2/4] Checking Qwen model...
ollama list | findstr /i "qwen3-coder:30b" >nul
if errorlevel 1 (
    echo Downloading Qwen3 Coder 30B. This may take time...
    ollama pull qwen3-coder:30b
    if errorlevel 1 (
        echo ERROR: Could not download the model.
        pause
        exit /b 1
    )
)

echo [3/4] Starting backend...
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Python virtual environment not found.
    pause
    exit /b 1
)

start "AI Panel Designer Backend" cmd /k "cd /d D:\Panel_Designer && .venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

echo Waiting for backend...
powershell -NoProfile -Command "$ok=$false; for($i=0;$i -lt 30;$i++){try{Invoke-WebRequest 'http://127.0.0.1:8000/docs' -TimeoutSec 2 -UseBasicParsing | Out-Null; $ok=$true; break}catch{Start-Sleep -Seconds 2}}; if(-not $ok){exit 1}"
if errorlevel 1 (
    echo ERROR: Backend did not start. Check the backend window.
    pause
    exit /b 1
)

echo [4/4] Opening AI Panel Designer...
start "" "http://127.0.0.1:8000/ui/"

echo.
echo AI Panel Designer startup completed.
echo UI:   http://127.0.0.1:8000/ui/
echo Docs: http://127.0.0.1:8000/docs
echo Keep the backend and Ollama windows open.
echo.
pause
