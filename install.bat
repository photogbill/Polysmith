@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
echo == Polysmith install ==
echo Everything stays in this folder: %CD%
echo (the Python environment in local\venv, every download cache in local\cache, temporary files in local\tmp)
echo.
if defined PYX goto have
call tools\find_python.bat
if errorlevel 1 (
  echo Python 3.10 or later is needed: https://www.python.org/downloads/windows/ - tick "Add python.exe to PATH".
  pause & exit /b 1
)
echo Making Polysmith's own Python environment in local\venv ...
%PYSYS% -m venv local\venv
if errorlevel 1 ( echo Could not make local\venv. & pause & exit /b 1 )
set PYX="%CD%\local\venv\Scripts\python.exe"
:have
%PYX% -m polysmith.install
if errorlevel 1 ( echo. & echo The install stopped; what it said is above and in logs\runs\. & pause & exit /b 1 )
echo.
%PYX% -m polysmith doctor
echo.
echo Next: fetch.bat (the templates and licence texts), then doctor.bat whenever you want a check.
pause
