#!/usr/bin/env python
"""
Map each extracted protein record to a UniProt (Swiss-Prot) accession and a
subcellular-localization class.

Input   : the extracted purification records (enzyme_name + organism_source per
          record); set PROTOPURE_PROTEINS_JSON, or take
          protopure_purification_records.json.gz from the data deposit
Ref     : Swiss-Prot TSV dump, downloaded once to CACHE_DIR
Output  : protein_uniprot_localization.csv     (one row per protein record)

Two independent anchors are used, in this order:

  1. PUBLICATION.  Swiss-Prot records which papers each entry was curated from,
     so the PMID of the source paper gives a short candidate list (median 1
     entry per paper for this corpus).  The extracted name is matched inside
     that list.
  2. ORGANISM.  Fall back to matching the name against every Swiss-Prot entry
     of the same species.

Matching itself is exact-alias only: a normalized form of `enzyme_name` must
equal a gene name, a protein name, a synonym, or the UniProt ID.  No fuzzy
matching and no free-text search -- both produced visibly wrong hits in testing
(e.g. "11b-HSD1" -> Intersectin-1).

Where both anchors fire they agree on 95.5% of accessions and 98.3% of
localization classes, which is the main evidence that either is trustworthy.
"""
import gzip, json, os, pickle, re, sys, unicodedata
from collections import defaultdict

import pandas as pd
import requests

# Paths.  The defaults reproduce the layout the published results were produced
# with; each can be redirected with an environment variable so the stage can be
# run on pipeline output on another machine, without writing into the package.
#   PROTOPURE_PROTEINS_JSON   extraction output, {pmid: {"proteins": [...]}}
#                             (.json or .json.gz)
#   PROTOPURE_UNIPROT_CACHE   where the Swiss-Prot dump and indexes live
#   PROTOPURE_LOCALIZATION_CSV  this stage's output table
DASH = os.environ.get("PROTOPURE_DASHBOARD",
                      os.path.join(os.path.dirname(os.path.dirname(
                          os.path.dirname(os.path.abspath(__file__)))), "outputs"))
HERE      = os.path.dirname(os.path.abspath(__file__))
PROTEINS  = os.environ.get("PROTOPURE_PROTEINS_JSON",
                           os.path.join(DASH, "data", "proteins.json.gz"))
CACHE_DIR = os.environ.get("PROTOPURE_UNIPROT_CACHE",
                           os.path.join(HERE, "uniprot_cache"))
SP_TSV    = os.path.join(CACHE_DIR, "swissprot_all.tsv.gz")
SP_PMIDS  = os.path.join(CACHE_DIR, "swissprot_pmids.tsv.gz")
SP_INDEX  = os.path.join(CACHE_DIR, "sp_index.pkl")
PMID_IDX  = os.path.join(CACHE_DIR, "pmid2acc.pkl")
OUT       = os.environ.get("PROTOPURE_LOCALIZATION_CSV",
                           os.path.join(HERE, "protein_uniprot_localization.csv"))

SP_FIELDS = ("accession,id,protein_name,gene_names,organism_name,organism_id,"
             "cc_subcellular_location,ft_signal,ft_transmem,ec,length")

# ─── normalization ────────────────────────────────────────────────────────────
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon",
         "κ": "kappa", "λ": "lambda", "μ": "mu", "σ": "sigma", "ω": "omega",
         "θ": "theta", "ζ": "zeta", "η": "eta"}

def norm(s):
    s = str(s)
    for g, l in GREEK.items():
        s = s.replace(g, l)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "", s)

STRIP = re.compile(r"\b(recombinant|his[-\s]?tagged?|his[-\s]?6|6x?[-\s]?his|n[-\s]?terminal|"
                   r"c[-\s]?terminal|gst[-\s]?fusion|mbp[-\s]?fusion|full[-\s]?length|truncated|"
                   r"wild[-\s]?type|apoenzyme|apo|holo|selenomethionine|semet|isoform|precursor|"
                   r"protein|enzyme|fragment|domain|subunit|tagged|fusion|mutant|variant)\b", re.I)
MUT   = re.compile(r"\b[A-Z]\d{1,4}[A-Z]\b")                       # C411S
RANGE = re.compile(r"\(?\s*(residues\s*)?\d{1,4}\s*[-–]\s*\d{1,4}\s*\)?")

