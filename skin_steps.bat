@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - skin steps (Phase 8)
rem Runs Phase 8's skin steps on the test subject named in local\head_subject.json, through the same operations the
rem connector calls. The skin lane works on its own asset (<name>_skin), made from the subject's newest head asset,
rem which it only reads.
rem   skin_steps.bat                 every step of build 8a: source delight pin tone base measure gate
rem   skin_steps.bat all nogate      the same without the game engine
rem   skin_steps.bat base gate       those steps, in order (source delight pin tone base measure gate)
rem   skin_steps.bat new             a fresh skin asset from the newest head first (the old one stays)
rem   skin_steps.bat mh ...          on the MakeHuman head (<name>_mh) instead
rem The first skin.base carries a CC0 skin sheet onto the template once (about a minute; kept in local\cache\skin_base).
rem The whole run, with every picture: logs\runs\<stamp>_skin_steps_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
%PYX% -m polysmith.skin.steps %*
echo.
echo Say it has run (the folder is named above: logs\runs\...skin_steps...).
pause
