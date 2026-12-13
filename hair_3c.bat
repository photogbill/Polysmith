@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - hair build 3c (Blender tiles, the picture model, the engine)
rem Build 3c's steps that need this computer: Blender and the game engine, on each hair subject (the test subject and
rem the ones named in local\hair_subjects.json), through the same operations the connector calls:
rem   the test subject, the braided and the wavy subject: the strips' tiles by Blender, the look laid on, the engine gate
rem   the tight-curl subject: the whole hair chain (the library route by rule, fitted to its outline), the engine gate
rem No picture-model jobs. Each step's whole run: logs\runs\<stamp>_hair_steps_<n>\ ; the stills: work\<hair asset>\gate\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\hair_subjects.json (echo local\hair_subjects.json is missing: it names the hair subjects. & pause & exit /b 1)
echo === the test subject
%PYX% -m polysmith.hair.steps tiles look gate
echo.
echo === the braided subject
%PYX% -m polysmith.hair.steps subject=braided tiles look gate
echo.
echo === the wavy subject
%PYX% -m polysmith.hair.steps subject=wavy tiles look gate
echo.
echo === the tight-curl subject
%PYX% -m polysmith.hair.steps subject=curls recipe gate
echo.
echo All four done. Say it has run: the runs are found by their own stamps (logs\runs, newest hair_steps).
pause
