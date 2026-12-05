#!/usr/bin/env python3
"""
llama_classification.py

Classify scientific papers with LlamaParse and save results to CSV.
Also tees stdout to a .log file (so downstream tools can parse job_ids).

USAGE
  python llama_classification.py <input.txt|input.json> [api_key.txt]
  # Optional flags:
  #   --outdir ./outputs        -> where CSV & LOG go (default: cwd)
  #   --premium                 -> enable LlamaParse premium mode (default: off)
  #   --instruction PATH        -> custom parsing instruction file (utf-8 text)

INPUT
  - TXT: newline-separated list of file basenames to classify
  - JSON: object mapping IDs to metadata; will try:
      meta["Format"] → "<ID>.<ext>"
      or meta["filename"] / meta["name"]
      or basename(meta["Path"])

OUTPUT
  - classification_<manifest_name>.log
  - df_classification_llama_cloud_<manifest_name>.csv

CSV COLUMNS
  file_name, page, text, doc_id
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from getpass import getpass
from pathlib import Path
from typing import List, Dict, Any, Optional

import nest_asyncio
nest_asyncio.apply()

import pandas as pd
from llama_parse import LlamaParse

# =========================
# Configurable defaults
# =========================
FALLBACK_API_KEY = ""  # optional: put a default LLAMA_CLOUD_API_KEY here

TRANSFORM_CONFIG = {
    "mode": "advanced",
    "segmentation_config": {"mode": "none"},
    "chunking_config": {"mode": "none"},
}

DEFAULT_PARSING_INSTRUCTION = (
    "We will show you a science paper and you have to classify it as whether it is "
    "an experimental enzymology paper or not. An experimental enzymology paper typically "
    "discusses (generally in the Methods section) the overexpression and purification of "
    "a protein/enzyme and an in vitro enzymatic assay to measure the activity of the "
    "purified enzyme. Papers that are not experimental enzymology do not include any "
    "mention of such enzymatic assays. Once you classify the paper, explain the reason "
    "for your choice. Your explanation should be in this general format: "
    "“Yes: this paper is a good example of an enzymology paper [details on what was mentioned that points to experimental enzymology]; "
    "or No: this paper is not a good example of an enzymology paper [explanation of what the paper seems to be about instead]”."
)

# =========================
# Utilities
# =========================

class TeeStdout:
    """Tee stdout to both console and a log file."""
    def __init__(self, logfile_path: Path) -> None:
        logfile_path.parent.mkdir(parents=True, exist_ok=True)
        self.console = sys.stdout
        self.log = open(logfile_path, "w", encoding="utf-8", buffering=1)

    def write(self, msg: str) -> None:
        self.console.write(msg)
        self.log.write(msg)

    def flush(self) -> None:
        self.console.flush()
        self.log.flush()

    def close(self) -> None:
        try:
            self.log.close()
        except Exception:
            pass


def setup_logging(log_path: Path) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, mode="a", encoding="utf-8"),
        ],
        force=True,
    )


def read_api_key(maybe_api_key_file: Optional[Path]) -> str:
    """
    Priority: explicit file > env var > fallback > prompt
    """
    if maybe_api_key_file:
        if not maybe_api_key_file.is_file():
            raise FileNotFoundError(f"API key file not found: {maybe_api_key_file}")
        key = maybe_api_key_file.read_text(encoding="utf-8").strip()
        if not key:
            raise ValueError(f"API key file {maybe_api_key_file} is empty.")
        return key

    env_key = os.environ.get("LLAMA_CLOUD_API_KEY", "").strip()
    if env_key:
        return env_key

    if FALLBACK_API_KEY:
        return FALLBACK_API_KEY

    # Prompt as last resort (interactive environments)
    return getpass("Enter your Llama Cloud API Key: ").strip()


def build_file_list_from_txt(txt_path: Path) -> List[str]:
    lines = [ln.strip() for ln in txt_path.read_text(encoding="utf-8").splitlines()]
    files = [ln for ln in lines if ln and not ln.startswith("#")]
    return files


def _ext_from_format(fmt: str) -> str:
    fmt = (fmt or "").strip().lower()
    mapping = {
        "pdf": "pdf", "xml": "xml", "html": "html",
        "txt": "txt", "text": "txt",
        "doc": "doc", "docx": "docx",
    }
    return mapping.get(fmt, fmt or "")


def build_file_list_from_json(json_path: Path) -> List[str]:
    data: Dict[str, Any] = json.loads(json_path.read_text(encoding="utf-8"))
    files: List[str] = []
    for key, meta in data.items():
        if not isinstance(meta, dict):
            logging.warning(f'Entry {key}: unexpected non-dict metadata; skipping.')
            continue

        # 1) If Path is provided, use it as-is (absolute or relative)
        path_val = meta.get("Path") or meta.get("path")
        if path_val:
            files.append(path_val)
            continue

        # 2) Else fall back to filename/name
        filename = meta.get("filename") or meta.get("name")
        if filename:
            files.append(filename)
            continue

        # 3) Else fall back to key + ext if Format exists
        fmt = meta.get("Format") or meta.get("format") or meta.get("FORMAT")
        ext = _ext_from_format(fmt) if fmt else ""
        if ext:
            files.append(f"{key}.{ext}")
        else:
            logging.warning(
                f'Entry {key}: no "Path", "filename"/"name", or "Format"; skipping.'
            )
    return files

def parse_input_paths(input_manifest: Path) -> List[str]:
    if not input_manifest.exists():
        raise FileNotFoundError(f"Input file not found: {input_manifest}")

    if input_manifest.suffix.lower() == ".txt":
        return build_file_list_from_txt(input_manifest)
    if input_manifest.suffix.lower() == ".json":
        return build_file_list_from_json(input_manifest)

    raise ValueError("Input file must be a .txt or .json")


def run_classification(
    file_list: List[str],
    output_csv: Path,
    parsing_instruction: str,
    premium_mode: bool,
) -> None:
    df = pd.DataFrame(columns=["file_name", "page", "text", "doc_id", "Path", "Format"])

    parser = LlamaParse(
        result_type="markdown",
        transform_config=TRANSFORM_CONFIG,
        parsing_instruction=parsing_instruction,
        premium_mode=premium_mode,
    )

    processed = 0
    failures = 0
    grouped = {}

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    output_json = output_csv.with_suffix(".json")

    def _save(path: Path, data: dict) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    try:
        for fname in file_list:
            try:
                rel_path = Path("./") / fname  # search in CWD
                print(f"\n=== Processing: {fname} ===")
                if not rel_path.exists():
                    logging.error(f"File does not exist: {rel_path.resolve()}")
                    failures += 1
                    continue

                documents = parser.load_data(str(rel_path))

                rows = []
                for position, document in enumerate(documents, start=1):
                    doc_id = getattr(document, "id_", None) or str(document)
                    rows.append(
                        {
                            "file_name": Path(fname).stem,
                            "page": position,
                            "text": getattr(document, "text", ""),
                            "doc_id": str(doc_id),
                            "Path": str(rel_path.resolve()),
                            "Format": rel_path.suffix.lstrip(".").lower()
                        }
                    )

                if rows:
                    stem = Path(fname).stem
                    fmt = rows[0]["Format"]
                    path_str = rows[0]["Path"]
                    pages = [{"page": r["page"], "text": r["text"], "doc_id": r["doc_id"]} for r in rows]
                    grouped[stem] = {"Path": path_str, "Format": fmt, "pages": pages}

                df = pd.concat([df, pd.DataFrame(rows)], ignore_index=True)
                processed += 1

                # Save incrementally after each successful file
                _save(output_json, grouped)

            except Exception as e:
                logging.exception(f"Failed to process {fname}: {e}")
                failures += 1
                # Save whatever we have so far
                if grouped:
                    _save(output_json, grouped)

    finally:
        # Always save on exit, even if interrupted
        if grouped:
            _save(output_json, grouped)
            print(f"\nSaved classification to: {output_json.resolve()}")
        else:
            print("\nNo files were successfully processed — output JSON not written.")
        print(f"Files processed: {processed} | Failures: {failures}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Classify scientific papers with LlamaParse and save results to CSV."
    )
    parser.add_argument(
        "input_manifest",
        type=str,
        help="Path to a .txt (list of filenames) or .json manifest file.",
    )
    parser.add_argument(
        "api_key_file",
        nargs="?",
        default=None,
        help="Optional path to a text file containing LLAMA_CLOUD_API_KEY.",
    )
    parser.add_argument(
        "--outdir",
        default=".",
        help="Directory to write the CSV and LOG (default: current directory).",
    )
    parser.add_argument(
        "--premium",
        action="store_true",
        help="Enable LlamaParse premium_mode (off by default).",
    )
    parser.add_argument(
        "--instruction",
        type=str,
        default=None,
        help="Path to a UTF-8 text file with a custom parsing instruction.",
    )
    args = parser.parse_args()

    manifest_path = Path(args.input_manifest).expanduser().resolve()
    out_dir = Path(args.outdir).expanduser().resolve()

    #manifest_name = manifest_path.name  # includes extension
    #log_path = out_dir / f"classification_{manifest_name}.log"
    #csv_path = out_dir / f"df_classification_llama_cloud_{manifest_name}.csv"
    
    manifest_stem = manifest_path.stem
    log_path = out_dir / f"classification_{manifest_stem}.log"
    csv_path = out_dir / f"df_classification_llama_cloud_{manifest_stem}.csv"

    # Tee stdout to log
    tee = TeeStdout(log_path)
    sys.stdout = tee
    try:
        setup_logging(log_path)

        # API key setup
        api_key_path = Path(args.api_key_file).expanduser().resolve() if args.api_key_file else None
        api_key_val = read_api_key(api_key_path)
        if not api_key_val:
            raise ValueError("No API key provided.")
        os.environ["LLAMA_CLOUD_API_KEY"] = api_key_val
        print("LLAMA_CLOUD_API_KEY configured.")

        # Instruction selection
        if args.instruction:
            parsing_instruction = Path(args.instruction).read_text(encoding="utf-8")
        else:
            parsing_instruction = DEFAULT_PARSING_INSTRUCTION

        # Build file list
        file_list = parse_input_paths(manifest_path)
        if not file_list:
            print("No files found to process. Exiting.")
            return

        print(f"Number of files to process: {len(file_list)}")
        for f in file_list:
            print(f" - {f}")

        # Run
        run_classification(
            file_list=file_list,
            output_csv=csv_path,
            parsing_instruction=parsing_instruction,
            premium_mode=bool(args.premium),
        )

    finally:
        # Restore stdout and close log
        sys.stdout = tee.console
        tee.close()
        print(f"Log saved to: {log_path.resolve()}")


if __name__ == "__main__":
    main()
