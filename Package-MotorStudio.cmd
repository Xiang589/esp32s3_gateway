@echo off
setlocal

cd /d "%~dp0"

set "NO_PAUSE="
:parse_args
if "%~1"=="" goto after_parse_args
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"
shift
goto parse_args
:after_parse_args

set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py -3"
)

if "%PYTHON_CMD%"=="" (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(sys.version_info[0] < 3)" >nul 2>nul
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

if "%PYTHON_CMD%"=="" (
    echo Python 3 was not found. Install Python 3 and try again.
    if "%NO_PAUSE%"=="" pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating .venv ...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto :fail
)

echo Installing Motor Studio dependencies ...
".venv\Scripts\python.exe" -m pip install -r tools\motor_studio\requirements.txt
if errorlevel 1 goto :fail

echo Installing PyInstaller ...
".venv\Scripts\python.exe" -m pip install pyinstaller
if errorlevel 1 goto :fail

echo Building dist\MotorStudio\MotorStudio.exe ...
".venv\Scripts\python.exe" -m PyInstaller ^
    --noconfirm ^
    --noconsole ^
    --name MotorStudio ^
    --distpath dist ^
    --workpath build\pyinstaller-work ^
    --specpath build\pyinstaller-spec ^
    tools\motor_studio\run.py
if errorlevel 1 goto :fail

echo Copying runtime assets ...
".venv\Scripts\python.exe" tools\motor_studio\package_assets.py
if errorlevel 1 goto :fail

echo Running packaged smoke test ...
set "QT_QPA_PLATFORM=offscreen"
set "APPDATA=%CD%\build\appdata-package-smoke"
"dist\MotorStudio\MotorStudio.exe" --smoke-test
if errorlevel 1 goto :fail

echo.
echo Motor Studio package is ready:
echo %CD%\dist\MotorStudio\MotorStudio.exe
echo.
if "%NO_PAUSE%"=="" pause
exit /b 0

:fail
echo.
echo Packaging failed. Review the console output above.
echo.
if "%NO_PAUSE%"=="" pause
exit /b 1
