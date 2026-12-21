@echo off
rem Opens the NOVA AR viewer (Unity + Vuforia, Labs 9-10) in the Unity editor. Press Play there.
rem where Unity is
set "UNITY=C:\Program Files\Unity\Hub\Editor\6000.5.2f1\Editor\Unity.exe"
rem it is missing: say what to do
if not exist "%UNITY%" (
    echo Unity 6000.5.2f1 was not found. Open Unity Hub, click Add, and choose
    echo %~dp0
    pause
    exit /b
)
rem open the project in Unity
start "" "%UNITY%" -projectPath "%~dp0."
