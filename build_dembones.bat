@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - build the Dem Bones library (for baked cloth)
rem Builds the Dem Bones library (EA SEED, BSD 3-Clause) that body.bake_sim uses: the library only, never its
rem command-line tool (which links the Autodesk FBX SDK). It downloads Dem Bones' five headers and its licence files,
rem pinned to one commit and checked by their hashes, and Eigen 3.4.0's source (MPL-2.0), checked by its SHA-256, all
rem into local\downloads\dembones\. It needs a C++ compiler: Visual Studio 2022 or its free Build Tools ("Desktop
rem development with C++"), or MinGW-w64's g++ on the PATH. The library goes to local\native\psdb.dll.
rem The whole run: logs\runs\<stamp>_build_dembones_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
echo It will download about 2.3 MB: Dem Bones' headers and licences (github.com, commit 09b899b) and Eigen 3.4.0
echo (gitlab.com), into local\downloads\dembones\, then compile them here.
choice /c YN /m "Download and build"
if errorlevel 2 (echo Nothing was downloaded. & pause & exit /b 1)
%PYX% -m polysmith.body.build_dembones --yes
if errorlevel 1 (echo It did not build: the words above say why. & pause & exit /b 1)
echo.
echo Built. Then: phase4_test.bat cloth   (the body and garment named in local\cloth_subject.json)
pause
