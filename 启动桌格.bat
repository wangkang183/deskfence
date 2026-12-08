@echo off
rem Launch DeskFence (desktop grid organizer) without a console window.
rem Keep this file ASCII-only: cmd.exe misreads UTF-8 Chinese comments.
cd /d "%~dp0"
set "PYW=%LOCALAPPDATA%\Programs\Python\Python315\pythonw.exe"
if not exist "%PYW%" set "PYW=pythonw"
if exist "%~dp0main.pyw" goto run
echo main.pyw not found next to this script.
pause
exit /b 1

:run
start "" "%PYW%" "%~dp0main.pyw"
exit /b 0
