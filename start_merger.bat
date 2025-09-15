@echo off
setlocal EnableDelayedExpansion

:: Create a log file
set "LOGFILE=%~dp0merger_error.log"
echo Starting merger application at %date% %time% > "%LOGFILE%"

echo Checking Python installation...
python --version >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo Error: Python is not installed or not in PATH
    echo Please install Python from https://www.python.org/
    echo Error: Python not found >> "%LOGFILE%"
    pause
    exit /b 1
)

echo Checking required packages...
python -c "import tkinter" >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo Error: tkinter module not found
    echo This usually means Python was not installed properly
    echo Please reinstall Python and select "tcl/tk and IDLE" during installation
    echo Error: tkinter not found >> "%LOGFILE%"
    pause
    exit /b 1
)

python -c "import ffmpeg" >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo Installing ffmpeg-python package...
    python -m pip install ffmpeg-python >> "%LOGFILE%" 2>&1
    if errorlevel 1 (
        echo Error: Failed to install ffmpeg-python
        echo Please run: pip install ffmpeg-python
        echo Error: ffmpeg-python installation failed >> "%LOGFILE%"
        pause
        exit /b 1
    )
)

echo Checking ffmpeg installation...
ffmpeg -version >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo Error: ffmpeg is not installed or not in PATH
    echo Please download ffmpeg from https://ffmpeg.org/download.html
    echo and add it to your system PATH
    echo Error: ffmpeg not found >> "%LOGFILE%"
    pause
    exit /b 1
)

echo Starting Audio/Video Merger...
echo Running Python script at %time% >> "%LOGFILE%"
python "%~dp0merger.py" >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo Error occurred while running the application
    echo Please check the error log: %LOGFILE%
    type "%LOGFILE%"
    pause
    exit /b 1
)

endlocal
