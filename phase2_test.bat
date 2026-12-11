@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - Phase 2 test (the head, from the connector alone)
rem Phase 2's test, on this computer's real files, Blender and game engine, through the connector exactly as an assistant
rem uses it: a fresh head asset from the picked subject (local\head_subject.json), the whole head chain in one call
rem (landmarks, fit, delight, bake, skin detail, eyes, mouth, shapes, levels, the join onto its body, the gate's head
rem set), then the stills the look is judged on. About ten minutes. It makes one test-only asset in work\ (head_p2test).
rem   Needs: install.bat and mcp_setup.bat run once; local\head_subject.json naming the subject.
rem   The whole run, with every picture the connector returned: logs\runs\<stamp>_phase2_test_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
%PYX% -c "import mediapipe" 2>nul
if errorlevel 1 (
  echo mediapipe ^(Apache-2.0, Google's face landmarks^) is not in Polysmith's environment yet.
  choice /c YN /m "Install it now into local\venv"
  if errorlevel 2 (echo Not installed; the landmark step cannot run without it. & pause & exit /b 1)
  %PYX% -m pip install "mediapipe>=0.10"
  if errorlevel 1 (echo mediapipe could not be installed; the output above says why. & pause & exit /b 1)
)
if not exist templates\mediapipe_face\files\face_landmarker.task (
  %PYX% -m polysmith fetch templates --only mediapipe_face
  if not exist templates\mediapipe_face\files\face_landmarker.task (echo The face landmark model could not be fetched; see above. & pause & exit /b 1)
)
local\venv_mcp\Scripts\python.exe -m polysmith.connector.phase2_test
echo.
echo Say it has run (the folder is named above: logs\runs\...phase2_test...).
pause
