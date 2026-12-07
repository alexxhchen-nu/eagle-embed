# Installs the Semantic Search plugin into Eagle by linking the BUILT plugin folder (adapters/eagle-plugin/dist)
# into Eagle's Plugins folder, so a rebuild takes effect after a plugin reload (no copy to keep in step).
# The plugin is a Vite + React app: this script builds it first (pnpm install when node_modules is missing, then
# pnpm run build). Use -NoBuild to link a dist that is already built.
# Eagle reads its Plugins folder at start-up: restart Eagle after installing or removing.
#
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1            # build + install (junction)
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1 -Copy      # build + install as a plain copy instead
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1 -NoBuild   # link the dist that is already built
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1 -Remove    # uninstall (removes only the link or copy)
param([switch]$Remove, [switch]$Copy, [switch]$NoBuild)
$ErrorActionPreference = 'Stop'

$repo    = Split-Path $PSScriptRoot -Parent
$project = Join-Path $repo 'adapters\eagle-plugin'
$source  = Join-Path $project 'dist'
$id      = (Get-Content (Join-Path $project 'public\manifest.json') -Raw | ConvertFrom-Json).id
$plugins = Join-Path $env:APPDATA 'Eagle\Plugins'
$target  = Join-Path $plugins $id

if (-not (Test-Path $plugins)) { throw "Eagle's Plugins folder not found: $plugins" }

function Remove-Installed($path) {
    if (-not (Test-Path $path)) { return }
    $item = Get-Item $path -Force
    if ($item.LinkType) { cmd /c rmdir "`"$path`"" | Out-Null }   # a junction: never touch the target's files
    else { Remove-Item $path -Recurse -Force }
}

Remove-Installed $target
if ($Remove) { Write-Host "Removed '$id' from $plugins. Restart Eagle."; return }

if (-not $NoBuild) {
    Push-Location $project
    try {
        if (-not (Test-Path 'node_modules')) { pnpm install --frozen-lockfile; if ($LASTEXITCODE) { throw 'pnpm install failed' } }
        pnpm run build
        if ($LASTEXITCODE) { throw 'pnpm run build failed' }
    } finally { Pop-Location }
}
if (-not (Test-Path (Join-Path $source 'manifest.json'))) { throw "No built plugin at $source. Run without -NoBuild." }

if ($Copy) {
    Copy-Item $source $target -Recurse -Force
    Write-Host "Copied to $target"
} else {
    New-Item -ItemType Junction -Path $target -Target $source | Out-Null
    Write-Host "Linked $target -> $source"
}
Write-Host "Restart Eagle, then open the plugin panel (P) and choose 'Semantic Search'."
