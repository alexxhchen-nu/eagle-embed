"""Fast Eagle HTTP client. Uses Eagle's own REST API on 127.0.0.1:41595 instead of the node CLI wrapper,
which costs ~1.2 s per call (node startup) versus ~0.4 s here.
Endpoints used: GET /api/item/list, POST /api/item/update, GET /api/library/info.
The MCP plugin's tools (smart folders, tag groups) stay on the CLI: they are not exposed on this API."""
import json, os, urllib.request, urllib.error

BASE = os.environ.get("EAGLE_API_BASE", "http://localhost:41595/api")


def _get(path, timeout=30):
    with urllib.request.urlopen(f"{BASE}/{path.lstrip('/')}", timeout=timeout) as r:
        return json.loads(r.read())


def _post(path, body, timeout=30):
    req = urllib.request.Request(f"{BASE}/{path.lstrip('/')}", data=json.dumps(body).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def library_path():
    return _get("library/info")["data"]["library"]["path"]


def list_items(limit=4000, timeout=60):
    """All items with id, name, ext, tags, folders, annotation, url, width, height."""
    return _get(f"item/list?limit={limit}", timeout=timeout)["data"]


def item_paths(lib, item):
    """(image_path, thumbnail_path) on disk for an item.
    The file keeps its original name after an Eagle rename, so the .info folder is listed
    instead of guessing from the current item name."""
    d = os.path.join(lib, "images", f"{item['id']}.info")
    try: entries = os.listdir(d)
    except OSError: return None, None
    ext = (item.get("ext") or "jpg").lower()
    thumbs = [e for e in entries if e.endswith("_thumbnail.png")]
    imgs = [e for e in entries if e.lower().endswith("." + ext) and not e.endswith("_thumbnail.png")]
    if not imgs: imgs = [e for e in entries if e.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")) and not e.endswith("_thumbnail.png")]
    img = os.path.join(d, imgs[0]) if imgs else None
    th = os.path.join(d, thumbs[0]) if thumbs else None
    return img, th


def update_item(item_id, **fields):
    """Write name/tags/folders/annotation/url/star. Only the given fields are sent."""
    body = {"id": item_id}
    body.update({k: v for k, v in fields.items() if v is not None})
    return _post("item/update", body)


def available():
    try:
        _get("application/info", timeout=5); return True
    except Exception:
        return False
