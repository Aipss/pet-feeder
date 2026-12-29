@echo off
cd /d "%~dp0"
py -3 -B verify.py
if errorlevel 1 exit /b 1
