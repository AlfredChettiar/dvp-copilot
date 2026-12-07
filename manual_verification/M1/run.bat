@echo off
rem M1 manual check: run from this folder (double-click, or .\run.bat in PowerShell).
rem Outputs go to this folder's results\ subfolder, one folder per run.
setlocal
set "HERE=%~dp0"
set "OUT=%HERE%results"
cd /d "%HERE%..\.."
if not defined CCX_PATH set "CCX_PATH=C:\Users\alfre\Downloads\PrePoMax\PrePoMax v3.0.0\Solver\ccx_dynamic.exe"
echo === Full automated test suite ===
.venv\Scripts\python -m pytest -q
for %%C in (DVP-FR-01 DVP-FR-02 DVP-FR-03 DVP-FR-05 DVP-FR-06) do (
  echo.
  echo === %%C ===
  .venv\Scripts\python -m dvp_copilot.run_clause %%C --out "%OUT%"
)
echo.
echo === DVP-FR-04 without the luggage mass: should ask ===
.venv\Scripts\python -m dvp_copilot.run_clause DVP-FR-04 --out "%OUT%"
echo.
echo === DVP-FR-04 with 10 kg rated luggage ===
.venv\Scripts\python -m dvp_copilot.run_clause DVP-FR-04 --param rated_luggage_mass=10 --out "%OUT%"
echo.
echo === DVP-FR-05 with a 3.2 mm top tube: should pass ===
.venv\Scripts\python -m dvp_copilot.run_clause DVP-FR-05 --gauge top=38x3.2 --out "%OUT%"
echo.
echo === Cantilever ===
.venv\Scripts\python -m dvp_copilot.cantilever --out "%OUT%"
rem Keep the window open when started by double-click from Explorer
echo %%cmdcmdline%% | find /i "%%~nx0" >nul && pause
endlocal
