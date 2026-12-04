@echo off
rem Gets the newest version of Recoil from GitHub into this folder.
rem Close Unity (or at least stop Play mode), then double-click this file.
rem Everything is in one block so Windows reads it all before git changes any file, this one included.
(
  cd /d "%~dp0"
  where git >nul 2>nul
  if errorlevel 1 (
    echo Git is not installed on this PC.
    echo Install it with:  winget install --id Git.Git -e --source winget
    echo or from https://git-scm.com/download/win, then double-click this file again.
    echo.
    pause
    exit /b 1
  )
  git rev-parse --is-inside-work-tree >nul 2>nul
  if errorlevel 1 (
    echo This folder is not linked to GitHub, so it cannot be updated: it was probably downloaded as a ZIP.
    echo Get a linked copy once, in a new folder, with:
    echo     git clone https://github.com/aidenobrad-ctrl/fps-game.git
    echo and use update.bat and build.bat from that folder from then on.
    echo.
    pause
    exit /b 1
  )
  echo Getting the newest Recoil...
  echo.
  git stash
  git pull
  if errorlevel 1 (
    echo.
    echo The update did not go through. The lines above say why.
  ) else (
    echo.
    echo You now have this update:
    git log -1 --format="    %%cd  %%s" --date=short
    echo.
    echo Playing in Unity: click back into Unity so it imports the new files.
    echo Playing the .exe: run build.bat now, then play Builds\Recoil\Recoil.exe - the old .exe does not change by itself.
    echo In the game, the bottom line of the firing range help panel names the update it has.
  )
  echo.
  pause
)
