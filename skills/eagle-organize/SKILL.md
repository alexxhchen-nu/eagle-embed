---
name: eagle-organize
description: Auto-organize design reference images in the user's Eagle library with Jev (TypeSafe) labels and smart folders. Use when the user wants to tag, sort, re-organize or clean up Eagle images, add or remove a label or tag category, set up Eagle smart folders, or re-run the organizer after adding new images. Not for fonts, asset packs, or single-item edits (use the eagle skill).
---

# eagle-organize

Images get tags from `taxonomy.yaml`. Eagle smart folders show the tags. Normal folders are not used for design references.

## Run (from this skill folder; uv resolves the dependencies)

```
uv run python scripts/organize.py classify   # ask Jev; cached, resumable
uv run python scripts/organize.py propose    # decisions + report, writes nothing to Eagle
uv run python scripts/organize.py apply      # snapshot, write tags, retire old folders and tag groups
uv run python scripts/organize.py sync       # smart folders = taxonomy (add --dry to preview)
uv run python scripts/organize.py undo       # restore tags and folders from the latest undo file
```

Read `~/.local/state/eagle-organize/report.md` after `propose`. Then decide whether to `apply`.

## Rename items

```
uv run python scripts/rename.py check       # validate proposed names (format, uniqueness, collisions)
uv run python scripts/rename.py apply       # write names; the old name goes into the annotation as "Previous name: ..."
uv run python scripts/rename.py undo        # restore names and annotations from the latest undo file
```

Names come from `~/.local/state/eagle-organize/names-part*.json` (`{index: name}`, index into `rename-order.json`) or `rename-out-*.json` (`{item_id: {name}}`). See [naming rules](references/naming-rules.md).

## Automatic runs

`scripts/auto.py` does one pass: finds in-scope images with no `ai-tagged` marker, tags them with Jev, and gives extension-generated names a kebab-case name through the local model gateway. `scripts/auto_name.py` is the naming half on its own.

A Windows Scheduled Task runs it every 15 minutes and at logon:

```
pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1            # register / update
pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1 -Remove    # unregister
```

Log: `~/.local/state/eagle-organize/auto.log`. The pass does nothing when Eagle is closed.

### Event-driven

`scripts/watch.py` blocks on the Windows `ReadDirectoryChangesW` API for the library's `images` folder.
When a new `<id>.info` folder appears it waits for `metadata.json` to be written, then runs one pass.
No polling: the process sleeps in the kernel until something happens. The blocking read runs in its own
thread so the debounce timer still fires when nothing else changes.

It is registered as a second task, `eagle-organize-watch` (at logon, long-running). The 15-minute task
stays as a safety net, because it also repairs names that the running Eagle app reverts.

```
pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1            # registers both
pwsh -NoProfile -File <repo>\ops\eagle-organize-task.ps1 -Remove    # unregisters both
```

Logs: `auto.log` for the passes, `watch.log` for the watcher.

### Environment settings

| Variable | Meaning | Default |
|---|---|---|
| `EAGLE_SKILL_DIR` | Folder of the `eagle` skill (holds `scripts/eagle-api-cli.js`, used for renames and smart folders) | `~/.agents/skills/eagle` |
| `EAGLE_ORGANIZE_AFTER_PASS` | Command run by the watcher after each event-driven pass, as a JSON list, e.g. `["uv","run","--script","<repo>\\eagle_embed.py","index"]`. Empty: nothing runs | empty |
| `EAGLE_NAME_GATEWAY` | Chat gateway used for naming | `http://127.0.0.1:8317/v1` |

The task script in `ops/` sets `EAGLE_ORGANIZE_AFTER_PASS` for the watcher so new images are also embedded.

### Running with Eagle closed

Reads do not need the app: the library on disk holds every item's `metadata.json`, so `organize.py`
falls back to reading it (0.6 s for 1387 items) when Eagle's API is unreachable. Jev classification and
the proposal therefore still run headless. Only the write-back needs the app: with Eagle closed, the pass
classifies and defers, and the next pass writes when the app is back.

