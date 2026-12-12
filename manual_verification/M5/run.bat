@echo off
rem M5 manual check: run from this folder (in PowerShell: .\run.bat). Needs Ollama (qwen3:8b). Runs the tests,
rem prints the guardrail before/after numbers, then opens the DVP Copilot page at http://localhost:8501 (Ctrl+C here
rem to stop it). App runs go to this folder's results\ subfolder.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
curl -s -o nul http://127.0.0.1:11434 || (echo Starting Ollama... & start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe" & timeout /t 10 /nobreak >nul)
ollama list | findstr /c:"qwen3:8b" >nul || echo WARNING: qwen3:8b is not installed. Run: ollama pull qwen3:8b
echo === Automated tests ===
.venv\Scripts\python -m pytest -q
echo.
echo === Guardrail results (bench\results\guardrails): file, requests, correct, wrong load cases ===
.venv\Scripts\python -c "import json,glob;[print(f, m['requests'], m['success'], m['wrong_case']) for f in sorted(glob.glob('bench/results/guardrails/**/*.json',recursive=True)) for m in [json.load(open(f,encoding='utf-8'))['metrics']]]"
echo.
echo === Surrogate fit (leave-one-out R2 per clause) ===
.venv\Scripts\dvp-copilot surrogate-r2
echo.
echo === DVP Copilot page: http://localhost:8501 ===
set "DVP_APP_OUT=%HERE%results"
.venv\Scripts\streamlit run app\streamlit_app.py --browser.gatherUsageStats false
endlocal
