@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - head steps (Phase 2)
rem Runs Phase 2's head steps on the test subject named in local\head_subject.json, through the same operations the
rem connector calls, on this computer's real files, Blender and game engine.
rem   head_steps.bat                 the landmarks step (H2)
rem   head_steps.bat fit bake ...    those steps, in order (landmarks fit delight bake skin eyes mouth shapes lod export join gate)
rem   head_steps.bat new landmarks   a fresh subject asset first (the old one stays)
rem It brings what it needs: the face landmark model (fetched, about 4 MB) and mediapipe in Polysmith's environment
rem (installed only if you say Y). The whole run, with every picture: logs\runs\<stamp>_head_steps_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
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
%PYX% -m polysmith.head.steps %*
echo.
echo Say it has run (the folder is named above: logs\runs\...head_steps...).
pause
