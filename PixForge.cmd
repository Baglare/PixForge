@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "QT_PLUGIN_PATH="
set "QT_QPA_PLATFORM_PLUGIN_PATH="
set "PIP_REQUIRE_VIRTUALENV=1"
set "PY=.venv\Scripts\python.exe"
set "PYW=.venv\Scripts\pythonw.exe"
if not exist "%PY%" (
  if exist ".venv" goto damaged
  if /i "%~1"=="--check" exit /b 1
  py -3.14 -m venv .venv || goto error
)
if not exist "%PYW%" goto damaged
if /i "%~1"=="--check" goto check
"%PY%" preflight.py 2>nul
if errorlevel 1 (
  "%PY%" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt || goto error
  "%PY%" preflight.py || goto error
)
if /i "%~1"=="--setup" goto check
start "" "%PYW%" -m pixforge %*
if errorlevel 1 goto error
exit /b 0
:check
"%PY%" preflight.py --verbose
exit /b %errorlevel%
:damaged
echo .venv eksik. Mevcut klasor silinmedi. Python 3.14 x64 kurulumunu kontrol edin.
goto failed
:error
echo PixForge baslatilamadi. Python 3.14 x64, Visual C++ x64 ve ilk kurulum icin internet gerekir.
:failed
if /i not "%~1"=="--setup" if /i not "%~1"=="--check" pause
exit /b 1
