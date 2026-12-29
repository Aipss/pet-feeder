@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if defined D02_PYTHON goto selected
if defined IDF_PYTHON_ENV_PATH call :probe "%IDF_PYTHON_ENV_PATH%\Scripts\python.exe"
if defined D02_PYTHON goto selected
for /d %%P in ("%USERPROFILE%\.espressif\python_env\idf5.5*") do if exist "%%~P\Scripts\python.exe" call :probe "%%~P\Scripts\python.exe"
if defined D02_PYTHON goto selected
where python.exe >nul 2>nul && call :probe python.exe
if defined D02_PYTHON goto selected
where py.exe >nul 2>nul && call :probe py.exe
if defined D02_PYTHON goto selected
where python.exe >nul 2>nul
if errorlevel 1 (set "D02_PYTHON=py.exe") else (set "D02_PYTHON=python.exe")
:selected
"%D02_PYTHON%" -B collect.py
if errorlevel 1 (
  echo Check Python 3.9+, tkinter and the interpreter path. See FIELD_GUIDE.md.
  pause
)
popd
exit /b
:probe
if defined D02_PYTHON exit /b
"%~1" -B -c "import sys,tkinter,serial;sys.exit(0 if sys.version_info[:2]>=(3,9) and callable(serial.Serial) else 1)" >nul 2>nul
if not errorlevel 1 set "D02_PYTHON=%~1"
exit /b
