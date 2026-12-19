@echo off
setlocal
chcp 65001 >nul
call "%~dp0run.bat"
set "code=%errorlevel%"
if not "%code%"=="0" echo Check Python 3.10+ and the project files. 1>&2
pause
exit /b %code%
