@echo off
setlocal
cd /d "%~dp0"
REM C: is often too small for torch wheels. Keep pip temp/cache on this drive.
set "TEMP=%~dp0.pip-tmp"
set "TMP=%TEMP%"
set "PIP_CACHE_DIR=%~dp0.pip-cache"
set "PIP_CONFIG_FILE=%~dp0.venv-dots\pip.ini"
if not exist "%TEMP%" mkdir "%TEMP%"
if not exist "%PIP_CACHE_DIR%\wheels" mkdir "%PIP_CACHE_DIR%\wheels"

if not exist ".venv-dots\Scripts\python.exe" (
  if not exist "D:\Python\Python3_11\python.exe" (
    echo ERROR: Python 3.11 not found at D:\Python\Python3_11\python.exe
    exit /b 1
  )
  D:\Python\Python3_11\python.exe -m venv .venv-dots
)

if not exist ".venv-dots\pip.ini" (
  >".venv-dots\pip.ini" echo [global]
  >>".venv-dots\pip.ini" echo index-url = https://pypi.org/simple
  >>".venv-dots\pip.ini" echo extra-index-url =
)

set "PY=.venv-dots\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip
"%PY%" -c "import torch, torchaudio" 1>nul 2>nul
if errorlevel 1 (
  "%PY%" -m pip install torch==2.8.0+cu126 torchaudio==2.8.0+cu126 --index-url https://download.pytorch.org/whl/cu126
)

set "WHEEL=%PIP_CACHE_DIR%\wheels\pynini-2.1.6.post1-cp311-cp311-win_amd64.whl"
if not exist "%WHEEL%" (
  curl.exe -L --fail --retry 8 --retry-all-errors -C - -o "%WHEEL%" "https://github.com/billwuhao/pynini-windows-wheels/releases/download/v2.1.6.post1/pynini-2.1.6.post1-cp311-cp311-win_amd64.whl"
)
"%PY%" -m pip install "%WHEEL%"
"%PY%" -m pip install WeTextProcessing --no-deps
"%PY%" -m pip install -r requirements-dots.txt
"%PY%" -m pip install "dots.tts==0.3.1" --no-deps
echo dots sidecar venv ready
exit /b 0
