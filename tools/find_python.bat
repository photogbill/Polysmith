@echo off
rem Sets PYSYS to a Python 3.10 or later on this computer (used only to make local\venv, or before it exists).
set "PYSYS="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PYSYS=py -3"
if defined PYSYS exit /b 0
where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PYSYS=python"
if defined PYSYS exit /b 0
exit /b 1
