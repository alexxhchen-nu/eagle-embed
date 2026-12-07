"""Apply kebab-case names produced by the naming agents. Usage:
  python rename.py check            validate rename-out-*.json (format, duplicates, collisions with existing names)
  python rename.py apply            write names to Eagle; the old name goes into the annotation ("Previous name: ...") and an undo file is saved
  python rename.py undo [file]      restore names and annotations from an undo file (latest by default)
Name rules: lowercase a-z 0-9 and hyphens, 3 to 8 words, unique across the library."""
import glob, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.argv, args = sys.argv[:1], sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import organize as o

S = o.STATE
OK = re.compile(r"^[a-z0-9]+(-[a-z0-9]+){2,7}$")

JUNK = re.compile(
    r"^(Pin on .*"                                   # extension-generated board names
    r"|\(\d+\) Pinterest"                          # page-title capture
    r"|Home|Art|Pinterest|Image|Search Results Page|Untitled.*"
    r"|This contains an image.*"                     # extension-generated description
    r"|.* on (Twitter|X|Instagram|Threads|Reddit|Facebook|Pinterest|小红书|微博)$"
    r"|.{0,5})$", re.I)

def needs_rename(name):
    """True when the current name carries no information about the item."""
    return bool(JUNK.match((name or "").strip()))

def load_out():
    """Accepts either {id: {name}} files (rename-out-*.json) or {index: name} files (names-part*.json)."""
    out = {}
    order = json.load(open(os.path.join(S, "rename-order.json"), encoding="utf-8"))
    for f in sorted(glob.glob(os.path.join(S, "rename-out-*.json"))):
        out.update(json.load(open(f, encoding="utf-8")))
    for f in sorted(glob.glob(os.path.join(S, "names-part*.json"))):
        for idx, n in json.load(open(f, encoding="utf-8")).items():
            iid = order[int(idx) - 1]
            out.setdefault(iid, {"name": n})
    return out

def validate(out, items):
    # a name already set on the item itself is not a collision
    existing = {i["name"] for iid, i in items.items() if iid not in out}
    good, bad, seen = {}, [], {}
    for iid, v in out.items():
        n = v.get("name")
        if not n: bad.append((iid, "no name: " + (v.get("reason") or ""))); continue
        if iid not in items: bad.append((iid, "unknown id")); continue
        if not OK.match(n): bad.append((iid, f"format: {n}")); continue
        if n in seen or n in existing: bad.append((iid, f"duplicate: {n}")); continue
        seen[n] = iid; good[iid] = n
    return good, bad

def cmd_check():
    items = {i["id"]: i for i in o.fetch_items()}; out = load_out()
    todo = json.load(open(os.path.join(S, "rename-todo.json"), encoding="utf-8"))
    missing = [t["id"] for t in todo if t["id"] not in out]
    good, bad = validate(out, items)
    print(f"{len(out)} answers: {len(good)} valid, {len(bad)} problems, {len(missing)} ids missing")
    for b in bad[:40]: print("  ", b[0], items.get(b[0], {}).get("name", "")[:25], "|", b[1])
    return good, bad

def cmd_apply():
    items = {i["id"]: i for i in o.fetch_items()}; good, bad = validate(load_out(), items)
    undo = {i: {"name": items[i]["name"], "annotation": items[i].get("annotation") or ""} for i in good}
    ts = time.strftime("%Y%m%d-%H%M%S"); uf = os.path.join(S, f"rename-undo-{ts}.json")
    json.dump(undo, open(uf, "w", encoding="utf-8"), ensure_ascii=False); print("undo file:", uf)
    def new_ann(i):
        old, a = items[i]["name"], items[i].get("annotation") or ""
        return a if f"Previous name: {old}" in a else (f"Previous name: {old}\n{a}".strip())
    def write(i):
        # The raw HTTP API silently ignores `name`; only the CLI (Eagle app IPC) renames for real.
        o.eagle("item_update", {"items": [{"id": i, "name": good[i], "annotation": new_ann(i)}]}, to=60)
    def pending():
        cur = {i["id"]: i for i in o.fetch_items()}; return [i for i in good if cur[i]["name"] != good[i]]
    for rnd in range(6):
        todo = pending(); print(f"round {rnd}: {len(todo)} pending", flush=True)
        if not todo: break
        with ThreadPoolExecutor(15) as ex: list(ex.map(write, todo[:150]))
        time.sleep(4)
    print("remaining:", len(pending()), "| skipped (see check):", len(bad))

def cmd_undo(path=None):
    path = path or max(glob.glob(os.path.join(S, "rename-undo-*.json")))
    undo = json.load(open(path, encoding="utf-8"))
    for k in range(0, len(undo), 50):
        o.eagle("item_update", {"items": [{"id": i, **v} for i, v in list(undo.items())[k:k + 50]]}, to=120)
    print("restored", len(undo), "names from", path)

if __name__ == "__main__":
    if args and args[0] == "check": cmd_check()
    elif args and args[0] == "apply": cmd_apply()
    elif args and args[0] == "undo": cmd_undo(args[1] if len(args) > 1 else None)
    else: print(__doc__)
