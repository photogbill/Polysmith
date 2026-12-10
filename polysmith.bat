@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - the window
rem Starts Polysmith's service and opens its window in the browser (this computer only, 127.0.0.1).
rem If the service is already running, it only opens the window again. Close this window to stop the service.
if not defined PYX (echo Run install.bat first. & pause & exit /b 1)
%PYX% -m polysmith window %*
if errorlevel 1 pause
