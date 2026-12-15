@echo off
cd /d "%~dp0"
python infra\sira.py
if errorlevel 1 pause
