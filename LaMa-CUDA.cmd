@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "%PIXFORGE_CUDA_PYTHON%" (
  echo PIXFORGE_CUDA_PYTHON eksik. Python 3.13, PyTorch CUDA ve onnxruntime-gpu gerekir.
  exit /b 1
)
if not defined PIXFORGE_CUDA_ORT if exist "%~dp0.local\lab04\ort\onnxruntime\__init__.py" set "PIXFORGE_CUDA_ORT=%~dp0.local\lab04\ort"
call "%~dp0PixForge.cmd" %*
exit /b %errorlevel%
