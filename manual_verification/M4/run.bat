@echo off
rem M4 manual check: run from this folder (in PowerShell: .\run.bat). Needs Ollama (qwen3:8b) and the claude CLI
rem logged in once (claude, then /login). Runs the tests, prints the committed results table, then reruns three
rem requests on each arm. The reruns go to this folder's results\ subfolder (about 10 minutes, mostly the local model).
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
curl -s -o nul http://127.0.0.1:11434 || (echo Starting Ollama... & start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" & timeout /t 10 /nobreak >nul)
ollama list | findstr /c:"qwen3:8b" >nul || echo WARNING: qwen3:8b is not installed. Run: ollama pull qwen3:8b
echo === Automated tests ===
.venv\Scripts\python -m pytest -q
echo.
echo === Committed benchmark results (bench\results) ===
.venv\Scripts\dvp-copilot bench-table
echo.
echo === Rerun B05 (should FAIL), B31 (should ask), B44 (conflicting load, should ask): local model ===
.venv\Scripts\dvp-copilot bench --arm local --only B05,B31,B44 --out "%HERE%results"
echo.
echo === Same three on Claude Code ===
.venv\Scripts\dvp-copilot bench --arm claude --only B05,B31,B44 --out "%HERE%results"
endlocal
