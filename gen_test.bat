@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - one generation test job (from the connector alone)
rem One TRELLIS.2 job at the proven 1024 preset: the picture named in local\test_things.json ("picture") to a model,
rem sent only when the card lock is free and the art ComfyUI's queue is empty (otherwise it refuses and says why).
rem Then the model is finished up to the gate (mend, tidy, measure, levels, collision, the gate) and looked at in clay.
rem Needs the art ComfyUI already running (Polysmith never starts it). About five to ten minutes.
rem   The whole run: logs\runs\<stamp>_gen_test_<n>\
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
local\venv_mcp\Scripts\python.exe -m polysmith.connector.gen_test
echo.
echo Say it has run: the assistant reads the run's folder and the gate's stills itself.
pause
