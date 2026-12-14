@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Eerste keer: omgeving installeren...
  py -3 -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
if not exist config.json copy config.voorbeeld.json config.json >nul
.venv\Scripts\python schoonschip.py %*
pause
