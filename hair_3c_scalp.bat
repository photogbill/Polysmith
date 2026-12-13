@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - hair build 3c (the portrait as witness to the scalp)
rem Build 3c, after build 2d's skull: the split now takes the portrait as a second witness to the scalp (hair the
rem portrait shows over the cranium is scalp, even where the generated model paints it in colours read as skin).
rem The whole hair chain again on the three subjects with the new skull, then Blender's tiles, the look and the engine:
rem   the test subject, the braided subject, the wavy subject
rem Each step's whole run: logs\runs\<stamp>_hair_steps_<n>\ ; the stills: work\<hair asset>\gate\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\hair_subjects.json (echo local\hair_subjects.json is missing: it names the hair subjects. & pause & exit /b 1)
echo === the test subject
%PYX% -m polysmith.hair.steps split shell flow field strands cards bones tiles look gate
echo.
echo === the braided subject
%PYX% -m polysmith.hair.steps subject=braided split shell flow field strands cards bones tiles look gate
echo.
echo === the wavy subject
%PYX% -m polysmith.hair.steps subject=wavy split shell flow field strands cards bones tiles look gate
echo.
echo All three done. Say it has run: the runs are found by their own stamps (logs\runs, newest hair_steps).
pause
