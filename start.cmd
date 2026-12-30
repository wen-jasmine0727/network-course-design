@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "RUNTIME=python"
if exist "D:\Python\python.exe" set "RUNTIME=D:\Python\python.exe"
"%RUNTIME%" -c "import tkinter,sys; sys.exit(sys.version_info < (3,10))"
if errorlevel 1 (
    echo Python 3.10+ with Tkinter is required.
    pause
    exit /b 1
)
"%RUNTIME%" -m member_B
if errorlevel 1 pause
