@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
rem Reads only: starts no ComfyUI, sends no job, installs nothing.
rem   doctor.bat                                   the full check
rem   doctor.bat --pretend-missing a.safetensors   the same, treating that model file as absent (nothing is touched)
rem   doctor.bat --pretend-missing                 the same, treating every generation model file as absent
if defined PYX goto run
call tools\find_python.bat
if errorlevel 1 ( echo Python 3.10 or later is needed; then run install.bat. & pause & exit /b 1 )
echo (install.bat has not been run yet: checking with this computer's Python; packages will show as missing)
set "PYX=%PYSYS%"
:run
%PYX% -m polysmith doctor %*
pause
