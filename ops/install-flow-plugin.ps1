# Builds the Flow Launcher plugin (Go, one exe, no runtime) and installs it into Flow's Plugins folder.
# Flow reads plugins at start-up: restart Flow Launcher afterwards (or run `Restart Flow Launcher` in Flow).
#
#   pwsh -NoProfile -File <repo>\ops\install-flow-plugin.ps1            # build + install
#   pwsh -NoProfile -File <repo>\ops\install-flow-plugin.ps1 -Remove    # uninstall
param([switch]$Remove)
$ErrorActionPreference = 'Stop'

$repo    = Split-Path $PSScriptRoot -Parent
$source  = Join-Path $repo 'adapters\flow-launcher'
$meta    = Get-Content (Join-Path $source 'plugin.json') -Raw | ConvertFrom-Json
$target  = Join-Path $env:APPDATA 'FlowLauncher\Plugins\EagleEmbedSearch'

if (-not (Test-Path (Split-Path $target -Parent))) { throw "Flow Launcher's Plugins folder not found: $(Split-Path $target -Parent)" }

if (Test-Path $target) { Remove-Item $target -Recurse -Force }
if ($Remove) { Write-Host "Removed $target. Restart Flow Launcher."; return }

$go = (Get-Command go -ErrorAction Stop).Source
New-Item -ItemType Directory -Force -Path $target | Out-Null
Push-Location $source
try {
    & $go test ./... | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'go test failed; not installing' }
    & $go build -trimpath -ldflags '-s -w' -o (Join-Path $target $meta.ExecuteFileName) .
    if ($LASTEXITCODE -ne 0) { throw 'go build failed' }
} finally { Pop-Location }
Copy-Item (Join-Path $source 'plugin.json') $target
Copy-Item (Join-Path $source 'Images') $target -Recurse
Write-Host "Installed to $target (keyword: $($meta.ActionKeyword)). Restart Flow Launcher."
