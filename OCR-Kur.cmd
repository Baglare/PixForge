@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call PixForge.cmd --setup || goto failed
".venv\Scripts\python.exe" -m pip install --only-binary=:all: --disable-pip-version-check --no-deps --target ".local\ocr\engine" tesserocr==2.13.0 || goto failed
".venv\Scripts\python.exe" -c "from pixforge.letters import install_data;install_data()" || goto failed
echo OCR hazir.
exit /b 0
:failed
echo OCR kurulumu tamamlanamadi.
pause
exit /b 1
