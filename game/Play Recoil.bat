@echo off
rem Starts the game that Update.bat built.
cd /d "%~dp0"
if exist "Builds\Recoil\Recoil.exe" if not exist "Builds\Recoil\version.txt" (
  echo The game built on this PC is an old version. Double-click Update in the folder above
  echo this one to get the new one, or press any key to play the old one.
  echo.
  pause
)
if exist "Builds\Recoil\Recoil.exe" (
  start "" "Builds\Recoil\Recoil.exe"
  exit /b 0
)
echo The game has not been built on this PC yet.
echo Double-click Update in the folder above this one, and it will be.
echo.
pause
