@echo off
rem M2 manual check: run from this folder (in PowerShell: .\run.bat). Needs Ollama running with qwen3:8b.
rem Outputs (agent traces, decks, .bdf, .hwascii, batch summary) go to this folder's results\ subfolder.
rem The batch takes roughly 20 minutes on this PC (about 2 to 3 minutes per request on the CPU).
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
rem Ollama must be running: start it if nothing answers on its port
curl -s -o nul http://127.0.0.1:11434 || (echo Starting Ollama... & start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" & timeout /t 10 /nobreak >nul)
ollama list | findstr /c:"qwen3:8b" >nul || echo WARNING: qwen3:8b is not installed. Run: ollama pull qwen3:8b
if not defined CCX_PATH set "CCX_PATH=C:\Users\alfre\Downloads\PrePoMax\PrePoMax v3.0.0\Solver\ccx_dynamic.exe"
echo === Automated tests (agent loop with a scripted backend, no LLM) ===
.venv\Scripts\python -m pytest -q
echo.
echo === All requests through qwen3:8b (every DVP clause, five request categories) ===
.venv\Scripts\dvp-copilot batch bench\m2_requests.yaml --out "%HERE%results"
endlocal
