@echo off
rem M7 manual check: run from this folder (in PowerShell: .\run.bat). Runs the automated tests, then opens the demo app
rem at http://localhost:8600 in your browser (Ctrl+C here to stop it). Claude mode needs Claude Code, logged in once.
rem For another model, before run.bat:  $env:DVP_CLAUDE_MODEL = "opus"
rem Decks, .bdf and .hwascii files go to this folder's results\ subfolder.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
echo === Claude Code login ===
call claude auth status || echo WARNING: Claude Code is missing or not logged in. Run: claude   then type /login
echo === Automated tests ===
.venv\Scripts\python -m pytest -q
echo.
echo === DVP Copilot demo app: http://localhost:8600 (opens in your browser) ===
set "DVP_APP_OUT=%HERE%results"
.venv\Scripts\python -m dvp_copilot.web
endlocal
