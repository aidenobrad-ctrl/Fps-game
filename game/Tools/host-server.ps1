# What Host Server.bat opens: a window that runs a private server on this PC and shows the code
# friends join with. The server is the game itself, without a picture; it writes what it is doing
# to a small file (see Server/Unity/HostStatus.cs), which this window reads.
#
#   host-server.ps1                     the window
#   host-server.ps1 -MakeCopy           only makes game\Builds\Recoil-for-friends.zip
#   host-server.ps1 -Picture FILE.png   draws the window into a picture without showing it, for checking its looks;
#                    -Seconds N         after running a real server in it for so long
param([switch]$MakeCopy, [string]$Picture = '', [int]$Seconds = 0, [string]$Exe = '')

$ErrorActionPreference = 'Stop'
$Game = Split-Path $PSScriptRoot
$Top = Split-Path $Game
$Builds = Join-Path $Game 'Builds'
if (-not $Exe) { $Exe = Join-Path $Builds 'Recoil\Recoil.exe' }
$Folder = Join-Path $Builds 'host'
$StatusFile = Join-Path $Folder 'status.json'
$StopFile = Join-Path $Folder 'stop'
$ChoiceFile = Join-Path $Folder 'choice.txt'
$ServerLog = Join-Path $Folder 'server.log'
$Zip = Join-Path $Builds 'Recoil-for-friends.zip'

# ------------------------------------------------------------------ the copy for friends

if ($MakeCopy) {
    $stage = Join-Path $Builds 'ForFriends'
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    $copy = Join-Path $stage 'Recoil'
    Copy-Item -LiteralPath (Split-Path $Exe) -Destination $copy -Recurse
    # Only the game: not this PC's logs, and nothing for running servers.
    Get-ChildItem -LiteralPath $copy -File | Where-Object { $_.Extension -eq '.log' -or $_.Name -eq 'Start matchmaking server.bat' } | Remove-Item -Force
    Get-ChildItem -LiteralPath $copy -Directory | Where-Object { $_.Name -like '*DoNotShip*' -or $_.Name -like '*BackUpThisFolder*' } | Remove-Item -Recurse -Force
    # What puts it on their PC, with an icon on the Desktop.
    $install = Join-Path $PSScriptRoot 'Install Recoil.bat'
    if (Test-Path -LiteralPath $install) { Copy-Item -LiteralPath $install -Destination $stage }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
    [IO.Compression.ZipFile]::CreateFromDirectory($stage, $Zip)
    Remove-Item -LiteralPath $stage -Recurse -Force
    exit 0
}

# ------------------------------------------------------------------ the window

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Dark = [Drawing.Color]::FromArgb(11, 15, 22)
$Panel = [Drawing.Color]::FromArgb(20, 27, 38)
$Line = [Drawing.Color]::FromArgb(44, 56, 74)
$White = [Drawing.Color]::FromArgb(240, 244, 250)
$Grey = [Drawing.Color]::FromArgb(150, 162, 180)
$Blue = [Drawing.Color]::FromArgb(56, 198, 255)
$Red = [Drawing.Color]::FromArgb(255, 122, 104)

$Modes = @(
    @('Team Deathmatch', 'tdm'), @('Free-for-All', 'ffa'), @('Duel (1 v 1)', 'duel'), @('Elimination', 'elimination'),
    @('Domination', 'domination'), @('Hardpoint', 'hardpoint'), @('Gun Game', 'gungame'))
$Maps = @(@('Crossroads (up to 12)', 'crossroads'), @('Lattice (up to 12)', 'lattice'), @('Saltworks (up to 8)', 'saltworks'), @('Relay Yard (up to 6)', 'relay_yard'), @('Kiln (up to 4)', 'kiln'))
# These two maps have no zones to hold.
$NoZones = @('kiln', 'relay_yard')
$ZoneModes = @('domination', 'hardpoint')

