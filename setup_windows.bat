@echo off
cd /d "%~dp0"
where g++ >nul 2>nul || (echo g++ not found. Install MinGW-w64 first. & pause & exit /b 1)
py -3 -m venv .studio-venv || goto fail
.studio-venv\Scripts\python -m pip install -r requirements-studio.txt -r requirements-studio-ml.txt || goto fail
.studio-venv\Scripts\python -c "from studio.engine import build_engine; print(build_engine())" || goto fail
echo Setup done. Double-click run_studio.bat
pause
exit /b 0
:fail
echo Setup failed. & pause & exit /b 1
