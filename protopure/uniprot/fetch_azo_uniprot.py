#!/usr/bin/env python3
"""
Fetch UniProt IDs for azoreductase PMIDs missing them in test_uniprot_id.json.
Run from the repo root:
    python additional_code/fetch_azo_uniprot.py
"""

import json
import os
import time

import requests
from tqdm import tqdm

REPO_ROOT      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTEINS_JSON  = os.path.join(REPO_ROOT, "additional_code", "test_uniprot_id.json")
METADATA_JSON  = os.path.join(REPO_ROOT, "jsons", "joint_json_all_groups", "all_groups_metadata.json")
UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
DELAY          = 0.3


def fetch_uniprot(pmid: str, session: requests.Session) -> dict:
    empty = {"Uniprot_IDS": [], "Protein_names": [], "Organisms": [], "Sequences": []}
    try:
        resp = session.get(
            UNIPROT_SEARCH,
            params={"query": f"lit_pubmed:{pmid}", "fields": "accession,protein_name,organism_name,sequence",
                    "format": "json", "size": 50},
            timeout=15,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        if not results:
            return empty

        ids, names, orgs, seqs = [], [], [], []
        for r in results:
            ids.append(r.get("primaryAccession", ""))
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

        return {"Uniprot_IDS": ids, "Protein_names": names, "Organisms": orgs, "Sequences": seqs}

    except Exception as e:
        print(f"  [WARN] PMID {pmid}: {e}")
        return empty


def main():
    with open(PROTEINS_JSON) as f:
        proteins = json.load(f)
    with open(METADATA_JSON) as f:
        metadata = json.load(f)

    # Find azoreductase PMIDs missing UniProt IDs
    missing = [
        pmid for pmid, entry in proteins.items()
        if "azoreductases" in metadata.get(str(pmid), {}).get("groups", [])
        and not entry.get("Uniprot_IDS")
    ]

    print(f"Azoreductases missing UniProt IDs: {len(missing)}")

    session = requests.Session()
    session.headers.update({"Accept": "application/json"})

    updated = 0
    for pmid in tqdm(missing, desc="Fetching UniProt"):
        result = fetch_uniprot(pmid, session)
        proteins[pmid].update(result)
        proteins[pmid]["Number_of_proteins_collected"] = len(result["Uniprot_IDS"])
        if result["Uniprot_IDS"]:
            updated += 1
        time.sleep(DELAY)

    with open(PROTEINS_JSON, "w") as f:
        json.dump(proteins, f, indent=2)

    print(f"\nUpdated: {updated}/{len(missing)} PMIDs with UniProt entries")
    print(f"Saved → {PROTEINS_JSON}")


if __name__ == "__main__":
    main()
