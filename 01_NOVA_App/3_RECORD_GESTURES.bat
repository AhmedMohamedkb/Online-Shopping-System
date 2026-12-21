@echo off
rem Records the DollarPy gesture dataset with your own hand (Lab 5), then trains and tests it.
rem Close NOVA first: only one program can use the camera.
rem   3_RECORD_GESTURES.bat              record videos (hold an open palm to record, 1-5 gesture, U undo, Q quit), then test
rem   3_RECORD_GESTURES.bat --evaluate   only train and test what is already recorded
rem go to the folder of this file
cd /d "%~dp0"
rem use NOVA's own Python
set "PY=%~dp001_Application\05_python-env\python.exe"
rem or the Python on this computer
if not exist "%PY%" set "PY=python"
rem start the recording
"%PY%" -u 01_Application\03_tools\record_dataset.py %*
rem keep this window open
pause
