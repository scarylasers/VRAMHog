# Builds dist\VRAMHog.exe and prints the SHA-256 to publish alongside it.
#
#   powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# The hash printed here is of the LOCAL build. After uploading a release asset,
# download it back and re-hash that file -- that is the number that belongs in
# README.md and docs/index.html.

[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $py = (Get-Command python.exe).Source
    Write-Output "python: $py"

    # Verify the icon, never regenerate it. assets\vramhog.ico is a designed
    # asset; rebuilding it here would silently replace hand-tuned frames with a
    # plain downscale. Run assets\make_icon.py by hand after changing the art.
    & $py assets\make_icon.py --check
    if ($LASTEXITCODE -ne 0) { throw "icon check failed" }

    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "tests failed - not building" }

    if (Test-Path build) { Remove-Item build -Recurse -Force }
    if (Test-Path dist)  { Remove-Item dist  -Recurse -Force }

    & $py -m PyInstaller VRAMHog.spec --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

    $exe = Join-Path $PSScriptRoot "dist\VRAMHog.exe"
    if (-not (Test-Path $exe)) { throw "expected $exe to exist" }

    # Smoke test. A frozen build can fail in ways the test suite cannot see --
    # missing hidden imports, an entry script that breaks relative imports, a
    # data file that didn't get bundled. All of those show up as "launches, then
    # dies", so launch it and check it is still alive a few seconds later.
    # VRAMHog is single-instance: a second launch hands off to the running copy
    # and exits 0. If a source build is already running, the smoke test below
    # would read that clean exit as a crash. Catch it here with a clear message.
    $running = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
        Where-Object { $_.CommandLine -like "*vramhog*" }
    if ($running) {
        throw "A source copy of VRAMHog is already running (PID $($running.ProcessId)). " +
              "Stop it first -- the smoke test cannot tell its handoff from a crash."
    }

    Write-Output "smoke test: launching the exe..."
    $proc = Start-Process $exe -PassThru
    Start-Sleep -Seconds 12
    $alive = Get-Process -Id $proc.Id -ErrorAction SilentlyContinue
    $crashed = Get-Process VRAMHog -ErrorAction SilentlyContinue |
        Where-Object { $_.MainWindowTitle -match "exception|error" }
    Get-Process VRAMHog -ErrorAction SilentlyContinue | Stop-Process -Force
    if (-not $alive) { throw "smoke test failed: the exe exited on its own" }
    if ($crashed)    { throw "smoke test failed: the exe showed an error dialog" }
    Write-Output "smoke test: OK"

    $size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
    $hash = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
    Write-Output ""
    Write-Output "built  : $exe"
    Write-Output "size   : $size MB"
    Write-Output "sha256 : $hash"
}
finally {
    Pop-Location
}
