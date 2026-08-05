# Creates Desktop + Start Menu shortcuts for VRAMHog (windowless launch).
#
# Run from anywhere -- every path is derived from this script's own location, so
# the repository can live wherever you cloned it.
#
#   powershell -ExecutionPolicy Bypass -File install_shortcuts.ps1
#   powershell -ExecutionPolicy Bypass -File install_shortcuts.ps1 -Startup
#   powershell -ExecutionPolicy Bypass -File install_shortcuts.ps1 -Remove

[CmdletBinding()]
param(
    [switch]$Startup,  # also add a shortcut to the Startup folder
    [switch]$Remove    # delete the shortcuts instead of creating them
)

$ErrorActionPreference = "Stop"

$proj = $PSScriptRoot
$icon = Join-Path $proj "assets\vramhog.ico"

$desktop   = [Environment]::GetFolderPath("Desktop")
$startmenu = [Environment]::GetFolderPath("Programs")
$startupdir = [Environment]::GetFolderPath("Startup")

$targets = @(
    (Join-Path $desktop   "VRAMHog.lnk"),
    (Join-Path $startmenu "VRAMHog.lnk")
)
if ($Startup) { $targets += (Join-Path $startupdir "VRAMHog.lnk") }

if ($Remove) {
    # Always sweep the Startup folder on removal, whether or not -Startup was passed.
    foreach ($p in ($targets + (Join-Path $startupdir "VRAMHog.lnk") | Select-Object -Unique)) {
        if (Test-Path $p) { Remove-Item $p -Force; Write-Output "removed $p" }
    }
    return
}

# Find the console-less interpreter. Prefer the one already on PATH so the
# shortcut matches whichever Python has the dependencies installed.
$pyw = $null
$cmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if ($cmd) {
    $pyw = $cmd.Source
} else {
    $py = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($py) {
        $candidate = Join-Path (Split-Path $py.Source -Parent) "pythonw.exe"
        if (Test-Path $candidate) { $pyw = $candidate }
    }
}
if (-not $pyw) {
    Write-Error "Could not find pythonw.exe on PATH. Install Python 3.10+ and re-run."
}
Write-Output "using interpreter: $pyw"

function New-Shortcut($path) {
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($path)
    $sc.TargetPath = $pyw
    $sc.Arguments = "-m vramhog.main"
    $sc.WorkingDirectory = $proj
    if (Test-Path $icon) { $sc.IconLocation = $icon }
    $sc.Description = "VRAMHog - GPU and per-process VRAM widget"
    $sc.WindowStyle = 7
    $sc.Save()
    Write-Output "created $path"
}

foreach ($t in $targets) { New-Shortcut $t }
