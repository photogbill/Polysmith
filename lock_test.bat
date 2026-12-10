@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
rem The card lock tested against the other program that shares the card (its lock file is set in local\settings.json).
rem Run it while that program's queue is running: Polysmith waits its turn, takes the card for ten seconds, gives it
rem back, and watches the other program take it again. Nothing else is touched.
if defined PYX goto run
call tools\find_python.bat
if errorlevel 1 ( echo Python 3.10 or later is needed; run install.bat first. & pause & exit /b 1 )
set "PYX=%PYSYS%"
:run
%PYX% -m polysmith lock-test %*
pause
