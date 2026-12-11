@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - Phase 5 test (the object lane, from the connector alone)
rem Phase 5's test on this computer's real Blender and game engine, through the connector exactly as an assistant
rem uses it: a chair, a vehicle and a building piece RPG_Forge made are taken in (read only on the forge's side) and
rem finished up to the gate (mend, tidy, measure, levels of detail, collision, the gate with every level and the
rem collision drawn); then the chair at the hero finish (retopology, new UVs, bake) up to its gate.
rem Nothing is sent to a ComfyUI. Assets are named thing_... in work\. About ten to twenty minutes.
rem   things_test.bat piece hero    runs only those (chair, vehicle, piece, hero) and skips the quick tests.
rem   Needs: install.bat and mcp_setup.bat run once; local\test_things.json naming the three models.
rem   The whole run, with every picture the connector returned: logs\runs\<stamp>_things_test_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
if not exist local\test_things.json (
  echo local\test_things.json is missing. Write it as:
  echo   {"chair": "D:\\path\\chair.glb", "vehicle": "D:\\path\\vehicle.glb", "piece": "D:\\path\\piece.glb"}
  pause & exit /b 1
)
if not "%~1"=="" goto lane
echo == The quick tests (numpy only) ==
local\venv\Scripts\python.exe tests\test_phase5.py
echo.
:lane
echo == The object lane through the connector, on the real Blender and engine ==
local\venv_mcp\Scripts\python.exe -m polysmith.connector.things_test %*
echo.
echo Say it has run: the assistant reads the run's folder (logs\runs\...things_test...) and the gate's stills itself.
pause
