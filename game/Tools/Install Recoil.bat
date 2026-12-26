@echo off
rem Installs Recoil on a Windows PC: double-click it. Nothing else is needed: no Unity, no Git, no administrator.
rem It installs the game it finds beside itself (a folder or a zip), or else downloads the newest one from GitHub.
rem Run it again to get a newer version. To take the game off again: Settings, Apps, Recoil, Uninstall.
rem
rem The work is done by the PowerShell below the line. Everything here is in one block, so that Windows has
rem read it all before the uninstaller takes this file away with the rest.
(
  setlocal DisableDelayedExpansion
  title Recoil
  set "RECOIL_SETUP=%~f0"
  set "RECOIL_DO=%~1"
  cd /d "%SystemRoot%"
  "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "$t = [IO.File]::ReadAllText($env:RECOIL_SETUP); & ([ScriptBlock]::Create($t.Substring($t.IndexOf('#--' + '--#'))))"
  exit
)
#----#
# "Install Recoil.bat"          installs (or updates) the game
# "Install Recoil.bat" quiet    the same without a question, and without starting it
# "Install Recoil.bat" remove   takes it off again (what Uninstall in Settings runs)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Self = $env:RECOIL_SETUP
$Here = [IO.Path]::GetDirectoryName($Self)
$Do = "$env:RECOIL_DO".ToLowerInvariant()
$Quiet = $Do -like '*quiet*'
$Online = 'aidenobrad-ctrl/fps-game'
$Api = "https://api.github.com/repos/$Online/releases/latest"
$Direct = "https://github.com/$Online/releases/latest/download/Recoil.zip"

$Programs = Join-Path $env:LOCALAPPDATA 'Programs'
$Desktop = [Environment]::GetFolderPath('Desktop')
$Menu = [Environment]::GetFolderPath('Programs')
$Entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Recoil'
# For trying this file out: everything goes into one folder instead, and nothing on the PC is touched.
if ($env:RECOIL_TRY) {
    $Programs = Join-Path $env:RECOIL_TRY 'Programs'
    $Desktop = Join-Path $env:RECOIL_TRY 'Desktop'
    $Menu = Join-Path $env:RECOIL_TRY 'Menu'
    $Entry += '-try'
    if ($env:RECOIL_TRY_API) { $Api = $env:RECOIL_TRY_API; $Direct = "$Api.zip" }
    foreach ($folder in $Desktop, $Menu) { [void][IO.Directory]::CreateDirectory($folder) }
}
$Target = Join-Path $Programs 'Recoil'
$New = "$Target.new"
$Old = "$Target.old"
$Exe = Join-Path $Target 'Recoil.exe'
$Links = (Join-Path $Desktop 'Recoil.lnk'), (Join-Path $Menu 'Recoil.lnk')

function Say([string]$text = '', [string]$color = 'Gray') { Write-Host "  $text" -ForegroundColor $color }

function Close-Window([int]$code) {
    if (-not $Quiet) { Say; Read-Host '  Press Enter to close' | Out-Null }
    exit $code
}

function Stop-Here([string[]]$lines) {
    Say
    foreach ($line in $lines) { Say $line 'Yellow' }
    Close-Window 1
}

function Test-Game([string]$folder) {
    return [IO.File]::Exists((Join-Path $folder 'Recoil.exe')) -and [IO.Directory]::Exists((Join-Path $folder 'Recoil_Data'))
}

function Read-Version([string]$folder) {
    $file = Join-Path $folder 'version.txt'
    if ([IO.File]::Exists($file)) { return [IO.File]::ReadAllText($file).Trim() }
    return ''
}

# A virus scanner can hold a new file open for a moment, so everything that moves or deletes tries a few times.
function Invoke-Patiently([scriptblock]$what) {
    for ($try = 1; ; $try++) {
        try { & $what; return } catch { if ($try -ge 6) { throw }; Start-Sleep -Milliseconds 700 }
    }
}

function Remove-Folder([string]$folder) {
    if ([IO.Directory]::Exists($folder)) { Invoke-Patiently { Remove-Item -LiteralPath $folder -Recurse -Force } }
}

