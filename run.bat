@echo off
setlocal
set "errorlevel="
pushd "%~dp0" || exit /b 1
call scripts\python-path.bat
python -X utf8 -m src.demo
set "code=%errorlevel%"
popd
exit /b %code%
