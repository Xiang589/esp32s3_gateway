@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Please run install.bat first.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 (
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m PyInstaller --onefile --windowed --name ESP32S3_BLE_Debugger ble_debugger_gui.py
if errorlevel 1 (
    pause
    exit /b 1
)

echo.
echo EXE: dist\ESP32S3_BLE_Debugger.exe
pause
