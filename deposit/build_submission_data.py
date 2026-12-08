#!/usr/bin/env python3
"""Assemble the data deposit for the ProtoPure (GPT) manuscript.

Everything written here already exists somewhere in the project; this script only
collects it, converts the one file that is not safe to distribute, and checks the
pieces line up with each other.

  1. purification records   proteins.json.gz as published to the dashboard --
                            4,539 papers, 12,179 protein records, the 12 extracted
                            fields. Also emitted flat as CSV, because journals and
                            reviewers ask for a table.
  2. field-value clusters   min=2/t=0.9_ALL_FIELDS.csv from the grid search --
                            one row per (paper, protein, field): the raw extracted
                            string, its cluster, the cluster's representative label
                            and the UMAP x/y used for display only. This is the
                            configuration the manuscript's abundance analyses use
                            (BioSimCSE-BioLinkBERT-BASE, min_community_size 2,
                            threshold 0.9) over the full corpus: 96,270 values from
                            4,149 papers.
  3. embeddings             one .npz per grid-search encoder. The vectors live only
                            inside the run pickles; a pickle executes arbitrary code
                            when loaded, so it must not be the distributed artifact.
                            Written as .npz with explicit unicode dtypes, so each
                            opens with allow_pickle=False, and verified to.
                            Deduplicated: the encoder sees the value string alone,
                            so one vector is stored per distinct string (38,409 of
                            the 96,270 rows) and the cluster table carries a
                            text_id into it. Expansion is embeddings[text_id].
  4. cluster metrics        per-field silhouette / Davies-Bouldin / n_clusters.
  5. corpus manifest        metadata.json -- the publications the pipeline saw,
                            with title, journal, date and collection. This is
                            bibliographic metadata only, never full text, so there
                            is nothing to redistribute. It is what the screening
                            funnel in the manuscript counts, and it is the join
                            table for every PMID in the other files.

One repair is applied. Five extracted values (two PMIDs) contain a literal NUL
byte where a degree sign should be -- the sequence "\x00b0" instead of U+00B0.
A NUL truncates the field in every CSV reader, which is how it was found: the
cluster CSV lost everything after "4 " in one desalting_process entry. The
deposit writes "\u00b0" in all four artifacts, and the count is reported so the
change is on the record rather than silent.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import pickle
import re
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

SRC_JSON = Path("/data/ralmadamonter/llm_dashboard/data/proteins.json.gz")
SRC_JSON_UNIPROT = Path("/data/ralmadamonter/llm_dashboard/data/proteins_with_uniprot.json.gz")
SRC_META = Path("/data/ralmadamonter/llm_dashboard/data/metadata.json")
GRID = Path("/data/ralmadamonter/llm_project/joint_clustering/"
            "join_clustering_grid_third")
PRIMARY = "kamalkraj__BioSimCSE-BioLinkBERT-BASE"

# every encoder in the grid search that has stored embeddings, with the short
# label used in the figures and whether the manuscript names it (the paper
# reports ten; BioMed-RoBERTa and BiomedBERT were run and appear in the grid
# tables, the two pritamdeka S-BioBERT variants were run but not reported).
MODELS = {
    "allenai__scibert_scivocab_uncased":              ("SciBERT", True),
    "bioformers__bioformer-8L":                       ("Bioformer-8L", True),
    "dmis-lab__biobert-large-cased-v1.1-mnli":        ("BioBERT-large", True),
    "dmis-lab__biobert-v1.1":                         ("BioBERT", True),
    "cambridgeltl__SapBERT-from-PubMedBERT-fulltext": ("SapBERT", True),
    "kamalkraj__BioSimCSE-BioLinkBERT-BASE":          ("BioSimCSE-BioLinkBERT", True),
    "NeuML__pubmedbert-base-embeddings":              ("PubMedBERT", True),
    "FremyCompany__BioLORD-2023-C":                   ("BioLORD-2023-C", True),
    "sentence-transformers__all-MiniLM-L6-v2":        ("all-MiniLM-L6-v2", True),
    "sentence-transformers__all-mpnet-base-v2":       ("all-mpnet-base-v2", True),
    "allenai__biomed_roberta_base":                   ("BioMed-RoBERTa", False),
    "microsoft__BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext":
                                                      ("BiomedBERT", False),
    "pritamdeka__BioBERT-mnli-snli-scinli-scitail-mednli-stsb":
                                                      ("S-BioBERT-stsb", False),
    "pritamdeka__S-BioBert-snli-multinli-stsb":       ("S-BioBERT-multinli", False),
}
OUT = Path("/data/ralmadamonter/llm_project/submission_data")

FIELDS = ["enzyme_name", "organism_source", "strain", "expression_strain", "plasmid",
          "molecular_weight", "medium_name", "inducer", "induction_temperature",
          "lysis_buffer", "elution_buffer", "desalting_process"]
JOIN = ["key", "protein_index", "field"]
NUL_DEGREE = "\x00b0"      # a mangled U+00B0; NUL truncates CSV fields


def repair(v):
    """Replace the mangled degree sign; leave everything else untouched."""
    if isinstance(v, str) and "\x00" in v:
        return v.replace(NUL_DEGREE, "\u00b0").replace("\x00", "")
    return v


def jkey(df: pd.DataFrame) -> pd.Series:
    return df[JOIN].astype(str).agg("|".join, axis=1)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    # ── 1. purification records ──────────────────────────────────────────────
    with gzip.open(SRC_JSON, "rt") as f:
        raw = json.load(f)
    meta = json.load(open(SRC_META))
    nprot = sum(len(e.get("proteins") or []) for e in raw.values())
    print(f"records : {len(raw):,} papers, {nprot:,} protein records")

    nfix = 0
    for entry in raw.values():
        for p in (entry.get("proteins") or []):
            for f, v in list(p.items()):
                r = repair(v)
                if r is not v:
                    p[f] = r
                    nfix += 1
    print(f"          repaired {nfix} NUL-mangled degree signs")
    with gzip.open(OUT / "protopure_purification_records.json.gz", "wt",
                   encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)

    with gzip.open(SRC_JSON_UNIPROT, "rt") as f:
        rawu = json.load(f)
    for entry in rawu.values():
        for p in (entry.get("proteins") or []):
            for fn, v in list(p.items()):
                p[fn] = repair(v)
    with gzip.open(OUT / "protopure_purification_records_with_uniprot.json.gz", "wt",
                   encoding="utf-8") as f:
        json.dump(rawu, f, ensure_ascii=False)

    rows = []
    for key, entry in raw.items():
        m = meta.get(key, {})
        for pi, p in enumerate(entry.get("proteins") or []):
            r = {"pmid": key, "protein_index": pi,
                 "title": m.get("title"), "journal": m.get("source"),
                 "pub_date": m.get("pub_date"),
                 "collection": ";".join(m.get("groups") or entry.get("groups") or []),
                 "uniprot_ids": ";".join(entry.get("Uniprot_IDS") or [])}
            for f in FIELDS:
                r[f] = p.get(f)
            rows.append(r)
    flat = pd.DataFrame(rows)
    flat.to_csv(OUT / "protopure_purification_records.csv.gz", index=False,
                compression="gzip")
    print(f"          flat table {flat.shape[0]:,} x {flat.shape[1]}")

    # ── 2. field-value clusters ──────────────────────────────────────────────
    # the configuration the manuscript's abundance analyses use:
    # BioSimCSE-BioLinkBERT-BASE, min_community_size 2, cosine threshold 0.9,
    # over the full seven-collection corpus.
    clu = pd.read_csv(GRID / f"model={PRIMARY}" / "min=2" / "t=0.9_ALL_FIELDS.csv")
    with open(GRID / f"model={PRIMARY}" / "min=2" / "t=0.9.pkl", "rb") as f:
        pk = pickle.load(f)
    rec = pd.DataFrame(pk["records"])
    assert len(rec) == len(clu), "pickle and ALL_FIELDS row counts disagree"

    # the CSV truncated the NUL rows on write; take those values from the pickle
    pos0 = pd.Series(np.arange(len(rec)), index=jkey(rec))
    assert pos0.index.is_unique, "pickle join key is not unique"
    ord0 = pos0.reindex(jkey(clu))
    assert ord0.notna().all(), "a cluster row has no pickle record"
    ord0 = ord0.to_numpy(np.int64)
    pkv = np.array([repair(x) for x in rec.value.astype(str).to_numpy()[ord0]])
    trunc = np.flatnonzero(pkv != clu.value.astype(str).map(repair).to_numpy())
    clu["value"] = clu["value"].map(repair)
    clu.loc[clu.index[trunc], "value"] = pkv[trunc]
    clu["cluster_label"] = clu["cluster_label"].map(repair)
    print(f"          restored {len(trunc)} value(s) truncated at a NUL byte")

    # the encoder sees the value string and nothing else, so identical strings
    # get identical vectors (verified below to ~1e-6).  Store one vector per
    # distinct string and an index back into the rows: 96,270 rows -> 38,409
    # vectors, which is what makes fourteen models' worth of embeddings a
    # sane download.
    texts = clu.value.astype(str)
    uniq = pd.Index(pd.unique(texts))
    clu["text_id"] = uniq.get_indexer(texts).astype(np.int32)
    assert (clu.text_id >= 0).all()
    clu.to_csv(OUT / "protopure_field_value_clusters.csv.gz", index=False,
               compression="gzip")
    print(f"clusters: {len(clu):,} field-value rows, "
          f"{clu.field.nunique()} fields, "
          f"{(clu.cluster_id != -1).sum():,} assigned / "
          f"{(clu.cluster_id == -1).sum():,} noise")

    txt = pd.DataFrame({"text_id": np.arange(len(uniq), dtype=np.int32),
                        "value": uniq.astype(str),
                        "n_rows": clu.text_id.value_counts().sort_index().to_numpy()})
    txt.to_csv(OUT / "protopure_value_texts.csv.gz", index=False, compression="gzip")
    print(f"texts   : {len(txt):,} distinct strings")

    # first row of the cluster table at which each distinct string appears,
    # expressed in PICKLE row order (the two orders differ)
    first = clu.groupby("text_id", sort=True).head(1).sort_values("text_id")
    take = ord0[first.index.to_numpy()]

    # ── 3. embeddings, one file per grid-search model ────────────────────────
    # flat, no subdirectory: a Zenodo record is flat, and keeping the local
    # layout identical means SHA256SUMS verifies in both places
    EDIR = OUT
    tid = txt.text_id.to_numpy(np.int32)
    val = txt.value.astype(str).to_numpy(dtype="<U800")
    index_rows = []

    for key, (label, cite) in MODELS.items():
        pkls = sorted((GRID / f"model={key}").glob("min=*/t=*.pkl"))
        if not pkls:
            print(f"  !! {label}: no stored embeddings, skipped")
            continue
        with open(pkls[0], "rb") as f:
            d = pickle.load(f)
        r = pd.DataFrame(d["records"])
        assert jkey(r).equals(jkey(rec)), f"{label}: record order differs"
        e = np.asarray(d["embeddings"], dtype=np.float32)

        # duplicate strings must agree before we keep only the first of each
        # (element-wise noise from batch padding is ~1e-4 for some encoders;
        # what has to hold is that the vectors are the same direction)
        dup = np.flatnonzero(clu.text_id.duplicated().to_numpy())[:20000]
        if len(dup):
            a = e[ord0[dup]]
            b = e[take[clu.text_id.to_numpy()[dup]]]
            delta = float(1.0 - (a * b).sum(1).min())
            assert delta < 1e-5, f"{label}: duplicate strings differ by {delta:.2e}"
        else:
            delta = 0.0

        emb = e[take]
        n = np.linalg.norm(emb, axis=1)
        assert abs(n.min() - 1) < 1e-3 and abs(n.max() - 1) < 1e-3, f"{label}: not unit norm"
        primary = key == PRIMARY
        emb = emb.astype(np.float32 if primary else np.float16)

        path = EDIR / f"protopure_embeddings_{label}.npz"
        np.savez_compressed(
            path,
            embeddings=emb,
            text_id=tid,
            value=val,
            model=np.array(key.replace("__", "/"), dtype="<U96"),
            label=np.array(label, dtype="<U32"),
            dtype_note=np.array(
                "float32" if primary else
                "float16; cast to float32 before use (cosine error < 1e-3)",
                dtype="<U96"),
            note=np.array("row i == text_id i of protopure_value_texts.csv.gz; "
                          "expand to the cluster table with embeddings[text_id]",
                          dtype="<U160"),
            normalised=np.array("L2 unit norm: cosine similarity = dot product",
                                dtype="<U64"),
        )
        with np.load(path, allow_pickle=False) as z:   # must open without pickle
            assert z["embeddings"].shape == emb.shape
        mb = path.stat().st_size / 2**20
        index_rows.append({"label": label, "model": key.replace("__", "/"),
                           "dim": emb.shape[1], "dtype": str(emb.dtype),
                           "in_manuscript": cite, "primary": primary,
                           "file": path.name, "size_mb": round(mb, 1)})
        print(f"  {label:24s} {emb.shape} {str(emb.dtype):8s} 1-cos {delta:.1e} "
              f"{mb:6.1f} MB{'   <- primary' if primary else ''}")

    idx = pd.DataFrame(index_rows)
    idx.to_csv(OUT / "protopure_embedding_models.csv", index=False)
    print(f"embed   : {len(idx)} models, "
          f"{idx.size_mb.sum():,.0f} MB total, {len(txt):,} vectors each")

    # ── 4. cluster metrics ───────────────────────────────────────────────────
    shutil.copy(GRID / f"model={PRIMARY}" / "min=2" / "t=0.9_FIELD_CLUSTER_METRICS.csv",
                OUT / "protopure_cluster_metrics.csv")
    for src, dst in [("grid_internal.csv", "protopure_grid_internal_metrics.csv"),
                     ("grid_diversity.csv", "protopure_grid_diversity.csv")]:
        p = Path("/data/ralmadamonter/llm_project/grid_eval") / src
        if p.exists():
            shutil.copy(p, OUT / dst)


    # ── 5. corpus manifest ───────────────────────────────────────────────────
    with_records = set(raw)
    man = []
    for pmid, m in meta.items():
        man.append({
            "pmid": pmid,
            "title": repair(m.get("title")),
            "journal": m.get("source"),
            "pub_date": m.get("pub_date"),
            "year": next((int(t) for t in re.findall(r"1[89]\d\d|20\d\d",
                                                     str(m.get("pub_date") or ""))), None),
            "collection": ";".join(m.get("groups") or []),
            "full_text_format": m.get("format"),
            "url": m.get("url"),
            "has_purification_record": pmid in with_records,
            "n_protein_records": len(raw.get(pmid, {}).get("proteins") or []),
        })
    man = pd.DataFrame(man).sort_values(["collection", "year", "pmid"])
    man.to_csv(OUT / "protopure_corpus_manifest.csv.gz", index=False,
               compression="gzip")
    with gzip.open(OUT / "protopure_corpus_metadata.json.gz", "wt",
                   encoding="utf-8") as f:
        json.dump({k: {kk: repair(vv) for kk, vv in v.items()}
                   for k, v in meta.items()}, f, ensure_ascii=False)
    print(f"manifest: {len(man):,} publications, "
          f"{int(man.has_purification_record.sum()):,} with >=1 purification record, "
          f"{man.year.min():.0f}-{man.year.max():.0f}")
    orphan = with_records - set(meta)
    if orphan:
        print(f"          WARNING: {len(orphan)} PMIDs have records but no metadata")

    # ── 6. screening funnel, by collection ───────────────────────────────────
    # Reproduces the manuscript's funnel. Counted by COLLECTION MEMBERSHIP, not
    # by unique PMID: 710 publications belong to more than one collection, so the
    # column sums exceed the 10,521 distinct PMIDs in the manifest. The two
    # benchmark sets (azoreductases, sams) are excluded from the headline totals
    # because they are the validation data, not the large-scale application.
    BENCH = {"azoreductases", "sams"}
    fun = []
    for coll in sorted({c for m in meta.values() for c in (m.get("groups") or [])}):
        scr = [k for k, m in meta.items() if coll in (m.get("groups") or [])]
        hit = [k for k in scr if k in with_records]
        fun.append({"collection": coll,
                    "role": "benchmark" if coll in BENCH else "application",
                    "publications_screened": len(scr),
                    "with_purification_record": len(hit),
                    "pct": round(100 * len(hit) / len(scr), 1) if scr else np.nan,
                    "protein_records": sum(len(raw[k]["proteins"]) for k in hit)})
    fun = pd.DataFrame(fun)
    app = fun[fun.role == "application"]
    fun.loc[len(fun)] = {"collection": "TOTAL (application only)", "role": "",
                         "publications_screened": int(app.publications_screened.sum()),
                         "with_purification_record": int(app.with_purification_record.sum()),
                         "pct": round(100 * app.with_purification_record.sum()
                                      / app.publications_screened.sum(), 1),
                         "protein_records": int(app.protein_records.sum())}
    fun.to_csv(OUT / "protopure_funnel_by_collection.csv", index=False)
    print("\nfunnel (application collections only, by collection membership):")
    print(fun.to_string(index=False))

    # end-to-end check on the primary model: open without pickle, expand
    # through text_id, and confirm the strings land back on the cluster rows
    with np.load(OUT / "protopure_embeddings_BioSimCSE-BioLinkBERT.npz",
                 allow_pickle=False) as z:
        back = pd.read_csv(OUT / "protopure_field_value_clusters.csv.gz")
        assert (z["value"][back.text_id.to_numpy()]
                == back.value.astype(str).to_numpy()).all()
        assert z["embeddings"][back.text_id.to_numpy()].shape == (len(back), 768)
    print("          verified: npz opens with allow_pickle=False; "
          "embeddings[text_id] lands on all 96,270 cluster rows")

    # ── 7. checksums ─────────────────────────────────────────────────────────
    # basenames, not paths: a Zenodo record is flat, so this is the list a
    # downloader can actually run `sha256sum -c SHA256SUMS` against.
    sums = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS":
            h = hashlib.sha256()
            with p.open("rb") as fh:
                for b in iter(lambda: fh.read(1 << 20), b""):
                    h.update(b)
            sums.append(f"{h.hexdigest()}  {p.name}")
    (OUT / "SHA256SUMS").write_text("\n".join(sorted(sums, key=lambda x: x[66:])) + "\n")
    print(f"sums    : {len(sums)} files checksummed")

    print("\nfiles written to", OUT)
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            print(f"  {p.stat().st_size / 1e6:8.2f} MB  "
                  f"{p.relative_to(OUT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
