---
title: A service restarted through its scheduled task kept running the old code
date: 2026-12-08
category: workflow-issues
module: ops (scheduled tasks for serve and the watcher)
problem_type: workflow_issue
component: tooling
symptoms:
  - "New routes answer 404 or do nothing after a restart"
  - "Stop-ScheduledTask then Start-ScheduledTask leaves a start log line missing"
  - "Start-ScheduledTask returns at once and the service never comes up"
  - "A health check right after start fails for a minute or more on a busy machine"
root_cause: wrong_api
resolution_type: workflow_improvement
severity: medium
tags: [windows, scheduled-task, uv, restart, verification]
---

# A service restarted through its scheduled task kept running the old code

## Problem
`serve` and the library watcher run as scheduled tasks whose action is `pwsh -> uv run -> python`. After changing code, `Stop-ScheduledTask` stopped the pwsh wrapper but the `uv` and `python` children stayed alive on the old code. The task still counted as running, so `Start-ScheduledTask` was ignored (`MultipleInstances = IgnoreNew`). The reverse also bit: killing the process tree and starting the task in the same breath made the start land while the task still read as running, so nothing started.

## Solution
1. Find the real processes by command line (`Get-CimInstance Win32_Process`, match the script name) and end the whole tree: `uv`, then its `python` children.
2. Read the task state until it is `Ready`.
3. `Start-ScheduledTask`.
4. Verify against the new code, not just liveness: call a route that only the new code has (or read the newest `watching ...` line in the log). `/health` alone proves nothing about which version answers.
5. On a loaded machine allow minutes, not seconds: `serve` took about 100 s to answer after a start while the CPU sat at 100 %.

## Prevention
- Never trust `Running` as "running the new code".
- Wait for the state to change before the next command that depends on it.
- A bare `python` shim can block on mise's install lock while another tool installs; scripts that must run now can call the mise Python executable by path.

## Related
- `ops/eagle-embed-serve-task.ps1`, `ops/eagle-organize-task.ps1`
