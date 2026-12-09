"""Where the analysis scripts find their inputs and write their figures.

Every figure in the paper is built from the **published data deposit**, not from
a pipeline re-run. That is deliberate: re-running the pipeline costs hundreds of
dollars in API calls and needs copies of the papers, whereas the deposit is a
free download and is the exact data behind the published numbers.

    1. Download the dataset record:  https://doi.org/10.5281/zenodo.24767276
    2. Unpack it into one directory (the record is flat).
    3. Point PROTOPURE_DATA at that directory.

        export PROTOPURE_DATA=~/protopure_data
        export PROTOPURE_FIGURES=~/protopure_figures   # optional
        python analysis/corpus/plot_kingdoms.py

Individual inputs can be overridden one at a time, which is what you want when
running these against your own pipeline output instead of the deposit --
see the table below.

Scripts import this as:

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from _paths import RECORDS, FIGURES, need
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

# Root of the unpacked Zenodo dataset record.
DATA = os.environ.get("PROTOPURE_DATA", os.path.join(REPO, "outputs", "deposit"))

# Pipeline output root, matching replication/common.sh's PROTOPURE_OUT.
OUTPUTS = os.environ.get("PROTOPURE_OUT", os.path.join(REPO, "outputs"))

# Where figures are written.  Defaults inside the repo, which .gitignore covers.
FIGURES = os.environ.get("PROTOPURE_FIGURES", os.path.join(REPO, "outputs", "figures"))
# Created on import: every script here writes into it, and several build the
# path by hand rather than through figure() below.
os.makedirs(FIGURES, exist_ok=True)

#                            env override                deposit filename
_INPUTS = {
    # Per-paper extracted purification records, with the UniProt mapping
    # attached.  6 scripts.
    "RECORDS":         ("PROTOPURE_RECORDS",
                        "protopure_purification_records.json.gz"),
    # The clustering reported in the paper: one row per (paper, protein, field,
    # value) with its cluster assignment and 2-D coordinates.  3 scripts.
    # Produced by replication/clustering/run_clustering.sh final.
    "CLUSTERS":        ("PROTOPURE_CLUSTERS",
                        "protopure_field_value_clusters.csv.gz"),
    # Per-paper corpus metadata: title, date, journal, collections, UniProt
    # entries.  1 script.
    "CORPUS_METADATA": ("PROTOPURE_CORPUS_METADATA",
                        "protopure_corpus_metadata.json.gz"),
    # Per-configuration clustering metrics across the encoder grid.  Shipped in
    # analysis/grid/ as well, so these rarely need the deposit.
    "GRID_INTERNAL":   ("PROTOPURE_GRID_INTERNAL",
                        "protopure_grid_internal_metrics.csv"),
    "GRID_DIVERSITY":  ("PROTOPURE_GRID_DIVERSITY",
                        "protopure_grid_diversity.csv"),
}


def __getattr__(name: str) -> str:
    """Resolve an input path lazily, so importing this never fails."""
    if name in _INPUTS:
        env, filename = _INPUTS[name]
        return os.environ.get(env) or os.path.join(DATA, filename)
    raise AttributeError(name)


# Outputs of the uniprot stage, not of the deposit.  Defaults match
# protopure/uniprot/map_uniprot_localization.py, so the two agree by default.
LOCALIZATION_CSV = os.environ.get(
    "PROTOPURE_LOCALIZATION_CSV",
    os.path.join(REPO, "protopure", "uniprot", "protein_uniprot_localization.csv"))
UNIPROT_CACHE = os.environ.get(
    "PROTOPURE_UNIPROT_CACHE",
    os.path.join(REPO, "protopure", "uniprot", "uniprot_cache"))

# Tree of raw grid-search output, one subdirectory per configuration.  Only the
# two build_*_table.py scripts need it; everything else reads their output.
GRID_ROOT = os.environ.get("PROTOPURE_GRID_ROOT",
                           os.path.join(REPO, "outputs", "clustering", "grid"))


def need(path: str, what: str) -> str:
    """Exit with an actionable message instead of a traceback."""
    if os.path.exists(path):
        return path
    sys.exit(
        f"\nMissing input: {path}\n"
        f"  {what}\n\n"
        f"  Most analysis inputs come from the published dataset record:\n"
        f"      https://doi.org/10.5281/zenodo.24767276\n"
        f"  Unpack it into one directory and point PROTOPURE_DATA at it:\n"
        f"      export PROTOPURE_DATA=/path/to/unpacked/record\n"
        f"  (currently PROTOPURE_DATA={DATA})\n"
    )


def figure(*parts: str) -> str:
    """Absolute path inside the figure output directory, creating it."""
    os.makedirs(FIGURES, exist_ok=True)
    return os.path.join(FIGURES, *parts)
