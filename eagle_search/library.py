"""Library: where the images come from.

Interface
  images()          -> list[ImageRef]   non-deleted images only, any order
  thumbnail(id)     -> bytes            JPEG, longest side <= MAX_SIDE
  available()       -> bool             can the source be reached right now (never raises)
Errors: LibraryUnavailable when the source cannot be read.
"""
from __future__ import annotations

import io
import urllib.parse
from pathlib import Path
from typing import Protocol

from PIL import Image

from .http import HttpError, request_json
from .types import ImageRef, LibraryUnavailable

IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "gif"}
MAX_SIDE = 1024
AVAILABLE_TIMEOUT = 3  # seconds. available() is a status check, and /health asks it while holding the service lock


class Library(Protocol):
    def images(self) -> list[ImageRef]: ...
    def thumbnail(self, id: str) -> bytes: ...
    def available(self) -> bool: ...


class EagleApi:
    """Reads Eagle through its local HTTP API (Eagle must be running)."""

    def __init__(self, base_url: str = "http://localhost:41595"):
        self._base = base_url

    def _get(self, path: str):
        try:
            return request_json(f"{self._base}{path}", retries=2)
        except HttpError as e:
            raise LibraryUnavailable(str(e)) from e

    def available(self) -> bool:
        try:
            request_json(f"{self._base}/api/application/info", retries=1, timeout=AVAILABLE_TIMEOUT)
            return True
        except HttpError:
            return False

    def images(self) -> list[ImageRef]:
        items = self._get("/api/item/list?limit=1000000")["data"]
        return [
            ImageRef(i["id"], i["name"], i["ext"], f"{i.get('size')}:{i.get('width')}x{i.get('height')}")
            for i in items
            if not i.get("isDeleted") and i.get("ext", "").lower() in IMAGE_EXTS
        ]

    def thumbnail(self, id: str) -> bytes:
        raw = self._get(f"/api/item/thumbnail?id={urllib.parse.quote(id)}")["data"]
        path = Path(raw)
        if not path.exists():  # Eagle returns non-ASCII file names percent-encoded
            path = Path(urllib.parse.unquote(raw))
        return _jpeg(path)


def _jpeg(path: Path) -> bytes:
    with Image.open(path) as im:
        im.seek(0)
        im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
        if im.mode == "RGBA":
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[3])
            im = bg
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return buf.getvalue()
