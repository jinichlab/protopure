"""
Generates grid_metric_heatmaps/{silhouette,davies_bouldin,n_clusters}_heatmap__<model>.png

Three heatmaps per embedding model — silhouette, Davies-Bouldin, cluster count —
over the full parameter grid: rows are the 12 purification fields, columns are
the 25 (min_community_size, threshold) configurations. Cells where the field
collapsed to a single cluster carry no silhouette or Davies-Bouldin value; they
are drawn grey and labelled "1 cl".

Same layout as additional_code/check_metrics_clustering.py, with three changes:
the source data is the current grid rather than join_clustering_grid_second, the
model set is the twelve models reported in the paper, and n_clusters uses a log
colour scale because its values span 1 to ~1,600.

source_key is excluded: it is a record identifier, not a semantic field.

Input is grid_eval/grid_internal.csv, written by grid_eval/build_grid_table.py.
"""

# --- shared input/output paths ---------------------------------------------
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import FIGURES
import os

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# The grid tables ship alongside this script (grid_internal.csv,
# grid_diversity.csv), written there by build_grid_table.py and
# build_diversity_table.py.  They used to live in a grid_eval/ subdirectory.
EVAL = HERE
OUT = os.path.join(FIGURES, "grid_metric_heatmaps")

# The twelve models reported in the paper, in the order they are cited there.
MODELS = {
    "allenai__scibert_scivocab_uncased":                             "SciBERT",
    "bioformers__bioformer-8L":                                      "Bioformer-8L",
    "dmis-lab__biobert-large-cased-v1.1-mnli":                       "BioBERT-large",
    "dmis-lab__biobert-v1.1":                                        "BioBERT",
    "allenai__biomed_roberta_base":                                  "BioMed-RoBERTa",
    "cambridgeltl__SapBERT-from-PubMedBERT-fulltext":                "SapBERT",
    "kamalkraj__BioSimCSE-BioLinkBERT-BASE":                         "BioSimCSE-BioLinkBERT",
    "microsoft__BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext": "BiomedBERT",
    "NeuML__pubmedbert-base-embeddings":                             "PubMedBERT",
    "FremyCompany__BioLORD-2023-C":                                  "BioLORD-2023-C",
    "sentence-transformers__all-MiniLM-L6-v2":                       "all-MiniLM-L6-v2",
    "sentence-transformers__all-mpnet-base-v2":                      "all-mpnet-base-v2",
}

# metric column, file prefix, colourbar label, lower-is-better?, log colour?
METRICS = [
    ("silhouette_cosine", "silhouette", "silhouette (cosine)", False, False),
    ("davies_bouldin", "davies_bouldin", "Davies–Bouldin", True, False),
    ("n_clusters", "n_clusters", "number of clusters", False, True),
]

df = pd.read_csv(f"{EVAL}/grid_internal.csv")
missing = set(MODELS) - set(df.model.unique())
if missing:
    raise SystemExit(f"models absent from the grid: {sorted(missing)}")
df = df[df.model.isin(MODELS)].copy()
df["config"] = ("mcs=" + df.min_size.astype(str) + ", thr=" + df.threshold.astype(str))

CONFIG_ORDER = (df[["min_size", "threshold"]].drop_duplicates()
                  .sort_values(["min_size", "threshold"])
                  .apply(lambda r: f"mcs={int(r.min_size)}, thr={r.threshold}", axis=1)
                  .tolist())

os.makedirs(OUT, exist_ok=True)


def blank_labels(model_key, index):
    """Why each empty cell is empty.

    A field that collapsed to one cluster has a cluster count but no silhouette
    and no Davies-Bouldin value ("1 cl"); a field with nothing left after the
    size filter has no row in the metrics file at all ("n/a").
    """
    k = (df[df.model == model_key]
         .pivot_table(index="field", columns="config", values="n_clusters",
                      aggfunc="mean", dropna=False)
         .reindex(columns=CONFIG_ORDER).reindex(index))
    return k.map(lambda v: "n/a" if pd.isna(v) else ("1 cl" if v == 1 else ""))


