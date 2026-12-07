"""Show what the Eagle organizer has done. Run with: mise run eagle
Usage: python status.py [--apply]   --apply runs one pass first, then prints the status."""
import collections, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import organize as o
import rename as R

if "--apply" in sys.argv:
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto.py")],
                       capture_output=True, text=True, timeout=1800)
    for line in (r.stdout or "").strip().splitlines()[-4:]: print("  " + line)

items = o.fetch_items()
scope, fx = o.in_scope(items)
tags = collections.Counter(t for i in items for t in (i.get("tags") or []))
untagged = [i for i in scope if "ai-tagged" not in (i.get("tags") or [])]
junk = [i for i in scope if R.needs_rename(i["name"])]
review = [i for i in scope if "needs-review" in (i.get("tags") or [])]
mine = {}
for f in ("names-part0.json", "names-part1.json", "names-part2.json"):
    p = o.P(f)
    if os.path.exists(p): mine.update(json.load(open(p, encoding="utf-8")))
order = json.load(open(o.P("rename-order.json"), encoding="utf-8")) if os.path.exists(o.P("rename-order.json")) else []
byid = {i["id"]: i for i in items}
curated = sum(1 for iid, n in zip(order, [mine[str(k)] for k in range(1, len(order) + 1)]) if iid in byid and byid[iid]["name"] == n)

print()
print("  Eagle library")
print(f"    items                 {len(items)}")
print(f"    design references     {len(scope)}   (fonts and asset packs are out of scope)")
print()
print("  Organizer")
print(f"    tagged                {tags['ai-tagged']}   of {len(scope)}")
print(f"    need your review      {len(review)}")
print(f"    not tagged yet        {len(untagged)}")
print(f"    junk names left       {len(junk)}")
print(f"    curated names kept    {curated} of {len(order)}")
print()
counts = collections.Counter(t for i in scope for t in (i.get("tags") or []))
top = [t for t in counts if t not in ("ai-tagged", "needs-review")]
print("  Labels")
for g in ("type", "color", "subject", "style"):
    lab = [t for t in top if t in o.TAX["groups"][g]["labels"]]
    print(f"    {g:8} " + "  ".join(f"{t} {counts[t]}" for t in lab))
print()
for f in ("auto.log", "watch.log"):
    p = o.P(f)
    if os.path.exists(p):
        lines = open(p, encoding="utf-8", errors="replace").read().strip().splitlines()
        if lines:
            print(f"  {f}: {lines[-1][:100]}")
print()
