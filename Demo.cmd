@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0runtime\pythonw.exe" (
  start "" "%~dp0runtime\pythonw.exe" -B -I -X utf8 -m family_ai --tray --demo
  exit /b
)
where python.exe >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.11+ or use the Windows x64 portable release.
  pause
  exit /b 1
)
python.exe -B -X utf8 -m family_ai --demo
if errorlevel 1 pause
