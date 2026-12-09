#!/usr/bin/env bash
#
# Download the data the figures need from the published Zenodo record.
#
# The full record is 794 MB, almost all of it sentence embeddings that the
# figures do not use.  By default this fetches only the three files they do
# need, about 7.6 MB:
#
#     protopure_purification_records.json.gz    extracted records per paper
#     protopure_field_value_clusters.csv.gz     the clustering in the paper
#     protopure_corpus_metadata.json.gz         per-paper corpus metadata
#
# Usage:
#     bash analysis/download_figure_data.sh              # the three above
#     bash analysis/download_figure_data.sh --all        # the entire record
#     bash analysis/download_figure_data.sh --list       # show what is in it
#
# Files are written to $PROTOPURE_DATA (default outputs/deposit), which is
# where the analysis scripts look.  Already-downloaded files whose checksum
# matches are skipped, so an interrupted download can simply be re-run.
#
# Afterwards:
#     bash analysis/run_corpus_figures.sh
#     bash analysis/run_grid_figures.sh

set -Eeuo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${PROTOPURE_DATA:-$REPO/outputs/deposit}"
RECORD="${PROTOPURE_ZENODO_RECORD:-24767276}"
HOST="${PROTOPURE_ZENODO_HOST:-https://zenodo.org}"

WANTED=(
    protopure_purification_records.json.gz
    protopure_field_value_clusters.csv.gz
    protopure_corpus_metadata.json.gz
)

MODE="needed"
case "${1:-}" in
    --all)  MODE="all" ;;
    --list) MODE="list" ;;
    "")     ;;
    -h|--help) sed -n '2,27p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1  (try --all, --list, --help)" >&2; exit 1 ;;
esac

command -v python3 >/dev/null 2>&1 || {
    echo "python3 is required." >&2; exit 1; }

echo "record : $HOST/records/$RECORD"
echo "dest   : $DEST"
echo

PROTOPURE_DEST="$DEST" PROTOPURE_MODE="$MODE" PROTOPURE_WANTED="${WANTED[*]}" \
PROTOPURE_RECORD="$RECORD" PROTOPURE_HOST="$HOST" \
python3 - <<'PY'
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

host   = os.environ["PROTOPURE_HOST"].rstrip("/")
record = os.environ["PROTOPURE_RECORD"]
dest   = os.environ["PROTOPURE_DEST"]
mode   = os.environ["PROTOPURE_MODE"]
wanted = os.environ["PROTOPURE_WANTED"].split()

UA = {"User-Agent": "protopure-figure-data/1.0"}


def api(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                    timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            sys.exit(
                f"Zenodo returned {e.code} for {url}\n\n"
                "  The record is not publicly readable. Either the DOI is wrong,\n"
                "  or the record has not been published yet (a draft is visible\n"
                "  only to its owner, signed in).\n"
                "  Override with PROTOPURE_ZENODO_RECORD=<id>, or download the\n"
                "  files by hand from https://doi.org/10.5281/zenodo.24767276\n"
                f"  into {dest}")
        raise


# Zenodo has served two shapes for a record's file list over the years; accept
# both rather than depending on which one is live.
rec = api(f"{host}/api/records/{record}")
raw = rec.get("files", [])
if isinstance(raw, dict):                       # InvenioRDM: {"entries": {...}}
    entries = list(raw.get("entries", {}).values())
else:                                           # legacy: a list
    entries = raw

files = {}
for e in entries:
    key = e.get("key") or e.get("filename")
    if not key:
        continue
    link = (e.get("links", {}) or {}).get("content") \
        or (e.get("links", {}) or {}).get("self") \
        or f"{host}/records/{record}/files/{key}?download=1"
    files[key] = {
        "url": link,
        "size": e.get("size") or e.get("filesize"),
        "checksum": e.get("checksum") or "",
    }

if not files:
    sys.exit(f"The record lists no files. Check {host}/records/{record}")

if mode == "list":
    print(f"{len(files)} files in the record:\n")
    for k in sorted(files):
        mb = (files[k]["size"] or 0) / 1048576
        mark = " *" if k in wanted else "  "
        print(f"{mark} {mb:9.2f} MB  {k}")
    print("\n  * = needed by the figures")
    raise SystemExit(0)

targets = sorted(files) if mode == "all" else wanted
missing = [k for k in targets if k not in files]
if missing:
    print("Not present in the record:", ", ".join(missing), file=sys.stderr)
    print("Run with --list to see what is.", file=sys.stderr)
    sys.exit(1)

os.makedirs(dest, exist_ok=True)


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ok(path, checksum):
    """A file already on disk is acceptable if its checksum matches."""
    if not os.path.exists(path):
        return False
    if checksum.startswith("md5:"):
        return md5(path) == checksum[4:]
    return os.path.getsize(path) > 0


total = sum(files[k]["size"] or 0 for k in targets)
print(f"{len(targets)} file(s), {total / 1048576:.1f} MB\n")

got = skipped = 0
for k in targets:
    f = files[k]
    out = os.path.join(dest, k)
    mb = (f["size"] or 0) / 1048576
    if ok(out, f["checksum"]):
        print(f"  [have] {k}")
        skipped += 1
        continue
    print(f"  [get ] {k}  ({mb:.1f} MB)", flush=True)
    tmp = out + ".part"
    try:
        with urllib.request.urlopen(urllib.request.Request(f["url"], headers=UA),
                                    timeout=300) as r, open(tmp, "wb") as fh:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    except Exception as exc:
        if os.path.exists(tmp):
            os.remove(tmp)
        sys.exit(f"  failed: {exc}\n  Re-run to retry; completed files are kept.")
    if f["checksum"].startswith("md5:") and md5(tmp) != f["checksum"][4:]:
        os.remove(tmp)
        sys.exit(f"  checksum mismatch on {k}; re-run to retry.")
    os.replace(tmp, out)
    got += 1

print(f"\ndownloaded {got}, already had {skipped}")
print(f"\nNow:  export PROTOPURE_DATA={dest}")
print("      bash analysis/run_corpus_figures.sh")
PY
