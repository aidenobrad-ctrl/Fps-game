# What Update.bat does: gets the newest version of the game from GitHub, builds it into
# game\Builds\Recoil, and says which version it is and what came with it.
#
# It runs in two halves, because the first may replace this very file: getting the new version,
# then (the new version's own copy of this file) tidying up, building and telling.
#
#   update.ps1                          both
#   update.ps1 -Half finish -Before N   the second, coming from version N
param([string]$Half = 'get', [int]$Before = 0, [switch]$NoBuild, [switch]$NoWait)

# Not 'Stop': Windows PowerShell 5.1 turns anything git prints as progress into an error.
$ErrorActionPreference = 'Continue'
$Game = Split-Path $PSScriptRoot
$Top = Split-Path $Game
$Builds = Join-Path $Game 'Builds'
$Built = Join-Path $Builds 'Recoil'
$Exe = Join-Path $Built 'Recoil.exe'
$StampFile = Join-Path $Builds 'built-version.txt'
$Log = Join-Path $Builds 'build.log'
$Updates = Join-Path $Game 'Assets\_Project\Resources\Updates.txt'
Set-Location -LiteralPath $Top

function Say([string]$text = '', [string]$color = 'Gray') { Write-Host "  $text" -ForegroundColor $color }

function Close-Window([int]$code) {
    if (-not $NoWait) {
        Say
        Read-Host '  Press Enter to close' | Out-Null
    }
    exit $code
}

function Stop-Here([string[]]$lines) {
    Say
    foreach ($line in $lines) { Say $line 'Yellow' }
    Close-Window 1
}

# Every version in Updates.txt, newest first: Number, Date, Title, News.
function Read-Versions {
    $all = @()
    if (-not (Test-Path -LiteralPath $Updates)) { return $all }
    foreach ($raw in [IO.File]::ReadAllLines($Updates)) {
        $line = $raw.Trim()
        if ($line -match '^(\d+)\s*\|\s*([^|]+?)\s*\|\s*(.+)$') {
            $all += [pscustomobject]@{ Number = [int]$Matches[1]; Date = $Matches[2]; Title = $Matches[3]; News = @() }
        } elseif ($line.StartsWith('- ') -and $all.Count -gt 0) {
            $all[$all.Count - 1].News += $line.Substring(2)
        }
    }
    return $all
}

# What was built last: Number, and the exact files it was built from.
function Read-Stamp {
    $stamp = [pscustomobject]@{ Number = 0; Tree = '' }
    if ((Test-Path -LiteralPath $StampFile) -and (Test-Path -LiteralPath $Exe)) {
        $lines = @(Get-Content -LiteralPath $StampFile)
        if ($lines.Count -ge 2) { $stamp.Number = [int]$lines[0]; $stamp.Tree = $lines[1] }
    }
    return $stamp
}

# Unity holds this file open for as long as it has the project open.
function Test-UnityOpen {
    $lock = Join-Path $Game 'Temp\UnityLockfile'
    if (-not (Test-Path -LiteralPath $lock)) { return $false }
    try {
        $file = [IO.File]::Open($lock, 'Open', 'ReadWrite', 'None')
        $file.Close()
        return $false
    } catch {
        return $true
    }
}

function Test-NoLicense {
    if (-not (Test-Path -LiteralPath $Log)) { return $false }
    # The last word on it: a build that worked can have the other lines too.
    return (Get-Content -LiteralPath $Log -Raw) -match 'No valid Unity Editor license|No ULF license found'
}

function Wait-ForUnityToClose {
    while (Test-UnityOpen) {
        if ($NoWait) { Stop-Here 'Unity has the game open. Close Unity and run this again.' }
        Say 'Unity has the game open, and it cannot be updated until it is closed.' 'Yellow'
        Read-Host '  Save your work, close Unity, then press Enter' | Out-Null
    }
}

function Find-Unity {
    if ($env:UNITY_EXE -and (Test-Path -LiteralPath $env:UNITY_EXE)) { return $env:UNITY_EXE }
    $wanted = '6000.3.29f1'
    $project = Join-Path $Game 'ProjectSettings\ProjectVersion.txt'
    if ((Test-Path -LiteralPath $project) -and ((Get-Content -LiteralPath $project -Raw) -match 'm_EditorVersion:\s*(\S+)')) { $wanted = $Matches[1] }
    $editors = Join-Path $env:ProgramFiles 'Unity\Hub\Editor'
    $exact = Join-Path $editors "$wanted\Editor\Unity.exe"
    if (Test-Path -LiteralPath $exact) { return $exact }
    $close = Get-ChildItem -Path $editors -Filter '6000.3.*' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName 'Editor\Unity.exe' } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    return $close
}

