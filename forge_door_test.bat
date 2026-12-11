@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - RPG_Forge asks Polysmith to finish a model
rem Phase 5's last "Done when": RPG_Forge asks Polysmith to finish a model it made, through the forge's hand-off door.
rem   forge_door_test.bat        1. the forge hands out the 3D try named in local\test_things.json (forge_try)
rem                              2. Polysmith takes it in and finishes it up to the gate (a few minutes)
rem                              then say it has run: the assistant looks at the gate's stills and gives its verdict
rem   forge_door_test.bat in     3. Polysmith hands the passed model back into the door's done folder
rem                              4. the forge files it as a new try beside its parent, in Art -> Review & approve
rem It records Polysmith in the forge's tool register once ("Polysmith 0.5": GPL-3.0-or-later, what it makes is yours).
rem Nothing is sent to a ComfyUI. Everything is logged under logs\runs\ (and the forge's own logs).
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
for /f "usebackq delims=" %%A in (`local\venv\Scripts\python.exe -c "import json;d=json.load(open('local/test_things.json',encoding='utf-8'));print(d['forge_root'])"`) do set "FORGE=%%A"
for /f "usebackq delims=" %%A in (`local\venv\Scripts\python.exe -c "import json;d=json.load(open('local/test_things.json',encoding='utf-8'));print(d['forge_game'])"`) do set "GAME=%%A"
for /f "usebackq delims=" %%A in (`local\venv\Scripts\python.exe -c "import json;d=json.load(open('local/test_things.json',encoding='utf-8'));print(d['forge_try'])"`) do set "TRY=%%A"
if not exist "%FORGE%\venv\Scripts\python.exe" (echo The forge's environment was not found at %FORGE%\venv. & pause & exit /b 1)
set "DOOR=%FORGE%\out\handoff\thing_door_test"
if /i "%~1"=="in" goto back

echo == 1. The forge hands out %TRY% ==
pushd "%FORGE%"
venv\Scripts\python.exe -m forge handoff tool list | findstr /c:"Polysmith 0.5" >nul || venv\Scripts\python.exe -m forge handoff tool add "Polysmith" "0.5" yes "" "Polysmith's LICENSE: GPL-3.0-or-later; what it makes belongs to whoever makes it"
venv\Scripts\python.exe -m forge handoff out-models %GAME% %TRY% --to out/handoff/thing_door_test/in
popd
echo.
echo == 2. Polysmith finishes it up to the gate ==
local\venv\Scripts\python.exe -m polysmith.forge_door "%DOOR%"
echo.
echo Say it has run: the assistant looks at the gate, then you run:  forge_door_test.bat in
pause
exit /b 0

:back
echo == 3. Polysmith hands the passed model back ==
local\venv\Scripts\python.exe -m polysmith.forge_door "%DOOR%"
echo.
echo == 4. The forge files it as a new try ==
pushd "%FORGE%"
venv\Scripts\python.exe -m forge handoff in "%DOOR%" --tool "Polysmith 0.5"
popd
echo.
echo Say it has run.
pause
