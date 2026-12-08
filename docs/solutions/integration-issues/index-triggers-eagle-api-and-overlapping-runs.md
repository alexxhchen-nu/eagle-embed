---
title: Indexing missed new images when Eagle's local API was down, and overlapping runs fought each other
date: 2026-12-08
category: integration-issues
module: eagle_search, ops (index triggers)
problem_type: integration_issue
component: service_object
symptoms:
  - "index reports network error WinError 10061 although Eagle is running and port 41595 has a listener"
  - "/health says eagle: false"
  - "A tagging pass dies with KeyError: 'data' and skips the rename step"
  - "PermissionError writing report.md when two passes start together"
  - "New images added while Eagle's API was down are never embedded"
root_cause: async_timing
resolution_type: code_fix
severity: high
tags: [eagle, index, lock, event-driven, scheduled-task, sleep]
---

# Indexing missed new images when Eagle's local API was down, and overlapping runs fought each other

## Problem
Embedding new images depends on Eagle's local HTTP API (port 41595). Three separate things went wrong together:

1. The API stopped answering. A process owned the port but every connection was refused, so `index`, the rename step and `/health` all failed. The cause was not determined (see Not established). Recovery that worked: end every Eagle process, wait until none is left, start Eagle again.
2. Work was started by two doorbells: a 15 minute timer and a watcher that reacts to new images. Only the watcher ran `index`, so an image added during the outage was skipped until some later image arrived. When both fired at once they raced on the same state files.
3. A helper returned an error dict when Eagle did not answer, and the caller indexed `["data"]` without looking: `KeyError`, and the rest of the pass (rename) never ran.

## What did not work
- Closing the Eagle window: it only goes to the tray, the process and the dead listener stay.
- Starting Eagle straight after killing it: the new instance meets the old one still exiting, treats itself as a second instance and quits. Zero Eagle processes after the first relaunch.
- A timer as a safety net: it ran into the outage too (`eagle down`, nothing done) and cost a wake-up every 15 minutes for nothing.

## Solution
- **Events and a manual button, no timer.** Doorbells are: a new image appears (directory watcher), logon, wake from sleep (Task Scheduler event trigger, System log, provider `Microsoft-Windows-Power-Troubleshooter`, EventID 1, one minute delay so Eagle can bring its API back), and the plugin's "Index new images" button or `index` by hand. `ops/eagle-organize-task.ps1` registers them.
- **Every doorbell ends in the same `index`**, which is idempotent: it embeds only images that are new or changed, so a run with nothing new costs no API call.
- **One lock for every caller.** `eagle_search/lock.py` (`one_index_at_a_time`, exclusive lock file `<db>.lock`, released when the process ends even if it crashes). The CLI waits its turn; the service tries once and answers `409 busy`.
- **Honest status.** The service reports `state`, `total`, `todo`, `embedded`, `failed`, `reason` (`eagle`, `embedder`, `other`). The tagging pass logs `tagged 9 of 12` and leaves an `unfinished` marker instead of claiming success.
- **Bounded retry of the same event.** A pass that did not finish is retried at 30 s, 2 min and 5 min, then waits for the next event.
- **Check the shape at the boundary.** The tag-group step now looks at whether Eagle answered before reading `data`.

## Prevention
- Anything that needs Eagle's API must treat "no answer" as a normal state: report it, keep what is done, let the next event finish. Never index a reply you have not checked.
- A second trigger for the same job needs a lock first, then the trigger.
- Restart Eagle by ending all its processes, confirming none remain, then launching it once.

## Not established
- Why the API stopped. Eagle's log shows it stopping its API at sleep and starting it at resume, and the outage began after a restart, so sleep and resume are suspects. Not proven. If it comes back, read `%APPDATA%\Eagle\log.log` around the last `start api server` line first.
- The wake-from-sleep trigger is registered and its subscription is correct, but it has not yet fired on a real wake.

## Related
- `docs/DESIGN.md` section 4 (index routes)
- `tests/test_lock.py`, `tests/test_settings_api.py` (index route cases)
