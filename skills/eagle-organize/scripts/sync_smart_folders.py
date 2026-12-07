"""Make Eagle smart folders match the skill's taxonomy.yaml: one parent per group, one child per label (rule: tags contain <label>).
Creates missing ones, deletes managed ones whose label was removed. Only touches smart folders whose description
starts with MARK. Never touches items, tags or normal folders.
Usage: python sync_smart_folders.py [--dry]"""
import json, os, subprocess, sys, yaml

STATE = os.path.expanduser("~/.local/state/eagle-organize")
TAX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "taxonomy.yaml")
CWD = os.environ.get("EAGLE_SKILL_DIR") or os.path.expanduser("~/.agents/skills/eagle")
MARK = "[taxonomy] "
DRY = "--dry" in sys.argv
COLORS = {"type": "blue", "color": "pink", "subject": "aqua", "style": "yellow", "review": "red"}

def eagle(tool, args=None):
    cmd = ["node", "scripts/eagle-api-cli.js", "call", tool] + (["--json", json.dumps(args)] if args is not None else [])
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=CWD, encoding="utf-8", timeout=120)
    out = r.stdout.strip() or r.stderr.strip()
    try: return json.loads(out)
    except Exception: raise SystemExit(f"{tool} failed: {out[:300]}")

tax = yaml.safe_load(open(TAX, encoding="utf-8"))["groups"]
existing = eagle("smart_folder_get", {"getAllHierarchy": True, "fullDetails": True})["data"]
flat = []
def walk(nodes, parent=None):
    for n in nodes:
        flat.append({**n, "_parent": parent}); walk(n.get("children", []) or [], n["id"])
walk(existing)
managed = [n for n in flat if (n.get("description") or "").startswith(MARK)]
by_parent = {}
for n in managed: by_parent.setdefault(n["_parent"], {})[n["name"]] = n
roots = by_parent.get(None, {})

log = {"created": [], "deleted": []}
def tag_rule(l): return {"property": "tags", "method": "union", "value": l if isinstance(l, list) else [l]}
def fetch_managed():
    flat.clear(); walk(eagle("smart_folder_get", {"getAllHierarchy": True, "fullDetails": True})["data"])
    m = {}
    for n in flat:
        if (n.get("description") or "").startswith(MARK): m.setdefault(n["_parent"], {})[n["name"]] = n
    return m
for g, spec in tax.items():
    want = list(spec["labels"])
    parent = roots.get(g)
    group_cond = [{"match": "AND", "rules": [tag_rule(want)]}]
    if not parent:
        print(f"create group  {g}")
        if not DRY:
            r = eagle("smart_folder_create", {"smartFolders": [{"name": g, "description": MARK + f"group {g}", "iconColor": COLORS.get(g, "none"), "conditions": group_cond}]})
            if not r.get("success"): raise SystemExit(f"create group {g}: {r}")
            parent = fetch_managed().get(None, {}).get(g)
            log["created"].append(parent["id"])
    elif not DRY:
        eagle("smart_folder_update", {"smartFolders": [{"id": parent["id"], "conditions": group_cond}]})
    kids = by_parent.get(parent["id"], {}) if parent else {}
    new = [l for l in want if l not in kids]
    for l in new: print(f"create label  {g}/{l}")
    if new and not DRY:
        r = eagle("smart_folder_create", {"smartFolders": [
            {"name": l, "description": MARK + spec["labels"][l], "iconColor": COLORS.get(g, "none"), "parent": parent["id"],
             "conditions": [{"match": "AND", "rules": [tag_rule(l)]}]} for l in new]})
        if not r.get("success"): raise SystemExit(f"create labels {g}: {r}")
        log["created"] += [n["id"] for n in fetch_managed().get(parent["id"], {}).values() if n["name"] in new]
    for l, n in kids.items():
        if l not in want:
            print(f"delete label  {g}/{l}")
            if not DRY: eagle("smart_folder_delete", {"ids": [n["id"]]}); log["deleted"].append(n["id"])
for g, n in roots.items():
    if g not in tax:
        print(f"delete group  {g} (and its children)")
        if not DRY: eagle("smart_folder_delete", {"ids": [n["id"]]}); log["deleted"].append(n["id"])

# --- views: smart folders that are not derived from a label (no tag, own conditions) ---
VMARK = "[view] "
views = yaml.safe_load(open(TAX, encoding="utf-8")).get("views") or {}
allflat = fetch_managed()
vflat = {n["name"]: n for n in allflat.get(None, {}).values() if (n.get("description") or "").startswith(VMARK)}
for name, spec in views.items():
    if name in vflat:
        n = vflat[name]
        if n.get("conditions") != spec["conditions"] or n.get("description") != VMARK + spec["description"]:
            print(f"update view   {name}")
            if not DRY: eagle("smart_folder_update", {"smartFolders": [{"id": n["id"], "description": VMARK + spec["description"], "conditions": spec["conditions"]}]})
    else:
        print(f"create view   {name}")
        if not DRY:
            r = eagle("smart_folder_create", {"smartFolders": [{"name": name, "description": VMARK + spec["description"], "conditions": spec["conditions"]}]})
            if not r.get("success"): raise SystemExit(f"create view {name}: {r}")
            log["created"] += [x["id"] for x in fetch_managed().get(None, {}).values() if x["name"] == name]
for name, n in vflat.items():
    if name not in views:
        print(f"delete view   {name}")
        if not DRY: eagle("smart_folder_delete", {"ids": [n["id"]]}); log["deleted"].append(n["id"])

if not DRY: json.dump(log, open(os.path.join(STATE, "smart-folders-last-sync.json"), "w"))
print("dry run, nothing changed" if DRY else f"done: created {len(log['created'])}, deleted {len(log['deleted'])}")
