"""Cluster-count and effective-cluster-count tables for every grid configuration.

For each (model, min_community_size, threshold) x field it records

  n_clusters  distinct clusters, noise and "not mentioned" clusters removed
  H_bits      Shannon entropy of the cluster-size distribution
  eff_n       effective number of clusters, 2**H

Conventions follow plot_cluster_diversity.py: entries whose cluster is a
"not mentioned" placeholder are dropped, so both counts describe the protocols
that were actually reported, and entropy is taken over record counts per
cluster rather than over distinct strings.

source_key is excluded: it is a record identifier, not a semantic field.
"""
# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import GRID_ROOT, need
import glob
import math
import os
import re
from collections import Counter

import pandas as pd

ROOT = need(GRID_ROOT, "Tree of raw grid-search output, one directory per configuration. Produced by replication/clustering/run_clustering.sh grid.")
OUT = os.path.dirname(os.path.abspath(__file__))
DROP_FIELDS = {"source_key"}
NM_PATTERN = "not mention|not specified|not reported|^none$"


def H_bits(counts):
    total = sum(counts.values())
    return -sum((n / total) * math.log2(n / total) for n in counts.values() if n > 0)


def main():
    paths = sorted(glob.glob(f"{ROOT}/model=*/min=*/t=*_ALL_FIELDS.csv.gz"))
    rows = []
    for k, path in enumerate(paths, 1):
        m = re.search(r"model=([^/]+)/min=(\d+)/t=([\d.]+)_ALL_FIELDS", path)
        model, mcs, thr = m.group(1), int(m.group(2)), float(m.group(3))

        df = pd.read_csv(path, usecols=["field", "cluster_id", "cluster_label_short"])
        df = df[~df.field.isin(DROP_FIELDS)]
        df = df[df.cluster_id != -1]
        df = df[~df.cluster_label_short.str.lower()
                  .str.contains(NM_PATTERN, na=False, regex=True)]

        for field, sub in df.groupby("field"):
            sizes = Counter(sub.cluster_id)
            H = H_bits(sizes) if sizes else 0.0
            rows.append(dict(model=model, min_size=mcs, threshold=thr, field=field,
                             n=len(sub), n_clusters=len(sizes), H_bits=H, eff_n=2 ** H))
        if k % 50 == 0:
            print(f"  {k}/{len(paths)}", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(f"{OUT}/grid_diversity.csv", index=False)
    print(f"wrote grid_diversity.csv ({len(out)} rows)")


if __name__ == "__main__":
    main()
