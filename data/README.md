# `data/`


| Directory | What it is | Role |
|---|---|---|
| [`uniprot/`](#uniprot) | UniProt selection tables | **Input.** Define which proteins, and therefore which papers, a run covers |
| [`corpus/`](#corpus) | Per-collection paper manifests | **Record.** The exact PMID lists behind the published numbers |
| [`ground_truth/`](#ground_truth) | Hand-curated purification conditions | **Benchmark.** What the extraction is scored against |

Article text is **not** here, and neither are the PDFs

---

## `uniprot/`

The starting point of every run. Each table is a UniProt query result listing
reviewed (Swiss-Prot) entries and the papers they are curated from; the
pipeline reads the `PubMed ID` column to decide which publications to retrieve.
Pass one with `-c` / `-u`, or let `replication/applications/run_applications.sh`
pick it from `targets.tsv`.

All tables are gzipped TSV with the same nine columns:

```
Entry  Reviewed  Entry Name  Protein names  Gene Names  Organism  Length  PubMed ID  DOI ID
```

| File | Entries | Selection |
|---|---|---|
| `uniprot_IPR002347.tsv.gz` | 1,191 | InterPro IPR002347 — short-chain dehydrogenase/reductase (**SDRs**) |
| `uniprot_IPR005225.tsv.gz` | 7,031 | InterPro IPR005225 — small GTP-binding domain (**sGTPB**) |
| `uniprot_IPR013126.tsv.gz` | 1,303 | InterPro IPR013126 — heat shock protein 70 family (**HSP70**) |
| `uniprot_UP000001584.tsv.gz` | 3,996 | Proteome UP000001584 — *Mycobacterium tuberculosis* |
| `UP000000532_reviewed.tsv.gz` | 438 | Proteome UP000000532 — *Thermus thermophilus* |
| `UP000000625_reviewed.tsv.gz` | 4,402 | Proteome UP000000625 — *Escherichia coli* |
| `UP000005640_reviewed.tsv.gz` | 20,405 | Proteome UP000005640 — *Homo sapiens*. Not used by any pipeline in this repository; included only as a selection table |
| `test_table.tsv.gz` | 5 | A deliberately tiny table for smoke-testing the pipeline end to end in a few minutes |

The first six are the paper's three protein families and three proteomes.
`replication/download_uniprot_tables.sh` re-fetches them from the UniProt REST
API, so the selection is reproducible — but UniProt grows, so a fresh download
will not be byte-identical to what ships here.

> **Attribution.** UniProt data is released under
> [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The tables in this
> directory are UniProt query results and carry that licence, not this
> repository's MIT licence. Cite: The UniProt Consortium, *UniProt: the
> Universal Protein Knowledgebase*, Nucleic Acids Research.

---

## `corpus/`

One manifest per collection, recording the papers that were actually retrieved.
These are the **published corpora** — the PMID lists the paper's numbers were
computed over. Keys are PMIDs; each value carries `title`, `pub_date`,
`source`, `url` and `Format` (`pdf` or `xml`).

| File | Papers | Collection |
|---|---|---|
| `sam_pdfs.json` | 292 | SAM-dependent enzymes (benchmark collection) |
| `mtubercolosis_pdfs.json` | 1,362 | *M. tuberculosis* |
| `escherichia_coli_pdfs.json` | 5,011 | *E. coli* |
| `escherichia_coli_pdfs_filtered.json` | 4,905 | …after deduplication |
| `sgtpb_pdfs.json` | 2,423 | Small GTP-binding proteins |
| `sgtpb_pdfs_filtered.json` | 2,399 | …after deduplication |
| `hsp_70_pdfs.json` | 798 | HSP70 family |
| `hsp_70_pdfs_filtered.json` | 448 | …after deduplication |
| `thermus_thermophilus_pdfs.json` | 224 | *T. thermophilus* |
| `thermus_thermophilus_pdfs_filtered.json` | 224 | …after deduplication (nothing removed) |

**What `_filtered` means.** It is *not* a quality filter. Collections overlap —
a paper about an *E. coli*-expressed HSP70 belongs to both — and processing the
same paper twice would both cost money and double-count it in the results. So
`protopure/classify/filter_pdfs_json.py` removes PMIDs already present in
another collection. Where a collection overlaps heavily with others the
reduction is large (HSP70: 798 → 448); where it does not, nothing is removed
(*T. thermophilus*: 224 → 224). The `_filtered` variant is the one the
downstream stages were run on.

> **These manifests are a record, not runnable input.** They list which PMIDs
> were in which collection; they carry no local file paths, so nothing here
> resolves a PDF through them. The replication scripts download their own
> copies and write their own manifests, and use these only to report how much
> of the published corpus a fresh download reproduced. `replication/sams/run_sams.sh`
> additionally rebases `sam_pdfs.json` onto whatever PDFs you supply.

---

## `ground_truth/`

Purification conditions read out of the papers by hand. This is the benchmark:
the LLM's extraction is scored against these records, so they are the only data
here that was created by the authors rather than queried or downloaded.

Two collections, each present twice — as the curation spreadsheet and as the
JSON the pipeline consumes:

| File | Rows / records | |
|---|---|---|
| `Master_File_Azoreductases_Collection.csv` | 44 protein records | Azoreductase curation, as curated |
| `azo_gt.json` | 28 papers, 44 records | …converted by `protopure/common/convert_csv_to_json_azo.py` |
| `sam_enzyme_purification_conditions.csv` | 59 protein records | SAM-enzyme curation, as curated |
| `sams_purification_gt.json` | 43 papers, 59 records | …converted by `protopure/common/convert_csv_to_json_sam.py` |
| `papers_metadata_azoreductase_bacteria_pubmed_complete.csv` | 31 papers | Bibliographic metadata for the 31 azoreductase PDFs that were selected by hand |

A paper contributes more than one record when it purifies more than one enzyme,
which is why the record counts exceed the paper counts.

Both JSONs use the extraction schema — thirteen fields per protein record:

```
enzyme_name   organism_source   strain        expression_strain   plasmid
medium_name   inducer           induction_temperature
lysis_buffer  elution_buffer    desalting_process
molecular_weight                source_key
```

Two things a reader should know before quoting a benchmark number:

- **4 of the 43 curated SAM PMIDs are not in `sam_pdfs.json`.** A run that
  starts from that manifest can therefore be scored against at most 39 of them.
- **28 of the 31 azoreductase papers are curated.** The other three appear in
  `papers_metadata_...complete.csv` and are extracted from, but contribute
  nothing to the score.

---

## What is deliberately absent

**No article text, and no PDFs.** Publishers' terms do not permit
redistributing them, so the inputs to extraction are not in this repository.
That has one consequence worth stating plainly: you cannot reproduce the
paper's numbers from this repository alone. You need your own copies of the
papers.

What stands in for them is
[`reproducibility/input_checksums.csv`](../reproducibility/) — the SHA-256 of
every extracted methods section used in the paper, 15,069 of them. Rebuild the
inputs from your own copies, run `reproducibility/verify_inputs.py`, and you can
prove your reconstruction is byte-identical to ours without the text itself
ever being redistributed.

The extraction *outputs* — the structured records, cluster assignments, cluster
metrics and sentence embeddings for all fourteen encoders — are published
separately at Zenodo: **[10.5281/zenodo.24767276](https://doi.org/10.5281/zenodo.24767276)**.
If you want the paper's results rather than the means of recomputing them, start
there.

Where to put the PDFs you do have:

```
$PROTOPURE_PDFS/azo_reductases/<pmid>.pdf    # 31 azoreductase papers
$PROTOPURE_PDFS/sams/<pmid>.pdf              # SAM-enzyme papers
```

The six application corpora are downloaded by stage 1 of
`replication/applications/run_applications.sh`; see
[`replication/README.md`](../replication/README.md).
