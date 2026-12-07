"""Eagle auto-organize pipeline: Jev labels images from taxonomy.yaml, tags go on the items, smart folders show them.
Subcommands (run in this order; each is safe to re-run):
  scope                 list how many items are in scope
  classify [--limit N]  ask Jev (two passes per group) for every in-scope item; cached in state/results.json
  propose               turn cached answers into tag decisions -> state/proposal.json + state/report.md (writes nothing to Eagle)
  apply                 snapshot, then write tags, retire old folders/tag groups; writes state/undo-<time>.json
  sync                  make smart folders match taxonomy.yaml
  undo [file]           restore tags and folders from an undo file (latest by default)
The Typesafe key is read from ~/.config/mise/secrets.env (TYPESAFE_API_KEY) and never printed."""
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
import base64, collections, hashlib, io, json, os, subprocess, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TAXFILE = os.path.join(os.path.dirname(HERE), "taxonomy.yaml")
STATE = os.path.expanduser("~/.local/state/eagle-organize")
EAGLE = os.environ.get("EAGLE_SKILL_DIR") or os.path.expanduser("~/.agents/skills/eagle")
os.makedirs(STATE, exist_ok=True)
TAX = yaml.safe_load(open(TAXFILE, encoding="utf-8"))
POL, GROUPS = TAX["policy"], TAX["groups"]
P = lambda n: os.path.join(STATE, n)

def eagle(tool, args, to=120):
    try:
        r = subprocess.run(["node", "scripts/eagle-api-cli.js", "call", tool, "--json", json.dumps(args)],
                           capture_output=True, text=True, cwd=EAGLE, encoding="utf-8", timeout=to)
        return json.loads(r.stdout)
    except Exception as e:
        return {"success": False, "error": str(e)[:100]}

def library_root():
    """Path of the Eagle library. Cached, so it is known even when Eagle is closed."""
    f = P("library-path.txt")
    if os.path.exists(f):
        return open(f, encoding="utf-8").read().strip()
    try:
        import eagle_http as H
        lib = H.library_path()
        open(f, "w", encoding="utf-8").write(lib)
        return lib
    except Exception:
        for p in ("D:/Eagle/eagle-collection",):
            base = os.path.expanduser(p)
            if os.path.isdir(base):
                for d in os.listdir(base):
                    if d.endswith(".library"):
                        lib = os.path.join(base, d); open(f, "w", encoding="utf-8").write(lib); return lib
    return None

def fetch_items_disk():
    """Read the library from disk. Works with Eagle closed: every item has an .info/metadata.json."""
    lib = library_root()
    if not lib: return []
    base = os.path.join(lib, "images")
    dirs = [d for d in os.listdir(base) if d.endswith(".info")]
    def read(d):
        folder = os.path.join(base, d)
        md_path = os.path.join(folder, "metadata.json")
        if not os.path.exists(md_path): return None
        try: it = json.load(open(md_path, encoding="utf-8"))
        except Exception: return None
        stem = it.get("name") or ""
        ext = (it.get("ext") or "jpg").lower()
        it["filePath"] = os.path.join(folder, f"{stem}.{ext}")
        th = os.path.join(folder, f"{stem}_thumbnail.png")
        it["thumbnailPath"] = th if os.path.exists(th) else None
        return it
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as ex:
        return [x for x in ex.map(read, dirs) if x]

def fetch_items():
    """All items. Uses Eagle's own HTTP API when it is up (about 0.15 s), else the node CLI,
    else reads the library from disk so the pipeline still runs with Eagle closed."""
    try:
        import eagle_http as H
        if H.available():
            lib = H.library_path()
            open(P("library-path.txt"), "w", encoding="utf-8").write(lib)
            out = []
            for it in H.list_items():
                img, th = H.item_paths(lib, it)
                it = dict(it); it["filePath"] = img; it["thumbnailPath"] = th
                out.append(it)
            return out
    except Exception: pass
    try:
        d = fetch_items_disk()
        if d: return d
    except Exception: pass
    out, off = [], 0
    while True:
        d = eagle("item_get", {"limit": 500, "offset": off, "fullDetails": True})["data"]
        out += d; off += len(d)
        if len(d) < 500: return out