def heatmap(model_key, label, metric, prefix, cbar_label, lower_better, logscale):
    sub = df[df.model == model_key]
    mat = (sub.pivot_table(index="field", columns="config", values=metric,
                           aggfunc="mean", dropna=False)
              .reindex(columns=CONFIG_ORDER))

    # rank fields by their best achievable value, best at the top
    key = mat.min(axis=1) if lower_better else mat.max(axis=1)
    mat = mat.loc[key.sort_values(ascending=lower_better).index]

    masked = np.ma.masked_invalid(mat.values)
    cmap = plt.cm.viridis.copy()
    cmap.set_bad(color="lightgray")

    fig, ax = plt.subplots(figsize=(max(8, 0.6 * mat.shape[1]),
                                    max(6, 0.25 * mat.shape[0])))
    norm = LogNorm(vmin=max(1, np.nanmin(mat.values)),
                   vmax=np.nanmax(mat.values)) if logscale else None
    im = ax.imshow(masked, aspect="auto", interpolation="nearest", cmap=cmap, norm=norm)

    ax.set_title(f"{cbar_label} by field/config — {label}")
    ax.set_xlabel("Configuration")
    ax.set_ylabel("Field")
    ax.set_xticks(np.arange(mat.shape[1]))
    ax.set_xticklabels(mat.columns, rotation=45, ha="right")
    ax.set_yticks(np.arange(mat.shape[0]))
    ax.set_yticklabels(mat.index)

    plt.colorbar(im, ax=ax).set_label(cbar_label)

    why = blank_labels(model_key, mat.index)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            if np.isnan(mat.iloc[i, j]):
                ax.text(j, i, why.iloc[i, j], ha="center", va="center", fontsize=7)

    plt.tight_layout()
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)
    path = os.path.join(OUT, f"{prefix}_heatmap__{safe}.png")
    plt.savefig(path, dpi=200)
    plt.close(fig)
    return path


def stacked(model_key, label):
    """One SI-ready figure per model: the three metrics stacked vertically.

    All three panels share the field order — taken from the silhouette panel —
    so a row means the same field in each, and only the bottom panel carries the
    configuration labels.
    """
    sub = df[df.model == model_key]
    mats = {metric: (sub.pivot_table(index="field", columns="config", values=metric,
                                     aggfunc="mean", dropna=False)
                        .reindex(columns=CONFIG_ORDER))
            for metric, *_ in METRICS}

    order = mats["silhouette_cosine"].max(axis=1).sort_values(ascending=False).index
    mats = {k: v.loc[order] for k, v in mats.items()}
    why = blank_labels(model_key, order)

    fig, axes = plt.subplots(3, 1, figsize=(11, 12.5), sharex=True)
    for ax, (metric, _, cbar_label, _, logscale), letter in zip(axes, METRICS, "ABC"):
        mat = mats[metric]
        cmap = plt.cm.viridis.copy()
        cmap.set_bad(color="lightgray")
        norm = LogNorm(vmin=max(1, np.nanmin(mat.values)),
                       vmax=np.nanmax(mat.values)) if logscale else None
        im = ax.imshow(np.ma.masked_invalid(mat.values), aspect="auto",
                       interpolation="nearest", cmap=cmap, norm=norm)

        ax.set_title(f"{letter}   {cbar_label}", loc="left", fontsize=11, pad=6)
        ax.set_ylabel("Field")
        ax.set_yticks(np.arange(mat.shape[0]))
        ax.set_yticklabels(mat.index, fontsize=8)
        fig.colorbar(im, ax=ax, pad=0.012).set_label(cbar_label, fontsize=9)

        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if np.isnan(mat.iloc[i, j]):
                    ax.text(j, i, why.iloc[i, j], ha="center", va="center", fontsize=6)

    axes[-1].set_xticks(np.arange(len(CONFIG_ORDER)))
    axes[-1].set_xticklabels(CONFIG_ORDER, rotation=45, ha="right", fontsize=8)
    axes[-1].set_xlabel("Configuration")

    fig.suptitle(label, fontsize=13, y=0.995)
    fig.tight_layout(rect=(0, 0, 1, 0.985))
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in label)
    path = os.path.join(OUT, f"grid_metrics__{safe}.png")
    plt.savefig(path, dpi=200)
    plt.close(fig)
    return path


n = 0
for metric, prefix, cbar_label, lower_better, logscale in METRICS:
    for model_key, label in MODELS.items():
        heatmap(model_key, label, metric, prefix, cbar_label, lower_better, logscale)
        n += 1
    print(f"saved {len(MODELS)} {prefix} heatmaps")

for model_key, label in MODELS.items():
    stacked(model_key, label)
    n += 1
print(f"saved {len(MODELS)} stacked three-panel figures")
print(f"{n} files in {OUT}")
