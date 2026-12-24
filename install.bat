@echo off
chcp 65001 >nul
title Playerok Keeper - установка
cd /d "%~dp0"
echo == Playerok Keeper: установка зависимостей ==
where python >nul 2>nul
if errorlevel 1 (
    echo Python не найден. Скачайте его с https://www.python.org/downloads/
    echo и при установке включите "Add python.exe to PATH".
    pause
    exit /b 1
)
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Установка не удалась.
    pause
    exit /b 1
)
echo.
echo Готово! Теперь запустите start.bat
pause
