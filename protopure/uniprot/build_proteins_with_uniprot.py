#!/usr/bin/env python
"""
Write a copy of proteins.json.gz with the UniProt mapping attached.

The original file is left untouched.  Every protein record keeps all of its
original keys and gains one extra key, "uniprot", holding the mapping produced
by map_uniprot_localization.py (None when the record could not be mapped).

    data/proteins.json.gz  +  protein_uniprot_localization.csv
                           +  uniprot_cache/uniprot_annotations.tsv.gz
        -> data/proteins_with_uniprot.json.gz
"""
import gzip, json, os, re
import pandas as pd

# See map_uniprot_localization.py for the environment variables; the defaults
# are unchanged from the run that produced the published results.
DASH = os.environ.get("PROTOPURE_DASHBOARD",
                      os.path.join(os.path.dirname(os.path.dirname(
                          os.path.dirname(os.path.abspath(__file__)))), "outputs"))
HERE = os.path.dirname(os.path.abspath(__file__))
SRC  = os.environ.get("PROTOPURE_PROTEINS_JSON",
                      os.path.join(DASH, "data", "proteins.json.gz"))
MAP  = os.environ.get("PROTOPURE_LOCALIZATION_CSV",
                      os.path.join(HERE, "protein_uniprot_localization.csv"))
ANN  = os.path.join(os.environ.get("PROTOPURE_UNIPROT_CACHE",
                                   os.path.join(HERE, "uniprot_cache")),
                    "uniprot_annotations.tsv.gz")
OUT  = os.environ.get("PROTOPURE_PROTEINS_WITH_UNIPROT",
                      os.path.join(DASH, "data", "proteins_with_uniprot.json.gz"))

# fields copied into each record's "uniprot" block
KEEP = ["uniprot_accession", "uniprot_id", "uniprot_protein_name", "uniprot_gene",
        "uniprot_organism", "ec_number", "subcellular_location_cc", "localization",
        "localization_confident", "signal_peptide", "transmembrane",
        "match_status", "n_candidates"]
RENAME = {"uniprot_accession": "accession", "uniprot_id": "entry_name",
          "uniprot_protein_name": "protein_name", "uniprot_gene": "gene",
          "uniprot_organism": "organism", "subcellular_location_cc": "subcellular_location_raw"}

# per-accession annotations fetched by fetch_uniprot_annotations.py
ANN_COLS = {"Keywords": "keywords", "Cofactor": "cofactor_raw",
            "Protein families": "protein_family", "Length": "length",
            "Mass": "mass", "Taxonomic lineage": "lineage"}
ANN_KEYS = list(ANN_COLS.values()) + ["cofactors", "ec_class"]

EC_NAME = {"1": "Oxidoreductase", "2": "Transferase", "3": "Hydrolase",
           "4": "Lyase", "5": "Isomerase", "6": "Ligase", "7": "Translocase"}
COF_NAME = re.compile(r"Name=([^;]+);")


def cofactor_names(raw):
    """['Mg(2+)', 'Zn(2+)'] from the COFACTOR comment block."""
    if not raw:
        return None
    seen, out = set(), []
    for n in COF_NAME.findall(raw):
        n = n.strip()
        if n and n not in seen:
            seen.add(n)
            out.append(n)
    return out or None


def ec_classes(ec):
    """['Hydrolase'] from '3.4.21.-' (an entry can carry several EC numbers)."""
    if not ec:
        return None
    out = []
    for e in str(ec).split(";"):
        e = e.strip()
        if e and e[0] in EC_NAME and EC_NAME[e[0]] not in out:
            out.append(EC_NAME[e[0]])
    return out or None


def load_annotations():
    """accession -> annotation block."""
    if not os.path.isfile(ANN):
        print(f"note: {ANN} not found — annotations will be null")
        return {}
    a = pd.read_csv(ANN, sep="\t", dtype=str)
    ann = {}
    for r in a.to_dict("records"):
        blk = {dst: clean(r.get(src)) for src, dst in ANN_COLS.items()}
        for k in ("length", "mass"):
            blk[k] = int(float(blk[k])) if blk[k] not in (None, "") else None
        blk["keywords"] = [k.strip() for k in blk["keywords"].split(";")] if blk["keywords"] else None
        blk["cofactors"] = cofactor_names(blk.pop("cofactor_raw"))
        ann[r["Entry"]] = blk
    return ann


def clean(v):
    """NaN/NaT -> None, numpy scalars -> python scalars."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (pd.Timestamp,)):
        return str(v)
    if hasattr(v, "item"):
        return v.item()
    return v


def main():
    if os.path.abspath(SRC) == os.path.abspath(OUT):
        raise SystemExit("refusing to overwrite the source file")

    ann = load_annotations()
    m = pd.read_csv(MAP, low_memory=False)
    lookup = {}
    for r in m.to_dict("records"):
        block = {RENAME.get(k, k): clean(r.get(k)) for k in KEEP}
        extra = ann.get(block["accession"]) if block["accession"] else None
        block.update(extra or {k: None for k in ANN_KEYS if k != "ec_class"})
        block["ec_class"] = ec_classes(block.get("ec_number"))
        lookup[(str(r["pmid"]), int(r["protein_index"]))] = block

    opener = gzip.open if SRC.endswith(".gz") else open
    with opener(SRC, "rt") as fh:
        data = json.load(fh)
    n_rec = n_mapped = n_loc = n_kw = n_cof = 0
    for pmid, entry in data.items():
        for i, p in enumerate(entry.get("proteins", [])):
            blk = lookup.get((str(pmid), i))
            if blk is None:                       # record absent from the mapping table
                blk = {RENAME.get(k, k): None for k in KEEP}
                blk.update({k: None for k in ANN_KEYS})
                blk["match_status"] = "not_evaluated"
            p["uniprot"] = blk
            n_rec += 1
            n_mapped += blk["accession"] is not None
            n_loc += bool(blk["localization_confident"])
            n_kw  += blk.get("keywords") is not None
            n_cof += blk.get("cofactors") is not None

    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

    print(f"papers                     : {len(data)}")
    print(f"protein records            : {n_rec}")
    print(f"  with a UniProt accession : {n_mapped} ({n_mapped/n_rec:.1%})")
    print(f"  with a confident locali. : {n_loc} ({n_loc/n_rec:.1%})")
    print(f"  with keywords            : {n_kw} ({n_kw/n_rec:.1%})")
    print(f"  with a cofactor          : {n_cof} ({n_cof/n_rec:.1%})")
    print(f"\nsource kept as {SRC}")
    print(f"written -> {OUT}  ({os.path.getsize(OUT)/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
