#!/usr/bin/env python3
"""Verify that a locally reconstructed corpus matches the one used in the paper.

The pipeline's text inputs -- full article text and extracted methods sections --
are not redistributed here, because they are the publishers' copyrighted
material. What is published instead is a SHA-256 per input, in
reproducibility/input_checksums.csv.

Re-run the extraction on your own legally obtained copies of the papers, then
point this script at your output. It reports, per field, how many inputs match
the ones used in the paper. A match is proof you reconstructed byte-identical
inputs; it needs no text to change hands.

    python verify_inputs.py my_extracted_methods.json
    python verify_inputs.py jsons/*/extracted_methods_*.json

Checksums are over the exact UTF-8 bytes of the string, with no normalisation.
For the page-wise full text the unit is the whole document: the per-page `text`
values joined in page order with a blank line ("\\n\\n") between them, which the
manifest records as field `pages_concat` with `n_parts` pages.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "input_checksums.csv"
TEXT_FIELDS = {"methods_text", "full_text", "Materials and Methods", "abstract",
               "LLM", "GT", "Portion"}


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_manifest() -> dict[tuple[str, str], set[str]]:
    if not MANIFEST.exists():
        sys.exit(f"manifest not found: {MANIFEST}")
    want: dict[tuple[str, str], set[str]] = {}
    with MANIFEST.open(newline="") as f:
        for r in csv.DictReader(f):
            want.setdefault((str(r["pmid"]), r["field"]), set()).add(r["sha256"])
    return want


def candidates(path: Path):
    """Yield (pmid, field, text) from one of the pipeline's JSON outputs."""
    d = json.loads(path.read_text(errors="replace"))
    items = d.items() if isinstance(d, dict) else enumerate(d)
    for key, rec in items:
        if not isinstance(rec, dict):
            continue
        pages = rec.get("pages")
        if isinstance(pages, list) and pages:
            txt = "\n\n".join(x.get("text", "") for x in pages
                              if isinstance(x, dict))
            if txt.strip():
                yield str(key), "pages_concat", txt
            continue
        for field, v in rec.items():
            if field in TEXT_FIELDS and isinstance(v, str) and v.strip():
                yield str(key), field, v


def main(argv: list[str]) -> int:
    if not argv:
        sys.exit(__doc__)
    want = load_manifest()
    tally: Counter[tuple[str, str]] = Counter()
    missing, mismatch = [], []

    for a in argv:
        p = Path(a)
        if not p.exists():
            print(f"!! no such file: {p}")
            continue
        for pmid, field, txt in candidates(p):
            exp = want.get((pmid, field))
            if exp is None:
                tally[(field, "not in manifest")] += 1
                missing.append((pmid, field))
            elif sha(txt) in exp:
                tally[(field, "match")] += 1
            else:
                tally[(field, "DIFFERS")] += 1
                mismatch.append((pmid, field))

    if not tally:
        print("nothing comparable found -- are these pipeline output JSONs?")
        return 1

    print(f"{'field':24s} {'result':16s} {'n':>7s}")
    for (field, result), n in sorted(tally.items()):
        print(f"{field:24s} {result:16s} {n:7d}")

    ok = sum(n for (f, r), n in tally.items() if r == "match")
    bad = sum(n for (f, r), n in tally.items() if r == "DIFFERS")
    print(f"\n{ok:,} inputs reproduced byte-identically; {bad:,} differ; "
          f"{len(missing):,} not in the manifest")
    if mismatch[:5]:
        print("first differing records:",
              ", ".join(f"{p}/{f}" for p, f in mismatch[:5]))
    print("\nA difference is usually a different PDF text-extraction backend or "
          "a different\npublisher version of the file, not a pipeline error.")
    return 0 if bad == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
