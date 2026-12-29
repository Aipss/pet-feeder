@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PY=python"
where py >nul 2>&1 && set "PY=py -3"
%PY% -B -c "import sys,csv,zlib,json,struct;sys.exit(sys.version_info[:2] < (3,9))"
if errorlevel 1 (
 echo 需要 Python 3.9 或更新版本，无需安装串口库。
 popd
 pause
 exit /b 1
)
if "%~1"=="" (
 %PY% -B analysis.py verify
) else (
 %PY% -B analysis.py analyze "%~f1" "%~dp1VIS03-%RANDOM%"
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo 离线处理失败，请核对输入文件和输出权限。
popd
pause
exit /b %RC%
