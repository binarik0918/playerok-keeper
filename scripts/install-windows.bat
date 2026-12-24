@echo off
cd /d "%~dp0.."
echo == Playerok Keeper: Windows setup ==
where python >nul 2>nul
if errorlevel 1 (
    echo Python not found. Install it from https://www.python.org/downloads/
    echo and enable "Add python.exe to PATH".
    pause
    exit /b 1
)
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installation failed.
    pause
    exit /b 1
)
echo.
echo Done! Now run scripts\start-windows.bat
pause
