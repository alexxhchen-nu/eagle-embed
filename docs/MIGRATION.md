# Migration notes: moving the Eagle tooling into this repository

Goal: one repository holds everything that belongs to the Eagle search and organizing system, with
nothing important living only in `~/.agents/skills` or `~/bin`. This file records what exists, what was
copied, what was changed in the copies, and how to cut over. **The live system has not been changed.**
Copies only; the originals still run.

Written 2026-12-07.

## 1. Inventory

| Item | Live location | In this repo | Status |
|---|---|---|---|
| `eagle-organize` skill: `SKILL.md`, `taxonomy.yaml`, `pyproject.toml`, `uv.lock`, `references/`, `scripts/` (auto, auto_name, eagle_http, organize, rename, status, sync_smart_folders, watch) | `~/.agents/skills/eagle-organize` (untracked by the skills git repo) | `skills/eagle-organize/` | copied, adapted |
| Task registration script (registers `eagle-organize` and `eagle-organize-watch`) | `~/bin/eagle-organize-task.ps1` | `ops/eagle-organize-task.ps1` | copied, adapted |
| AI Action template `00_OrganizeTaxonomy.eagleaction` | `D:\Eagle\appdata\Plugins\ai-action\templates\zh_CN\` (inside Eagle's plugin folder, which a plugin reinstall can overwrite) | `assets/ai-action/` | copied |
| Embedding hook in the watcher | hard-coded in the live `watch.py` | replaced by an environment hook in the copy | adapted |
| `eagle` skill (Eagle's MCP command-line client, `scripts/eagle-api-cli.js`) | `~/.agents/skills/eagle` | not copied | external dependency, see section 3 |
| Runtime state: Jev classification cache, undo files, `names-part*.json`, logs | `~/.local/state/eagle-organize/` | not copied | state, not source |
| Secrets: `TYPESAFE_API_KEY`, `GEMINI_API_KEY` | `~/.config/mise/secrets.env` | not copied | never committed |
| Gateway key read by `auto_name.py` | `~/.omp/agent/models.yml` | not copied | never committed |
| Scheduled tasks `eagle-organize` (every 15 min and at logon) and `eagle-organize-watch` (at logon, long-running) | Windows Task Scheduler, pointing at `~/.agents/skills/eagle-organize` | registered from `ops/` after cutover | not yet re-registered |

## 2. What was changed in the copies

| File | Change | Why |
|---|---|---|
| `skills/eagle-organize/scripts/watch.py` | The hard-coded call to `~/dev/projects/eagle-embed/eagle_embed.py index` became a generic hook: run the JSON list in `EAGLE_ORGANIZE_AFTER_PASS` if set | The organizer must not know about the embedder; the seam is one environment variable. A skill installed on its own still works with the variable empty |
| `skills/eagle-organize/scripts/organize.py`, `sync_smart_folders.py` | The `eagle` skill folder comes from `EAGLE_SKILL_DIR`, default `~/.agents/skills/eagle` | Removes a hard-coded path without changing behaviour |
| `skills/eagle-organize/SKILL.md` | Commands are `uv run python scripts/...` from the skill folder; task script path is `<repo>\ops\...`; new table of environment settings | The old paths pointed at `~/.agents/skills/eagle-organize` |
| `ops/eagle-organize-task.ps1` | `$proj` is `<repo>\skills\eagle-organize`, found from the script's own location; the watcher command sets `EAGLE_ORGANIZE_AFTER_PASS` to `uv run --script <repo>\eagle_embed.py index` | Registers tasks that run from the repository and embed new images after tagging |

Unchanged: all logic in `organize.py`, `auto.py`, `auto_name.py`, `rename.py`, `status.py`, `eagle_http.py`; `taxonomy.yaml`; `uv.lock`.

## 3. Dependencies the organizer still has outside this repo

- The `eagle` skill at `~/.agents/skills/eagle` (renames and smart folders go through its CLI). Not ours to copy; point `EAGLE_SKILL_DIR` elsewhere if it moves.
- `~/.local/state/eagle-organize/` for state; the `uv` and mise Python runtimes.
- `TYPESAFE_API_KEY` (Jev) in `secrets.env`; the local gateway on `127.0.0.1:8317` and its key in `~/.omp/agent/models.yml`.
- Eagle running with its local API on `41595`.

## 4. Agent skills in this bundle

`skills/` holds two skills: `eagle-embed` (new, how to search) and `eagle-organize` (the copy). The skills CLI
finds `skills/*/SKILL.md` in a repository (`npx skills add . --list` lists both), so the bundle can be installed from a clone with
`npx skills add . -g -y` (installing from the private GitHub URL was not tried). Installing copies only the skill folders: `eagle-embed` tells the
agent to run the tool from `EAGLE_EMBED_HOME`, and `eagle-organize` is self-contained apart from section 3.

## 5. Verified and not verified

Verified:
- All eight copied scripts compile (`py_compile`).
- `ops/eagle-organize-task.ps1` parses without errors; the `EAGLE_ORGANIZE_AFTER_PASS` value it builds is valid JSON and Python reads it back as the intended command.
- The skills CLI discovers the skills in this repository.

Not verified (would touch live state, so not done):
- The copied `watch.py` and `auto.py` have not been run against the live Eagle library.
- The task script has not been run, so the tasks are not registered from the new paths.
- The environment hook has not been exercised by a real new image.

## 6. Cutover (not executed; needs a go-ahead)

1. Back up the live skill: copy `~/.agents/skills/eagle-organize` to `~/.agents/skills-archive/eagle-organize.pre-migration`.
2. Stop the watcher: `Stop-ScheduledTask eagle-organize-watch`, then end the `watch.py` python process.
3. Run `pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1`. It re-registers both tasks (`-Force`) with repository paths.
4. Check `~/.local/state/eagle-organize/watch.log` for a new `watching ...` line and `auto.log` for a clean pass.
5. Add one test image to Eagle and confirm `watch.log` shows `trigger: 1 new item(s)` followed by `after: ... done`.
6. Make the skills one copy: replace `~/.agents/skills/eagle-organize` with a junction to `<repo>\skills\eagle-organize`, and add one for `eagle-embed`. This follows the machine rule that every agent sees the single tree in `~/.agents/skills`.
7. Keep `~/bin/eagle-organize-task.ps1` until step 5 passes; then delete it or turn it into a one-line forwarder to the repo script.

Rollback: re-run the old `~/bin/eagle-organize-task.ps1` (it re-registers the tasks against `~/.agents/skills/eagle-organize`) and restore the folder from the backup in step 1.

## 7. Open points

- The repository is named `eagle-embed` but now also holds the organizer. Rename (for example `eagle-tools`) before publishing anything.
- The 15-minute `auto.py` safety-net pass does not run `index`. Running `index` there too would catch missed events at almost no cost (an unchanged library makes no Gemini calls). Not done.
- The AI Action template lives in Eagle's plugin folder; copy it again if you edit it there.
