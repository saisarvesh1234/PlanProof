@echo off
setlocal
set "PYTHONDONTWRITEBYTECODE=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "OMP_NUM_THREADS=1"
set "OPENBLAS_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys; sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,13)))" >nul 2>&1
if errorlevel 1 (
    py -3.13 -m venv .venv || py -3.12 -m venv .venv || py -3.11 -m venv .venv || python -m venv .venv || exit /b 1
)
"%PY%" launch.py %*
exit /b %errorlevel%
