# `analysis/`

The scripts that turn the extracted data into the paper's figures and tables.

**You do not need to run the pipeline to use these.** Every figure is built from
the published dataset record, which is a free download and is the exact data
behind the published numbers. Re-running the pipeline would cost in API calls 
and requires your own copies of the papers; it reproduces
the *data*, not the figures.

```bash
conda activate protopure

bash analysis/download_figure_data.sh    # 7.6 MB from Zenodo, not the full 794 MB
bash analysis/run_corpus_figures.sh      # draws the figures
```

`download_figure_data.sh` fetches only the three files the figures actually
need, verifies their checksums, and skips anything already downloaded, so an
interrupted run can just be repeated. `--all` takes the whole record, `--list`
shows what is in it. Figures go to `outputs/figures`, or
`$PROTOPURE_FIGURES` if you set it.

Prefer to download by hand? Unpack the record from
<https://doi.org/10.5281/zenodo.24767276> into one directory and set
`PROTOPURE_DATA` to it; nothing else changes.

Run from the repository root. Nothing needs installing beyond
`environment.yml`.

---

## One script per section

Each group has a runner that draws all of its figures in order, reports which
were drawn and which were skipped for want of an input, and does not abort the
whole run because one input is missing.

```bash
conda activate protopure

bash analysis/run_grid_figures.sh        # needs nothing (tables ship in analysis/grid/)
bash analysis/run_corpus_figures.sh      # needs PROTOPURE_DATA
bash analysis/run_benchmark_figures.sh   # needs a replication run
```

```
=== corpus/plot_kingdoms.py
    proteins per biological kingdom
    done
=== corpus/plot_uniprot_overview.py
    what the Swiss-Prot mapping adds
    Missing input: .../protein_uniprot_localization.csv
      Swiss-Prot mapping table. Produced by protopure/uniprot/map_uniprot_localization.py.
    skipped (input not available)
----------------------------------------------------------------
drawn: 7   skipped: 1   failed: 0
figures in .../outputs/figures: 73
```

`run_grid_figures.sh --rebuild` additionally re-aggregates the grid tables from
the raw 350-configuration tree. `_figures.sh` is the shared helper they source;
it also checks the environment up front, so a forgotten `conda activate` fails
immediately instead of part-way through.

The sections below describe the individual scripts, which you can of course
still run one at a time.

---

## The three groups

