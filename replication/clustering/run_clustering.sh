#!/usr/bin/env bash
#
# Clustering of the extracted purification conditions, beginning to end.
#
#   1. grid search   14 encoders x 5 min_community_size x 5 thresholds = 350 runs
#   2. summary       silhouette / Davies-Bouldin / cluster-count heatmaps
#   3. final         the configuration reported in the paper
#
# INPUT: the joint purification JSON, i.e. the merged purification output of
# every corpus (azo + sams + the six application targets).  Build it first by
# running azo/run_azo.sh, sams/run_sams.sh and applications/run_applications.sh,
# or point PROTOPURE_JOINT_JSON at an existing one.
#
# Usage:
#   bash clustering/run_clustering.sh            # grid + summary + final
#   bash clustering/run_clustering.sh final      # just the reported run
#   bash clustering/run_clustering.sh grid       # just the sweep
#
# COST: no API calls; GPU time.  The full grid is ~350 clustering runs.

source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"

STAGE="${1:-all}"
JOINT="${PROTOPURE_JOINT_JSON:-$OUT/joint/purification_all_groups.json}"
GRID_BASE="$OUT/clustering/grid"
FINAL_BASE="$OUT/clustering/final"
SCRIPT="$PKG/cluster/create_clustering_plots.py"

# The 14 encoders reported in the manuscript.
MODELS=(
  "allenai/biomed_roberta_base"
  "allenai/scibert_scivocab_uncased"
  "bioformers/bioformer-8L"
  "cambridgeltl/SapBERT-from-PubMedBERT-fulltext"
  "dmis-lab/biobert-large-cased-v1.1-mnli"
  "dmis-lab/biobert-v1.1"
  "FremyCompany/BioLORD-2023-C"
  "kamalkraj/BioSimCSE-BioLinkBERT-BASE"
  "microsoft/BiomedNLP-BiomedBERT-base-uncased-abstract-fulltext"
  "NeuML/pubmedbert-base-embeddings"
  "pritamdeka/BioBERT-mnli-snli-scinli-scitail-mednli-stsb"
  "pritamdeka/S-BioBert-snli-multinli-stsb"
  "sentence-transformers/all-MiniLM-L6-v2"
  "sentence-transformers/all-mpnet-base-v2"
)
MINS=(2 5 10 20 30)
TS=(0.5 0.6 0.7 0.8 0.9)

# The configuration reported in the paper.
FINAL_MODEL="kamalkraj/BioSimCSE-BioLinkBERT-BASE"
FINAL_MIN=2
FINAL_T=0.9

check_env
need_file "$JOINT" "Merged purification output of every corpus. See the header of this script."

do_grid() {
    banner "Grid search: ${#MODELS[@]} models x ${#MINS[@]} min x ${#TS[@]} thresholds"
    for m in "${MODELS[@]}"; do
        local safe="${m//\//__}"
        for min in "${MINS[@]}"; do
            for t in "${TS[@]}"; do
                local d="$GRID_BASE/model=${safe}/min=${min}/t=${t}"
                if [[ -s "$d/$(basename "$d")_FIELD_CLUSTER_METRICS.csv" ]] \
                   || compgen -G "$d/*_FIELD_CLUSTER_METRICS.csv" >/dev/null; then
                    echo "  [have] model=$safe min=$min t=$t -- skipping"
                    continue
                fi
                mkdirs "$d"
                banner "model=$m min=$min t=$t"
                run python "$SCRIPT" -j "$JOINT" -o "$d" --clustering \
                    -min "$min" -t "$t" -m "$m"
            done
        done
    done
}

do_summary() {
    banner "Summarising the grid"
    PROTOPURE_GRID_DIR="$GRID_BASE" \
    PROTOPURE_GRID_METRICS_DIR="$OUT/clustering/grid_metrics" \
        run python "$PKG/cluster/check_metrics_clustering.py"
}

do_final() {
    banner "Final clustering reported in the paper"
    echo "  model=$FINAL_MODEL  min=$FINAL_MIN  t=$FINAL_T"
    mkdirs "$FINAL_BASE"
    run python "$SCRIPT" -j "$JOINT" -o "$FINAL_BASE/final_clustering" --clustering \
        -min "$FINAL_MIN" -t "$FINAL_T" -m "$FINAL_MODEL"
}

case "$STAGE" in
    grid)    do_grid ;;
    summary) do_summary ;;
    final)   do_final ;;
    all)     do_grid; do_summary; do_final ;;
    *) echo "Usage: $0 [all|grid|summary|final]" >&2; exit 1 ;;
esac

banner "clustering done -> $OUT/clustering"
