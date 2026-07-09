"""One-off: dump raw text of the survival guide PDF so it can be restructured.

Run from the project root (venv active):
    python scripts/extract_guide.py
Writes: data/survival_guide_raw.txt  (page-tagged raw text)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from pypdf import PdfReader  # noqa: E402

import config  # noqa: E402

out = config.DATA_DIR / "survival_guide_raw.txt"
reader = PdfReader(str(config.SURVIVAL_GUIDE_PATH))
with open(out, "w", encoding="utf-8") as f:
    for i, page in enumerate(reader.pages, start=1):
        f.write(f"\n===== PAGE {i} =====\n")
        f.write((page.extract_text() or "").strip() + "\n")
print(f"Wrote {out} ({len(reader.pages)} pages). "
      "Now ask Claude to restructure it.")
