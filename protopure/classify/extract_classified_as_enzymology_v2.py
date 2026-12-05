#!/usr/bin/env python3
"""
extract_classified_as_enzymology.py

Filter rows whose 'text' starts with the specific phrase:
  "Yes: this paper is a good example of an enzymology paper"
(case-insensitive; allows flexible whitespace)

USAGE
  python extract_classified_as_enzymology.py df_classification_llama_cloud_<manifest>.csv \
      [-o out.csv] \
      [--pattern "^\s*Yes\s*:\s*this paper is a good example of an enzymology paper\b"]

INPUT FORMATS
  - CSV with columns: file_name, page, text  (file_name is the STEM only, e.g. '32972995')
  - JSON (grouped, NEW): { "<file_name>": { "Path": "...", "pages": [ { "page": ..., "text": ..., "doc_id": ... }, ... ] }, ... }
  - JSON (grouped, OLD): { "<file_name>": [ { "page": ..., "text": ..., "doc_id": ... }, ... ], ... }

OUTPUT (default)
  <input_stem>_classified_as_enzymology.csv
  <input_stem>_classified_as_enzymology.json   # companion JSON in grouped form

Also prints a summary and the list of unique files that match.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd
import re
import sys
import json
from typing import Dict, Any, List


def _load_df_from_csv(p: Path) -> pd.DataFrame:
    try:
        df = pd.read_csv(p)
    except Exception as e:
        print(f"Error reading CSV: {e}", file=sys.stderr)
        sys.exit(2)

    required = ("file_name", "page", "text")
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"Error: CSV missing required column(s): {', '.join(missing)}", file=sys.stderr)
        sys.exit(3)

    # Ensure optional columns exist for uniform handling later
    for col in ("doc_id", "Path", "Format"):
        if col not in df.columns:
            df[col] = None

    return df


def _load_df_from_grouped_json(p: Path) -> pd.DataFrame:
    """
    Accepts NEW format:
      {
        "32972995": {
          "Path": "/full/path/to/file.pdf",
          "pages": [ {"page": 1, "text": "...", "doc_id": "..."}, ... ]
        },
        ...
      }

    And OLD format:
      {
        "32972995": [ {"page": 1, "text": "...", "doc_id": "..."}, ... ],
        ...
      }
    """
    try:
        data: Dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Error reading JSON: {e}", file=sys.stderr)
        sys.exit(2)

    if not isinstance(data, dict):
        print("Error: JSON must be an object mapping file_name -> records.", file=sys.stderr)
        sys.exit(3)

    rows: List[Dict[str, Any]] = []
    for file_name, val in data.items():
        # NEW format: dict with "pages"
        if isinstance(val, dict) and "pages" in val:
            file_path = val.get("Path")
            records = val.get("pages", [])
            file_format = val.get("Format")
            if not isinstance(records, list):
                print(f"Warning: 'pages' for '{file_name}' is not a list; skipping.", file=sys.stderr)
                continue
            for rec in records:
                rows.append(
                    {
                        "file_name": str(file_name),
                        "page": rec.get("page"),
                        "text": rec.get("text", ""),
                        "doc_id": rec.get("doc_id"),
                        "Path": file_path,
                        "Format": file_format,
                    }
                )
        # OLD format: value is the list of page records
        elif isinstance(val, list):
            for rec in val:
                rows.append(
                    {
                        "file_name": str(file_name),
                        "page": rec.get("page"),
                        "text": rec.get("text", ""),
                        "doc_id": rec.get("doc_id"),
                        "Path": None,  # unknown in old format,
                        "Format": rec.get("format") or rec.get("Format"),
                    }
                )
        else:
            print(f"Warning: value for key '{file_name}' not recognized; skipping.", file=sys.stderr)

    if not rows:
        print("Error: No rows parsed from JSON.", file=sys.stderr)
        sys.exit(3)

    df = pd.DataFrame(rows)

    # Validate minimal columns
    required = ("file_name", "page", "text")
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"Error: JSON missing required field(s) in records: {', '.join(missing)}", file=sys.stderr)
        sys.exit(3)

    # Ensure optional column exists
    if "doc_id" not in df.columns:
        df["doc_id"] = None
    if "Path" not in df.columns:
        df["Path"] = None
    
    if "Format" not in df.columns:   # <-- ensure exists
        df["Format"] = None

    return df


def _write_outputs(yes_rows: pd.DataFrame, out_csv: Path) -> None:
    """
    Write filtered rows to CSV and a companion JSON next to it.
    JSON prefers the NEW grouped format (path once per file) when path is available;
    otherwise falls back to the OLD list-per-file grouped format.
    """
    # CSV
    yes_rows.to_csv(out_csv, index=False)

    # JSON path (companion)
    out_json = out_csv.with_suffix(".json")

    # If we have path info for at least one file, build NEW grouped format.
    has_any_path = "Path" in yes_rows.columns and yes_rows["Path"].notna().any()

    if has_any_path:
        grouped: Dict[str, Any] = {}
        for (fname, path), g in yes_rows.groupby(["file_name", "Path"], dropna=False, sort=False):
            pages = g[["page", "text"]].copy()
            if "doc_id" in g.columns:
                pages["doc_id"] = g["doc_id"]
            records = pages.to_dict(orient="records")
            nonnull_formats = [f for f in g.get("Format", pd.Series()).dropna().unique().tolist() if f]
            fmt_val = nonnull_formats[0] if nonnull_formats else None
            grouped[str(fname)] = {"Path": path, "Format": fmt_val, "pages": records}
    else:
        # OLD grouped format (no path)
        grouped = {}
        for fname, g in yes_rows.groupby("file_name", sort=False):
            pages = g[["page", "text"]].copy()
            if "doc_id" in g.columns:
                pages["doc_id"] = g["doc_id"]
            grouped[str(fname)] = pages.to_dict(orient="records")

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(grouped, f, ensure_ascii=False, indent=2)

    print(f"Saved matching rows -> {out_csv}")
    print(f"Also wrote grouped JSON -> {out_json}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=(
            "Extract rows whose 'text' begins with the phrase "
            "'Yes: this paper is a good example of an enzymology paper' and save them to CSV; "
            "also report unique file count."
        )
    )
    ap.add_argument("input_path", help="Path to the CSV or grouped-JSON produced by llama_classification_v2.py")
    ap.add_argument(
        "-o",
        "--out",
        help="Output .csv file (default: <input_stem>_classified_as_enzymology.csv)",
        default=None,
    )
    ap.add_argument(
        "--pattern",
        default = r"^\s*Yes\s*:.+",
        #default=r"^\s*Yes\s*:\s*this paper is a good example of an enzymology paper\b",
        help=(
            "Regex (case-insensitive) that identifies positive rows in 'text'. "
            "Default: '^\\s*Yes\\s*:\\s*this paper is a good example of an enzymology paper\\b'"
        ),
    )
    args = ap.parse_args()

    in_path = Path(args.input_path).resolve()
    if not in_path.exists():
        print(f"Error: input not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    # Choose output path
    out_path = (
        Path(args.out).resolve()
        if args.out
        else in_path.with_name(in_path.stem + "_classified_as_enzymology.csv")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Load input (CSV or grouped JSON)
    if in_path.suffix.lower() == ".json":
        df = _load_df_from_grouped_json(in_path)
    else:
        df = _load_df_from_csv(in_path)

    # Ensure text is string for regex
    texts = df["text"].astype(str)

    # Filter using the stricter phrase (case-insensitive)
    mask_yes = texts.str.contains(args.pattern, regex=True, flags=re.IGNORECASE, na=False)
    yes_rows = df.loc[mask_yes, ["file_name", "page", "text", "doc_id", "Path", "Format"]].copy()

    # Write outputs (CSV + companion JSON)
    _write_outputs(yes_rows, out_path)

    # Summary
    unique_count = yes_rows["file_name"].nunique()
    print(f"Unique file_name count (matches only): {unique_count}")

    if unique_count:
        files_list = ", ".join(sorted(yes_rows["file_name"].unique(), key=str))
        print(
            "The following files are classified as a good example of an enzymology paper: "
            + files_list
        )

    sys.exit(0)


if __name__ == "__main__":
    main()
