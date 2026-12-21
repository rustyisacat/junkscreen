@echo off
if not exist "%~dp0python.txt" echo Run windows\install.ps1 first. & pause & exit /b 1
set /p PY=<"%~dp0python.txt"
"%PY%" "%~dp0..\junkscreen" %*
pause
