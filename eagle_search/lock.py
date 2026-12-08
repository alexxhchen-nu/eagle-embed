"""Cross-process lock: only one index run at a time against one database.

Interface
  one_index_at_a_time(db, wait=1200)   context manager; holds the lock for the body of the `with`
    wait > 0   keep trying for that many seconds (the command line: the later run waits for the earlier one),
               then give up with sys.exit("another index run is still going; gave up waiting for it")
    wait = 0   try once; raise IndexBusy at once when someone else holds the lock (the service: it answers "busy")
The lock is an exclusive lock on `<db>.lock` and is released when the process ends, even if it crashes.
"""
from __future__ import annotations

import contextlib
import sys
import time
from pathlib import Path
from typing import IO


class IndexBusy(Exception):
    """Another index run holds the lock and the caller asked not to wait."""


def _lock(f: IO[bytes]) -> None:
    """Take an exclusive lock on the open file without waiting; raises OSError when someone else holds it."""
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def one_index_at_a_time(db: Path, wait: float = 1200):
    """Indexing has three doorbells now (the library watcher, the logon and wake-up catch-up, you by hand),
    and two syncs against one store must never overlap. The later one waits for the earlier one, which leaves it
    nothing to do. The lock lives next to the database and is released when the process ends, even if it crashes."""
    end, told = time.monotonic() + wait, False
    with open(Path(db).with_name(Path(db).name + ".lock"), "a+b") as f:
        while True:
            try:
                _lock(f)
                break
            except OSError:
                if wait <= 0:
                    raise IndexBusy("another index run holds the lock") from None
                if time.monotonic() >= end:
                    sys.exit("another index run is still going; gave up waiting for it")
                if not told:
                    print("another index run is going; waiting for it to finish", flush=True)
                    told = True
                time.sleep(min(2, max(0.05, end - time.monotonic())))
        yield
