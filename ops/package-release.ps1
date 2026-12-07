# Builds the two release files into <repo>\release\ :
#   eagle-embed-search-<ver>.eagleplugin      the Eagle plugin (what Eagle's "Pack Plugin" produces: a zip of the plugin folder)
#   eagle-embed-flow-plugin-<ver>.zip         the Flow Launcher plugin (plugin.json, the exe, Images)
# and checks that neither holds anything it should not (secrets, caches, window state, nested archives).
#
#   pwsh -NoProfile -File ops\package-release.ps1
#   pwsh -NoProfile -File ops\package-release.ps1 -SkipTests     # when you have just run the tests
param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem

$repo    = Split-Path $PSScriptRoot -Parent
$eagle   = Join-Path $repo 'adapters\eagle-plugin'
$flow    = Join-Path $repo 'adapters\flow-launcher'
$out     = Join-Path $repo 'release'
$eagleId = (Get-Content (Join-Path $eagle 'public\manifest.json') -Raw | ConvertFrom-Json)
$flowMeta = Get-Content (Join-Path $flow 'plugin.json') -Raw | ConvertFrom-Json
$ver     = $flowMeta.Version
if ($eagleId.version -ne $ver) { throw "Eagle plugin version $($eagleId.version) and Flow plugin version $ver differ; release them together." }

Remove-Item $out -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $out | Out-Null

# --- build ---
Push-Location $eagle
try {
    if (-not (Test-Path node_modules)) { pnpm install --frozen-lockfile; if ($LASTEXITCODE) { throw 'pnpm install failed' } }
    if ($SkipTests) { pnpm run build } else { pnpm run test }
    if ($LASTEXITCODE) { throw 'Eagle plugin build or tests failed' }
} finally { Pop-Location }

$stage = Join-Path $out '_stage'
$flowStage = Join-Path $stage 'flow'
New-Item -ItemType Directory -Force $flowStage | Out-Null
$go = (Get-Command go -ErrorAction Stop).Source
Push-Location $flow
try {
    if (-not $SkipTests) { & $go test -count=1 ./...; if ($LASTEXITCODE) { throw 'go test failed' } }
    $env:GOOS = 'windows'; $env:GOARCH = 'amd64'; $env:CGO_ENABLED = '0'
    & $go build -trimpath -ldflags '-s -w' -o (Join-Path $flowStage $flowMeta.ExecuteFileName) .
    if ($LASTEXITCODE) { throw 'go build failed' }
} finally { Pop-Location; Remove-Item Env:GOOS, Env:GOARCH, Env:CGO_ENABLED -ErrorAction SilentlyContinue }
Copy-Item (Join-Path $flow 'plugin.json') $flowStage
Copy-Item (Join-Path $flow 'Images') $flowStage -Recurse
Copy-Item (Join-Path $repo 'LICENSE') $flowStage

# --- zip with forward slashes, level Optimal, manifest at the root (what Eagle's extractor and Flow's both expect) ---
function New-Zip($dir, $dest) {
    $zip = [System.IO.Compression.ZipFile]::Open($dest, 'Create')
    try {
        Get-ChildItem $dir -Recurse -File | Sort-Object FullName | ForEach-Object {
            $rel = $_.FullName.Substring($dir.Length).TrimStart('\', '/') -replace '\\', '/'
            [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $_.FullName, $rel, 'Optimal')
        }
    } finally { $zip.Dispose() }
}
$eaglePkg = Join-Path $out "eagle-embed-search-$ver.eagleplugin"
$flowPkg  = Join-Path $out "eagle-embed-flow-plugin-$ver.zip"
# Eagle writes window-state.json into the plugin folder at run time (the install is a junction to dist): never ship it.
$eagleStage = Join-Path $stage 'eagle'
Copy-Item (Join-Path $eagle 'dist') $eagleStage -Recurse
Get-ChildItem $eagleStage -Recurse -Include 'window-state.json', '*.log', 'Thumbs.db', '.DS_Store' | Remove-Item -Force
New-Zip $eagleStage $eaglePkg
New-Zip $flowStage $flowPkg
Remove-Item $stage -Recurse -Force

# --- inspect the result ---
$forbidden = '(^|/)(\.git|\.env|node_modules|__pycache__|\.venv)(/|$)|\.(pem|key|p12|pfx|db|log|tmp|zip|7z|rar|tar|gz|map)$|(^|/)(window-state\.json|secrets\.env|serve\.token|credentials\.json)$'
function Test-Zip($path, $mustHave) {
    $z = [System.IO.Compression.ZipFile]::OpenRead($path)
    try {
        $names = $z.Entries | ForEach-Object { $_.FullName }
        $bad = $names | Where-Object { $_ -match $forbidden -or $_ -match '\\' }
        if ($bad) { throw "$([IO.Path]::GetFileName($path)) holds files it should not: $($bad -join ', ')" }
        foreach ($m in $mustHave) { if ($names -notcontains $m) { throw "$([IO.Path]::GetFileName($path)) lacks $m" } }
        '{0}: {1} files, {2:N0} KB' -f [IO.Path]::GetFileName($path), $names.Count, ((Get-Item $path).Length / 1KB)
    } finally { $z.Dispose() }
}
Test-Zip $eaglePkg @('manifest.json', 'index.html', 'logo.png', 'LICENSE', 'THIRD_PARTY_NOTICES.md', '_locales/en.json', '_locales/zh_CN.json', '_locales/zh_TW.json', '_locales/ja_JP.json')
Test-Zip $flowPkg  @('plugin.json', $flowMeta.ExecuteFileName, 'Images/icon.png', 'LICENSE')

$m = [System.IO.Compression.ZipFile]::OpenRead($eaglePkg)
try {
    $e = $m.GetEntry('manifest.json'); $r = New-Object IO.StreamReader($e.Open()); $mj = $r.ReadToEnd() | ConvertFrom-Json; $r.Dispose()
    if ($mj.devTools -eq $true) { throw 'manifest.json has devTools: true; Eagle rejects that' }
    if (-not $mj.id -or -not $mj.name) { throw 'manifest.json needs id and name' }
} finally { $m.Dispose() }

Get-FileHash $eaglePkg, $flowPkg -Algorithm SHA256 | ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } | Tee-Object (Join-Path $out 'SHA256SUMS.txt')
Write-Host "Release files are in $out"
