# Runs the settings-dialog layout check in Electron 22.3.7 (Eagle 4.0's own Chromium 108) for several window sizes.
# Needs a built plugin (pnpm run build in adapters/eagle-plugin). Downloads Electron once into $env:EAGLE_ELECTRON_DIR
# (default D:\tmp\electron22\app; the C: drive is nearly full).  Exit code 1 when any setup fails.
param([string]$ElectronDir = $(if ($env:EAGLE_ELECTRON_DIR) { $env:EAGLE_ELECTRON_DIR } else { 'D:\tmp\electron22\app' }))
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$exe = Join-Path $ElectronDir 'electron.exe'

if (-not (Test-Path $exe)) {
    $zip = Join-Path (Split-Path $ElectronDir -Parent) 'electron-v22.3.7-win32-x64.zip'
    New-Item -ItemType Directory -Force (Split-Path $zip -Parent) | Out-Null
    Invoke-WebRequest 'https://registry.npmmirror.com/-/binary/electron/22.3.7/electron-v22.3.7-win32-x64.zip' -OutFile $zip
    Expand-Archive $zip $ElectronDir -Force
}
if (-not (Test-Path (Join-Path $here '..\..\adapters\eagle-plugin\dist\index.html'))) { throw 'Build the plugin first: pnpm run build in adapters/eagle-plugin' }

$bad = 0
$resultFile = Join-Path $env:TEMP 'c108-result.txt'
foreach ($c in @(@('file', 'DARK', 1100, 760), @('plugin', 'DARK', 920, 620), @('plugin', 'LIGHT', 520, 480), @('plugin', 'LIGHT', 420, 480))) {
    Remove-Item $resultFile -ErrorAction SilentlyContinue
    $env:C108_RESULT = $resultFile
    # Electron is a GUI-subsystem exe: its stdout is not a pipe, so the result comes back through a file, and each run has a deadline.
    $p = Start-Process -FilePath $exe -ArgumentList @("`"$here`"", $c[0], $c[1], "$($c[2])", "$($c[3])") -PassThru
    if (-not $p.WaitForExit(60000)) { Get-Process electron -ErrorAction SilentlyContinue | Stop-Process -Force; Write-Host "TIMEOUT $($c -join ' ')"; $bad++; continue }
    if (-not (Test-Path $resultFile)) { Write-Host "NO RESULT $($c -join ' ')"; $bad++; continue }
    $json = (Get-Content $resultFile -Raw).Substring(7) | ConvertFrom-Json
    Write-Host ("{0} {1} {2}x{3}: scrollW={4} clientW={5} failures={6}" -f $json.mode, $json.theme, $c[2], $c[3], $json.scrollW, $json.clientW, ($json.failures -join '; '))
    if ($json.failures.Count) { $bad++ }
}
Get-Process electron -ErrorAction SilentlyContinue | Stop-Process -Force
if ($bad) { Write-Host "FAILED: $bad setup(s)"; exit 1 }
Write-Host 'OK: all setups pass in Chromium 108'
