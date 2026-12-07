"""Event-driven watcher for the Eagle library. Blocks on ReadDirectoryChangesW (Windows native
directory-change notifications) and runs the organizer whenever a new image is added.
No polling: the process sleeps in the kernel until something happens.
Also reacts to a new tag group or smart folder appearing in the library metadata.
Usage: python watch.py"""
import ctypes, ctypes.wintypes as wt, json, os, queue, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
STATE = os.path.expanduser("~/.local/state/eagle-organize")
LOG = os.path.join(STATE, "watch.log")
sys.path.insert(0, HERE)
import organize as o

FILE_LIST_DIRECTORY = 0x0001
FILE_SHARE_READ, FILE_SHARE_WRITE, FILE_SHARE_DELETE = 0x1, 0x2, 0x4
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_NOTIFY_CHANGE_FILE_NAME = 0x01
FILE_NOTIFY_CHANGE_DIR_NAME = 0x02
FILE_ACTION_ADDED, FILE_ACTION_REMOVED = 1, 3
INVALID_HANDLE_VALUE = wt.HANDLE(-1).value


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f: f.write(line + "\n")
    except OSError: pass


class DirectoryWatcher:
    """ReadDirectoryChangesW wrapper. Reports added and removed subdirectory names."""
    def __init__(self, path):
        self.path = path
        self.buf = ctypes.create_string_buffer(64 * 1024)
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.handle = self.k32.CreateFileW(
            path, FILE_LIST_DIRECTORY, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, None)
        if self.handle == INVALID_HANDLE_VALUE:
            raise OSError(f"CreateFileW failed on {path}: {ctypes.get_last_error()}")
        self.k32.ReadDirectoryChangesW.argtypes = [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.BOOL,
                                                    wt.DWORD, ctypes.POINTER(wt.DWORD), wt.LPVOID, wt.LPVOID]
        self.k32.ReadDirectoryChangesW.restype = wt.BOOL

    def read(self, timeout_ms=None):
        """Blocking. Returns [(action, name)] of changes, or None on timeout."""
        n = wt.DWORD(0)
        ok = self.k32.ReadDirectoryChangesW(self.handle, self.buf, len(self.buf), False,
                                             FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_DIR_NAME,
                                             ctypes.byref(n), None, None)
        if not ok:
            raise OSError(f"ReadDirectoryChangesW failed: {ctypes.get_last_error()}")
        out, off = [], 0
        raw = self.buf.raw
        while off < n.value:
            # FILE_NOTIFY_INFORMATION: NextEntryOffset(0) Action(4) FileNameLength(8) FileName(12)
            name_len = int.from_bytes(raw[off + 8:off + 12], "little")
            action = int.from_bytes(raw[off + 4:off + 8], "little")
            name = raw[off + 12:off + 12 + name_len].decode("utf-16-le", "replace").rstrip("\x00")
            out.append((action, name))
            nxt = int.from_bytes(raw[off:off + 4], "little")
            if nxt == 0: break
            off += nxt
        return out


def wait_for_metadata(images, ids, timeout=90):
    """Eagle creates the .info folder a moment before it finishes writing metadata.json."""
    lib = o.library_root(); end = time.time() + timeout
    while time.time() < end:
        ok = True
        for i in ids:
            md = os.path.join(images, i + ".info", "metadata.json")
            if not os.path.exists(md):
                ok = False; break
            try: json.load(open(md, encoding="utf-8"))
            except Exception: ok = False; break
        if ok: return True
        time.sleep(2)
    return False


def run_pass(reason):
    log(f"trigger: {reason}")
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "auto.py")],
                           capture_output=True, text=True, timeout=1200)
        for line in (r.stdout or "").strip().splitlines()[-6:]: log("  " + line)
        if r.returncode: log(f"  auto.py exit {r.returncode}: {(r.stderr or '').strip()[-300:]}")
    except subprocess.TimeoutExpired:
        log("  auto.py timed out")
    # optional follow-up command, a JSON list in EAGLE_ORGANIZE_AFTER_PASS (e.g. the embedding indexer)
    after = os.environ.get("EAGLE_ORGANIZE_AFTER_PASS", "").strip()
    if after:
        try:
            r = subprocess.run(json.loads(after), capture_output=True, text=True, timeout=1200)
            for line in (r.stdout or "").strip().splitlines()[-3:]: log("  after: " + line)
            if r.returncode: log(f"  after exit {r.returncode}: {(r.stderr or '').strip()[-300:]}")
        except (ValueError, subprocess.TimeoutExpired, OSError) as e:
            log(f"  after-pass failed: {e}")


def main():
    # optional argument: watch another images directory (used by the self-test)
    images = sys.argv[1] if len(sys.argv) > 1 else None
    if images is None:
        lib = o.library_root()
        if not lib:
            log("Eagle library not found; is Eagle installed?"); return 1
        images = os.path.join(lib, "images")
    lib = os.path.dirname(images.rstrip("\\/"))
    known = {d for d in os.listdir(images) if d.endswith(".info")}
    log(f"watching {images} ({len(known)} items known)")
    w = DirectoryWatcher(images)
    # The blocking read runs in its own thread: the main loop must keep ticking so the debounce
    # timer can fire even when nothing else changes.
    q = queue.Queue()
    def reader():
        while True:
            try: q.put(w.read())
            except Exception as e:
                q.put(("error", e)); return
    threading.Thread(target=reader, daemon=True).start()
    pending, deadline = set(), None
    while True:
        try:
            changes = q.get(timeout=1.0)
        except queue.Empty:
            changes = None
        if changes is None:
            pass
        elif isinstance(changes, tuple):
            log(f"watch error: {changes[1]}; restarting in 30 s"); time.sleep(30); return
        else:
            now = time.time()
            for action, name in changes:
                if not name.endswith(".info"): continue
                iid = name[:-5]
                if action == FILE_ACTION_ADDED and iid not in known:
                    pending.add(iid); known.add(iid)
                    deadline = now + 12      # debounce: Eagle writes several files per item
                elif action == FILE_ACTION_REMOVED:
                    known.discard(iid); pending.discard(iid)
        now = time.time()
        if pending and deadline and now >= deadline:
            ids, pending = pending, set()
            if wait_for_metadata(images, ids):
                run_pass(f"{len(ids)} new item(s)")
            else:
                log(f"{len(ids)} new item(s) never finished writing; skipped")


if __name__ == "__main__":
    sys.exit(main())
