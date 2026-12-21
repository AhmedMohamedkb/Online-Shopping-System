@echo off
rem Starts NOVA with the phone as the face camera (Face ID, expressions, eye tracking).
rem On the Android phone: install "IP Webcam", tap "Start server" and read the address at the bottom of the screen.
rem Put the phone on a stand next to the screen, at eye level, facing you. Phone and laptop on the same Wi-Fi.
rem go to the folder of this file
cd /d "%~dp0"
rem ask for the phone's address
set /p PHONE=Phone address shown in IP Webcam (for example 192.168.1.5:8080): 
rem start NOVA with this address
call 1_START_NOVA.bat --face-camera %PHONE%