# ------------------------------------------------------------------ the first half: get it

if ($Half -eq 'get') {
    Say
    Say 'RECOIL UPDATE' 'Cyan'
    Say
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Stop-Here 'Git is not installed on this PC, and it is what fetches the game. Install it with:', '    winget install --id Git.Git -e --source winget', 'then double-click Update again.'
    }
    git rev-parse --is-inside-work-tree *> $null
    if ($LASTEXITCODE -ne 0) {
        Stop-Here 'This folder is not linked to GitHub, so it cannot be updated: it was probably downloaded as a ZIP.', 'Get a linked copy once, in a new folder, with:', '    git clone https://github.com/aidenobrad-ctrl/fps-game.git recoil'
    }
    Wait-ForUnityToClose

    $had = @(Read-Versions)
    $before = (Read-Stamp).Number
    if ($before -eq 0 -and $had.Count -gt 0) { $before = $had[0].Number }

    Say 'Looking for a newer version...'
    git fetch --quiet
    if ($LASTEXITCODE -ne 0) { Stop-Here 'GitHub could not be reached. Check your internet connection and try again. The lines above say more.' }

    $waiting = 0
    $count = git rev-list --count 'HEAD..@{upstream}'
    if ($LASTEXITCODE -eq 0) { $waiting = [int]$count }
    if ($waiting -gt 0) {
        # Unity saves some of its files again by itself, and git will not write over changed
        # files. They are set aside, not thrown away: git stash list shows them.
        git diff --quiet HEAD
        if ($LASTEXITCODE -ne 0) {
            git stash push --quiet -m ('Set aside by Update on ' + (Get-Date -Format 'd MMM yyyy HH:mm'))
            if ($LASTEXITCODE -ne 0) { Stop-Here 'Files changed on this PC could not be set aside, so nothing was updated. The lines above say why.' }
        }
        Say 'Getting it...'
        git merge --ff-only --quiet '@{upstream}'
        if ($LASTEXITCODE -ne 0) { Stop-Here 'The update did not go through. The lines above say why.' }
    }

    $next = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Half', 'finish', '-Before', "$before")
    if ($NoBuild) { $next += '-NoBuild' }
    if ($NoWait) { $next += '-NoWait' }
    $finish = Start-Process -FilePath 'powershell' -ArgumentList $next -NoNewWindow -Wait -PassThru
    exit $finish.ExitCode
}

# ------------------------------------------------------------------ the second half: tidy up

# Three things to see in the folder: game, Update and Host Server. The rest is only for making
# the game, so Windows is told not to show it. Nothing is deleted, and only what belongs to
# Recoil is hidden: anything of yours stays as it is. (To see it all: View > Show > Hidden items.)
foreach ($name in 'art', 'backend', 'docs', 'README.md', '.gitignore', '.gitattributes') {
    $path = Join-Path $Top $name
    if (Test-Path -LiteralPath $path) {
        $item = Get-Item -LiteralPath $path -Force
        if (-not ($item.Attributes -band [IO.FileAttributes]::Hidden)) { $item.Attributes = $item.Attributes -bor [IO.FileAttributes]::Hidden }
    }
}

# The built game used to go beside the game folder. It is inside it now.
New-Item -ItemType Directory -Force -Path $Builds | Out-Null
$oldBuilds = Join-Path $Top 'Builds'
if (Test-Path -LiteralPath $oldBuilds) {
    foreach ($item in Get-ChildItem -LiteralPath $oldBuilds -Force) {
        $to = Join-Path $Builds $item.Name
        if (-not (Test-Path -LiteralPath $to)) { Move-Item -LiteralPath $item.FullName -Destination $to -ErrorAction SilentlyContinue }
    }
    if (@(Get-ChildItem -LiteralPath $oldBuilds -Force).Count -eq 0) { Remove-Item -LiteralPath $oldBuilds }
}
$oldLog = Join-Path $Top 'build.log'
if ((Test-Path -LiteralPath $oldLog) -and -not (Test-Path -LiteralPath $Log)) { Move-Item -LiteralPath $oldLog -Destination $Log -ErrorAction SilentlyContinue }

# ------------------------------------------------------------------ build it

$versions = @(Read-Versions)
if ($versions.Count -eq 0) { Stop-Here 'The list of versions is missing (game\Assets\_Project\Resources\Updates.txt), so this copy is not whole.' }
$now = $versions[0]
$tree = "$(git rev-parse HEAD:game)".Trim()
$stamp = Read-Stamp
$upToDate = $stamp.Tree -eq $tree -and $tree -ne ''

