@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - hair steps (Phase 3)
rem Runs Phase 3's hair steps on the hair asset made from the head named in local\head_subject.json, through the same
rem operations the connector calls, on this computer's real files, Blender and game engine.
rem   hair_steps.bat                   the steps a build's own shell cannot do: Blender hair curves, then the gate
rem   hair_steps.bat flowedit          hair.flow with the picture model too: SIX JOBS on the art ComfyUI's card,
rem                                    one at a time, only when the card is free (asks first)
rem   hair_steps.bat split shell ...   those steps, in order:
rem                                    split shell flow field strands curves cards bones tiles look numbers gate
rem                                    fallback fallbackfit route recipe gatebefore (build 3c: tiles = the strips'
rem                                    tiles by Blender, tilesboth = by Blender and the picture model, look = the
rem                                    tiles and the portrait's colour laid on, gatebefore = the gate on hair.bones)
rem                                    build R: groom = the full groom (6000 seeds), gateflat = the gate with a
rem                                    head that has no skin yet drawn in its subject's measured skin tone
rem   hair_steps.bat new split ...     a fresh hair asset first (the old one stays)
rem   hair_steps.bat subject=NAME landmarks fit       another subject, named in local\hair_subjects.json;
rem                                    landmarks and fit run head.landmarks and head.fit on its head asset
rem The whole run, with every picture: logs\runs\<stamp>_hair_steps_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
echo %* | findstr /i "flowedit" >nul
if not errorlevel 1 (
  echo hair.flow with the picture model sends six picture-edit jobs to the ComfyUI that has picture.edit,
  echo one at a time, each only when the card lock and the queue are free.
  choice /c YN /m "Send them"
  if errorlevel 2 (echo Not sent. & pause & exit /b 1)
)
%PYX% -m polysmith.hair.steps %*
echo.
echo Say it has run (the folder is named above: logs\runs\...hair_steps...).
pause
