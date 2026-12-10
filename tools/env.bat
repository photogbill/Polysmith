@echo off
rem Called by every Polysmith .bat: every cache and temporary file goes under local\, never to C:\ or the profile.
for %%I in ("%~dp0..") do set "POLYSMITH_ROOT=%%~fI"
set "PIP_CACHE_DIR=%POLYSMITH_ROOT%\local\cache\pip"
set "UV_CACHE_DIR=%POLYSMITH_ROOT%\local\cache\uv"
set "HF_HOME=%POLYSMITH_ROOT%\local\cache\huggingface"
set "XDG_CACHE_HOME=%POLYSMITH_ROOT%\local\cache\xdg"
set "MPLCONFIGDIR=%POLYSMITH_ROOT%\local\cache\matplotlib"
set "TEMP=%POLYSMITH_ROOT%\local\tmp"
set "TMP=%POLYSMITH_ROOT%\local\tmp"
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
if not exist "%TEMP%" mkdir "%TEMP%"
set "PYX="
if exist "%POLYSMITH_ROOT%\local\venv\Scripts\python.exe" set PYX="%POLYSMITH_ROOT%\local\venv\Scripts\python.exe"
exit /b 0