# The usual way to make a shortcut cannot write letters this Windows was not set up for (a user called Zoe with
# two dots, say, or in Chinese). Those go the way Explorer itself does it.
function New-Shortcut([string]$link) {
    $ansi = [Text.Encoding]::Default
    if ($ansi.GetString($ansi.GetBytes("$link$Exe")) -eq "$link$Exe") {
        $made = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
        $made.TargetPath = $Exe; $made.WorkingDirectory = $Target; $made.IconLocation = "$Exe,0"; $made.Description = 'Recoil'
        $made.Save()
        return
    }
    if (-not ('RecoilSetup.Shortcut' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
namespace RecoilSetup {
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath(IntPtr file, int size, IntPtr data, uint flags);
        void GetIDList(out IntPtr list);
        void SetIDList(IntPtr list);
        void GetDescription(IntPtr text, int size);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string text);
        void GetWorkingDirectory(IntPtr folder, int size);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string folder);
        void GetArguments(IntPtr text, int size);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string text);
        void GetHotkey(out short key);
        void SetHotkey(short key);
        void GetShowCmd(out int how);
        void SetShowCmd(int how);
        void GetIconLocation(IntPtr file, int size, out int index);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string file, int index);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
        void Resolve(IntPtr window, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string file);
    }
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class ShellLink { }
    public static class Shortcut {
        public static void Make(string link, string file, string folder) {
            var made = (IShellLinkW)new ShellLink();
            made.SetPath(file); made.SetWorkingDirectory(folder); made.SetIconLocation(file, 0); made.SetDescription("Recoil");
            ((IPersistFile)made).Save(link, true);
        }
    }
}
'@
    }
    [RecoilSetup.Shortcut]::Make($link, $Exe, $Target)
}

function Wait-ForGameToClose {
    while (Get-Process -Name 'Recoil' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Exe }) {
        if ($Quiet) { Stop-Here 'Recoil is running. Close it and run this again.' }
        Say 'Recoil is running.' 'Yellow'
        Read-Host '  Close the game, then press Enter' | Out-Null
    }
}

# ------------------------------------------------------------------ take it off again

if ($Do -like '*remove*') {
    Say
    Say 'UNINSTALL RECOIL' 'Cyan'
    Say
    if (-not (Test-Game $Target)) { Stop-Here 'Recoil is not installed on this PC.' }
    if (-not $Quiet) {
        $answer = Read-Host '  Take Recoil off this PC? Type Y and press Enter'
        if ($answer -notmatch '^\s*y') { exit 0 }
    }
    Wait-ForGameToClose
    try { Remove-Folder $Target } catch { Stop-Here 'Some of the game could not be deleted. Restart the PC and try again.', "$_" }
    foreach ($link in $Links) { if ([IO.File]::Exists($link)) { Remove-Item -LiteralPath $link -Force } }
    if (Test-Path -LiteralPath $Entry) { Remove-Item -LiteralPath $Entry -Recurse -Force }
    Say 'Recoil is gone. Your settings are kept, in case you come back.' 'Green'
    Close-Window 0
}

# ------------------------------------------------------------------ find the game

Say
Say 'INSTALL RECOIL' 'Cyan'
Say
if (-not [Environment]::Is64BitOperatingSystem) { Stop-Here 'Recoil needs 64-bit Windows, and this PC has 32-bit Windows.' }
if ([Environment]::OSVersion.Version.Build -lt 19043) { Say 'This Windows is old for Recoil. If the game does not start, run Windows Update first.' 'Yellow' }

Add-Type -AssemblyName System.IO.Compression.FileSystem

function Test-Zip([string]$file) {
    try {
        $zip = [IO.Compression.ZipFile]::OpenRead($file)
        try { return @($zip.Entries | Where-Object { $_.Name -eq 'Recoil.exe' }).Count -gt 0 } finally { $zip.Dispose() }
    } catch { return $false }
}

