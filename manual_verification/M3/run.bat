@echo off
rem M3 manual check: run from this folder (in PowerShell: .\run.bat). Needs Ollama running with qwen3:8b.
rem Runs the automated tests, then opens the DVP Copilot page at http://localhost:8501 (Ctrl+C here to stop it).
rem Agent traces, decks, .bdf and .hwascii files from the page go to this folder's results\ subfolder.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
echo === Automated tests ===
.venv\Scripts\python -m pytest -q
echo.
echo === DVP Copilot page: http://localhost:8501 ===
set "DVP_APP_OUT=%HERE%results"
.venv\Scripts\streamlit run app\streamlit_app.py --browser.gatherUsageStats false
endlocal
