@echo off
setlocal
cd /d "%~dp0"

echo Local PO Invoice Checker is starting...
echo This app runs locally only.
echo Do not close this window while using the app.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup_and_run_windows.ps1"
set EXIT_CODE=%ERRORLEVEL%

if not "%EXIT_CODE%"=="0" (
  echo.
  echo Startup failed. Review the messages above or logs\setup.log.
  pause
)

exit /b %EXIT_CODE%
