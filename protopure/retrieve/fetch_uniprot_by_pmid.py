#!/usr/bin/env python3
"""
fetch_uniprot_by_pmid.py

Queries the UniProt REST API for each PMID in a metadata JSON and adds
UniProt accession IDs, protein names, organisms, and sequences.

Run after merge_metadata_groups.py.  Can target all groups or a subset.

Usage:
    # Fetch UniProt data for azoreductases only (fast, only 31 PMIDs)
    python scripts/fetch_uniprot_by_pmid.py \
        -j jsons/joint_json_all_groups/all_groups_metadata.json \
        -g azoreductases

    # Fetch for multiple groups
    python scripts/fetch_uniprot_by_pmid.py \
        -j jsons/joint_json_all_groups/all_groups_metadata.json \
        -g azoreductases sams

    # Fetch for all groups (slow — thousands of API calls)
    python scripts/fetch_uniprot_by_pmid.py \
        -j jsons/joint_json_all_groups/all_groups_metadata.json \
        --all-groups

    # Re-fetch only PMIDs that have no UniProt entries yet
    python scripts/fetch_uniprot_by_pmid.py \
        -j jsons/joint_json_all_groups/all_groups_metadata.json \
        -g azoreductases \
        --missing-only
"""

import argparse
import json
import os
import time

import requests
from tqdm import tqdm

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
FIELDS = "accession,protein_name,organism_name,sequence"
DELAY  = 0.3   # seconds between requests (be polite to UniProt API)


def fetch_uniprot_for_pmid(pmid: str, session: requests.Session) -> dict:
    """
    Returns dict with keys: uniprot_ids, protein_names, organisms, sequences
    Returns empty lists on failure.
    """
    empty = {"uniprot_ids": [], "protein_names": [], "organisms": [], "sequences": []}
    try:
        resp = session.get(
            UNIPROT_SEARCH,
            params={"query": f"lit_pubmed:{pmid}", "fields": FIELDS, "format": "json", "size": 50},
            timeout=15,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results:
            return empty

        ids, names, orgs, seqs = [], [], [], []
        for r in results:
            ids.append(r.get("primaryAccession", ""))

            # Protein name — try recommended → submitted → gene
            desc = r.get("proteinDescription", {})
            rec  = desc.get("recommendedName", {})
            name = rec.get("fullName", {}).get("value", "")
            if not name:
                for sub in desc.get("submissionNames", []):
                    name = sub.get("fullName", {}).get("value", "")
                    if name:
                        break
            names.append(name)

            orgs.append(r.get("organism", {}).get("scientificName", ""))
            seqs.append(r.get("sequence", {}).get("value", ""))

        return {
            "uniprot_ids":      ids,
            "protein_names":    names,
            "organisms":        orgs,
            "sequences":        seqs,
        }

    except Exception as e:
        print(f"  [WARN] PMID {pmid}: {e}")
        return empty


def run(json_path: str, target_groups: list, missing_only: bool) -> None:
    with open(json_path) as f:
        data = json.load(f)

    # Select PMIDs to process
    to_process = []
    for pmid, entry in data.items():
        groups = entry.get("groups", [])
        if not any(g in target_groups for g in groups):
            continue
        if missing_only and entry.get("n_uniprot_entries", 0) > 0:
            continue
        to_process.append(pmid)

    print(f"Target groups : {target_groups}")
    print(f"PMIDs to query: {len(to_process)}")

    session = requests.Session()
    session.headers.update({"Accept": "application/json"})

    updated = 0
    for pmid in tqdm(to_process, desc="Fetching UniProt"):
        result = fetch_uniprot_for_pmid(pmid, session)
        data[pmid].update(result)
        data[pmid]["n_uniprot_entries"] = len(result["uniprot_ids"])
        if result["uniprot_ids"]:
            updated += 1
        time.sleep(DELAY)

    with open(json_path, "w") as f:
        json.dump(data, f, indent=2)

    print(f"\nPMIDs with ≥1 UniProt entry: {updated} / {len(to_process)}")
    print(f"Saved → {json_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
ALL_GROUPS = [
    "azoreductases", "sdrs", "sams", "mtuberculosis",
    "escherichia_coli", "hsp_70", "sgtpb", "thermus_thermophilus",
]


def main():
    ap = argparse.ArgumentParser(
        description="Add UniProt metadata to the merged groups JSON via the UniProt REST API"
    )
    ap.add_argument(
        "-j", "--json",
        required=True,
        help="Path to the merged metadata JSON (output of merge_metadata_groups.py)",
    )
    ap.add_argument(
        "-g", "--groups",
        nargs="+",
        choices=ALL_GROUPS,
        metavar="GROUP",
        help="One or more groups to fetch (e.g. azoreductases sams)",
    )
    ap.add_argument(
        "--all-groups",
        action="store_true",
        help="Fetch UniProt data for all groups (slow)",
    )
    ap.add_argument(
        "--missing-only",
        action="store_true",
        default=True,
        help="Only query PMIDs that have no UniProt entries yet (default: True)",
    )
    ap.add_argument(
        "--no-missing-only",
        dest="missing_only",
        action="store_false",
        help="Re-fetch even PMIDs that already have UniProt entries",
    )
    args = ap.parse_args()

    if args.all_groups:
        target_groups = ALL_GROUPS
    elif args.groups:
        target_groups = args.groups
    else:
        ap.error("Specify --groups or --all-groups")

    run(args.json, target_groups, args.missing_only)


if __name__ == "__main__":
    main()
