@echo off
cd /d "%~dp0"
python infra\sira.py --defensa
if errorlevel 1 pause
