@echo off
rem Calculates the ANOVA from the comparison test (in NOVA: key C) and opens the report.
cd /d "%~dp0"
set "PY=%~dp001_Application\05_python-env\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" 01_Application\03_tools\anova_results.py %*
pause
