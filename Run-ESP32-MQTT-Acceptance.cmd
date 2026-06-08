@echo off
setlocal EnableDelayedExpansion

cd /d "%~dp0"

set "NO_PAUSE="
set "HAS_ARGS="
set "USER_ARGS="
set "DEFAULT_ARGS=--host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --wait-offline --log-file build\mqtt-hardware-acceptance.log --summary-json build\mqtt-hardware-acceptance.json"
set "RUN_ARGS="
set "SHOW_HELP="

:parse_args
if "%~1"=="" goto after_parse_args
if /I "%~1"=="--no-pause" (
    set "NO_PAUSE=1"
) else (
    if /I "%~1"=="--help" set "SHOW_HELP=1"
    if /I "%~1"=="-h" set "SHOW_HELP=1"
    set HAS_ARGS=1
    set USER_ARGS=!USER_ARGS! "%~1"
)
shift
goto parse_args

:after_parse_args
echo === ESP32 Gateway MQTT hardware acceptance ===
echo Repository: %CD%
echo.

echo Ensuring Motor Studio dependencies ...
call MotorStudio-Debug.cmd --smoke-test --no-pause
if errorlevel 1 (
    echo.
    echo Motor Studio dependency setup failed.
    goto fail
)

if not exist ".venv\Scripts\python.exe" (
    echo.
    echo .venv\Scripts\python.exe was not found after setup.
    goto fail
)

set "RUN_ARGS=!DEFAULT_ARGS! !USER_ARGS!"

echo.
echo Running hardware MQTT acceptance:
echo   .venv\Scripts\python.exe tools\motor_studio\mqtt_hardware_check.py !RUN_ARGS!
echo.
".venv\Scripts\python.exe" tools\motor_studio\mqtt_hardware_check.py !RUN_ARGS!
if errorlevel 1 goto fail

if "%SHOW_HELP%"=="1" exit /b 0

echo.
echo ESP32 MQTT hardware acceptance passed.
if "%NO_PAUSE%"=="" pause
exit /b 0

:fail
echo.
echo ESP32 MQTT hardware acceptance failed or is incomplete.
echo Check that:
echo   - Mosquitto is installed or available under tools\mosquitto / third_party\mosquitto
echo   - TCP 1883 is allowed through Windows Firewall
echo   - ESP32 was flashed with the PC LAN IP as broker host
echo   - ESP32 is powered on and connected to the same LAN
if "%NO_PAUSE%"=="" pause
exit /b 1
