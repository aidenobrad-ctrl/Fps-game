@echo off
rem Starts a private server on this PC and shows the code your friends join with.
rem What it does is in game\Tools\host-server.ps1.
cd /d "%~dp0"
start "" powershell -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "game\Tools\host-server.ps1"
