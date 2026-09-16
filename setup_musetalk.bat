@echo off
setlocal
cd /d "%~dp0"
REM Keep pip temp/cache on this drive. Overlay .venv must not get these packages.
set "TEMP=%~dp0.pip-tmp"
set "TMP=%TEMP%"
set "PIP_CACHE_DIR=%~dp0.pip-cache"
set "PIP_CONFIG_FILE=%~dp0.venv-musetalk\pip.ini"
if not exist "%TEMP%" mkdir "%TEMP%"
if not exist "%PIP_CACHE_DIR%\wheels" mkdir "%PIP_CACHE_DIR%\wheels"

if not exist "vendor\MuseTalk\musetalk\models\unet.py" (
  git clone --depth 1 https://github.com/TMElyralab/MuseTalk.git "vendor\MuseTalk"
)

if not exist ".venv-musetalk\Scripts\python.exe" (
  if not exist "D:\Python\Python3_11\python.exe" (
    echo ERROR: Python 3.11 not found at D:\Python\Python3_11\python.exe
    exit /b 1
  )
  D:\Python\Python3_11\python.exe -m venv .venv-musetalk
)

if not exist ".venv-musetalk\pip.ini" (
  >".venv-musetalk\pip.ini" echo [global]
  >>".venv-musetalk\pip.ini" echo index-url = https://pypi.org/simple
  >>".venv-musetalk\pip.ini" echo extra-index-url =
)

set "PY=.venv-musetalk\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip
"%PY%" -c "import torch" 1>nul 2>nul
if errorlevel 1 (
  "%PY%" -m pip install torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu121
)
"%PY%" -m pip install -r requirements-musetalk.txt
"%PY%" download_musetalk.py
echo MuseTalk sidecar venv ready
exit /b 0
