"""Aggregate the clustering grid into one tidy table.

For every (model, min_community_size, threshold) config it collects
  * the internal indices already stored in *_FIELD_CLUSTER_METRICS.csv
  * compression  = n_clusters / n_unique_values
  * an external pairwise F1 against the rule-based gold synonym set

source_key is excluded everywhere: it is a record identifier, not a semantic
field (silhouette -0.09 over 4,149 values in every config).
"""
# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import GRID_ROOT, need
import glob
import os
import re
import sys
import numpy as np

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gold_probes as G  # noqa: E402

ROOT = need(GRID_ROOT, "Tree of raw grid-search output, one directory per configuration. Produced by replication/clustering/run_clustering.sh grid.")
OUT = os.path.dirname(os.path.abspath(__file__))
DROP_FIELDS = {"source_key"}
MAX_PER_CLASS = 20  # cap so one huge class cannot dominate the pairwise score


def parse_path(metrics_path):
    m = re.search(r"model=([^/]+)/min=(\d+)/t=([\d.]+)_FIELD_CLUSTER_METRICS", metrics_path)
    return m.group(1), int(m.group(2)), float(m.group(3))


def pairwise_prf(gold, pred):
    """Pairwise precision/recall/F1 between two labellings of the same items."""
    g = pd.factorize(pd.Series(gold))[0]
    p_ = np.asarray(pred)
    iu = np.triu_indices(len(g), k=1)
    same_gold = (g[:, None] == g[None, :])[iu]
    # noise (-1) is a singleton: two noise items are not a predicted match
    same_pred = ((p_[:, None] == p_[None, :]) & (p_[:, None] != -1))[iu]
    tp = int((same_gold & same_pred).sum())
    fp = int((~same_gold & same_pred).sum())
    fn = int((same_gold & ~same_pred).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def build_gold_index():
    """Pick the capped gold item set once, from value frequencies in the corpus.

    The value set is identical in every config (the same corpus is clustered),
    so the gold items are fixed across the grid and scores stay comparable.
    """
    ref = sorted(glob.glob(f"{ROOT}/model=*/min=2/t=0.9_ALL_FIELDS.csv.gz"))[0]
    df = pd.read_csv(ref, usecols=["field", "value"])
    df = df[df.field.isin(G.GOLD)]
    freq = df.groupby(["field", "value"]).size().rename("n").reset_index()
    freq["gold"] = [G.label(f, v) for f, v in zip(freq.field, freq.value)]
    freq = freq.dropna(subset=["gold"])
    keep = (freq.sort_values("n", ascending=False)
                .groupby(["field", "gold"], sort=False)
                .head(MAX_PER_CLASS))
    return keep[["field", "value", "gold"]].reset_index(drop=True)


def main():
    gold_idx = build_gold_index()
    print(f"gold items: {len(gold_idx)}")
    print(gold_idx.groupby("field").agg(values=("value", "size"),
                                        classes=("gold", "nunique")).to_string())

    n_unique = None
    rows_internal, rows_gold = [], []

    paths = sorted(glob.glob(f"{ROOT}/model=*/min=*/t=*_FIELD_CLUSTER_METRICS.csv"))
    for k, mp in enumerate(paths, 1):
        model, mcs, thr = parse_path(mp)

        met = pd.read_csv(mp)
        met = met[~met.field.isin(DROP_FIELDS)]
        met["model"], met["min_size"], met["threshold"] = model, mcs, thr
        rows_internal.append(met)

        af = mp.replace("_FIELD_CLUSTER_METRICS.csv", "_ALL_FIELDS.csv.gz")
        clus = pd.read_csv(af, usecols=["field", "value", "cluster_id"])
        clus = clus[~clus.field.isin(DROP_FIELDS)].drop_duplicates(["field", "value"])

        if n_unique is None:
            n_unique = clus.groupby("field").size().rename("n_unique")

        merged = gold_idx.merge(clus, on=["field", "value"], how="left")
        for field, sub in merged.groupby("field"):
            sub = sub.dropna(subset=["cluster_id"])
            p, r, f1 = pairwise_prf(sub.gold.tolist(), sub.cluster_id.astype(int).tolist())
            rows_gold.append(dict(model=model, min_size=mcs, threshold=thr, field=field,
                                  gold_p=p, gold_r=r, gold_f1=f1, n_items=len(sub)))
        if k % 25 == 0:
            print(f"  {k}/{len(paths)}", flush=True)

    internal = pd.concat(rows_internal, ignore_index=True)
    internal = internal.merge(n_unique, on="field")
    internal["compression"] = internal.n_clusters / internal.n_unique
    internal["coverage"] = internal.n_used / internal.n_total

    gold = pd.DataFrame(rows_gold)
    internal.to_csv(f"{OUT}/grid_internal.csv", index=False)
    gold.to_csv(f"{OUT}/grid_gold.csv", index=False)
    print(f"wrote grid_internal.csv ({len(internal)} rows), grid_gold.csv ({len(gold)} rows)")


if __name__ == "__main__":
    main()