def folder_index():
    """Folder id -> {name, root}. The CLI returns children as a list; the raw library metadata and
    the REST API return them as a stringified list, so both are normalised here."""
    def norm(nodes):
        import ast
        out = []
        for n in nodes or []:
            n = dict(n)
            kids = n.get("children")
            if isinstance(kids, str):
                try: kids = ast.literal_eval(kids)
                except Exception: kids = []
            n["children"] = kids or []
            out.append(n)
        return out
    # The CLI is the only source with a real hierarchy. The library metadata keeps children as a
    # stringified list that does not always parse, and library/info returns a flat list, so the tree
    # is read from the CLI and cached for the headless runs.
    tree = None
    try:
        tree = norm(eagle("folder_get", {"getAllHierarchy": True, "fullDetails": True})["data"])
    except Exception: tree = None
    cache = P("folder-tree.json")
    if tree:
        try: json.dump(tree, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        except OSError: pass
    elif os.path.exists(cache):
        try: tree = json.load(open(cache, encoding="utf-8"))
        except Exception: tree = []
    byid = {}
    def walk(nodes, root):
        for n in nodes:
            r = root or n["name"]; byid[n["id"]] = {"name": n["name"], "root": r}; walk(n.get("children") or [], r)
    walk(tree, None)
    return byid

def in_scope(items):
    """Images only. Font files are excluded by extension as well as by folder, so a broken folder
    tree can never pull them in."""
    fx = folder_index(); ex = set(TAX["scope"]["exclude_root_folders"]); exts = set(TAX["scope"]["image_ext"])
    bad_ext = set(TAX["scope"].get("exclude_ext", []))
    out = []
    for i in items:
        e = (i.get("ext") or "").lower()
        if e in bad_ext or e not in exts: continue
        if any(fx.get(f, {}).get("root") in ex for f in (i.get("folders") or [])): continue
        out.append(i)
    return out, fx

# ---------------------------------------------------------------- classify
def key():
    for l in open(os.path.expanduser("~/.config/mise/secrets.env"), encoding="utf-8"):
        if l.startswith("TYPESAFE_API_KEY="): return l.split("=", 1)[1].strip()
    raise SystemExit("TYPESAFE_API_KEY missing in ~/.config/mise/secrets.env")

qid = lambda l: "l_" + l.replace("-", "_")
DESIGN_REF = {"type": "noul", "instructions": "Is `image` a design reference (poster, layout, illustration, interface, infographic, map, photo worth keeping), rather than a search results page, an ad banner or a screenshot of text?"}

def sig(g, v):
    return hashlib.sha1(json.dumps([g, v, GROUPS[g]], sort_keys=True).encode()).hexdigest()[:10]

def questions(g, v):
    spec = GROUPS[g]; labels = list(spec["labels"]); labels = labels[::-1] if v == "C" else labels
    hint = "; the page title and site in `source` are weak hints only, the picture decides." if v == "C" else "."
    if spec["kind"] == "choice":
        q = {g: {"type": "choice", "instructions": f"This image is a design inspiration reference. Choose the one {g} that fits best. Judge by what the picture shows{hint}",
                 "criteria": {l: spec["labels"][l] for l in labels}}}
        if spec.get("gate"): q["gate"] = {"type": "noul", "instructions": f"For `image`: {spec['gate']}"}
        if g == "type": q["design_ref"] = DESIGN_REF
        return q
    return {qid(l): {"type": "noul", "instructions": f"Is this true of `image`: {spec['labels'][l]}"} for l in labels}

def prep(it):
    """JPEG for Jev. Prefer the original file over the 320px thumbnail, and upscale rather than
    reject when a side is under Jev's 280px minimum."""
    from PIL import Image
    im = None
    for p in (it.get("filePath"), it.get("thumbnailPath")):
        if p and os.path.exists(p):
            try: im = Image.open(p).convert("RGB"); break
            except Exception: pass
    if im is None: raise ValueError("no readable image file")
    im.thumbnail((1024, 1024))
    if min(im.size) < 280:
        # A very tall or very narrow image: pad to Jev's 280px minimum instead of upscaling,
        # which would push the long side past its 1568px limit.
        w, h = im.size
        canvas = Image.new("RGB", (max(280, w), max(280, h)), "white")
        canvas.paste(im, ((canvas.width - w) // 2, (canvas.height - h) // 2))
        im = canvas
    b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    return base64.b64encode(b.getvalue()).decode()

def dominant_color(it):
    """Label by pixel share: (label, share) or (None, share). Hue buckets after dropping very dark and grey pixels into black/neutral."""
    from PIL import Image
    c = collections.Counter()
    px = []
    for q in (it.get("filePath"), it.get("thumbnailPath")):
        if q and os.path.exists(q):
            try: px = list(Image.open(q).convert("RGB").resize((64, 64)).convert("HSV").get_flattened_data()); break
            except Exception: pass
    if not px: return None, 0
    for h, s_, v in px:
        H, S, V = h * 360 / 255, s_ / 255, v / 255
        if V < 0.22: b = "black"
        elif S < 0.15: b = "neutral"
        elif H < 15 or H >= 345: b = "pink" if V > 0.75 and S < 0.55 else "red"
        elif H < 45: b = "neutral" if S < 0.35 and V >= 0.65 else "brown" if V < 0.65 else "orange"  # pale warm = beige paper
        elif H < 70: b = "yellow"
        elif H < 165: b = "green"
        elif H < 260: b = "blue"
        elif H < 330: b = "pink" if V > 0.75 and S < 0.5 else "purple"
        else: b = "pink"
        c[b] += 1
    chroma = {k: v for k, v in c.items() if k not in ("black", "neutral")}
    if chroma and sum(chroma.values()) / len(px) >= POL["chroma_min"]:
        b, n = max(chroma.items(), key=lambda kv: kv[1])
    else:
        b, n = c.most_common(1)[0]
    return (b if n / len(px) >= POL["color_share"] or (b in chroma) else None), round(n / len(px), 2)

def ask(args):
    it, v, g, data = args
    ref = f"img-{it['id']}"; state = {"image": ref}
    if v == "C": state["source"] = {"title": (it.get("name") or "")[:120], "site": urlparse(it.get("url") or "").netloc}
    body = {"model": "jev-latest", "state": state, "assets": {ref: {"type": "image", "format": "jpg", "data_base64": data}}, "questions": questions(g, v)}
    req = urllib.request.Request("https://api.typesafe.ai/v1/systemone", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "TypeSafe-Danger-Zone-Images": "true"})
    for a in range(4):
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=120).read())["answers"]
            ans = {}
            for k, x in r.items():
                ans[k] = {"choice": x["choice"], "p": x["probabilities"][x["choice"]]} if x["type"] == "choice" else {"p": x["noul"]}
            return it["id"], f"{v}:{g}", {"sig": sig(g, v), "a": ans}
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(2 * (a + 1)); continue
            return it["id"], f"{v}:{g}", {"error": f"HTTP {e.code}"}
        except Exception as e:
            return it["id"], f"{v}:{g}", {"error": type(e).__name__}
    return it["id"], f"{v}:{g}", {"error": "rate limited"}

