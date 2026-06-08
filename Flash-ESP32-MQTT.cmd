@echo off
setlocal

cd /d "%~dp0"

powershell -NoProfile -ExecutionPolicy Bypass -File "tools\esp32_mqtt_flash.ps1" %*
exit /b %ERRORLEVEL%