if ($upToDate) {
    Say 'You already have the newest version.' 'Green'
} elseif (-not $NoBuild) {
    $unity = Find-Unity
    if (-not $unity) {
        Stop-Here "Version $($now.Number) is downloaded, but Unity 6000.3 was not found on this PC, and it is what builds the game.", 'Install Unity 6000.3.29f1 in Unity Hub, then double-click Update again.'
    }
    if (Get-Process -Name 'Recoil' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Exe }) {
        if ($NoWait) { Stop-Here 'Recoil is running. Close it (and Host Server) and run this again.' }
        Say 'Recoil is running, and a new one cannot take its place until it is closed.' 'Yellow'
        Read-Host '  Close the game, and Host Server if it is open, then press Enter' | Out-Null
    }
    Wait-ForUnityToClose

    Say "Building version $($now.Number). This takes a few minutes, longer the first time."
    while ($true) {
        $started = Get-Date
        $arguments = "-batchmode -quit -projectPath `"$Game`" -executeMethod Recoil.EditorTools.BuildGame.BuildWindowsFromCommandLine -logFile `"$Log`""
        $build = Start-Process -FilePath $unity -ArgumentList $arguments -PassThru
        # Read now, or Windows PowerShell forgets how the program ended.
        $null = $build.Handle
        while (-not $build.HasExited) {
            $passed = (Get-Date) - $started
            Write-Host ("`r  Working...  {0}:{1:00} " -f [int][Math]::Floor($passed.TotalMinutes), $passed.Seconds) -NoNewline
            Start-Sleep -Milliseconds 500
        }
        Write-Host "`r                              `r" -NoNewline

        # Unity asks Unity Hub for its license, so without the Hub it stops within seconds.
        if ($build.ExitCode -eq 0 -or $NoWait -or -not (Test-NoLicense)) { break }
        Say
        Say 'Unity cannot build yet: it gets its license from Unity Hub, and Unity Hub is closed or signed out.' 'Yellow'
        Say 'Open Unity Hub from the Start menu, sign in if it asks, and leave it open.' 'Yellow'
        $answer = Read-Host '  Then press Enter to go on (or type Q and press Enter to stop)'
        if ($answer -match '^\s*q') { break }
        Say 'Building...'
    }

    if ($build.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $Exe)) {
        $said = ''
        if (Test-Path -LiteralPath $Log) { $said = Get-Content -LiteralPath $Log -Raw }
        $lines = @("Version $($now.Number) is downloaded, but it could not be built.", '')
        if (Test-NoLicense) {
            $lines += 'Unity says it has no license just now. Open Unity Hub, make sure you are signed in,', 'leave it open, and double-click Update again.'
        } elseif ($said -match 'another Unity instance is running') {
            $lines += 'Unity has the game open somewhere else. Close Unity and double-click Update again.'
        } else {
            $reason = [regex]::Match($said, 'RECOIL BUILD FAILED: [^\r\n]+').Value
            $errors = @([regex]::Matches($said, '[^\r\n]*error CS[^\r\n]+') | ForEach-Object { $_.Value } | Select-Object -Unique -First 5)
            if ($reason) { $lines += $reason }
            $lines += $errors
            $lines += "The whole story is in $Log"
        }
        if (Test-Path -LiteralPath $Exe) { $lines += '', 'Until it is built, Play Recoil in the game folder starts the OLD version you had.' }
        Stop-Here $lines
    }
    Set-Content -LiteralPath $StampFile -Value @("$($now.Number)", $tree) -Encoding ASCII
    $upToDate = $true
}

# ------------------------------------------------------------------ and tell

Say
Write-Host '  ------------------------------------------------------------' -ForegroundColor DarkCyan
Say "RECOIL VERSION $($now.Number)" 'Cyan'
Say "$($now.Title)  ($($now.Date))" 'White'
Write-Host '  ------------------------------------------------------------' -ForegroundColor DarkCyan
$new = @($versions | Where-Object { $_.Number -gt $Before })
if ($Before -le 0) { $new = @($now) }
if ($new.Count -gt 0) {
    if ($Before -gt 0) { Say; Say "New since version ${Before}:" }
    foreach ($version in $new) {
        Say
        if ($new.Count -gt 1) { Say "$($version.Number)  $($version.Title)" 'White' }
        foreach ($line in $version.News) { Say "  - $line" }
    }
} else {
    Say
    foreach ($line in $now.News) { Say "  - $line" }
}

if ($NoWait) { exit 0 }
Say
if ($upToDate -and (Test-Path -LiteralPath $Exe)) {
    $answer = Read-Host '  Press Enter to close, or type P and press Enter to play'
    if ($answer -match '^\s*p') { Start-Process -FilePath $Exe -WorkingDirectory $Built }
} else {
    Read-Host '  Press Enter to close' | Out-Null
}
exit 0
