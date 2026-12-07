"""One automatic pass over the Eagle library. Safe to run repeatedly; it only touches what is new.
  1. finds in-scope images with no `ai-tagged` marker
  2. asks Jev for their labels, writes the tags (uncertain ones get `needs-review`)
  3. gives extension-generated names a kebab-case name via the local model gateway
Usage: python auto.py [--dry]
Run it from a scheduler; see ~/bin/eagle-organize-task.ps1."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import organize as o
import rename as R
import auto_name as A

DRY = "--dry" in sys.argv
LOG = o.P("auto.log")

def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    except OSError: pass

def main():
    # Reads work with Eagle closed (the library is read from disk). Writes need the app.
    try:
        import eagle_http as H
        online = H.available()
    except Exception:
        online = False
    scope, _ = o.in_scope(o.fetch_items())
    # guard: a broken scope filter once pulled 400 font files into the pass. Refuse a big jump.
    cf = o.P("scope-count.txt"); prev = int(open(cf).read()) if os.path.exists(cf) else 0
    if prev and len(scope) > prev * 1.2:
        log(f"scope jumped from {prev} to {len(scope)}, refusing to run; check the folder filter")
        return
    open(cf, "w", encoding="utf-8").write(str(len(scope)))
    untagged = [i["id"] for i in scope if "ai-tagged" not in (i.get("tags") or [])]
    junk = [i["id"] for i in scope if R.needs_rename(i["name"])]
    log(f"scope {len(scope)}, untagged {len(untagged)}, junk-named {len(junk)}, eagle {'up' if online else 'down'}")
    if untagged:
        o.cmd_classify()
        o.cmd_propose()
        if DRY:
            log("dry run: tags not written")
        elif online:
            o.cmd_apply(only=set(untagged))
            log(f"tagged {len(untagged)} new items")
        else:
            log(f"classified {len(untagged)} new items; write-back deferred until Eagle is open")
    if junk and not online:
        log(f"{len(junk)} items would be renamed; deferred until Eagle is open")
    elif junk:
        if DRY:
            log(f"dry run: {len(junk)} items would be renamed")
        else:
            good = A.run(junk)
            log(f"renamed {len(good)} of {len(junk)} junk-named items")
    log("pass done")

if __name__ == "__main__": main()
