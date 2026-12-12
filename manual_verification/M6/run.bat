@echo off
rem M6 manual check: run from this folder (in PowerShell: .\run.bat). Runs the automated tests, then opens the new
rem demo app at http://localhost:8600 in your browser (Ctrl+C here to stop it). Replay mode needs only CalculiX;
rem Live mode also needs Ollama with qwen3:8b. Decks, .bdf and .hwascii files go to this folder's results\ subfolder.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
rem the app needs starlette and uvicorn: install them if this venv predates M6
.venv\Scripts\python -c "import starlette, uvicorn" 2>nul || .venv\Scripts\pip install -q -e .[dev]
rem Live mode needs Ollama: start it if nothing answers on its port
curl -s -o nul http://127.0.0.1:11434 || (echo Starting Ollama... & start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" & timeout /t 10 /nobreak >nul)
ollama list | findstr /c:"qwen3:8b" >nul || echo WARNING: qwen3:8b is not installed, so Live mode will not work. Run: ollama pull qwen3:8b
echo === Automated tests ===
.venv\Scripts\python -m pytest -q
echo.
echo === DVP Copilot demo app: http://localhost:8600 (opens in your browser) ===
set "DVP_APP_OUT=%HERE%results"
.venv\Scripts\python -m dvp_copilot.web
endlocal