function New-Text([string]$text, [int]$x, [int]$y, [int]$w, [int]$h, [float]$size, $color, [string]$style = 'Regular', [string]$align = 'MiddleLeft') {
    $label = New-Object Windows.Forms.Label
    $label.Text = $text
    $label.SetBounds($x, $y, $w, $h)
    $label.Font = New-Object Drawing.Font('Segoe UI', $size, [Drawing.FontStyle]$style)
    $label.ForeColor = $color
    $label.BackColor = [Drawing.Color]::Transparent
    $label.TextAlign = $align
    $label.UseMnemonic = $false
    return $label
}

function New-Button([string]$text, [int]$x, [int]$y, [int]$w, [int]$h, [bool]$main) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $text
    $button.SetBounds($x, $y, $w, $h)
    $button.FlatStyle = 'Flat'
    $button.FlatAppearance.BorderSize = 1
    $button.Cursor = 'Hand'
    if ($main) {
        $button.Font = New-Object Drawing.Font('Segoe UI', 12, [Drawing.FontStyle]::Bold)
        $button.BackColor = $Blue; $button.ForeColor = $Dark; $button.FlatAppearance.BorderColor = $Blue
    } else {
        $button.Font = New-Object Drawing.Font('Segoe UI', 10)
        $button.BackColor = $Panel; $button.ForeColor = $White; $button.FlatAppearance.BorderColor = $Line
    }
    return $button
}

function New-Choice([int]$x, [int]$y, [int]$w, $choices) {
    $box = New-Object Windows.Forms.ComboBox
    $box.SetBounds($x, $y, $w, 28)
    $box.DropDownStyle = 'DropDownList'
    $box.FlatStyle = 'Flat'
    $box.Font = New-Object Drawing.Font('Segoe UI', 11)
    $box.BackColor = $Panel
    $box.ForeColor = $White
    # Drawn here, because Windows draws its own in white.
    $box.DrawMode = 'OwnerDrawFixed'
    $box.ItemHeight = 24
    $box.Add_DrawItem({
        param($from, $e)
        $back = $Panel
        if ($e.State -band [Windows.Forms.DrawItemState]::Selected -and -not ($e.State -band [Windows.Forms.DrawItemState]::ComboBoxEdit)) { $back = $Line }
        $brush = New-Object Drawing.SolidBrush($back)
        $e.Graphics.FillRectangle($brush, $e.Bounds)
        $brush.Dispose()
        if ($e.Index -ge 0) {
            $flags = [Windows.Forms.TextFormatFlags]::VerticalCenter -bor [Windows.Forms.TextFormatFlags]::NoPrefix
            [Windows.Forms.TextRenderer]::DrawText($e.Graphics, [string]$from.Items[$e.Index], $from.Font, $e.Bounds, $White, $flags)
        }
    })
    foreach ($choice in $choices) { [void]$box.Items.Add($choice[0]) }
    $box.SelectedIndex = 0
    return $box
}

$Form = New-Object Windows.Forms.Form
$Form.Text = 'Recoil Host Server'
$Form.ClientSize = New-Object Drawing.Size(560, 560)
$Form.StartPosition = 'CenterScreen'
$Form.FormBorderStyle = 'FixedSingle'
$Form.MaximizeBox = $false
$Form.BackColor = $Dark
$Form.ForeColor = $White
if (Test-Path -LiteralPath $Exe) { try { $Form.Icon = [Drawing.Icon]::ExtractAssociatedIcon($Exe) } catch { } }

$Heading = New-Text 'CODE FOR YOUR FRIENDS' 30 22 500 24 10 $Blue 'Bold' 'MiddleCenter'
$Code = New-Text '' 20 48 520 74 34 $White 'Bold' 'MiddleCenter'
$Code.Font = New-Object Drawing.Font('Consolas', 38, [Drawing.FontStyle]::Bold)
$Code.Cursor = 'Hand'
$News = New-Text '' 30 124 500 44 10 $Grey 'Regular' 'TopCenter'
$Copy = New-Button 'COPY CODE' 30 176 245 50 $true
$Play = New-Button 'PLAY' 285 176 245 50 $true

