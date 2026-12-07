"""check: a live self-test of an embedder configuration (base URL, key, model, dimension).

Embeds a text query and two solid-colour images (red, blue), then verifies:
  - every vector has the configured dimension and unit length;
  - the query "a solid red image" is closer to the red image than to the blue one
    (proves text and images share one space).
Costs three embeddings (a fraction of a cent).
"""
from __future__ import annotations

import io
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .embedder import Embedder


@dataclass
class CheckResult:
    ok: bool
    lines: list[str]


def _solid(rgb: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (128, 128), rgb).save(buf, "JPEG", quality=90)
    return buf.getvalue()


def run_check(emb: Embedder) -> CheckResult:
    lines: list[str] = []
    ok = True
    t0 = time.perf_counter()
    red, blue = emb.images([_solid((220, 20, 20)), _solid((20, 20, 220))])
    q = emb.query("a solid red image")
    dt = time.perf_counter() - t0
    for label, v in (("red image", red), ("blue image", blue), ("query", q)):
        norm = float(np.linalg.norm(v))
        good = v.shape == (emb.dim,) and abs(norm - 1.0) < 1e-3
        ok &= good
        lines.append(f"{'ok  ' if good else 'FAIL'} {label}: dim {v.shape[0]} (want {emb.dim}), norm {norm:.4f}")
    if not (q.shape == red.shape == blue.shape):  # a similarity between different spaces is meaningless
        ok = False
        lines.append("FAIL text-to-image: skipped, the vectors do not have the same dimension")
    else:
        s_red, s_blue = float(q @ red), float(q @ blue)
        aligned = s_red > s_blue
        ok &= aligned
        lines.append(
            f"{'ok  ' if aligned else 'FAIL'} text-to-image: 'a solid red image' scores red {s_red:.3f} vs blue {s_blue:.3f}"
        )
    lines.append(f"3 embeddings in {dt:.1f}s with {emb.name} @ {emb.dim}")
    return CheckResult(ok, lines)
