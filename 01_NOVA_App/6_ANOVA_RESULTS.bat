@echo off
rem Calculates the ANOVA from the comparison test (in NOVA: key C) and opens the report.
rem go to the folder of this file
cd /d "%~dp0"
rem use NOVA's own Python
set "PY=%~dp001_Application\05_python-env\python.exe"
rem or the Python on this computer
if not exist "%PY%" set "PY=python"
rem make the report
"%PY%" 01_Application\03_tools\anova_results.py %*
rem keep this window open
pause
