@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - build 2d (the skull under the hair)
rem Build 2d's steps that need this computer, through the same operations the connector calls:
rem   the test subject   head.fit with the skull drawn in under the hair, then its head chain to the engine gate
rem                      (build 2b's proportions are judged there), then its hair made again on the new skull and gated
rem   the braided and the wavy subject   head.fit, then the hair made again (a new hair asset) and gated
rem Every step's whole run: logs\runs\<stamp>_head_steps_<n>\ and logs\runs\<stamp>_hair_steps_<n>\ ; at the end the
rem runs this made are listed and written to local\run\skull_2d_last.json (the session finds them there).
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
if not exist local\hair_subjects.json (echo local\hair_subjects.json is missing: it names the hair subjects. & pause & exit /b 1)
%PYX% -m polysmith.head.skull_runs --stamp > local\tmp\skull_2d_start.txt
set /p START=<local\tmp\skull_2d_start.txt
echo Started %START%
echo.
echo === the test subject: head.fit, then the head chain to the gate
%PYX% -m polysmith.head.steps fit delight bake skin eyes mouth shapes lod join gate
echo.
echo === the test subject: its hair made again on the new skull
%PYX% -m polysmith.hair.steps new split shell flow field strands cards bones tiles look gate
echo.
echo === the braided subject: head.fit, its hair made again
%PYX% -m polysmith.hair.steps subject=braided fit new split shell flow field strands cards bones tiles look gate
echo.
echo === the wavy subject: head.fit, its hair made again
%PYX% -m polysmith.hair.steps subject=wavy fit new split shell flow field strands cards bones tiles look gate
echo.
echo === what this made
%PYX% -m polysmith.head.skull_runs %START%
echo.
echo All done. Say it has run; the runs are found from local\run\skull_2d_last.json.
pause
