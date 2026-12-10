@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
rem Fetches the template assets (MakeHuman system assets, face units, visemes; ICT-FaceKit light) into
rem templates\<name>\files\, each beside its licence, and the licence pages into docs\licences\fetched\.
rem A file already there is not fetched again; if it stops, run it again.
if defined PYX goto run
call tools\find_python.bat
if errorlevel 1 ( echo Python 3.10 or later is needed; run install.bat first. & pause & exit /b 1 )
set "PYX=%PYSYS%"
:run
%PYX% -m polysmith fetch all %*
pause
