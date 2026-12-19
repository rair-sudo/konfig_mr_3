@echo off
rem Both launchers use setlocal and change to the project root first.
if exist "runtime\python.exe" (
    set "PATH=%CD%\runtime;%PATH%"
    exit /b 0
)
rem Skip the Windows Store alias when looking for a local Python install.
for %%P in (python.exe) do set "python_path=%%~$PATH:P"
if defined python_path if /i not "%python_path%"=="%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" exit /b 0
for %%V in (315 314 313 312 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        set "PATH=%LOCALAPPDATA%\Programs\Python\Python%%V;%PATH%"
        exit /b 0
    )
)
