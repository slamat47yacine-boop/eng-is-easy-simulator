@echo off
cd /d "%~dp0"
if not exist .studio-venv\Scripts\pythonw.exe (echo Run setup_windows.bat first. & pause & exit /b 1)
start "" .studio-venv\Scripts\pythonw.exe -m studio.app
