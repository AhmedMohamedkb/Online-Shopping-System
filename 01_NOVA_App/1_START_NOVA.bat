@echo off
rem Starts NOVA: the hub, the gesture service and the Bluetooth service, then opens the store
rem at http://localhost:8000. Close this window (or press Ctrl+C) to stop everything.
rem Options:  1_START_NOVA.bat --preview   (camera window with the skeleton)
rem           1_START_NOVA.bat --camera 1  (use another camera)
rem           1_START_NOVA.bat --face-camera 192.168.1.5:8080  (the phone's IP Webcam for the face; see 2_START_NOVA_PHONE.bat)
rem go to the folder of this file
cd /d "%~dp0"
rem use NOVA's own Python
set "PY=%~dp001_Application\05_python-env\python.exe"
rem it is missing: use the Python on this computer
if not exist "%PY%" (
    echo 05_python-env was not found, using the Python on this computer.
    set "PY=python"
)
rem start everything
"%PY%" -u 01_Application\02_services\run.py %*
rem keep this window open
pause
