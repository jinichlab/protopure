#!/usr/bin/env bash
#
# Benchmark figures: how accurate the extraction is.
#
# Unlike the corpus and grid figures, these are drawn from benchmark *outputs*,
# so they follow a run of replication/azo/run_azo.sh or
# replication/sams/run_sams.sh rather than from the dataset record.
#
#     bash analysis/run_benchmark_figures.sh
#
# The per-run score comparisons (plot_scores_llm_evaluation*.py) take explicit
# arguments and are already invoked by those replication scripts with the right
# ones, so they are not repeated here -- see analysis/README.md.

source "$(dirname "${BASH_SOURCE[0]}")/_figures.sh"

figure benchmark/plot_classification_performance.py \
    "confusion matrix and rates for the paper-classification step" optional

summary
