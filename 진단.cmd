@echo off
rem MHWilds offline kit - diagnosis (read-only checks, result copied to clipboard)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_kit\kit\diagnose.ps1"
echo.
pause
