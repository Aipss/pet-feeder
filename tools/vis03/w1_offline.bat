@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PY=python"
where py >nul 2>&1 && set "PY=py -3"
%PY% -B -c "import sys,zipfile,hashlib;sys.exit(sys.version_info[:2] < (3,9))"
if errorlevel 1 (
 echo 需要 Python 3.9 或更新版本。
 popd
 pause
 exit /b 1
)
if "%~1"=="" (
 %PY% -B analyze_w1.py "SYNTHETIC.zip" --installed -o "SYNTHETIC-%RANDOM%"
) else (
 %PY% -B analyze_w1.py "%~f1"
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo 离线分析失败，请检查摘要、输入及输出目录。
popd
pause
exit /b %RC%
