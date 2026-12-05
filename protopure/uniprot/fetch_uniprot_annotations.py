"""
Fetches Swiss-Prot keywords and cofactor annotations for the accessions already
mapped by map_uniprot_localization.py.

Input : protein_uniprot_localization.csv  (column uniprot_accession)
Output: uniprot_cache/uniprot_annotations.tsv.gz  (one row per accession)

Uses the /uniprotkb/accessions endpoint, 100 accessions per request; no
searching or matching happens here, the accessions are already resolved.
"""

import os, sys, time, gzip, io
import pandas as pd
import requests

HERE      = os.path.dirname(os.path.abspath(__file__))
# See map_uniprot_localization.py for the environment variables; the defaults
# are unchanged from the run that produced the published results.
MAP_CSV   = os.environ.get("PROTOPURE_LOCALIZATION_CSV",
                           os.path.join(HERE, "protein_uniprot_localization.csv"))
CACHE_DIR = os.environ.get("PROTOPURE_UNIPROT_CACHE",
                           os.path.join(HERE, "uniprot_cache"))
OUT       = os.path.join(CACHE_DIR, "uniprot_annotations.tsv.gz")

FIELDS = ",".join([
    "accession", "keyword", "cc_cofactor", "protein_families",
    "length", "mass", "ec", "lineage",
])
URL   = "https://rest.uniprot.org/uniprotkb/accessions"
BATCH = 100

accs = sorted(pd.read_csv(MAP_CSV, usecols=["uniprot_accession"])
                .uniprot_accession.dropna().unique())
print(f"{len(accs)} distinct accessions")

os.makedirs(CACHE_DIR, exist_ok=True)
frames, sess = [], requests.Session()
for i in range(0, len(accs), BATCH):
    chunk = accs[i:i + BATCH]
    for attempt in range(4):
        try:
            r = sess.get(URL, params={"accessions": ",".join(chunk),
                                      "format": "tsv", "fields": FIELDS},
                         timeout=90)
            r.raise_for_status()
            frames.append(pd.read_csv(io.StringIO(r.text), sep="\t", dtype=str))
            break
        except Exception as e:
            if attempt == 3:
                raise
            print(f"  retry {attempt+1} on batch {i}: {e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    print(f"  {min(i+BATCH, len(accs))}/{len(accs)}", flush=True)
    time.sleep(0.2)

df = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["Entry"])
df.to_csv(OUT, sep="\t", index=False, compression="gzip")
print(f"\nSaved {OUT}  ({len(df)} rows)")
print("Columns:", list(df.columns))
missing = set(accs) - set(df["Entry"])
print(f"Accessions with no row returned: {len(missing)}")
