@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - the connector as an extension file
rem The other way to give an assistant Polysmith's connector: an extension file you install in the Claude desktop app.
rem Use it when mcp_setup.bat said "Done" and the app still has no Polysmith tools after a full quit and restart.
rem   1. Makes local\mcp\polysmith.mcpb (a small file that tells the app how to start the connector in this folder).
rem   2. Opens the folder with the file selected, and says where the Install button is in the app.
rem   3. If the app's settings file still has the polysmith entry from mcp_setup.bat, it offers to take it out (a copy
rem      of the file kept first): the entry and the extension carry one name, and only one of them is needed.
if not exist local\venv_mcp\Scripts\python.exe (echo Run mcp_setup.bat first. & pause & exit /b 1)
local\venv_mcp\Scripts\python.exe -m polysmith.connector.bundle
if errorlevel 1 (echo. & echo The extension file was not made - scroll up for the reason. & pause & exit /b 1)
explorer /select,"%~dp0local\mcp\polysmith.mcpb"
echo.
local\venv_mcp\Scripts\python.exe -m polysmith.connector.claude_settings --after-extension
echo.
pause
