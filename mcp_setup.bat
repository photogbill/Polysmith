@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
call tools\env.bat
title Polysmith - the connector for an assistant
rem Makes Polysmith a connector (an MCP server) an assistant can use from a chat.
rem   1. A small Python environment of its own, local\venv_mcp, so Polysmith's own environment is never touched.
rem   2. The MCP library and Pillow into it (requirements-mcp.txt).
rem   3. The self-test: the seven tools, and Polysmith answering.
rem   4. The Claude desktop app's settings: it adds Polysmith only if you say Y (a copy of the file is kept first),
rem      or puts the lines on the clipboard for you to paste. Then quit the app fully and open it again.
rem   5. If the app shows no Polysmith tools after a full quit and restart: mcp_extension.bat is the other way in.
rem Safe to run again: what is already there is kept.
if not exist local\venv\Scripts\python.exe (echo Run install.bat first. & pause & exit /b 1)
if exist local\venv_mcp\Scripts\python.exe goto have_env
echo Making local\venv_mcp ...
local\venv\Scripts\python.exe -m venv local\venv_mcp
if errorlevel 1 (echo Could not make local\venv_mcp - scroll up for the reason. & pause & exit /b 1)
:have_env
echo Installing the MCP library into local\venv_mcp ...
local\venv_mcp\Scripts\python.exe -m pip install --upgrade pip >nul
local\venv_mcp\Scripts\python.exe -m pip install -r requirements-mcp.txt
if errorlevel 1 (echo The install did not finish - scroll up for the reason. & pause & exit /b 1)
echo.
local\venv_mcp\Scripts\python.exe -m polysmith.connector --check
if errorlevel 1 (echo. & echo The self-test did not pass - scroll up. & pause & exit /b 1)
echo.
local\venv_mcp\Scripts\python.exe -m polysmith.connector.claude_settings
echo.
pause
