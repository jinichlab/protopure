# Replication

Four self-contained scripts. Each runs its target from beginning to end and is
resumable: re-running skips any stage whose output file already exists, so an
interrupted run re-pays only for the remainder.

| script | what it reproduces | API cost |
|---|---|---|
| `azo/run_azo.sh` | azoreductase benchmark: 31 PDFs, 28 curated (44 protein records), 3 models x {no RAG, RAG}, LLM-judge scoring, figures | moderate |
| `sams/run_sams.sh` | SAM-enzyme benchmark: same shape, 292-paper corpus, 43 curated (59 protein records) | moderate |
| `applications/run_applications.sh` | the six application corpora: 3 protein families + 3 proteomes | **large** |
| `clustering/run_clustering.sh` | encoder grid search (350 runs) + the final clustering reported in the paper | none (GPU time) |

Helper: `download_uniprot_tables.sh` re-fetches the six UniProt selection
tables. They already ship in `data/uniprot/`; this exists so the selection is
reproducible.

All commands below are run **from the repository root**.

## Before you start

```bash
conda env create -f environment.yml
conda activate protopure

cp api_keys.txt.example       api_keys.txt        # and fill in
cp api_keys_llama.txt.example api_keys_llama.txt  # and fill in

export ENTREZ_EMAIL="you@example.edu"   # NCBI requires a contact address
```

Configuration, all optional:

| variable | default | meaning |
|---|---|---|
| `PROTOPURE_OUT` | `../outputs` | where results are written |
| `PROTOPURE_PDFS` | `$PROTOPURE_OUT/pdfs` | where PDFs are downloaded to / read from |
| `PROTOPURE_USER` | `$USER` | `--user` hint passed to extraction |
| `PROTOPURE_MODEL` | `gpt-5` | model for the application corpora |
| `PROTOPURE_BATCH` | `1` | `0` runs purification synchronously instead of via the Batch API |
| `PROTOPURE_MAX_DOWNLOADS` | `1000000` | cap on papers downloaded per target |
| `PROTOPURE_JOINT_JSON` | `$PROTOPURE_OUT/joint/...` | merged purification JSON for clustering |

## Checking a script without running it

`PROTOPURE_DRYRUN=1` walks a script without executing anything and without
touching the filesystem. It verifies the active environment, prints every
command in order, reports which inputs are present or missing and which stages
are already complete, then exits non-zero if anything needed is absent.

```bash
PROTOPURE_DRYRUN=1 bash replication/azo/run_azo.sh
PROTOPURE_DRYRUN=1 bash replication/applications/run_applications.sh sdrs
```

```
  [env ok]        /home/you/miniconda3/envs/protopure/bin/python
  [input ok]      .../data/ground_truth/azo_gt.json
  [INPUT MISSING] .../outputs/pdfs/azo_reductases/
                  The 31 azoreductase PDFs do not ship -- see the header of this script.
  [have] filtered.json -- skipping
  ...
DRY RUN -- nothing was executed and nothing was spent.
  commands that would run : 34
  stages already complete : 0
  inputs missing          : 1
```

Run this first. It is the cheapest way to find a missing key, an unactivated
environment or an absent input before a paid stage has started.

## Running

```bash
bash replication/azo/run_azo.sh
bash replication/sams/run_sams.sh

bash replication/applications/run_applications.sh              # all six targets
bash replication/applications/run_applications.sh sdrs hsp_70  # just these two

bash replication/clustering/run_clustering.sh                  # grid + summary + final
bash replication/clustering/run_clustering.sh final            # just the reported run
```

On SLURM, wrap whichever you want in your own submission, e.g.

```bash
sbatch --job-name=protopure --cpus-per-task=10 --mem=30G --gpus=1 \
       --wrap="bash replication/clustering/run_clustering.sh"
```

## The six application targets

Defined in `applications/targets.tsv` — add a row to add a corpus.

| target | kind | selection |
|---|---|---|
| `sdrs` | protein family | InterPro IPR002347, short-chain dehydrogenase/reductase |
| `sgtpb` | protein family | InterPro IPR005225, small GTP-binding domain |
| `hsp_70` | protein family | InterPro IPR013126, heat shock protein 70 |
| `mtubercolosis` | proteome | UniProt UP000001584, *M. tuberculosis* |
| `thermus_thermophilus` | proteome | UniProt UP000000532, *T. thermophilus* |
| `escherichia_coli` | proteome | UniProt UP000000625, *E. coli* |

Each runs: download -> classify -> filter positives -> extract methods ->
extract purification conditions (OpenAI Batch API, half price, up to 24 h).

## What does not ship, and why

Article text cannot be redistributed, so three inputs are absent:

- **The azoreductase and SAM PDFs.** Put them in `$PROTOPURE_PDFS/azo_reductases/`
  and `$PROTOPURE_PDFS/sams/` as `<pmid>.pdf`. The PMIDs are in
  `data/ground_truth/papers_metadata_azoreductase_bacteria_pubmed_complete.csv`
  and in the keys of `data/corpus/sam_pdfs.json`.
- **`azo_metadata.json`**, which embeds the verbatim Materials and Methods
  section of all 31 azoreductase papers. It is only needed for the
  method-extraction NLP metrics; that stage is skipped unless you set
  `PROTOPURE_AZO_METADATA`.
- **The downloaded PDFs for the six application corpora.** These are fetched by
  stage 1 of `run_applications.sh`.

`reproducibility/input_checksums.csv` records the SHA-256 of every extracted
input, so a reconstruction can be proven byte-identical to the one used in the
paper without the text itself being redistributed.

The manifests in `data/corpus/` are the *published* corpora — the exact PMID
lists behind the paper's numbers. Their `Path` fields point at the machine the
paper was produced on, so the scripts do not read PDFs from them; they are used
to report how much of the published corpus a fresh download reproduced.

## Standalone utilities

Not part of any flow above:

```bash
# per-corpus paper counts and UniProt coverage
python protopure/retrieve/check_number_papers.py
```
