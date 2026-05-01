@echo off
setlocal
REM Use per-user Python 3.12 (py launcher may point at a broken C:\Python312 install)
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if exist "%PY%" (
  "%PY%" main_overlay.py %*
  exit /b %ERRORLEVEL%
)
echo ERROR: Python 3.12 not found at:
echo   %PY%
echo Install Python 3.12 from https://www.python.org/downloads/ ^(check "Add to PATH"^)
exit /b 1