| Directory | Figures about |
|---|---|
| [`corpus/`](#corpus) | What the extracted corpus contains — coverage, diversity, protocol structure |
| [`grid/`](#grid) | The encoder/clustering grid search: which embedding model and threshold were chosen, and why |
| [`benchmark/`](#benchmark) | How good the extraction is, measured against hand curation |

`_paths.py` is not a figure script. It resolves every input and output path in
one place — see [Inputs and configuration](#inputs-and-configuration).

---

## `corpus/`

Runs from the dataset record alone.

| Script | Writes | Shows |
|---|---|---|
| `plot_pipeline_overview.py` | `pipeline_overview.svg` | Papers retrieved → classified → extracted, per collection, split into proteomes and protein families |
| `plot_kingdoms.py` | `kingdoms.svg` | Proteins per biological kingdom |
| `plot_data_completeness.py` | `completeness_per_field.svg`, `completeness_histogram.svg` | How often each of the twelve fields is actually reported |
| `plot_cooccurrence_summary.py` | `cooccurrence_summary.svg/.png` | Which fields are reported together |
| `plot_diversity_collapse.py` | `diversity_collapse.svg/.png`, `diversity_sankey.svg` | How many distinct values collapse into how few clusters |
| `plot_dominant_clusters.py` | `dominant_clusters.svg` | The top three clusters per field — the field's most common answers |
| `plot_protocol_configs.py` | `protocol_configs_matrix.svg/.png`, `protocol_configs_matrix_full.svg/.png`, `protocol_configs_parcats.html` | The most common whole-protocol configurations |
| `plot_uniprot_overview.py` | `uniprot_overview.svg/.png` | Everything the Swiss-Prot mapping adds: localization, EC class, cofactors, families |

`plot_uniprot_overview.py` is the exception: it needs the output of the UniProt
stage rather than the deposit. Produce it with

```bash
python protopure/uniprot/map_uniprot_localization.py
python protopure/uniprot/fetch_uniprot_annotations.py
```

## `grid/`

The grid search behind the choice of encoder and clustering threshold: 14
sentence-embedding models x 5 minimum community sizes x 5 cosine thresholds.

| Script | Writes | Shows |
|---|---|---|
| `plot_embedding_grid.py` | `embedding_grid_*.svg/.png` | Each metric's response to the similarity threshold, per model |
| `plot_grid_heatmaps.py` | `grid_metric_heatmaps/*_heatmap__<model>.png` | Silhouette, Davies-Bouldin and cluster count as heatmaps, three per model |
| `plot_cluster_diversity.py` | `cluster_diversity.svg/.png` | Entropy and cluster count per field at the chosen configuration |

The two plotting scripts read `grid_internal.csv` and `grid_diversity.csv`,
**which ship in this directory** — so they run with no setup at all. The tables
were produced by:

| Script | Writes |
|---|---|
| `build_grid_table.py` | `grid_internal.csv`, `grid_gold.csv` |
| `build_diversity_table.py` | `grid_diversity.csv` |

Those two re-aggregate the raw grid output — one directory per configuration,
350 of them. That tree is not published, because its summary is what matters
and the summary is right here. If you do want to rebuild from scratch, produce
the tree with `replication/clustering/run_clustering.sh grid` and set
`PROTOPURE_GRID_ROOT`.

`gold_probes.py` is a helper, not a script: a rule-based set of synonym classes
for four fields (e.g. that `BL21(DE3)`, `BL21 (DE3)` and `E. coli BL21(DE3)` are
one entity). `build_grid_table.py` uses it to score whether a configuration puts
known-equivalent values in the same cluster.

## `benchmark/`

How accurate the extraction is. These need benchmark *outputs*, so unlike the
others they follow a run of `replication/azo/run_azo.sh` or
`replication/sams/run_sams.sh`.

| Script | Writes | Shows |
|---|---|---|
| `plot_scores_llm_evaluation.py` | `evaluation_results_ALL.png` | Per-field LLM-judge scores for one extraction run |
| `plot_scores_llm_evaluation_multiple.py` | `evaluation_results_ALL.png` | The same, several runs side by side — this is how the RAG / no-RAG and model comparisons are drawn |
| `plot_classification_performance.py` | `classification_performance_<collection>.svg` | Confusion matrix and derived rates for the paper-classification step |

The two `plot_scores_*` scripts take arguments rather than reading fixed paths:

```bash
python analysis/benchmark/plot_scores_llm_evaluation_multiple.py \
  -j run_a.json run_b.json -l "gpt-5" "gpt-5 RAG" -o comparison.png
```

The replication scripts already call them with the right arguments, so in
practice you get these figures by running those.

`plot_classification_performance.py` scores the classifier against
`data/ground_truth/sams_classification_labels.json` (292 papers, 85 labelled as
enzymology) and needs `filtered.json` from stages 1–1b of
`replication/sams/run_sams.sh`.

---

## Inputs and configuration

`_paths.py` resolves everything. Set `PROTOPURE_DATA` and you are done; the rest
exist for running these against your own pipeline output instead of the deposit.

| Variable | Default | What it points at |
|---|---|---|
| `PROTOPURE_DATA` | `outputs/deposit` | The unpacked dataset record. Everything below falls back to a file inside it |
| `PROTOPURE_FIGURES` | `outputs/figures` | Where figures are written |
| `PROTOPURE_RECORDS` | `$DATA/protopure_purification_records.json.gz` | Extracted records per paper, with the UniProt mapping |
| `PROTOPURE_CLUSTERS` | `$DATA/protopure_field_value_clusters.csv.gz` | The clustering reported in the paper, one row per field value |
| `PROTOPURE_CORPUS_METADATA` | `$DATA/protopure_corpus_metadata.json.gz` | Per-paper metadata: title, date, journal, collections |
| `PROTOPURE_GRID_ROOT` | `outputs/clustering/grid` | Raw grid-search tree, for the two `build_*_table.py` scripts |
| `PROTOPURE_LOCALIZATION_CSV` | `protopure/uniprot/protein_uniprot_localization.csv` | Swiss-Prot mapping, for `plot_uniprot_overview.py` |
| `PROTOPURE_UNIPROT_CACHE` | `protopure/uniprot/uniprot_cache` | UniProt annotations, same script |
| `PROTOPURE_OUT` | `outputs` | Pipeline output root, for the benchmark scripts |

A missing input is reported, not raised. You get the path, what produces it, and
where to download it:

```
Missing input: .../outputs/deposit/protopure_purification_records.json.gz
  Extracted purification records (one entry per paper).

  Most analysis inputs come from the published dataset record:
      https://doi.org/10.5281/zenodo.24767276
  Unpack it into one directory and point PROTOPURE_DATA at it:
      export PROTOPURE_DATA=/path/to/unpacked/record
```

## A note on the composite figures

The figures in the paper are composites: several panels assembled by hand into
Figure 1 … Figure 6. Each script here draws its own panels, so no single script
reproduces a numbered figure from the paper, and the filenames above are panel
names rather than figure names.
