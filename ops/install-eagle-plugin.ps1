# Installs the Semantic Search plugin into Eagle by linking the repository folder into Eagle's Plugins
# folder, so edits in adapters/eagle-plugin take effect after a plugin reload (no copy to keep in step).
# Eagle reads its Plugins folder at start-up: restart Eagle after installing or removing.
#
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1            # install (junction)
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1 -Copy      # install as a plain copy instead
#   pwsh -NoProfile -File <repo>\ops\install-eagle-plugin.ps1 -Remove    # uninstall (removes only the link or copy)
param([switch]$Remove, [switch]$Copy)
$ErrorActionPreference = 'Stop'

$repo    = Split-Path $PSScriptRoot -Parent
$source  = Join-Path $repo 'adapters\eagle-plugin'
$id      = (Get-Content (Join-Path $source 'manifest.json') -Raw | ConvertFrom-Json).id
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

if ($Copy) {
    Copy-Item $source $target -Recurse -Force -Exclude 'test'
    Write-Host "Copied to $target"
} else {
    New-Item -ItemType Junction -Path $target -Target $source | Out-Null
    Write-Host "Linked $target -> $source"
}
Write-Host "Restart Eagle, then open the plugin panel (P) and choose 'Semantic Search'."
