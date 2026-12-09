#!/usr/bin/env bash
#
# Corpus figures: what the extracted dataset contains.
#
# Runs from the published dataset record alone -- no pipeline run, no PDFs,
# no API calls.  Download https://doi.org/10.5281/zenodo.24767276, unpack it
# into one directory and point PROTOPURE_DATA at it:
#
#     export PROTOPURE_DATA=~/protopure_data
#     bash analysis/run_corpus_figures.sh
#
# Figures are written to $PROTOPURE_FIGURES (default outputs/figures).
#
# plot_uniprot_overview.py is the one exception: it needs the UniProt stage's
# output, so it is skipped unless that exists.  See analysis/README.md.

source "$(dirname "${BASH_SOURCE[0]}")/_figures.sh"

figure corpus/plot_pipeline_overview.py     "papers retrieved -> classified -> extracted, per collection"
figure corpus/plot_kingdoms.py              "proteins per biological kingdom"
figure corpus/plot_data_completeness.py     "how often each field is actually reported"
figure corpus/plot_cooccurrence_summary.py  "which fields are reported together"
figure corpus/plot_diversity_collapse.py    "distinct values collapsing into clusters"
figure corpus/plot_dominant_clusters.py     "the top three clusters per field"
figure corpus/plot_protocol_configs.py      "most common whole-protocol configurations"
figure corpus/plot_uniprot_overview.py      "what the Swiss-Prot mapping adds" optional

summary
