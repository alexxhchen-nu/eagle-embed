# Registers (or re-registers) a Windows Scheduled Task that runs the Eagle organizer.
# The Eagle app must be running: the task does nothing and exits quietly otherwise.
# Usage:
#   pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1            # register / update both tasks
#   pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1 -Remove    # unregister both
param([switch]$Remove)

$taskName = 'eagle-organize'

if ($Remove) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$taskName'."
    return
}

$pwsh   = (Get-Command pwsh -ErrorAction Stop).Source
$uv     = (Get-Command uv -ErrorAction Stop).Source
# The scripts live in this repository (copy of ~/.agents/skills/eagle-organize, see docs/MIGRATION.md)
$repo   = Split-Path $PSScriptRoot -Parent
$proj   = Join-Path $repo 'skills\eagle-organize'
# After each event-driven pass the watcher runs this command (a JSON list): embed the new images.
$after  = (@('uv', 'run', '--script', (Join-Path $repo 'eagle_embed.py'), 'index') | ConvertTo-Json -Compress)
$script = "$proj\scripts\auto.py"
$logDir = Join-Path $HOME '.local\state\eagle-organize'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'auto.log'

# One pass: tag new images with Jev, name extension-generated names through the local gateway.
# Python runs through uv so the project's dependencies (pyyaml, pillow) always resolve.
$cmd = @"
`$ErrorActionPreference = 'Continue'
if ((Test-Path '$log') -and (Get-Item '$log').Length -gt 1MB) { Move-Item '$log' '$log.old' -Force }
"=== `$(Get-Date -Format s) eagle organize ===" | Out-File -Append -Encoding utf8 '$log'
& '$uv' run --project '$proj' python '$script' *>&1 | Out-File -Append -Encoding utf8 '$log'
"=== exit `$LASTEXITCODE ===" | Out-File -Append -Encoding utf8 '$log'
"@
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))

$action   = New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand $encoded"
# Two triggers: once at logon, then every 15 minutes all day. A repetition cannot be bolted onto a
# logon trigger, so the repeating one is a daily trigger with a one-day duration.
$atLogon  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$everyDay = New-ScheduledTaskTrigger -Daily -At 00:00
$everyDay.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 15) `
                         -RepetitionDuration (New-TimeSpan -Days 1)).Repetition
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($atLogon, $everyDay) -Settings $settings `
    -Principal $principal -Description 'Every 15 min: label new Eagle design images with Jev and rename junk names' -Force | Out-Null

Write-Host "Registered '$taskName': runs auto.py every 15 minutes and at logon."
Write-Host "Log: $log"

# --- the event watcher ---
# A long-lived process that blocks on ReadDirectoryChangesW and runs the organizer the moment a
# new image appears in the Eagle library. Registered as a second task; the 15-minute task above
# stays as a safety net (it also repairs names that the running Eagle app reverts).
$watchTask = 'eagle-organize-watch'
if ($Remove) {
    Unregister-ScheduledTask -TaskName $watchTask -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$watchTask'."
    return
}
$watchLog = Join-Path $logDir 'watch.log'
$watchCmd = @"
`$ErrorActionPreference = 'Continue'
"=== `$(Get-Date -Format s) eagle watcher start ===" | Out-File -Append -Encoding utf8 '$watchLog'
`$env:EAGLE_ORGANIZE_AFTER_PASS = '$after'
& '$uv' run --project '$proj' python '$proj\scripts\watch.py' *>&1 | Out-File -Append -Encoding utf8 '$watchLog'
"=== exit `$LASTEXITCODE ===" | Out-File -Append -Encoding utf8 '$watchLog'
"@
$watchEncoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($watchCmd))
$watchAction = New-ScheduledTaskAction -Execute $pwsh -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand $watchEncoded"
$watchTrigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$watchSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $watchTask -Action $watchAction -Trigger $watchTrigger -Settings $watchSettings `
    -Principal $principal -Description 'Event watcher: runs the Eagle organizer when a new image is added' -Force | Out-Null
Write-Host "Registered '$watchTask': event-driven watcher."
