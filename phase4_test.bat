@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - Phase 4 test (hands, weights, the whole person, from the connector alone)
rem Phase 4 on this computer's real files, Blender and game engine, through the connector as an assistant uses it:
rem a fresh test-only person asset (person_p4test) from the subject's body named in local\head_subject.json, then
rem recipe.person_principal: hands grafted and posed, the subject's head joined (its head asset), weights, correctives,
rem finger poses layered into the motions, levels, and the hands' and the body's gate sets, then the stills.
rem About fifteen minutes. Options:
rem   phase4_test.bat rig                      also the rigger comparison: sends Make-It-Animatable and UniRig jobs
rem                                            to the rigging ComfyUI (asks first), the subject's own rig the third
rem   phase4_test.bat cloth                    also baked cloth: the body and garment named in local\cloth_subject.json,
rem                                            the garment hung on, simulated over one motion, baked (build_dembones.bat first)
rem The whole run, with every picture the connector returned: logs\runs\<stamp>_phase4_test_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
if not exist templates\makehuman_hand\files\mpfb2\rigs\standard\weights.default.json (
  %PYX% -m polysmith fetch templates --only makehuman_hand
)
echo %* | find /i "rig" >nul
if not errorlevel 1 (
  echo The rigger comparison sends two rigging jobs to the rigging ComfyUI, one at a time, only when the card is free.
  choice /c YN /m "Send them"
  if errorlevel 2 (echo Not sent: run it again without rig. & pause & exit /b 1)
)
local\venv_mcp\Scripts\python.exe -m polysmith.body.phase4_test %*
echo.
echo Say it has run (the folder is named above: logs\runs\...phase4_test...).
pause
