@echo off
setlocal
where python.exe >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.11 or newer and add it to PATH.
    pause
    exit /b 1
)
if "%~1"=="" (
    python "%~dp0run.py" demo --open
) else (
    python "%~dp0run.py" %*
)
if errorlevel 1 pause