def cmd_classify(limit=None):
    global KEY; KEY = key()
    items, _ = in_scope(fetch_items()); items = items[:limit] if limit else items
    cache = json.load(open(P("results.json"), encoding="utf-8")) if os.path.exists(P("results.json")) else {}
    jobs = []; imgs = {}
    for it in items:
        for v in "AC":
            for g, spec in GROUPS.items():
                if spec["kind"] == "manual" or spec.get("source") == "pixels": continue
                c = cache.get(it["id"], {}).get(f"{v}:{g}")
                if c and c.get("sig") == sig(g, v) and "a" in c: continue
                jobs.append((it, v, g))
    print(f"{len(items)} items in scope, {len(jobs)} requests to run", flush=True)
    def run(j):
        it = j[0]
        if it["id"] not in imgs:
            try: imgs[it["id"]] = prep(it)
            except Exception as e: imgs[it["id"]] = None; perr[it["id"]] = f"{type(e).__name__}: {e}"[:80]
        if imgs[it["id"]] is None: return it["id"], f"{j[1]}:{j[2]}", {"error": "image unusable"}
        return ask(j + (imgs[it["id"]],))
    t0 = time.time(); errs = collections.Counter()
    with ThreadPoolExecutor(10) as ex:
        for n, (iid, k, r) in enumerate(ex.map(run, jobs), 1):
            cache.setdefault(iid, {})[k] = r
            if "error" in r: errs[r["error"]] += 1
            if n % 500 == 0:
                json.dump(cache, open(P("results.json"), "w", encoding="utf-8")); print(f"  {n}/{len(jobs)} {round(time.time()-t0)}s", flush=True)
    json.dump(cache, open(P("results.json"), "w", encoding="utf-8"))
    print(f"done in {round(time.time()-t0)}s; errors: {dict(errs)}")

