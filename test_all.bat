@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - every test in one run
rem Every test this computer can run, one after another, with nobody at the keyboard: the doctor, the quick tests,
rem the head on both templates, Phase 2's test, the hair, Phase 4's test (with baked cloth when its library is built),
rem and Phase 5's test. It asks nothing: a step that would need an answer is skipped and the reason is written down;
rem a step that fails or runs past its time does not stop the ones after it. About two hours.
rem   test_all.bat                 every test that sends nothing to a graphics card
rem   test_all.bat card            the same, and the two that send jobs to a ComfyUI (six picture edits for the
rem                                hair's flow, two rigging jobs), each only when the card lock and the queue are free
rem   test_all.bat plan            only lists what would run and what would be skipped, and why
rem   test_all.bat only=head_ict,hair      only those steps (names as plan shows them)
rem Not in it: lock_test.bat (it needs another program holding the card) and forge_door_test.bat (it writes into
rem another program's folders and stops for a look half way).
rem The whole run: logs\runs\<stamp>_test_all\  (summary.txt first)
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
%PYX% tools\test_all.py %*
echo.
echo Say it has run, and send logs\runs\...test_all\summary.txt (the folder is named above).
pause
