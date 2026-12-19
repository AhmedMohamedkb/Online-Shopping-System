@echo off
rem Records the DollarPy gesture dataset with your own hand (Lab 5), then trains and tests it.
rem Close NOVA first: only one program can use the camera.
rem   3_RECORD_GESTURES.bat              record videos (hold an open palm to record, 1-5 gesture, U undo, Q quit), then test
rem   3_RECORD_GESTURES.bat --evaluate   only train and test what is already recorded
cd /d "%~dp0"
set "PY=%~dp001_Application\05_python-env\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -u 01_Application\03_tools\record_dataset.py %*
pause
