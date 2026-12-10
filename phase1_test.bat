@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - Phase 1 test (from the connector alone)
rem Phase 1's test, on this computer's real Blender and game engine, through the connector exactly as an assistant
rem uses it: a real model taken in, tidied, measured, looked at in clay and wire, sent through the gate, marked on one
rem view and looked at from another, then rolled back a stage. A few minutes. It makes one test-only asset in work\.
rem   Needs: install.bat and mcp_setup.bat run once; local\test_model.json naming a model on this computer.
rem   The whole run, with every picture the connector returned: logs\runs\<stamp>_phase1_test_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
if not exist local\test_model.json (
  echo local\test_model.json is missing. Write it as:
  echo   {"file": "D:\\path\\to\\a\\model.glb", "height_m": 0.65}
  pause & exit /b 1
)
local\venv_mcp\Scripts\python.exe -m polysmith.connector.phase1_test
echo.
echo Send back the folder named above (logs\runs\...phase1_test...), or just say it has run.
pause