def name_variants(name):
    """Progressively stripped forms of an extracted enzyme name, best first."""
    n = str(name)
    yield n
    n1 = re.sub(r"\([^)]*\)", " ", n)
    yield n1                                            # drop parentheticals
    for inner in re.findall(r"\(([^)]*)\)", n):
        yield inner                                     # keep only the acronym
    for base in (n, n1):
        v = MUT.sub(" ", RANGE.sub(" ", base))
        yield v
        yield STRIP.sub(" ", v)

def split_protein_names(pname):
    """'Chaperonin GroEL (EC 5.6.1.7) (60 kDa chaperonin)' -> each name form."""
    s, out, depth, cur = str(pname), [], 0, []
    for ch in s:
        if ch == "(":
            if depth == 0:
                out.append("".join(cur).strip()); cur = []
            else:
                cur.append(ch)
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                out.append("".join(cur).strip()); cur = []
            else:
                cur.append(ch)
        else:
            cur.append(ch)
    out.append("".join(cur).strip())
    return [o for o in out if o and not o.startswith("EC ")]

def species_key(org):
    """'Escherichia coli (strain K12)' / 'Escherichia coli K-12' -> ('escherichia','coli')."""
    o = re.sub(r"\(.*?\)", " ", str(org))
    toks = [t for t in re.findall(r"[A-Za-z.]+", o)]
    toks = [t.lower().strip(".") for t in toks]
    if not toks:
        return None
    genus = toks[0]
    sp = toks[1] if len(toks) > 1 and toks[1] not in ("sp", "spp", "strain") else None
    return (genus, sp)

# ─── Swiss-Prot reference ─────────────────────────────────────────────────────
def download_swissprot():
    os.makedirs(CACHE_DIR, exist_ok=True)
    if os.path.exists(SP_TSV):
        return
    print("[uniprot] downloading Swiss-Prot (this takes a few minutes)...", flush=True)
    r = requests.get("https://rest.uniprot.org/uniprotkb/stream",
                     params={"query": "(reviewed:true)", "fields": SP_FIELDS,
                             "format": "tsv", "compressed": "true"},
                     stream=True, timeout=3600)
    r.raise_for_status()
    with open(SP_TSV, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)

def download_pmids():
    os.makedirs(CACHE_DIR, exist_ok=True)
    if os.path.exists(SP_PMIDS):
        return
    print("[uniprot] downloading Swiss-Prot citation table...", flush=True)
    r = requests.get("https://rest.uniprot.org/uniprotkb/stream",
                     params={"query": "(reviewed:true)",
                             "fields": "accession,lit_pubmed_id",
                             "format": "tsv", "compressed": "true"},
                     stream=True, timeout=3600)
    r.raise_for_status()
    with open(SP_PMIDS, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)


def build_pmid_index():
    """PMID -> list of Swiss-Prot accessions curated from that publication."""
    if os.path.exists(PMID_IDX):
        return pickle.load(open(PMID_IDX, "rb"))
    download_pmids()
    d = pd.read_csv(SP_PMIDS, sep="\t")
    d.columns = ["acc", "pmids"]
    pm = defaultdict(list)
    for a, ps in zip(d.acc, d.pmids):
        if isinstance(ps, str):
            for x in ps.split(";"):
                x = x.strip()
                if x:
                    pm[x].append(a)
    pm = dict(pm)
    pickle.dump(pm, open(PMID_IDX, "wb"))
    return pm


def build_index():
    if os.path.exists(SP_INDEX):
        return pickle.load(open(SP_INDEX, "rb"))
    download_swissprot()
    df = pd.read_csv(SP_TSV, sep="\t", low_memory=False)
    df.columns = ["acc", "id", "pname", "genes", "org", "taxid",
                  "subcell", "signal", "transmem", "ec", "length"]
    print(f"[uniprot] {len(df)} Swiss-Prot entries", flush=True)

    alias   = defaultdict(list)     # normalized alias   -> row indices
    by_sp   = defaultdict(set)      # (genus, species)   -> row indices
    by_gen  = defaultdict(set)      # genus              -> row indices
    for i, r in enumerate(df.itertuples()):
        forms = split_protein_names(r.pname)
        if isinstance(r.genes, str):
            forms += r.genes.split()
        forms += [str(r.id), str(r.id).split("_")[0]]
        for f in forms:
            n = norm(f)
            if len(n) >= 2:
                alias[n].append(i)
        k = species_key(r.org)
        if k:
            by_gen[k[0]].add(i)
            if k[1]:
                by_sp[k].add(i)
    ix = {"df": df, "alias": dict(alias),
          "by_sp": {k: v for k, v in by_sp.items()},
          "by_gen": {k: v for k, v in by_gen.items()}}
    pickle.dump(ix, open(SP_INDEX, "wb"))
    return ix

