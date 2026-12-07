"""Tiny JSON-over-HTTP helper with retry, shared by the Library and Embedder adapters."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any


class HttpError(Exception):
    pass


def request_json(
    url: str,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    retries: int = 6,
    timeout: float = 120,
) -> dict[str, Any]:
    """GET (no body) or POST (JSON body). Retries 429/5xx and network errors with backoff. `timeout` is per attempt, in seconds."""
    data = json.dumps(body).encode() if body is not None else None
    hdr = {"Content-Type": "application/json", **(headers or {})}
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=hdr)
        last = attempt == retries - 1
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            if e.code in (429, 500, 502, 503, 504) and not last:
                time.sleep(min(2**attempt * 2, 60))
                continue
            raise HttpError(f"HTTP {e.code} from {url.split('?')[0]}: {msg}") from e
        except (urllib.error.URLError, TimeoutError) as e:
            if not last:
                time.sleep(2**attempt)
                continue
            raise HttpError(f"network error: {e}") from e
    raise HttpError("unreachable")
