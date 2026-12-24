@echo off
chcp 65001 >nul
title Playerok Keeper
cd /d "%~dp0.."
python main.py
pause
