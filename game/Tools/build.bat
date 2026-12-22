@echo off
rem Builds Recoil as a Windows program, game\Builds\Recoil\Recoil.exe, from the files as they are now.
rem Update.bat does this by itself after getting a new version; this is for changes made on this PC.
rem Close Unity first (it cannot build a project that is open in another Unity), then double-click this file.
rem It takes a few minutes the first time. Inside Unity the same is Recoil > Build > Windows Game (.exe).
setlocal
cd /d "%~dp0.."

set "UNITY=%UNITY_EXE%"
if defined UNITY if exist "%UNITY%" goto found
set "UNITY=C:\Program Files\Unity\Hub\Editor\6000.3.29f1\Editor\Unity.exe"
if exist "%UNITY%" goto found
for /d %%D in ("C:\Program Files\Unity\Hub\Editor\6000.3.*") do if exist "%%D\Editor\Unity.exe" set "UNITY=%%D\Editor\Unity.exe"
if exist "%UNITY%" goto found
echo Could not find Unity 6000.3 in C:\Program Files\Unity\Hub\Editor.
echo If it is somewhere else, run this first, with your Unity.exe's real path:
echo     set UNITY_EXE=D:\Unity\6000.3.29f1\Editor\Unity.exe
echo and then run build.bat from the same window.
echo.
pause
exit /b 1

:found
echo Building Recoil.exe with:
echo     %UNITY%
echo This takes a few minutes. Nothing shows until it is done; the details go to Builds\build.log.
echo.
if not exist Builds mkdir Builds
"%UNITY%" -batchmode -quit -projectPath "%CD%" -executeMethod Recoil.EditorTools.BuildGame.BuildWindowsFromCommandLine -logFile "%CD%\Builds\build.log"
if errorlevel 1 goto failed
if not exist "Builds\Recoil\Recoil.exe" goto failed

echo Done: Builds\Recoil\Recoil.exe
echo Double-click it to play. To give the game to someone, use Make a copy for friends in Host Server.
echo.
start "" explorer "%CD%\Builds\Recoil"
pause
exit /b 0

:failed
echo.
echo The build did not finish. Why, from Builds\build.log:
echo.
findstr /c:"RECOIL BUILD FAILED" /c:"error CS" /c:"another Unity instance" /c:"No valid Unity Editor license" "%CD%\Builds\build.log"
echo.
echo If it says another Unity instance is running, close Unity and try again.
echo Otherwise send Builds\build.log.
echo.
pause
exit /b 1
