# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow"]
# ///
"""Launcher. Run:  uv run --script eagle_embed.py index | search "text" | like <ref> | stats

The code lives in the eagle_search package next to this file; see docs/DESIGN.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eagle_search.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