$Rule = New-Object Windows.Forms.Label
$Rule.SetBounds(30, 246, 500, 1)
$Rule.BackColor = $Line
$ModeText = New-Text 'Mode' 30 260 100 20 9 $Grey
$Mode = New-Choice 30 282 245 $Modes
$MapText = New-Text 'Map' 285 260 100 20 9 $Grey
$Map = New-Choice 285 282 245 $Maps
$Bots = New-Object Windows.Forms.CheckBox
$Bots.Text = 'Bots fill the empty places'
$Bots.SetBounds(30, 322, 245, 32)
$Bots.Font = New-Object Drawing.Font('Segoe UI', 10)
$Bots.Checked = $true
# Only there when something was changed since the server started.
$Again = New-Button 'Restart with these' 285 322 245 32 $false
$Again.Visible = $false

$Rule2 = New-Object Windows.Forms.Label
$Rule2.SetBounds(30, 370, 500, 1)
$Rule2.BackColor = $Line
$WhoText = New-Text 'IN THE GAME NOW' 30 382 300 20 9 $Blue 'Bold'
$Who = New-Text '' 30 404 500 66 11 $White 'Regular' 'TopLeft'

$Friends = New-Button 'Make a copy of the game for friends' 30 488 330 42 $false
$Stop = New-Button 'Stop server' 370 488 160 42 $false

$Form.Controls.AddRange(@($Heading, $Code, $News, $Copy, $Play, $Rule, $ModeText, $Mode, $MapText, $Map, $Bots, $Again, $Rule2, $WhoText, $Who, $Friends, $Stop))

# ------------------------------------------------------------------ the server

$script:Server = $null
$script:Started = [DateTime]::MinValue
$script:Copied = ''
$script:Port = 7777
$script:Copying = $null
$script:Holding = [DateTime]::MinValue      # until when a message stays up

function Set-News([string]$text, $color = $Grey, [int]$seconds = 0) {
    $News.Text = $text
    $News.ForeColor = $color
    $script:Holding = (Get-Date).AddSeconds($seconds)
}

function Set-Code([string]$text, [bool]$isCode) {
    $size = 38
    if (-not $isCode) { $size = 20 }
    if ($Code.Font.Size -ne $size) { $Code.Font = New-Object Drawing.Font('Consolas', $size, [Drawing.FontStyle]::Bold) }
    $Code.Text = $text
    foreach ($button in $Copy, $Play) {
        $button.Enabled = $isCode
        $button.BackColor = $(if ($isCode) { $Blue } else { $Panel })
        $button.FlatAppearance.BorderColor = $(if ($isCode) { $Blue } else { $Line })
    }
}

function Copy-Code {
    if (-not $Copy.Enabled -or $Picture) { return $false }
    try { [Windows.Forms.Clipboard]::SetText($Code.Text); return $true } catch { return $false }
}

function Test-Running { return $script:Server -ne $null -and -not $script:Server.HasExited }

function Stop-Server {
    if (-not (Test-Running)) { return }
    # Asked first, so that everybody playing is told; then, if need be, made to.
    try { Set-Content -LiteralPath $StopFile -Value 'stop' -Encoding ASCII } catch { }
    if (-not $script:Server.WaitForExit(4000)) { try { $script:Server.Kill(); [void]$script:Server.WaitForExit(2000) } catch { } }
}

function Start-Server {
    if (-not (Test-Path -LiteralPath $Exe)) {
        Set-Code 'NOT BUILT YET' $false
        Set-News 'Close this window and double-click Update: it builds the game. Then open Host Server again.' $Red
        $Friends.Enabled = $false
        $Stop.Enabled = $false
        return
    }
    # A game built before there were codes would only sit there: say so at once.
    if (-not (Test-Path -LiteralPath (Join-Path (Split-Path $Exe) 'version.txt'))) {
        Set-Code 'TOO OLD' $false
        Set-News 'The game built on this PC is from before codes. Close this window, double-click Update, and open Host Server again.' $Red
        $Friends.Enabled = $false
        $Stop.Enabled = $false
        return
    }
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    foreach ($old in $StatusFile, $StopFile) { if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Force } }
    $modeId = $Modes[$Mode.SelectedIndex][1]
    $mapId = $Maps[$Map.SelectedIndex][1]
    Set-Content -LiteralPath $ChoiceFile -Value "$modeId $mapId $($Bots.Checked)" -Encoding ASCII
    $arguments = "-batchmode -nographics -server -share-code -mode $modeId -map $mapId -code-file `"$StatusFile`" -stop-file `"$StopFile`" -parent $PID -logFile `"$ServerLog`""
    if ($Bots.Checked) { $arguments += ' -bots' }
    $script:Server = Start-Process -FilePath $Exe -ArgumentList $arguments -WorkingDirectory (Split-Path $Exe) -WindowStyle Hidden -PassThru
    $script:Started = Get-Date
    $script:Copied = ''
    Set-Code 'STARTING...' $false
    Set-News 'If Windows asks whether Recoil may use the network, choose Allow.'
    $Who.Text = ''
    $Again.Visible = $false
    $Stop.Text = 'Stop server'
}

