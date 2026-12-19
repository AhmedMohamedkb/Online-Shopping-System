@echo off
rem Learns the color of your control object (for example a green stick) and tests it. Close NOVA first.
rem Run it again when the light in the room changes a lot.
cd /d "%~dp0"
set "PY=%~dp001_Application\05_python-env\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -u 01_Application\03_tools\test_control_object.py %*
pause
