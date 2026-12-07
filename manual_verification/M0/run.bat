@echo off
rem M0 manual check: run from this folder (in PowerShell: .\run.bat).
rem Outputs go to this folder's results\ subfolder.
setlocal
set "HERE=%~dp0"
cd /d "%HERE%..\.."
if not defined CCX_PATH set "CCX_PATH=C:\Users\alfre\Downloads\PrePoMax\PrePoMax v3.0.0\Solver\ccx_dynamic.exe"
echo === Automated cantilever tests ===
.venv\Scripts\python -m pytest tests\test_cantilever.py -v
echo.
echo === Cantilever through the pipeline ===
.venv\Scripts\python -m dvp_copilot.cantilever --out "%HERE%results"
endlocal