# ─── localization vocabulary (first stated location wins) ─────────────────────
LOC_RULES = [
    ("Secreted",              r"\bsecreted\b"),
    ("Periplasm",             r"\bperiplasm"),
    ("Cell outer membrane",   r"outer membrane"),
    ("Cell wall / surface",   r"cell wall|cell surface|fimbrium|flagell|pilus"),
    ("Mitochondrion",         r"\bmitochondri"),
    ("Chloroplast/plastid",   r"\bplastid|chloroplast|thylakoid"),
    ("Nucleus",               r"\bnucleus\b|\bnucleoplasm|\bnucleolus|\bnuclear\b"),
    ("Endoplasmic reticulum", r"endoplasmic reticulum|\bmicrosom|sarcoplasmic reticulum"),
    ("Golgi",                 r"\bgolgi"),
    ("Lysosome/vacuole",      r"\blysosom|\bvacuol"),
    ("Peroxisome",            r"peroxisom|glycosom"),
    ("Endosome",              r"\bendosom"),
    ("Lipid droplet",         r"lipid droplet"),
    ("Cell inner membrane",   r"cell inner membrane|plasma membrane"),
    ("Cell membrane",         r"\bcell membrane\b|\bmembrane\b"),
    ("Cytoplasm / cytosol",   r"\bcytoplasm|\bcytosol"),
]

def loc_class(cc):
    """UniProt lists the primary location first; classify that clause only."""
    if not isinstance(cc, str) or not cc.strip():
        return None
    s = re.sub(r"\{[^}]*\}", " ", cc.lower())
    s = s.split("subcellular location:", 1)[-1]
    s = re.split(r"[.;]", s)[0]
    for lab, pat in LOC_RULES:
        if re.search(pat, s):
            return lab
    return "other"

# ─── matching ─────────────────────────────────────────────────────────────────
def make_matcher(ix, pmid_map, n_records_per_pmid):
    SP, ALIAS, BY_SP, BY_GEN = ix["df"], ix["alias"], ix["by_sp"], ix["by_gen"]
    accs = SP.acc.values
    row_of = {a: i for i, a in enumerate(accs)}

    def alias_hits(enzyme, pool):
        """Rows in `pool` whose aliases match a normalized variant of the name."""
        if not isinstance(enzyme, str):
            return []
        pool, seen = set(pool), set()
        for v in name_variants(enzyme):
            n = norm(v)
            if not n or n in seen:
                continue
            seen.add(n)
            got, out = set(), []
            for i in ALIAS.get(n, ()):
                if i in pool and accs[i] not in got:
                    got.add(accs[i]); out.append(i)
            if out:
                return out
        return []

    def species_pool(organism):
        k = species_key(organism) if isinstance(organism, str) else None
        if k is None:
            return None, None
        pool = BY_SP.get(k)
        if pool:
            return pool, "species"
        pool = BY_GEN.get(k[0])
        return (pool, "genus_only") if pool else (None, None)

    def resolve(pmid, enzyme, organism):
        """-> (row, tier, n_candidates, localization_is_unambiguous)"""
        pool, ptier = species_pool(organism)

        # ── anchor 1: the publication ────────────────────────────────────────
        cited = [row_of[a] for a in pmid_map.get(str(pmid), ()) if a in row_of]
        if cited:
            hits = alias_hits(enzyme, cited)
            if len(hits) == 1:
                return hits[0], "pmid+name", 1, True
            if len(hits) > 1:
                narrowed = [i for i in hits if pool and i in pool] or hits
                return (narrowed[0],
                        "pmid+name+organism" if len(narrowed) == 1 else "pmid+name_ambiguous",
                        len(narrowed), _agree(SP, narrowed))
            # no name match: accept only when the paper is cited by a single
            # entry AND describes a single protein, so the pairing is forced
            narrowed = [i for i in cited if pool and i in pool] or cited
            if len(narrowed) == 1 and n_records_per_pmid.get(pmid, 99) == 1:
                return narrowed[0], "pmid_sole_entry", 1, True

        # ── anchor 2: the organism ───────────────────────────────────────────
        if pool is None:
            return None, ("no_organism" if not isinstance(organism, str)
                          else "organism_not_in_swissprot"), 0, False
        hits = alias_hits(enzyme, pool)
        if len(hits) == 1:
            return hits[0], f"organism+name_{ptier}", 1, True
        if len(hits) > 1:
            return hits[0], f"organism+name_ambiguous_{ptier}", len(hits), _agree(SP, hits)
        return None, "no_name_match", 0, False

    return resolve


