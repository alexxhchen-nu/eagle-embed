# Registers a Windows Scheduled Task that starts `eagle_embed.py serve` at logon and restarts it if it dies,
# so the Eagle plugin and the Flow Launcher plugin always find the service.
# Runs hidden, as you, only while you are logged on. Log: ~/.local/state/eagle-embed/serve.log
#
#   pwsh -NoProfile -File <repo>\ops\eagle-embed-serve-task.ps1            # register (and start now)
#   pwsh -NoProfile -File <repo>\ops\eagle-embed-serve-task.ps1 -Remove    # unregister and stop
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$taskName = 'eagle-embed-serve'

if ($Remove) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed '$taskName'."
    return
}

$pwsh   = (Get-Command pwsh -ErrorAction Stop).Source
$uv     = (Get-Command uv -ErrorAction Stop).Source
$repo   = Split-Path $PSScriptRoot -Parent
$script = Join-Path $repo 'eagle_embed.py'
$logDir = Join-Path $HOME '.local\state\eagle-embed'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'serve.log'

$cmd = @"
`$ErrorActionPreference = 'Continue'
if ((Test-Path '$log') -and (Get-Item '$log').Length -gt 1MB) { Move-Item '$log' '$log.old' -Force }
"=== `$(Get-Date -Format s) serve start ===" | Out-File -Append -Encoding utf8 '$log'
& '$uv' run --script '$script' serve *>&1 | Out-File -Append -Encoding utf8 '$log'
"=== `$(Get-Date -Format s) serve exit `$LASTEXITCODE ===" | Out-File -Append -Encoding utf8 '$log'
"@
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))

$action   = New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand $encoded" -WorkingDirectory $repo
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description 'Local HTTP interface for Eagle semantic search (127.0.0.1 only)' -Force | Out-Null
Write-Host "Registered '$taskName'. Log: $log"
Start-ScheduledTask -TaskName $taskName
Write-Host "Started."
