@echo off
rem Teaches NOVA your own products with short videos, then tests them.
rem It uses the phone through Iriun if it sends a picture (open Iriun on the phone and the PC), else the laptop camera.
rem With the laptop camera, close NOVA first: only one program can use a camera.
rem   4_TEACH_PRODUCTS.bat              record (SPACE record, N skip, U undo, Q quit), then test
rem   4_TEACH_PRODUCTS.bat --evaluate   only test what is already recorded
rem go to the folder of this file
cd /d "%~dp0"
rem use NOVA's own Python
set "PY=%~dp001_Application\05_python-env\python.exe"
rem or the Python on this computer
if not exist "%PY%" set "PY=python"
rem start the recording
"%PY%" -u 01_Application\03_tools\teach_products.py %*
rem keep this window open
pause
