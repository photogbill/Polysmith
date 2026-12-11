@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - clean colour and repaint (from the connector alone)
rem O15 and O16 on the real art ComfyUI, Blender and engine: the forge chair named in local\test_things.json is taken in
rem twice; one gets its painted-in light taken out (mesh.delight), the other is repainted from local\test_things.json's
rem "repaint_picture" (mesh.repaint); both then go through the gate. Twelve small picture-edit jobs (FLUX.2 klein 4B),
rem one at a time, each sent only when the card lock and the queue are free - otherwise it stops and says why.
rem colour_test.bat delight  or  colour_test.bat repaint  runs that one alone.
rem Needs the art ComfyUI already running. About ten to twenty minutes. The run: logs\runs\<stamp>_colour_test_<n>\
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
local\venv_mcp\Scripts\python.exe -m polysmith.connector.colour_test %*
echo.
echo Say it has run: the assistant reads the run's folder, the edited views and the gate's stills itself.
pause
