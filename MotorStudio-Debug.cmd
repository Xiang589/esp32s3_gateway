@echo off
setlocal

cd /d "%~dp0"

set "MODE=--console"
set "APP_ARGS="
set "NO_PAUSE="
:parse_args
if "%~1"=="" goto after_parse_args
if /I "%~1"=="--hidden" (
    set "MODE=--hidden"
) else if /I "%~1"=="--no-pause" (
    set "NO_PAUSE=1"
) else (
    set APP_ARGS=%APP_ARGS% "%~1"
)
shift
goto parse_args
:after_parse_args
set "LOG=tools\motor_studio\motor_studio_launcher.log"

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
    echo [%DATE% %TIME%] Python 3 was not found. Install Python 3 and try again.>>"%LOG%"
    if "%MODE%"=="--hidden" exit /b 1
    echo Python 3 was not found. Install Python 3 and try again.
    echo.
    if "%NO_PAUSE%"=="" pause
    exit /b 1
)

%PYTHON_CMD% "tools\motor_studio\launch.py" %MODE% %APP_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"

if not "%MODE%"=="--hidden" (
    if not "%EXIT_CODE%"=="0" (
        echo.
        echo Motor Studio failed to start. See %LOG%
        echo.
        if "%NO_PAUSE%"=="" pause
    )
)

exit /b %EXIT_CODE%
