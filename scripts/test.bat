@echo off
setlocal
pushd "%~dp0.." || exit /b 1
python -X utf8 -m unittest discover -s tests -v
set "code=%errorlevel%"
popd
exit /b %code%
