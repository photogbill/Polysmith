@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - a second ComfyUI for rigging
rem Makes a second ComfyUI kept only for rigging (the ComfyUI-UniRig node pack: Make-It-Animatable and UniRig), so
rem nothing installed for rigging can break the ComfyUI you make pictures and models with. Only for someone who wants
rem body.rig to rig on a ComfyUI: a rigged model from any tool is taken as it is, with no rigging ComfyUI at all.
rem
rem It says how much it downloads (about 15 to 25 GB) and asks first. Everything stays in one folder:
rem   rig_install.bat                        into local\rig\ComfyUI, inside this folder
rem   rig_install.bat --to E:\AI\rig        into a folder of your own (never the system drive or your user folder)
rem   rig_install.bat --dry-run              says every step and changes nothing
rem Safe to close and run again: finished steps are skipped. At the end it offers to add it to the settings, and leaves
rem rig_start.bat in its folder to start it. The whole run, and INSTALL_REPORT.txt: logs\runs\<stamp>_rig_install_<n>\
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
%PYX% tools\rig_install.py %*
echo.
echo Send logs\runs\...rig_install...\INSTALL_REPORT.txt if anything says FAILED.
pause
