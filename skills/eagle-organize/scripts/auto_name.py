"""Automatic naming through the local model gateway (vision).
Usage:
  python auto_name.py [item_id ...]      name the given items (default: every item whose name carries no information)
  python auto_name.py --check            print the proposed names, write nothing
Names follow references/naming-rules.md: lowercase ASCII kebab-case, 3-8 words, unique across the library.
The old name goes into the annotation as "Previous name: ..." so nothing is lost."""
import json, os, re, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import organize as o
import rename as R
import eagle_http

GATEWAY = os.environ.get("EAGLE_NAME_GATEWAY", "http://127.0.0.1:8317/v1")
MODEL = os.environ.get("EAGLE_NAME_MODEL", "max/claude-haiku-5-5")
KEY = re.search(r"apiKey:\s*['\"]?([^\s'\"]+)",
                open(os.path.expanduser("~/.omp/agent/models.yml"), encoding="utf-8").read()).group(1)
PROMPT = ("Name this image for a design-reference library. Reply with the name only, no explanation.\n"
          "Rules: lowercase ASCII letters, digits and hyphens only, 3 to 8 words, no spaces, no underscores, "
          "no parentheses, no number suffixes. Order: main subject first, then the features that tell it apart "
          "(pose, expression, framing, medium). Include text that is clearly readable in the image. Leave out "
          "generic words (image, picture, design, nice), and leave out the type or colour unless they are the "
          "point of the picture. Describe only what is visible.")

def gateway(image_b64):
    # the gateway model is a reasoning model: it needs headroom or it spends every token thinking
    payload = {"model": MODEL, "max_tokens": 1500, "messages": [{"role": "user", "content": [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image_b64}}]}]}
    req = urllib.request.Request(f"{GATEWAY}/chat/completions", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    for a in range(3):
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=180).read())
            return r["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503): time.sleep(3 * (a + 1)); continue
            return ""
        except Exception:
            time.sleep(2); continue
    return ""

def clean(text):
    """Pull the name out of the reply. The model sometimes adds a sentence first, so take the
    first kebab-case phrase of 3 to 8 words anywhere in the text."""
    text = (text or "").strip()
    for cand in re.findall(r"[A-Za-z0-9][A-Za-z0-9 _-]{2,80}", text):
        n = cand.strip().lower().replace(" ", "-").replace("_", "-")
        n = re.sub(r"[^a-z0-9-]+", "-", n).strip("-")
        n = re.sub(r"-{2,}", "-", n)
        if R.OK.match(n): return n
        # too long: try progressively shorter prefixes instead of dropping the answer
        words = [w for w in n.split("-") if w]
        for k in range(len(words), 2, -1):
            short = "-".join(words[:k])
            if R.OK.match(short): return short
    return None

def run(ids=None, check=False):
    """Name the given items, or every in-scope item whose name carries no information.
    Returns {item_id: new_name}. Writes nothing when check=True."""
    scope, _ = o.in_scope(o.fetch_items())          # images only; fonts and asset packs are out of scope
    items = {i["id"]: i for i in scope}
    # names curated by hand are never overwritten by the model
    curated = set()
    op = o.P("rename-order.json")
    if os.path.exists(op):
        curated = set(json.load(open(op, encoding="utf-8")))
    if ids is not None:
        todo = [i for i in ids if i in items and i not in curated]
    else:
        todo = [i["id"] for i in scope if R.needs_rename(i["name"]) and i["id"] not in curated]
    print(f"{len(todo)} items to name", flush=True)
    used = {i["name"] for i in items.values()}
    def work(iid):
        it = items[iid]
        try: img = o.prep(it)
        except Exception: return iid, None
        n = clean(gateway(img))
        if not n: return iid, None
        if n in used: n = f"{n}-{it['id'][-4:].lower()}"
        return iid, n
    with ThreadPoolExecutor(6) as ex: res = list(ex.map(work, todo))
    good = {iid: n for iid, n in res if n}
    print(f"named {len(good)}/{len(todo)}")
    for iid, n in list(good.items())[:10]: print("  ", n, "<-", items[iid]["name"][:30])
    if check or not good: return good
    undo = {iid: {"name": items[iid]["name"], "annotation": items[iid].get("annotation") or ""} for iid in good}
    ts = time.strftime("%Y%m%d-%H%M%S")
    json.dump(undo, open(o.P(f"rename-undo-{ts}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("undo file:", o.P(f"rename-undo-{ts}.json"))
    def ann(iid):
        old, a = items[iid]["name"], items[iid].get("annotation") or ""
        return a if f"Previous name: {old}" in a else f"Previous name: {old}\n{a}".strip()
    for iid, n in good.items():
        # The raw HTTP API silently ignores `name`; only the CLI (Eagle app IPC) renames for real.
        try: o.eagle("item_update", {"items": [{"id": iid, "name": n, "annotation": ann(iid)}]}, to=60)
        except Exception as e: print("write failed", iid, e)
    print("written")
    return good

def main():
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    run(ids or None, "--check" in sys.argv)

if __name__ == "__main__": main()
