@echo off
rem Gets the newest version of Recoil, builds it, and says which version it is and what is new.
rem What it does is in game\Tools\update.ps1.
rem Everything is in one block so Windows reads it all before git changes any file, this one included.
(
  title Recoil Update
  cd /d "%~dp0"
  if not exist "game\Tools\update.ps1" (
    echo A part of the game is missing: game\Tools\update.ps1.
    echo Keep this file in the recoil folder, beside the game folder.
    echo.
    pause
    exit /b 1
  )
  powershell -NoProfile -ExecutionPolicy Bypass -File "game\Tools\update.ps1"
  exit /b
)
