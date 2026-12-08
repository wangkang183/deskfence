@echo off
rem Classic launcher: runs the Python source with the system pythonw.
rem Use this if the packaged exe is being sandboxed by security software
rem (tray icon / desktop-icon toggle need Medium integrity).
rem Keep ASCII-only: cmd.exe misreads UTF-8 comments.
cd /d "%~dp0"

set "PYW=%LOCALAPPDATA%\Programs\Python\Python315\pythonw.exe"
if not exist "%PYW%" set "PYW="
if not defined PYW for %%P in (pythonw.exe) do set "PYW=%%~$PATH:P"
if not defined PYW goto nopython

if not exist "%~dp0main.pyw" goto nosrc
start "" "%PYW%" "%~dp0main.pyw"
exit /b 0

:nopython
echo.
echo pythonw.exe not found. Install Python 3.11+ or use the packaged exe.
echo.
pause
exit /b 1

:nosrc
echo.
echo main.pyw not found next to this script.
echo.
pause
exit /b 1
