@echo off
setlocal
cd /d "%~dp0"
set "VENV=%cd%\.venv\Scripts"
set "PY=%VENV%\python.exe"
set "PYW=%VENV%\pythonw.exe"
set "NOTES=%VENV%\Notes.exe"

if /I "%~1"=="console" (
  if exist "%PY%" (
    "%PY%" -u main_overlay.py %2 %3 %4 %5 %6 %7 %8 %9
    exit /b %ERRORLEVEL%
  )
) else (
  if exist "%PYW%" if not exist "%NOTES%" copy /Y "%PYW%" "%NOTES%" >nul
  if exist "%NOTES%" (
    start "" /D "%cd%" "%NOTES%" main_overlay.py %*
    exit /b 0
  )
  if exist "%PYW%" (
    start "" /D "%cd%" "%PYW%" main_overlay.py %*
    exit /b 0
  )
)

if exist "%PY%" (
  "%PY%" -u main_overlay.py %*
  exit /b %ERRORLEVEL%
)

set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY%" (
  "%PY%" main_overlay.py %*
  exit /b %ERRORLEVEL%
)
echo ERROR: Python 3.12 not found at:
echo   %PY%
echo Install Python 3.12 from https://www.python.org/downloads/ ^(check "Add to PATH"^)
echo Or create .venv and retry. Use "run.bat console" to keep a terminal.
exit /b 1
