#!/usr/bin/env bash
#
# Grid-search figures: why that encoder and that threshold.
#
# The first two need no setup at all: the grid tables they read --
# grid_internal.csv and grid_diversity.csv -- ship in analysis/grid/, so they
# work in a fresh clone with nothing downloaded.  plot_cluster_diversity.py
# additionally needs the dataset record (PROTOPURE_DATA) and is skipped
# without it.
#
#     bash analysis/run_grid_figures.sh
#
# To rebuild those tables from the raw 350-configuration tree instead, produce
# it with replication/clustering/run_clustering.sh grid, set PROTOPURE_GRID_ROOT,
# and pass --rebuild.  See analysis/README.md.

source "$(dirname "${BASH_SOURCE[0]}")/_figures.sh"

if [[ "${1:-}" == "--rebuild" ]]; then
    figure grid/build_grid_table.py        "re-aggregate grid_internal.csv and grid_gold.csv"
    figure grid/build_diversity_table.py   "re-aggregate grid_diversity.csv"
fi

figure grid/plot_embedding_grid.py   "each metric's response to the similarity threshold"
figure grid/plot_grid_heatmaps.py    "silhouette / Davies-Bouldin / cluster count, per model"
figure grid/plot_cluster_diversity.py "entropy and cluster count per field, chosen config" optional

summary