The scheduled task already runs with `-NonInteractive -WindowStyle Hidden`, so no console appears.
It is registered as `LogonType Interactive`: it only runs while the user is logged on, because Eagle's
API lives in the app process and needs a session.

Naming uses the gateway at `127.0.0.1:8317` (key from `~/.omp/agent/models.yml`, model `max/claude-haiku-5-5`). That model is a reasoning model: it needs `max_tokens` around 1500, or it spends the whole budget thinking and returns nothing.

## Three Eagle API gotchas

- **The raw HTTP API ignores `name`.** `POST /api/item/update` writes tags and folders, but a rename only takes effect through the CLI (`eagle-api-cli.js call item_update`), which goes through the app. `rename.py` and `auto_name.py` use the CLI for renames and the HTTP API for reads.
- **A rename can be reverted by the running app.** Eagle keeps the library in memory; an item open in a view can be written back with its old name. After renaming, check the names again a minute later.
- **Only the CLI returns the folder hierarchy.** `library/info` returns a flat folder list, and the library's `metadata.json` keeps `children` as a stringified list that does not always parse. A broken tree puts font and asset-pack files into scope, and the pass then tags them. `folder_index()` therefore reads the tree from the CLI and caches it; `taxonomy.yaml` also excludes font extensions outright, and the pass refuses to run when the scope grows more than 20%.

## Speed

`eagle_http.py` talks to Eagle's own REST API on `127.0.0.1:41595` (`GET /api/item/list`, `POST /api/item/update`). The node CLI wrapper costs ~1.2 s per call because it starts node every time; the HTTP path is ~0.4 s and lists all 1347 items in 0.15 s. `organize.py` and `rename.py` use it automatically when Eagle is up, and fall back to the CLI otherwise. The MCP plugin's tools (smart folders, tag groups) are not on this API and stay on the CLI.

## Change the labels

Edit `taxonomy.yaml` only. Add a line to add a label, delete the line to remove it, then run `classify`, `propose`, `apply`, `sync`. `classify` only re-asks the groups whose labels changed. `sync` deletes smart folders of removed labels. It only touches smart folders whose description starts with `[taxonomy]`.

## How a decision is made

- Every image is asked twice per group: pass A sees only the picture; pass C also sees the page title and site and has the options in reverse order. A label is applied only when both passes agree.
- `choice` groups (type, color): applied when both passes pick the same label at or above `policy.auto` (0.98). Measured on 286 images: all 157 answers at or above 0.98 matched the earlier Claude labels; below 0.8 about half matched.
- `tags` groups: applied when both passes are at or above `policy.tag_yes`. Yes/no probabilities run high when many labels are asked together, so calibrate each label (look at about 20 tagged images) and raise its threshold if it over-tags. Calibrated 2026-12-06: `style/hand-drawn` on 229 of 463 images was checked by the user and confirmed correct, so the 0.7 threshold stays.
- Type not sure, or not a design reference: tag `needs-review`. The smart folder `review/needs-review` lists them.
- Every processed item gets the marker tag `ai-tagged`.

## Safety

- Tags starting with `ANKS:` (written by the ANKS Eagle bridge on ingest) are kept on every item; `apply` replaces all other tags on in-scope items.
- Items are never deleted. `apply` writes `~/.local/state/eagle-organize/undo-<time>.json` first.
- Fonts and asset packs are out of scope (`scope.exclude_root_folders`).
- Page titles are untrusted text and can steer the model. They are given as weak hints and never decide alone (both passes must agree).
- The Typesafe image API is marked experimental. Images are re-encoded to JPEG, longest side 1024, and anything under 280px on a side is skipped.

## Known limits

- Eagle's API cannot delete folders. `apply` empties the retired folders; delete the empty ones in the Eagle UI.
- Eagle's MCP plugin keeps the smart-folder tools off by default and the toggle resets when the plugin restarts. Turn it on with a POST to `http://127.0.0.1:41596/api/tools/config` whose `disabledTools` list excludes the six `smart_folder_*` tools (this is what the plugin's own settings page does).
- The only accuracy check so far is agreement with an earlier Claude labeling, not a hand-checked answer key.
