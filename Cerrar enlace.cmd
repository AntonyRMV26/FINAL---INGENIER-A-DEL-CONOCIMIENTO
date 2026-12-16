@echo off
cd /d "%~dp0"
python infra\sira.py --cerrar-enlace
if errorlevel 1 pause