# Beside this file: the game's own folder, or a zip of it. (Or this file is in game\Tools, and the game was built there.)
$Folder = @($Here, (Join-Path $Here 'Recoil'), (Join-Path $Here '..\Builds\Recoil')) |
    Where-Object { (Test-Game $_) -and ([IO.Path]::GetFullPath($_).TrimEnd('\') -ne $Target) } | Select-Object -First 1
$Zip = $null
if (-not $Folder) {
    $Zip = Get-ChildItem -LiteralPath $Here -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'Recoil*.zip' } | Sort-Object LastWriteTime -Descending |
        Where-Object { Test-Zip $_.FullName } | Select-Object -First 1 -ExpandProperty FullName
}

$Got = $null
if (-not $Folder -and -not $Zip) {
    Say 'Looking for the newest version...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $missing = @('The game could not be downloaded.', '')
    if ($Here -match '\.zip' -or ($Here.StartsWith([IO.Path]::GetTempPath().TrimEnd('\'), 'OrdinalIgnoreCase') -and -not $env:RECOIL_TRY)) {
        $missing += 'If you opened this from inside a zip: close this, right-click the zip, choose Extract All,', 'and double-click Install Recoil in the folder that makes.'
    } else {
        $missing += 'Check your internet connection and try again. Or ask whoever sent you this for', 'Recoil-for-friends.zip, put it in the same folder as this file, and double-click this again.'
    }
    $url = $Direct; $size = 0; $hash = ''
    try {
        $release = Invoke-RestMethod -Uri $Api -Headers @{ 'User-Agent' = 'Recoil-installer' } -TimeoutSec 30 -UseBasicParsing
        $asset = @($release.assets | Where-Object { $_.name -eq 'Recoil.zip' })[0]
        if ($asset) {
            $url = $asset.browser_download_url; $size = [long]$asset.size
            if ("$($asset.digest)" -match '^sha256:([0-9a-fA-F]{64})$') { $hash = $Matches[1] }
        }
    } catch { }          # (GitHub answers only so many questions an hour from one address: the plain link still works then.)

    $Got = Join-Path ([IO.Path]::GetTempPath()) ('Recoil-' + [Guid]::NewGuid().ToString('N') + '.zip')
    if ($size -gt 0) { Say ('Downloading the game ({0:0} MB)...' -f ($size / 1MB)) } else { Say 'Downloading the game...' }
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    $fine = $false
    if ([IO.File]::Exists($curl)) {
        & $curl --location --fail --retry 4 --connect-timeout 30 --progress-bar --output $Got $url
        $fine = $LASTEXITCODE -eq 0
    } else {
        try { (New-Object Net.WebClient).DownloadFile($url, $Got); $fine = $true } catch { }
    }
    if ($fine -and $hash) {
        $sha = [Security.Cryptography.SHA256]::Create()
        $stream = [IO.File]::OpenRead($Got)
        try { $fine = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '') -eq $hash } finally { $stream.Dispose() }
        if (-not $fine) { $missing = 'The download arrived damaged. Double-click this again to try once more.' }
    }
    if ($fine -and -not (Test-Zip $Got)) { $fine = $false }
    if (-not $fine) {
        if ([IO.File]::Exists($Got)) { Remove-Item -LiteralPath $Got -Force }
        Stop-Here $missing
    }
    $Zip = $Got
}

# ------------------------------------------------------------------ install it

$code = 0
try {
    # Not this PC's logs, nothing for running servers, nothing Unity says not to ship.
    $leave = { $_.Extension -eq '.log' -or $_.Extension -eq '.bat' -or $_.Extension -eq '.zip' -or $_.Name -like '*DoNotShip*' -or $_.Name -like '*BackUpThisFolder*' }
    if ($Folder) {
        $needs = (Get-ChildItem -LiteralPath $Folder | Where-Object { -not (& $leave) } | Get-ChildItem -Recurse -File -Force | Measure-Object Length -Sum).Sum
    } else {
        $open = [IO.Compression.ZipFile]::OpenRead($Zip)
        try { $needs = ($open.Entries | Measure-Object Length -Sum).Sum } finally { $open.Dispose() }
    }
    $room = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($Target))).AvailableFreeSpace
    if ($room -lt $needs + 300MB) { throw ('There is not enough room: the game needs {0:0.0} GB free on {1} and there is {2:0.0} GB.' -f (($needs + 300MB) / 1GB), [IO.Path]::GetPathRoot($Target), ($room / 1GB)) }
    if ([IO.Directory]::Exists($Target) -and -not (Test-Game $Target) -and @(Get-ChildItem -LiteralPath $Target -Force).Count -gt 0) {
        throw "There is something else in $Target. Move it away and try again."
    }

    # Beside the old one first, so that whatever goes wrong, the game that was there still works.
    Say 'Installing...'
    [void][IO.Directory]::CreateDirectory($Programs)
    Remove-Folder $New
    if ($Folder) {
        [void][IO.Directory]::CreateDirectory($New)
        Get-ChildItem -LiteralPath $Folder | Where-Object { -not (& $leave) } | Copy-Item -Destination $New -Recurse -Force
        $from = $New
    } else {
        [IO.Compression.ZipFile]::ExtractToDirectory($Zip, $New)
        $from = @($New) + @(Get-ChildItem -LiteralPath $New -Directory | ForEach-Object { $_.FullName }) | Where-Object { Test-Game $_ } | Select-Object -First 1
        if (-not $from) { throw 'The zip does not have the whole game in it. Get a new one.' }
    }

    Wait-ForGameToClose
    # Whoever plays through a friend's backend keeps that address, unless the new copy brings one of its own.
    $was = Join-Path $Target 'backend.txt'; $is = Join-Path $from 'backend.txt'
    if ([IO.File]::Exists($was) -and (-not [IO.File]::Exists($is) -or "$([IO.File]::ReadAllLines($is)[0])" -match '//localhost[:/]')) { Copy-Item -LiteralPath $was -Destination $is -Force }

    Remove-Folder $Old
    if ([IO.Directory]::Exists($Target)) {
        try { Invoke-Patiently { [IO.Directory]::Move($Target, $Old) } } catch { throw 'Something is using the game that is there now. Close Recoil and its folder (or restart the PC), then try again.' }
    }
    try { Invoke-Patiently { [IO.Directory]::Move($from, $Target) } } catch {
        if ([IO.Directory]::Exists($Old)) { [IO.Directory]::Move($Old, $Target) }
        throw
    }
    foreach ($rest in $New, $Old) { try { Remove-Folder $rest } catch { } }

    # To take it off again.
    $setup = Join-Path $Target 'Setup.bat'
    [IO.File]::Copy($Self, $setup, $true)
    $version = Read-Version $Target
    [void](New-Item -Path $Entry -Force)
    $cmd = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $about = @{ DisplayName = 'Recoil'; DisplayVersion = $version; Publisher = 'NXTBIT Games'; DisplayIcon = $Exe; InstallLocation = $Target; UninstallString = "`"$cmd`" /c `"`"$setup`" remove`"" }
    foreach ($name in $about.Keys) { [void](New-ItemProperty -LiteralPath $Entry -Name $name -Value $about[$name] -PropertyType String -Force) }
    foreach ($name in 'NoModify', 'NoRepair') { [void](New-ItemProperty -LiteralPath $Entry -Name $name -Value 1 -PropertyType DWord -Force) }
    [void](New-ItemProperty -LiteralPath $Entry -Name 'EstimatedSize' -Value ([int]($needs / 1KB)) -PropertyType DWord -Force)

    $linked = $true
    try {
        foreach ($link in $Links) { New-Shortcut $link }
    } catch { $linked = $false }

    Say
    if ($version) { Say "Recoil version $version is installed." 'Green' } else { Say 'Recoil is installed.' 'Green' }
    if ($linked) { Say 'It is on your Desktop and in the Start menu.' } else { Say "Windows would not make a shortcut. The game is here: $Exe" 'Yellow' }
    Say 'The first time, Windows may say it does not know the game: choose More info, then Run anyway.'
} catch {
    $code = 1
    Say
    Say 'Recoil could not be installed.' 'Yellow'
    Say "$($_.Exception.Message)" 'Yellow'
    if ([IO.Directory]::Exists($New)) { try { Remove-Folder $New } catch { } }
    if (Test-Game $Target) { Say 'The version you had is still there, and still works.' }
} finally {
    if ($Got -and [IO.File]::Exists($Got)) { Remove-Item -LiteralPath $Got -Force -ErrorAction SilentlyContinue }
}
if ($code -ne 0) { Close-Window $code }
if ($Quiet) { exit 0 }
Say
$answer = Read-Host '  Press Enter to play, or type N and press Enter to close'
if ($answer -notmatch '^\s*n') { Start-Process -FilePath $Exe -WorkingDirectory $Target }
exit 0
