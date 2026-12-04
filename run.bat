@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
python -X utf8 -m src.assembler examples\spec.csv output\spec.bin --test
set "result=%errorlevel%"
popd
exit /b %result%
