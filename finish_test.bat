@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - build F's finish test (everything, unattended)
rem Build F, G3: everything build F made, run on this computer with nobody at the keyboard, then one page.
rem It asks nothing; a step that fails or runs past its time does not stop the ones after it. Hours.
rem   finish_test.bat              every step, in order
rem   finish_test.bat plan         only lists the steps, and what would be skipped and why
rem   finish_test.bat only=kit,person      only those steps (names as plan shows them)
rem   finish_test.bat page         only makes the page again from the newest run
rem In order: the quick tests; on the first subject the head (both templates, to the gate), the skin (to the Skin set,
rem drawn by the kit), the sung line and its set, the hair, Phase 4's test (the join, the skin at the join, the body's
rem new surface), the person delivered, the kit's own project, the body by Blender's remesh; then the hair of the other
rem three subjects. No step sends a job to a graphics card's ComfyUI; Blender and the game engine run as programs.
rem The run: logs\runs\<stamp>_finish_test\ (summary.txt). The page: local\run\finish_test_last.html, opened at the end.
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if not exist local\head_subject.json (echo local\head_subject.json is missing: it names the test subject. & pause & exit /b 1)
%PYX% tools\finish_test.py %*
set "CODE=%ERRORLEVEL%"
if exist local\run\finish_test_last.html (
  echo %* | findstr /i "plan" >nul || start "" "local\run\finish_test_last.html"
)
echo.
echo Finished (code %CODE%). Say it has run: the page and the run are found by their own stamps.
pause
