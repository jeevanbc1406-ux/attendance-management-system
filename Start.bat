@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
)
if not exist ".venv\Scripts\python.exe" goto problem
set "PY=.venv\Scripts\python.exe"
if not exist ".venv\bit-ready" (
    "%PY%" -m pip install -r requirements.txt || goto problem
    echo ready > ".venv\bit-ready"
)
"%PY%" launch.py || goto problem
exit /b
:problem
echo Startup failed. Check the message above and the README. Python 3.11 or newer is required.
pause
exit /b 1
