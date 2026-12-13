@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call "%~dp0PixForge.cmd" --setup
set "status=%errorlevel%"
if "%status%"=="0" echo PixForge hazir. PixForge.cmd ile acabilirsiniz.
if not "%~1"=="--quiet" pause
exit /b %status%