def _agree(SP, rows):
    """True when every candidate entry gives the same localization class."""
    locs = {loc_class(SP.subcell.iloc[i]) for i in rows}
    locs.discard(None)
    return len(locs) <= 1


# ─── main ─────────────────────────────────────────────────────────────────────
def load_records():
    opener = gzip.open if PROTEINS.endswith(".gz") else open
    with opener(PROTEINS, "rt") as fh:
        d = json.load(fh)
    rows = []
    for pmid, v in d.items():
        for i, p in enumerate(v.get("proteins", [])):
            rows.append({"pmid": pmid, "protein_index": i,
                         "enzyme_name": p.get("enzyme_name"),
                         "organism_source": p.get("organism_source")})
    return pd.DataFrame(rows)

def main():
    ix = build_index()
    pmid_map = build_pmid_index()
    df = load_records()
    per_pmid = df.groupby("pmid").size().to_dict()
    SP = ix["df"]
    resolve = make_matcher(ix, pmid_map, per_pmid)

    out = []
    for r in df.itertuples():
        if not isinstance(r.enzyme_name, str) and not isinstance(r.organism_source, str):
            out.append((None, "missing_field", 0, False)); continue
        out.append(resolve(r.pmid, r.enzyme_name, r.organism_source))
    df["sp_row"]         = [a for a, _, _, _ in out]
    df["match_status"]   = [b for _, b, _, _ in out]
    df["n_candidates"]   = [c for _, _, c, _ in out]
    df["loc_unambiguous"] = [d for _, _, _, d in out]

    ok = df.sp_row.notna()
    idx = df.loc[ok, "sp_row"].astype(int)
    for col, src in [("uniprot_accession", "acc"), ("uniprot_id", "id"),
                     ("uniprot_protein_name", "pname"), ("uniprot_gene", "genes"),
                     ("uniprot_organism", "org"), ("subcellular_location_cc", "subcell"),
                     ("signal_peptide", "signal"), ("transmembrane", "transmem"),
                     ("ec_number", "ec")]:
        df[col] = None
        df.loc[ok, col] = SP[src].iloc[idx].values
    df["localization"] = df.subcellular_location_cc.map(loc_class)
    # a localization is trustworthy when the name matched one entry, or when every
    # candidate entry (usually the same protein in different strains) agrees
    df["localization_confident"] = df.localization.notna() & df.loc_unambiguous
    df.drop(columns=["sp_row"]).to_csv(OUT, index=False)

    n = len(df)
    elig = df[~df.match_status.isin(["missing_field", "no_organism",
                                     "organism_not_in_swissprot"])]
    df["anchor"] = df.match_status.str.split("+").str[0].str.split("_").str[0]
    print(f"\nrecords                     : {n}")
    print(f"mapped to an accession      : {ok.sum()} ({ok.sum()/n:.1%} of all, "
          f"{ok.sum()/max(1,len(elig)):.1%} of eligible)")
    print(f"distinct accessions         : {df.uniprot_accession.nunique()}")
    lok = df.localization.notna()
    print(f"with a localization         : {lok.sum()} ({lok.sum()/n:.1%} of all, "
          f"{lok.sum()/max(1,ok.sum()):.1%} of mapped)")
    print(f"\nmatch status:\n{df.match_status.value_counts().to_string()}")
    print(f"\nanchor used:\n{df[ok].anchor.value_counts().to_string()}")
    print(f"\nlocalization:\n{df.localization.value_counts().to_string()}")
    print(f"\nwritten -> {OUT}")

if __name__ == "__main__":
    main()
