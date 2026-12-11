@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - QRemeshify for quad retopology
rem Downloads the latest QRemeshify release (GPL-3.0-or-later; QuadWild Bi-MDF inside) from its GitHub page, says its
rem size and asks first, checks the licence in its manifest, and installs it into Polysmith's OWN Blender user folder
rem (local\home\blender) - never into your own Blender. mesh.retopo then tries it first, and keeps it when it is the best.
rem The download is kept in local\downloads\. The whole run: logs\runs\<stamp>_addons_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
local\venv\Scripts\python.exe -m polysmith.addons qremeshify
echo.
echo Then run:  things_test.bat hero      (the chair at the hero finish again, now with QRemeshify)
pause
