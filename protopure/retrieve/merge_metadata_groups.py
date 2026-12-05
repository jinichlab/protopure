#!/usr/bin/env python3
"""
merge_metadata_groups.py

Merges paper metadata from all protein-family JSONs into a single JSON file
with a 'groups' list per entry (PMIDs that appear in multiple families get
all their group labels).  The 'Materials and Methods' field is dropped (too
large) and local 'Path' fields are kept but marked as machine-specific.

Usage:
    python scripts/merge_metadata_groups.py \
        -o jsons/joint_json_all_groups/all_groups_metadata.json

Output structure per PMID:
{
  "pmid": {
    "groups":    ["sdrs", "hsp_70"],
    "title":     "...",
    "pub_date":  "...",
    "source":    "...",
    "url":       "...",
    "format":    "pdf",
    "uniprot_ids":      [],   # filled in by fetch_uniprot_by_pmid.py
    "protein_names":    [],
    "organisms":        [],
    "n_uniprot_entries": 0
  }
}
"""

import argparse
import json
import os

# ---------------------------------------------------------------------------
# Source files: group label → path (relative to repo root)
# ---------------------------------------------------------------------------
SOURCES = {
    "azoreductases":       "jsons/azoreductases_gt/azo_metadata.json",
    "sdrs":                "jsons/sdrs/sdrs_pdsf.json",
    "sams":                "jsons/sams/sam_pdfs.json",
    "mtuberculosis":       "jsons/mtubercolosis/mtubercolosis_pdfs.json",
    "escherichia_coli":    "jsons/escherichia_coli/escherichia_coli_pdfs.json",
    "hsp_70":              "jsons/hsp_70/hsp_70_pdfs.json",
    "sgtpb":               "jsons/sgtpb/sgtpb_pdfs.json",
    "thermus_thermophilus":"jsons/thermus_thermophilus/thermus_thermophilus_pdfs.json",
}

# Fields to carry over (drop 'Materials and Methods' — too large)
KEEP_FIELDS = {"title", "pub_date", "source", "url", "Format", "Path"}


def merge(repo_root: str, output_path: str) -> None:
    merged: dict = {}

    for group, rel_path in SOURCES.items():
        full_path = os.path.join(repo_root, rel_path)
        if not os.path.isfile(full_path):
            print(f"[WARN] not found, skipping: {full_path}")
            continue

        with open(full_path) as f:
            data = json.load(f)

        print(f"  {group:25s}: {len(data):5d} PMIDs  ({rel_path})")

        for pmid, entry in data.items():
            pmid = str(pmid)
            if pmid not in merged:
                merged[pmid] = {
                    "groups":           [],
                    "title":            entry.get("title", ""),
                    "pub_date":         entry.get("pub_date", ""),
                    "source":           entry.get("source", ""),
                    "url":              entry.get("url", ""),
                    "format":           entry.get("Format", ""),
                    # UniProt fields — populated later by fetch_uniprot_by_pmid.py
                    "uniprot_ids":      [],
                    "protein_names":    [],
                    "organisms":        [],
                    "n_uniprot_entries": 0,
                }
            # Append group (may appear in multiple families)
            if group not in merged[pmid]["groups"]:
                merged[pmid]["groups"].append(group)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(merged, f, indent=2)

    print(f"\nWrote {len(merged):,} entries → {output_path}")
    multi = sum(1 for v in merged.values() if len(v["groups"]) > 1)
    print(f"PMIDs in multiple groups: {multi:,}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    ap = argparse.ArgumentParser(description="Merge paper metadata from all protein-family JSONs")
    ap.add_argument(
        "-o", "--output",
        default=os.path.join(repo_root, "jsons", "joint_json_all_groups", "all_groups_metadata.json"),
        help="Output JSON path (default: jsons/joint_json_all_groups/all_groups_metadata.json)",
    )
    args = ap.parse_args()

    print("Merging metadata groups...")
    merge(repo_root, args.output)


if __name__ == "__main__":
    main()
