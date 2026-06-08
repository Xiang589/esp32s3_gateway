@echo off
setlocal EnableDelayedExpansion

cd /d "%~dp0"

set "NO_PAUSE="
:parse_args
if "%~1"=="" goto after_parse_args
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"
shift
goto parse_args
:after_parse_args
set "PF86=%ProgramFiles(x86)%"

echo === ESP32 Gateway MQTT setup check ===
echo Repository: %CD%
echo.

echo === Local IPv4 addresses for ESP32 broker host ===
powershell -NoProfile -ExecutionPolicy Bypass -Command "[System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object { $_.OperationalStatus -eq 'Up' } | ForEach-Object { $name = $_.Name; $_.GetIPProperties().UnicastAddresses | Where-Object { $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and $_.Address.IPAddressToString -notlike '127.*' -and $_.Address.IPAddressToString -notlike '169.254.*' } | ForEach-Object { '{0,-28} {1}' -f $name, $_.Address.IPAddressToString } }"
echo.
echo Address guidance:
echo   Motor Studio broker host: 127.0.0.1
echo   ESP32 broker host: use one of the LAN IPv4 addresses above
echo   Broker port for both: 1883
echo.

echo === Mosquitto executable lookup ===
set "FOUND_MOSQUITTO="
if exist "tools\mosquitto\mosquitto.exe" (
    echo Found: tools\mosquitto\mosquitto.exe
    set "FOUND_MOSQUITTO=1"
)
if exist "tools\mosquitto\mosquitto.cmd" (
    echo Found: tools\mosquitto\mosquitto.cmd
    set "FOUND_MOSQUITTO=1"
)
if exist "tools\mosquitto\mosquitto.bat" (
    echo Found: tools\mosquitto\mosquitto.bat
    set "FOUND_MOSQUITTO=1"
)
if exist "third_party\mosquitto\mosquitto.exe" (
    echo Found: third_party\mosquitto\mosquitto.exe
    set "FOUND_MOSQUITTO=1"
)
if exist "%ProgramFiles%\mosquitto\mosquitto.exe" (
    echo Found: "%ProgramFiles%\mosquitto\mosquitto.exe"
    set "FOUND_MOSQUITTO=1"
)
if not "%PF86%"=="" (
    if exist "%PF86%\mosquitto\mosquitto.exe" (
        echo Found: "%PF86%\mosquitto\mosquitto.exe"
        set "FOUND_MOSQUITTO=1"
    )
)
where mosquitto >nul 2>nul
if not errorlevel 1 (
    for /f "usebackq delims=" %%M in (`where mosquitto`) do echo Found on PATH: %%M
    set "FOUND_MOSQUITTO=1"
)
if "%FOUND_MOSQUITTO%"=="" (
    echo Mosquitto was not found.
    echo   Download: https://mosquitto.org/download/
    echo   Accepted locations:
    echo     tools\mosquitto\mosquitto.exe
    echo     tools\mosquitto\mosquitto.cmd
    echo     tools\mosquitto\mosquitto.bat
    echo     third_party\mosquitto\mosquitto.exe
    echo     %ProgramFiles%\mosquitto\mosquitto.exe
    if not "!PF86!"=="" echo     !PF86!\mosquitto\mosquitto.exe
    echo   Or add mosquitto.exe to PATH.
)
echo.

echo === TCP 1883 local port check ===
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-NetConnection -ComputerName 127.0.0.1 -Port 1883 -InformationLevel Quiet) { '127.0.0.1:1883 is reachable' } else { '127.0.0.1:1883 is not reachable yet' }"
echo.

echo === Windows Firewall rule check ===
netsh advfirewall firewall show rule name="ESP32 Gateway MQTT 1883" >nul 2>nul
if errorlevel 1 (
    echo Firewall rule not found: ESP32 Gateway MQTT 1883
    echo To allow ESP32 LAN clients, run as Administrator:
    echo   netsh advfirewall firewall add rule name="ESP32 Gateway MQTT 1883" dir=in action=allow protocol=TCP localport=1883
) else (
    echo Firewall rule exists: ESP32 Gateway MQTT 1883
)
echo.

echo === Motor Studio launcher smoke test ===
call MotorStudio-Debug.cmd --smoke-test --no-pause
if errorlevel 1 (
    echo Motor Studio launcher smoke test failed.
    goto fail
)
echo Motor Studio launcher smoke test passed.
echo.

if not exist ".venv\Scripts\python.exe" (
    echo .venv was not created; cannot run MQTT loopback check.
    goto fail
)

echo === Serial ports for ESP32 flash/monitor ===
".venv\Scripts\python.exe" -m serial.tools.list_ports -v
echo Port hints:
echo   Espressif native USB often shows VID:PID=303A:xxxx.
echo   CH340 USB serial often shows VID:PID=1A86:7523.
echo.

echo === MQTT loopback check ===
".venv\Scripts\python.exe" tools\motor_studio\mqtt_loopback_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001
if errorlevel 1 (
    echo.
    echo MQTT loopback did not pass. If Mosquitto is not installed yet, install it first and run this check again.
    goto fail
)

echo.
echo MQTT setup check passed.
if "%NO_PAUSE%"=="" pause
exit /b 0

:fail
echo.
echo MQTT setup check finished with issues.
if "%NO_PAUSE%"=="" pause
exit /b 1
