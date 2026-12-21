@echo off
rem Learns the color of your control object (for example a green stick) and tests it. Close NOVA first.
rem Run it again when the light in the room changes a lot.
rem go to the folder of this file
cd /d "%~dp0"
rem use NOVA's own Python
set "PY=%~dp001_Application\05_python-env\python.exe"
rem or the Python on this computer
if not exist "%PY%" set "PY=python"
rem start the test
"%PY%" -u 01_Application\03_tools\test_control_object.py %*
rem keep this window open
pause