function Read-Status {
    try {
        if (-not (Test-Path -LiteralPath $StatusFile)) { return $null }
        return Get-Content -LiteralPath $StatusFile -Raw -ErrorAction Stop | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Show-Status {
    if ($script:Copying -ne $null -and $script:Copying.HasExited) {
        $made = $script:Copying.ExitCode -eq 0 -and (Test-Path -LiteralPath $Zip)
        $script:Copying = $null
        $Friends.Enabled = $true
        $Friends.Text = 'Make a copy of the game for friends'
        if ($made) {
            Set-News 'Recoil-for-friends.zip is ready. Send it to them: they unzip it, double-click Install Recoil, and type in your code.' $White 20
            Start-Process explorer -ArgumentList "/select,`"$Zip`""
        } else {
            Set-News 'The copy could not be made. Is the zip open somewhere, or the disk full?' $Red 15
        }
    }

    if ($script:Server -eq $null) { return }
    $status = Read-Status
    if (-not (Test-Running)) {
        $script:Server = $null
        Set-Code 'STOPPED' $false
        $Who.Text = ''
        $Stop.Text = 'Start server'
        $Again.Visible = $false
        if ($status -ne $null -and $status.state -eq 'stopped') { Set-News 'Nobody can join until it is started again.' }
        else { Set-News "The server stopped by itself. What happened is in $ServerLog" $Red }
        return
    }
    if ($status -eq $null -or $status.state -eq 'starting') {
        if ($status -eq $null -and ((Get-Date) - $script:Started).TotalSeconds -gt 45) {
            Set-Code 'NO CODE YET' $false
            Set-News 'The server is taking very long. If the game is older than this window, double-click Update first.' $Red
        }
        return
    }
    if ($status.state -eq 'failed') {
        Stop-Server
        $script:Server = $null
        Set-Code 'NOT RUNNING' $false
        Set-News $status.problem $Red
        $Stop.Text = 'Try again'
        return
    }

    $script:Port = $status.port
    if ($Code.Text -ne $status.code) { Set-Code $status.code $true }
    if ($script:Copied -ne $status.code) {
        $script:Copied = $status.code
        $done = Copy-Code
        $text = 'Send it to your friends. In the game they press Play and type it under Join a friend.'
        if ($done) { $text = 'Copied: just paste it to your friends. In the game they press Play and put it under Join a friend.' }
        if ($status.reach -eq 'network') { $text = 'There is no internet, so this code only works on this network.' }
        Set-News $text
    } elseif ($News.Text -ne '' -and $script:Holding -gt [DateTime]::MinValue -and (Get-Date) -gt $script:Holding -and $News.ForeColor -ne $Grey) {
        Set-News 'In the game your friends press Play and put the code under Join a friend.'
    }

    $names = @($status.players)
    $text = 'Nobody yet.'
    if ($names.Count -gt 0) { $text = $names -join ',  ' }
    if ($status.bots -gt 0) { $text += "   (and $($status.bots) bots)" }
    $Who.Text = "$text`n$($status.mode)  on  $($status.map)"
}

# A mode with zones needs a map that has some.
function Repair-Map {
    if ($NoZones -contains $Maps[$Map.SelectedIndex][1] -and $ZoneModes -contains $Modes[$Mode.SelectedIndex][1]) { $Map.SelectedIndex = 0 }
}

function Update-Again { $Again.Visible = Test-Running }

# ------------------------------------------------------------------ the buttons

$Copy.Add_Click({ if (Copy-Code) { Set-News 'Copied. Paste it to your friends.' $White 4 } })
$Code.Add_Click({ if (Copy-Code) { Set-News 'Copied. Paste it to your friends.' $White 4 } })
$Play.Add_Click({ Start-Process -FilePath $Exe -WorkingDirectory (Split-Path $Exe) -ArgumentList "-connect 127.0.0.1:$($script:Port) -nointro" })
$Mode.Add_SelectedIndexChanged({
    if ($Modes[$Mode.SelectedIndex][1] -eq 'duel') { $Map.SelectedIndex = 3 }
    Repair-Map
    Update-Again
})
$Map.Add_SelectedIndexChanged({
    Repair-Map
    Update-Again
})
$Bots.Add_CheckedChanged({ Update-Again })
$Again.Add_Click({ $Again.Visible = $false; Set-Code 'RESTARTING...' $false; $Form.Refresh(); Stop-Server; Start-Server })
$Stop.Add_Click({
    if (Test-Running) { Set-Code 'STOPPING...' $false; $Form.Refresh(); Stop-Server; Show-Status } else { Start-Server }
})
$Friends.Add_Click({
    $Friends.Enabled = $false
    $Friends.Text = 'Making the copy, about a minute...'
    $script:Copying = Start-Process powershell -WindowStyle Hidden -PassThru -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -MakeCopy"
    $null = $script:Copying.Handle
})

$Clock = New-Object Windows.Forms.Timer
$Clock.Interval = 400
$Clock.Add_Tick({ Show-Status })

# As it was last time.
if (Test-Path -LiteralPath $ChoiceFile) {
    $choice = "$(Get-Content -LiteralPath $ChoiceFile -TotalCount 1)".Split(' ')
    for ($i = 0; $i -lt $Modes.Count; $i++) { if ($choice.Count -gt 0 -and $Modes[$i][1] -eq $choice[0]) { $Mode.SelectedIndex = $i } }
    for ($i = 0; $i -lt $Maps.Count; $i++) { if ($choice.Count -gt 1 -and $Maps[$i][1] -eq $choice[1]) { $Map.SelectedIndex = $i } }
    if ($choice.Count -gt 2) { $Bots.Checked = $choice[2] -ne 'False' }
}

if ($Picture) {
    $Form.StartPosition = 'Manual'
    $Form.Location = New-Object Drawing.Point(-4000, -4000)
    $Form.ShowInTaskbar = $false
    $Form.Show()
    if ($Seconds -gt 0) {
        Start-Server
        $end = (Get-Date).AddSeconds($Seconds)
        while ((Get-Date) -lt $end) { [Windows.Forms.Application]::DoEvents(); Show-Status; Start-Sleep -Milliseconds 100 }
    } else {
        Set-Code 'K7QF-2M9X-4RTP' $true
        Set-News 'Copied: just paste it to your friends. In the game they press Play and put it under Join a friend.'
        $Who.Text = "Alex,  Sam   (and 8 bots)`nTeam Deathmatch  on  Crossroads"
    }
    $image = New-Object Drawing.Bitmap($Form.Width, $Form.Height)
    $Form.DrawToBitmap($image, (New-Object Drawing.Rectangle(0, 0, $Form.Width, $Form.Height)))
    $image.Save($Picture)
    Stop-Server
    if ($Seconds -gt 0) { Show-Status; Write-Output "Afterwards: $($Code.Text) | $($News.Text) | $($Stop.Text)" }
    $Form.Close()
    exit 0
}

$Form.Add_Shown({ $Form.Activate(); Start-Server; $Clock.Start() })
$Form.Add_FormClosing({
    $Clock.Stop()
    if (Test-Running) { Set-Code 'STOPPING...' $false; $Form.Refresh(); Stop-Server }
})
[void]$Form.ShowDialog()