# ---------------------------------------------------------------- propose
def cmd_propose():
    items, _ = in_scope(fetch_items()); cache = json.load(open(P("results.json"), encoding="utf-8"))
    auto, review, no_yes, no_no = POL["auto"], POL["review"], POL["tag_yes"], POL["tag_no"]
    out = {}; stats = collections.defaultdict(collections.Counter); counts = collections.Counter(); rv = []
    for it in items:
        r = cache.get(it["id"], {}); tags = set(); why = []
        for g, spec in GROUPS.items():
            if spec["kind"] == "manual": continue
            if spec.get("source") == "pixels":
                try: lab, share = dominant_color(it)
                except Exception: lab, share = None, 0
                if lab and lab in spec["labels"]: tags.add(lab); stats[g][lab] += 1
                else: stats[g]["no dominant color"] += 1
                continue
            a, c = r.get(f"A:{g}"), r.get(f"C:{g}")
            if not a or not c or "a" not in a or "a" not in c:
                why.append(f"{g}: no answer"); stats[g]["no answer"] += 1
                if g == "type": why.append("type missing")
                continue
            a, c = a["a"], c["a"]
            if g == "type":
                if a["design_ref"]["p"] < POL["design_ref_min"] and c["design_ref"]["p"] < POL["design_ref_min"]: why.append("not a design reference")
            if spec.get("gate") and a["gate"]["p"] <= no_no and c["gate"]["p"] <= no_no: stats[g]["gate: skipped"] += 1; continue
            if spec["kind"] == "choice":
                lo = min(a[g]["p"], c[g]["p"])
                if a[g]["choice"] == c[g]["choice"] and lo >= auto: tags.add(a[g]["choice"]); stats[g]["auto"] += 1
                elif a[g]["choice"] == c[g]["choice"] and lo >= review:
                    stats[g]["mid"] += 1; tags.add(a[g]["choice"]); why.append(f"{g}: {a[g]['choice']} {lo:.2f} (applied, please check)")
                else: stats[g]["low"] += 1; why.append(f"{g}: A={a[g]['choice']} C={c[g]['choice']}") if g == "type" else None
            else:
                for l in spec["labels"]:
                    pa, pc = a[qid(l)]["p"], c[qid(l)]["p"]
                    if min(pa, pc) >= no_yes: tags.add(l); stats[g][l] += 1
                    elif max(pa, pc) > no_no: stats[g]["unsure"] += 1
        flag = any(w.startswith(("type", "not a design")) for w in why)
        if flag: tags.add("needs-review")
        tags.add(POL["marker_tag"]); counts["review" if flag else "clean"] += 1
        out[it["id"]] = {"name": it.get("name", "")[:60], "tags": sorted(tags), "why": why}
        if flag: rv.append((it.get("name", "")[:50], "; ".join(why)))
    json.dump(out, open(P("proposal.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    lines = [f"# Eagle organize proposal\n", f"{len(out)} items in scope: {counts['clean']} clean, {counts['review']} need review.\n"]
    for g, c in stats.items(): lines.append(f"- **{g}**: " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
    lines += ["", "## Needs review (first 60)"] + [f"- {n} | {w}" for n, w in rv[:60]]
    open(P("report.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("\n".join(lines[:12])); print("full report:", P("report.md"))

# ---------------------------------------------------------------- apply / undo
def write_item(args):
    iid, tags, folders = args
    try:
        import eagle_http as H
        H.update_item(iid, tags=tags, folders=folders); return
    except Exception: pass
    eagle("item_update", {"items": [{"id": iid, "tags": tags, "folders": folders}]}, to=60)

def cmd_apply(only=None):
    prop = json.load(open(P("proposal.json"), encoding="utf-8")); items = {i["id"]: i for i in fetch_items()}
    if only is not None:
        prop = {k: v for k, v in prop.items() if k in only}
    fx = folder_index(); retire = {fid for fid, f in fx.items() if f["name"] in set(TAX["retire_folders"])}
    ts = time.strftime("%Y%m%d-%H%M%S")
    keep = lambda iid: [t for t in (items[iid].get("tags") or []) if t.startswith("ANKS:")]  # tags written by ANKS ingest stay
    for iid, p in prop.items(): p["tags"] = sorted(set(p["tags"]) | set(keep(iid)))
    undo = {iid: {"tags": items[iid].get("tags") or [], "folders": items[iid].get("folders") or []} for iid in prop}
    json.dump(undo, open(P(f"undo-{ts}.json"), "w", encoding="utf-8")); print("undo file:", P(f"undo-{ts}.json"))
    plan = {iid: (p["tags"], [f for f in (items[iid].get("folders") or []) if f not in retire]) for iid, p in prop.items()}
    def pending():
        cur = {i["id"]: i for i in fetch_items()}
        return [(iid, t, f) for iid, (t, f) in plan.items() if set(cur[iid].get("tags") or []) != set(t) or set(cur[iid].get("folders") or []) != set(f)]
    for rnd in range(6):
        todo = pending(); print(f"round {rnd}: {len(todo)} pending", flush=True)
        if not todo: break
        with ThreadPoolExecutor(15) as ex: list(ex.map(write_item, todo[:150]))
        time.sleep(4)
    # tag groups: labels go into their Eagle tag group (full replacement); retired groups are deleted
    groups = {g["name"]: g["id"] for g in eagle("tag_group_get", {})["data"]}
    ups = [{"id": groups[s["eagle_tag_group"]], "tags": list(s["labels"])} for s in GROUPS.values() if s.get("eagle_tag_group") in groups]
    if ups: print("tag groups:", eagle("tag_group_update", {"tagGroups": ups}).get("message"))
    gone = [groups[n] for n in TAX["retire_tag_groups"] if n in groups]
    if gone: print("retired tag groups:", eagle("tag_group_delete", {"ids": gone}).get("message"))
    print("remaining pending:", len(pending()))

def cmd_undo(path=None):
    path = path or max((P(f) for f in os.listdir(STATE) if f.startswith("undo-")), default=None)
    undo = json.load(open(path, encoding="utf-8")); print("restoring", len(undo), "items from", path)
    for k in range(0, len(undo), 50):
        eagle("item_update", {"items": [{"id": i, **v} for i, v in list(undo.items())[k:k + 50]]}, to=120)
    print("done (tag groups and deleted tag groups are not restored; recreate them from the snapshot if needed)")

if __name__ == "__main__":
    a = sys.argv[1:]; c = a[0] if a else ""
    if c == "scope":
        s, _ = in_scope(fetch_items()); print(len(s), "items in scope")
    elif c == "classify": cmd_classify(int(a[a.index("--limit") + 1]) if "--limit" in a else None)
    elif c == "propose": cmd_propose()
    elif c == "apply": cmd_apply()
    elif c == "sync": sys.exit(subprocess.call([sys.executable, os.path.join(HERE, "sync_smart_folders.py")] + a[1:]))
    elif c == "undo": cmd_undo(a[1] if len(a) > 1 else None)
    else: print(__doc__)
