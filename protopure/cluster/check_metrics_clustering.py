import os
import sys
import pandas as pd
import glob
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

# Directory holding one subtree per grid point, each with a
# *FIELD_CLUSTER_METRICS.csv written by create_clustering_plots.py.
#
# NOTE: this helper was last run against the second grid sweep; the grid
# reported in the manuscript is the third (join_clustering_grid_third,
# model=kamalkraj__BioSimCSE-BioLinkBERT-BASE / min=2 / t=0.9).  Point
# PROTOPURE_GRID_DIR at whichever sweep you mean to summarise.
GRID_DIR = Path(os.environ.get("PROTOPURE_GRID_DIR", "")).expanduser()
if not GRID_DIR.name:
    sys.exit("Set PROTOPURE_GRID_DIR to a clustering grid directory "
             "(it holds */*/*FIELD_CLUSTER_METRICS.csv).")
if not GRID_DIR.is_dir():
    sys.exit(f"PROTOPURE_GRID_DIR is not a directory: {GRID_DIR}")

OUTPUT_DIR = Path(os.environ.get("PROTOPURE_GRID_METRICS_DIR",
                                 str(GRID_DIR / "metrics")))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

metrics_files = glob.glob(str(GRID_DIR / "*" / "*" / "*FIELD_CLUSTER_METRICS.csv"))
if not metrics_files:
    sys.exit(f"No *FIELD_CLUSTER_METRICS.csv found under {GRID_DIR}")

dfs = []

for f in metrics_files:
    path = Path(f)
    model = path.parents[1].name
    model = "-".join(model.split("model=")[-1].split("__")[-1].split("-")[0:2])
    df = pd.read_csv(f)
    df["model_name"] = model
    dfs.append(df)

all_metrics = pd.concat(dfs, ignore_index=True)
print(all_metrics)

plot_df = all_metrics.copy()

def heatmaps_per_model(
    df,
    metric_col: str,
    out_prefix: str = None,
    annotate_nan: str | None = "NaN",  # set None to disable text
):
    dfx = df.copy()

    # config label
    dfx["config"] = (
        "mcs=" + dfx["min_community_size"].astype(str)
        + ", thr=" + dfx["threshold"].astype(str)
    )

    # stable config order
    config_order = (
        dfx[["min_community_size", "threshold"]]
        .drop_duplicates()
        .sort_values(["min_community_size", "threshold"])
    )
    config_order["config"] = (
        "mcs=" + config_order["min_community_size"].astype(str)
        + ", thr=" + config_order["threshold"].astype(str)
    )
    config_order = config_order["config"].tolist()

    if out_prefix is None:
        out_prefix = metric_col

    for model, d in dfx.groupby("model_name", sort=True):
        mat = (
            d.pivot_table(
                index="field",
                columns="config",
                values=metric_col,
                aggfunc="mean",
                dropna=False  # keep NaNs
            )
            .reindex(columns=config_order)
        )

        # Sort fields by "best defined value" depending on metric
        # (silhouette: higher better; DB: lower better; unknown: higher better)
        if metric_col.lower() in {"davies_bouldin", "davies_bouldin_index"}:
            sort_key = mat.min(axis=1, skipna=True)  # lower is better
            mat = mat.loc[sort_key.sort_values(ascending=True).index]
        else:
            sort_key = mat.max(axis=1, skipna=True)  # higher is better
            mat = mat.loc[sort_key.sort_values(ascending=False).index]

        masked = np.ma.masked_invalid(mat.values)

        fig_h = max(6, 0.25 * len(mat))
        fig_w = max(8, 0.6 * len(mat.columns))
        fig, ax = plt.subplots(figsize=(fig_w, fig_h))

        cmap = plt.cm.viridis.copy()
        cmap.set_bad(color="lightgray")  # NaNs visible

        im = ax.imshow(masked, aspect="auto", interpolation="nearest", cmap=cmap)

        ax.set_title(f"{metric_col} by field/config — {model}")
        ax.set_xlabel("Configuration")
        ax.set_ylabel("Field")

        ax.set_xticks(np.arange(len(mat.columns)))
        ax.set_xticklabels(mat.columns, rotation=45, ha="right")

        ax.set_yticks(np.arange(len(mat.index)))
        ax.set_yticklabels(mat.index)

        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label(metric_col)

        # optional: annotate NaNs
        if annotate_nan is not None:
            for i in range(mat.shape[0]):
                for j in range(mat.shape[1]):
                    if np.isnan(mat.iloc[i, j]):
                        ax.text(j, i, annotate_nan, ha="center", va="center", fontsize=7)

        plt.tight_layout()

        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in model)
        plt.savefig(OUTPUT_DIR / f"{out_prefix}_heatmap__{safe}.png", dpi=200)
        plt.close(fig)

    print(f"Saved heatmaps for metric: {metric_col}")


heatmaps_per_model(plot_df, "silhouette_cosine", out_prefix="silhouette", annotate_nan="1 cl")
heatmaps_per_model(plot_df, "davies_bouldin", out_prefix="davies_bouldin", annotate_nan="1 cl")
heatmaps_per_model(plot_df, "n_clusters", out_prefix="n_clusters", annotate_nan="1 cl")
