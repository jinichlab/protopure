# ProtoPure

A pipeline for automated extraction of protein purification conditions from scientific publications using Large Language Models (LLMs). It classifies papers, extracts Methods sections, structures purification data, and evaluates extraction quality against curated ground truths.

---

## Quick Start — Run the Full Pipeline

`run_pipeline_extraction.sh` runs the entire pipeline from a UniProt table to structured purification data. Choose `rag` or `norag` extraction mode.

```bash
conda activate protopure

bash run_pipeline_extraction.sh \
  -s protopure/ \
  -u data/uniprot/your_table.tsv.gz \
  -a api_keys.txt \
  -l api_keys_llama.txt \
  -e "your@email.com" \
  -U "your@email.com" \
  -j outputs/ \
  -o artifacts/ \
  -g norag \
  -M gpt-4.1-mini
```

| Flag | Required | Description |
|---|---|---|
| `-s` | yes | Path to the `protopure/` package directory |
| `-u` | yes | UniProt table (`.tsv` or `.tsv.gz`) |
| `-a` | yes | Publisher API keys file (`api_keys.txt`) |
| `-l` | yes | LlamaCloud API key file (`api_keys_llama.txt`) |
| `-e` | yes | Email for NCBI Entrez |
| `-U` | yes | User/email hint passed to the extraction step |
| `-j` | yes | Output directory for all JSON files |
| `-o` | yes | Output directory for PDFs and vector store |
| `-g` | yes | Extraction mode: `rag` or `norag` |
| `-m` | no | Max papers to download (default: `15`) |
| `-M` | no | OpenAI model name (default: `gpt-4.1-mini`) |

Requires `OPENAI_API_KEY` set in the environment. At the end the script prints the paths to all outputs.

---

## Overview

```
UniProt table
      │
      ▼
1. Download papers (PDFs/XMLs from PubMed)
      │
      ▼
2. Classify papers (LlamaParse )
      │
      ▼
3. Extract Methods sections (OpenAI structured output)
      │
      ├──────────────────────┐
      ▼                      ▼
4a. Extract purification   4b. Extract purification
    (no RAG)                   (RAG + ChromaDB)
      │                      │
      └──────────┬───────────┘
                 ▼
5. Deduplicate / filter
                 │
                 ▼
6. Evaluate vs. ground truth (LLM scoring + NLP metrics)
                 │
                 ▼
7. Embed + cluster extracted fields (create_clustering_plots.py)
                 │
                 ▼
   Per-field UMAP plots · cluster CSVs · Silhouette / Davies-Bouldin scores
```

---

## Repository Structure

```
protopure/
├── protopure/                        # the pipeline, in the order it runs
│   ├── retrieve/                     # paperscraper download, UniProt -> PMID
│   ├── classify/                     # paper classification
│   ├── methods/                      # Methods-section extraction
│   ├── purification/                 # schema extraction (RAG and no-RAG)
│   ├── cluster/                      # embedding + community detection
│   ├── uniprot/                      # UniProt annotation joins
│   ├── prompts/                      # Pydantic schemas and prompt templates
│   │   ├── extractor.py              # ProteinPurification / InformationProteins
│   │   ├── extract_methods.py        # MethodsSection schema
│   │   ├── prompt.py                 # extraction prompts (no RAG)
│   │   ├── prompt_rag.py             # extraction prompts (with RAG)
│   │   └── evaluator.py              # LLM-as-judge prompts
│   └── common/                       # shared loaders, converters, metrics
├── analysis/                         # the paper's figures -- see analysis/README.md
│   ├── download_figure_data.sh       # fetch just the data the figures need
│   ├── run_corpus_figures.sh         # one runner per section
│   ├── run_grid_figures.sh
│   └── run_benchmark_figures.sh
│   ├── benchmark/                    # extraction quality, LLM judge, BERTScore
│   ├── grid/                         # embedding-model grid search
│   └── corpus/                       # corpus-scale figures
├── run_pipeline_extraction.sh        # <- START HERE: the whole pipeline, one command
├── replication/                      # one script per result set, each end-to-end
│   ├── azo/run_azo.sh                # azoreductase benchmark
│   ├── sams/run_sams.sh              # SAM-enzyme benchmark
│   ├── applications/                 # 3 protein families + 3 proteomes
│   └── clustering/run_clustering.sh  # encoder grid search + final clustering
├── data/                             # see data/README.md
│   ├── ground_truth/                 # curated gold-standard records
│   ├── corpus/                       # per-collection PMID manifests
│   └── uniprot/                      # UniProt source tables (.tsv.gz)
├── CITATION.cff                      # how to cite (GitHub reads this at the root)
├── .zenodo.json                      # metadata for the Zenodo record a release creates
├── reproducibility/                  # input checksums + verification script
├── environment.yml
└── LICENSE
```

## Citation

If you use ProtoPure, please cite the preprint and the dataset.

> Almada-Monter, R., Martinez-Lomeli, J., Garay, E., Trevilla-Santa Ana, J.,
> Spencer, A., Siordia, A., Chordiya, P., Luna-Armijo, S., Espinoza-Herrera, J.,
> Roethler, N., Veskimägi, S. M., Uppal, A., Shamshoum, M., & Jinich, A. (2026).
> *ProtoPure: Literature Mining and Analysis of Protein Purification Protocols
> at Proteome Scale*. bioRxiv. <https://doi.org/10.64898/2026.10.26.762056>

| | DOI |
|---|---|
| Preprint | [10.64898/2026.10.26.762056](https://doi.org/10.64898/2026.10.26.762056) |
| Dataset | [10.5281/zenodo.24767276](https://doi.org/10.5281/zenodo.24767276) |

`CITATION.cff` at the repository root carries the same details in machine-readable
form, so GitHub's "Cite this repository" button and reference managers stay in step.

---

Generated output (`outputs/`, `pdfs/`, `vectorstores/`, figures) is excluded from git tracking; see `.gitignore`. The published data, including the extracted records, cluster assignments and sentence embeddings, is deposited at Zenodo (DOI: 10.5281/zenodo.24767276).

---

## Installation

**Prerequisites:** Linux x86-64, and conda (Miniforge, Miniconda or Anaconda).
The environment pins Python 3.11.

```bash
git clone https://github.com/jinichlab/protopure.git
cd protopure

conda env create -f environment.yml
conda activate protopure
```

`mamba env create -f environment.yml` does the same thing considerably faster if
you have it.


### Post-install steps

Two downloads are not part of the conda environment. The NLP metrics stage
(`protopure/common/get_metrics_nlp.py`) needs them, and nothing else does:

```bash
python -m spacy download en_core_web_sm
```

NLTK's `punkt`, `punkt_tab`, `wordnet` and `omw-1.4` corpora are fetched
automatically on first use, so no action is needed unless the compute nodes have
no outbound network — in that case pre-fetch them on a login node with
`python -c "import nltk; [nltk.download(p) for p in ('punkt','punkt_tab','wordnet','omw-1.4')]"`.

### Verify the install

```bash
python -c "import openai, paperscraper, llama_parse, sentence_transformers, umap, sklearn, plotly; print('ok')"
```

PyTorch arrives as a dependency of `sentence-transformers`; pip resolves it to a
CUDA build on a GPU host. The embedding stage runs on CPU but is roughly an order
of magnitude slower.

### If the environment will not solve

`environment.yml` is a full `conda env export`, so its conda packages carry
exact build strings and will only resolve on **linux-64**. On another platform,
install the pip layer into a bare environment instead:

```bash
conda create -n protopure python=3.11 -y && conda activate protopure
python - <<'EOF' > requirements.txt
import yaml
env = yaml.safe_load(open("environment.yml"))
pip = next(d["pip"] for d in env["dependencies"] if isinstance(d, dict))
print("\n".join(pip))
EOF
pip install -r requirements.txt
```

Nine pip entries are unpinned — `sentence-transformers`, `umap-learn`,
`scikit-learn`, `bert-score`, `rouge-score`, `sacrebleu`, `spacy`, `nltk` and
`llama-parse` — so a fresh install picks up current releases of those. Everything
else is pinned.

---

## API Keys Setup

Templates are provided in this repository

```bash
cp api_keys.txt.example       api_keys.txt        && chmod 600 api_keys.txt
cp api_keys_llama.txt.example api_keys_llama.txt  && chmod 600 api_keys_llama.txt
export OPENAI_API_KEY=...
```

`API_KEYS.md` summarises which stage needs which credential. Note the two files
have different formats: `api_keys.txt` is `KEY=value` lines, while
`api_keys_llama.txt` is the bare token on a single line.

Three API keys are required before running the pipeline.

### 1. OpenAI API key

Set it as an environment variable (add to your `.bashrc` / `.zshrc` for persistence):

```bash
export OPENAI_API_KEY="sk-..."
```

### 2. LlamaCloud API key (`api_keys_llama.txt`)

Used by `llama_classification_v2.py` to classify papers via LlamaParse.

1. Go to [cloud.llamaindex.ai](https://cloud.llamaindex.ai) and sign in.
2. Click **API Key** in the left sidebar.
3. Click **Generate New Key**, give it a name, and click **Create new key**.
4. Copy the key immediately (it won't be shown again).
5. Paste it into `api_keys_llama.txt`:

```
llx-your-key-here
```

Reference: [LlamaCloud API Key docs](https://developers.llamaindex.ai/python/cloud/general/api_key/)

### 3. Publisher API keys (`api_keys.txt`)

Used by `download_from_paperscraper.py` to download full-text PDFs. You need keys from the publishers whose content you want to access.

#### Elsevier

1. Go to the [Elsevier Developer Portal](https://dev.elsevier.com/) and register for an account.
2. Create a new application to receive a personal API key.
3. Access is available to researchers at subscribing academic institutions for non-commercial TDM purposes.

Reference: [Elsevier Text and Data Mining policy](https://www.elsevier.com/about/policies-and-standards/text-and-data-mining)

#### Wiley

1. Go to the [Wiley TDM Token portal](https://static.wiley.com/tdm/) and accept the click-through TDM licence agreement.
2. You will receive a **Client API Token** (requires an ORCID ID and institutional subscription).
3. The token is passed as the `Wiley-TDM-Client-Token` header in API requests — `paperscraper` handles this automatically when the key is present in `api_keys.txt`.

Reference: [Wiley Text and Data Mining](https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining)

#### `api_keys.txt` format

Add one key per line in the format expected by paperscraper:

```
elsevier your-elsevier-api-key
wiley your-wiley-tdm-token
```

---

## Scripts

### 1. Download papers — `protopure/retrieve/download_from_paperscraper.py`

Downloads PDFs/XMLs from PubMed based on a UniProt table.

```bash
python protopure/retrieve/download_from_paperscraper.py \
  -c path/to/uniprot_table.tsv \
  -a api_keys.txt \
  -e your@email.com \
  -j output_metadata.json \
  -o path/to/pdfs/
```

| Argument | Description |
|---|---|
| `-c` / `--csv` | UniProt CSV/TSV file |
| `-pc` / `--pmid_col` | Column name containing PMIDs |
| `-a` / `--api_keys_txt` | File with publisher API keys |
| `-e` / `--email` | Email for NCBI Entrez |
| `-ea` / `--entrez_api_key` | NCBI Entrez API key (optional) |
| `-j` / `--json_name` | Output metadata JSON path |
| `-m` / `--max` | Max number of papers to download |
| `-o` / `--output` | Output directory for PDFs/XMLs |

---

### 2. Classify papers — `protopure/classify/llama_classification_v2.py`

Uses LlamaParse to classify

```bash
python protopure/classify/llama_classification_v2.py \
  manifest.txt \
  api_keys_llama.txt \
  --outdir path/to/output/ \
  --premium \
  --instruction path/to/instruction.txt
```

| Argument | Description |
|---|---|
| `input_manifest` | `.txt` list of PDF paths or `.json` manifest |
| `api_key_file` | Path to LlamaCloud API key file (optional) |
| `--outdir` | Output directory for CSV and log files |
| `--premium` | Enable LlamaParse premium mode |
| `--instruction` | Path to custom parsing instruction file |

Output: JSON with one entry per file and classification text. The script saves results **incrementally** after each file and resumes from an existing output if re-run after a failure.

---

### 2b. Filter classified papers — `protopure/classify/extract_classified_as_enzymology_v2.py`

Filters the CSV output above to keep only papers classified as enzymology.

```bash
python protopure/classify/extract_classified_as_enzymology_v2.py \
  path/to/classification.csv \
  --output classified_enzymology.json
```

---

### 3. Extract Methods sections — `protopure/methods/extract_methods_server.py`

Extracts Methods sections from paper text using OpenAI structured output.

```bash
python protopure/methods/extract_methods_server.py \
  -f path/to/pdfs/ \
  -j path/to/metadata.json \
  -m gpt-4.1-mini \
  --out extracted_methods.json
```

| Argument | Description |
|---|---|
| `-f` / `--folder` | Folder with PDFs or XMLs |
| `-j` / `--json_files` | JSON with document metadata |
| `-m` / `--model` | OpenAI model name (default: `gpt-4.1-mini`) |
| `--out` | Output JSON path |

Output structure: `{pmid: {section_title, page_numbers, full_text, subsections}}`

---

### 4a. Extract purification conditions (no RAG) — `protopure/purification/get_purification_methods_no_rag.py`

Extracts structured purification data from Methods text without retrieval augmentation.

```bash
# Sequential mode (default)
python protopure/purification/get_purification_methods_no_rag.py \
  -j extracted_methods.json \
  -m gpt-4.1 \
  -jn "methods_text" \
  -o outputs/purification_collection/no_rag/output.json

# Batch mode — 50% cost reduction via OpenAI Batch API (up to 24h turnaround)
python protopure/purification/get_purification_methods_no_rag.py \
  -j extracted_methods.json \
  -m gpt-4.1 \
  -jn "methods_text" \
  -o outputs/purification_collection/no_rag/output.json \
  --batch
```

| Argument | Description |
|---|---|
| `-j` / `--json` | Input JSON with Methods text |
| `-m` / `--model` | OpenAI model name |
| `-jn` / `--json_name` | Key in the JSON containing the Methods text |
| `-o` / `--output` | Output JSON path |
| `--batch` | Use OpenAI Batch API (50% cheaper, async, up to 24h) |

Both modes save results **incrementally** and support **resume** — re-running the same command after an interruption skips already-completed entries. In batch mode, the batch ID is saved to `<output>.batch_id` so polling can resume if the process is killed.

---

### 4b. Extract purification conditions (RAG) — `protopure/purification/get_purification_methods_rag.py`

Same as above but uses ChromaDB vector store for retrieval-augmented generation.

```bash
python protopure/purification/get_purification_methods_rag.py \
  -j extracted_methods.json \
  -m gpt-4.1 \
  -jn "methods_text" \
  -v vectorstores/azo_600_100 \
  -cs 600 \
  -co 100 \
  -o outputs/purification_collection/with_rag/output.json
```

| Argument | Description |
|---|---|
| `-j` / `--json` | Input JSON with Methods text |
| `-m` / `--model` | OpenAI model name |
| `-jn` / `--json_name` | Key in the JSON containing the Methods text |
| `-v` / `--vector_store` | Path to ChromaDB vector store (created if absent) |
| `-cs` / `--chunk_size` | Chunk size for vector store (default: 600) |
| `-co` / `--chunk_overlap` | Chunk overlap for vector store (default: 100) |
| `-o` / `--output` | Output JSON path |

Output structure for both extraction scripts:
```json
{
  "12345678": {
    "proteins": [
      {
        "enzyme_name": "Azoreductase",
        "organism_source": "Escherichia coli",
        "strain": "BL21(DE3)",
        "expression_strain": "BL21(DE3)",
        "plasmid": "pET28a",
        "molecular_weight": "35 kDa",
        "medium_name": "LB",
        "inducer": "IPTG 0.5 mM",
        "induction_temperature": "18°C",
        "lysis_buffer": "50 mM Tris-HCl pH 7.5, 300 mM NaCl",
        "elution_buffer": "50 mM Tris-HCl pH 7.5, 300 mM NaCl, 250 mM imidazole",
        "desalting_process": "dialysis against 50 mM Tris-HCl pH 7.5"
      }
    ]
  }
}
```

---

### 5. Deduplicate extractions — `protopure/classify/filter_pdfs_json.py`

Removes keys already present in the main output and deduplicates across multiple input JSONs, useful when running extraction in batches.

```bash
python protopure/classify/filter_pdfs_json.py \
  -jt outputs/purification_collection/no_rag/main.json \
  -js batch1.json batch2.json \
  -od path/to/out1/ path/to/out2/
```

| Argument | Description |
|---|---|
| `-jt` / `--json_t` | Main JSON (already-processed keys) |
| `-js` / `--jsons` | One or more new batch JSONs |
| `-od` / `--out_dir` | Output directories (one per input) |
| `--suffix` | Suffix appended to output filenames (default: `_filtered`) |

---

### 6a. Evaluate with LLM — `protopure/common/evaluation_by_llm_2.py`

Compares extracted data against ground truth using an LLM as judge (0–10 score per field).

```bash
python protopure/common/evaluation_by_llm_2.py \
  -j outputs/purification_collection/no_rag/output.json \
  -gt data/ground_truth/ground_truth.json \
  -m gpt-4.1 \
  -o outputs/evaluation_llm_results/eval_output.json
```

| Argument | Description |
|---|---|
| `-j` / `--json` | Extracted results JSON |
| `-gt` / `--ground_truth_json` | Ground truth JSON |
| `-m` / `--model` | OpenAI model for evaluation |
| `-o` / `--output` | Output evaluation JSON path |

---

### 6b. Compute NLP metrics — `protopure/common/get_metrics_nlp.py`

Computes BLEU, METEOR, ROUGE, BERTScore, and TF-IDF cosine similarity between extracted text and ground truth.

```bash
python protopure/common/get_metrics_nlp.py \
  -jl outputs/purification_collection/no_rag/output.json \
  -j data/ground_truth/ground_truth.json \
  -o results/nlp_metrics.json \
  -t Purification
```

| Argument | Description |
|---|---|
| `-jl` / `--json_llm` | LLM extraction results JSON |
| `-j` / `--json_gt` | Ground truth JSON (optional) |
| `-o` / `--output` | Output path |
| `-t` / `--type` | Analysis type: `Extraction` or `Purification` |

---

### 7. Embed + cluster extracted fields — `protopure/cluster/create_clustering_plots.py`

#### What it does

After purification data has been extracted, this script answers the question: **what patterns exist across all the extracted values?** It works field-by-field — it takes every value for, say, `inducer` across all proteins in the dataset, embeds them with a biomedical language model, and groups semantically similar ones into clusters. The same is done independently for every field (`organism_source`, `expression_strain`, `plasmid`, `lysis_buffer`, etc.).

This is useful for:
- **Discovering common conditions** — e.g., which inducers, buffers, or temperatures are most frequently reported across the literature.
- **Quality control** — noisy or hallucinated extractions tend to be isolated as `NOISE` points with no cluster neighbours.
- **Comparative analysis** — comparing cluster distributions between protein families or between RAG vs. no-RAG extractions.

#### How it works internally

1. **Embedding** — each extracted field value is encoded with a `SentenceTransformer` model (default: `neuml/pubmedbert-base-embeddings`, trained on biomedical text). Embeddings are saved to a `.pkl` file so they can be reused without re-running the model.
2. **Community detection** — for each field, cosine similarity between all pairs of embeddings is computed. Entries above `--threshold` that form groups of at least `--min_community_size` are assigned to the same cluster. Everything else is labelled `NOISE`.
3. **UMAP projection** — the high-dimensional embeddings are reduced to 2D with UMAP for visualisation. Each point is a single extracted value, coloured by cluster.
4. **Metrics** — Silhouette score (cosine) and Davies-Bouldin index are computed per field to quantify cluster quality.

#### Usage

```bash
# Embed only (no clustering) — fast, saves a .pkl for later reuse
python protopure/cluster/create_clustering_plots.py \
  -j outputs/purification_collection/no_rag/output.json \
  -o outputs/clusters/azo

# Embed + cluster + plot
python protopure/cluster/create_clustering_plots.py \
  -j outputs/purification_collection/no_rag/output.json \
  -o outputs/clusters/azo \
  -m neuml/pubmedbert-base-embeddings \
  --clustering \
  -min 5 \
  -t 0.75
```

| Argument | Description |
|---|---|
| `-j` / `--json` | Purification extraction JSON (output of step 4) |
| `-o` / `--output` | Output prefix — files are named `<prefix>_<field>_cluster.html`, etc. |
| `-m` / `--model` | SentenceTransformer model (default: `neuml/pubmedbert-base-embeddings`) |
| `--clustering` | Enable community-detection clustering and all plot generation |
| `-min` / `--min_community_size` | Minimum group size to form a cluster (default: `25`) |
| `-t` / `--threshold` | Cosine similarity threshold for cluster membership (default: `0.75`) |

#### Outputs (per field)

| File | Description |
|---|---|
| `<prefix>.pkl` | Saved embeddings and record metadata for reuse |
| `<prefix>_<field>_cluster.html` | Interactive UMAP scatter plot (Plotly, coloured by cluster) |
| `<prefix>_<field>_cluster.svg` | Static version of the UMAP plot |
| `<prefix>_<field>.csv` | All values with cluster assignments and 2D coordinates |
| `<prefix>_clusters_distribution_<field>.html/png/svg` | Bar chart of cluster sizes |
| `<prefix>_FIELD_CLUSTER_METRICS.csv` | Silhouette and Davies-Bouldin scores for every field |
| `<prefix>_ALL_FIELDS.csv` | Combined table across all fields |

#### Tuning tips

- **`-t` (threshold)**: lower values (e.g. `0.65`) produce broader clusters; higher values (e.g. `0.85`) produce tighter, more specific groups.
- **`-min` (min community size)**: set lower (e.g. `3–5`) when the dataset is small; the default `25` is suited for large collections.
- **Model choice**: `neuml/pubmedbert-base-embeddings` works well for biological text. For more general content, `sentence-transformers/all-MiniLM-L6-v2` is faster and `sentence-transformers/all-mpnet-base-v2` gives stronger quality. Other biomedical options: `pritamdeka/BioBERT-mnli-snli-scinli-scitail-mednli-stsb`, `FremyCompany/BioLORD-2023-C`, `kamalkraj/BioSimCSE-BioLinkBERT-BASE`.

---

## Data Models (`protopure/prompts/`)

### `extractor.py` — `InformationProteins` / `ProteinPurification`

Core Pydantic schema returned by extraction scripts. Fields:

| Field | Description |
|---|---|
| `enzyme_name` | Name of the protein/enzyme |
| `organism_source` | Source organism |
| `strain` | Strain of source organism |
| `expression_strain` | Heterologous expression host |
| `plasmid` | Expression vector |
| `molecular_weight` | Reported molecular weight |
| `medium_name` | Growth medium |
| `inducer` | Inducer and concentration |
| `induction_temperature` | Temperature during induction |
| `lysis_buffer` | Cell lysis buffer composition |
| `elution_buffer` | Elution buffer for chromatography |
| `desalting_process` | Post-purification desalting/dialysis |

### `extract_methods.py` — `MethodsSection`

Schema for Methods section extraction:

| Field | Description |
|---|---|
| `section_title` | Title of the Methods section |
| `page_numbers` | Pages where it appears |
| `full_text` | Complete Methods text |
| `subsections` | Parsed subsection titles and content |

---

## Replication Scripts

`replication/` holds four scripts. Each reproduces one set of the paper's
results from beginning to end, and each is resumable: re-running skips any
stage whose output already exists, so an interrupted run re-pays only for the
remainder. See `replication/README.md` for the full details.

| Script | Reproduces | API cost |
|---|---|---|
| `azo/run_azo.sh` | Azoreductase benchmark: 31 PDFs, 28 curated (44 protein records), 3 models x {no RAG, RAG}, LLM-judge scoring, figures | moderate |
| `sams/run_sams.sh` | SAM-enzyme benchmark: same shape, 292-paper corpus, 43 curated (59 protein records) | moderate |
| `applications/run_applications.sh` | The six application corpora: 3 protein families + 3 proteomes | **large** |
| `clustering/run_clustering.sh` | Encoder grid search (14 models x 5 x 5 = 350 runs) + the final clustering reported in the paper | none (GPU time) |

Check any of them without running or spending anything first:

```bash
PROTOPURE_DRYRUN=1 bash replication/azo/run_azo.sh
```

That verifies the environment, prints every command in order, lists which
inputs are present or missing and which stages are already complete, and exits
non-zero if anything needed is absent -- without touching the filesystem.

```bash
export ENTREZ_EMAIL="you@example.edu"

bash replication/azo/run_azo.sh
bash replication/sams/run_sams.sh
bash replication/applications/run_applications.sh              # all six
bash replication/applications/run_applications.sh sdrs hsp_70  # a subset
bash replication/clustering/run_clustering.sh final            # just the reported run
```

The six application targets are declared in
`replication/applications/targets.tsv` -- add a row to add a corpus:

| Target | Kind | Selection |
|---|---|---|
| `sdrs` | protein family | InterPro IPR002347, short-chain dehydrogenase/reductase |
| `sgtpb` | protein family | InterPro IPR005225, small GTP-binding domain |
| `hsp_70` | protein family | InterPro IPR013126, heat shock protein 70 |
| `mtubercolosis` | proteome | UniProt UP000001584, *M. tuberculosis* |
| `thermus_thermophilus` | proteome | UniProt UP000000532, *T. thermophilus* |
| `escherichia_coli` | proteome | UniProt UP000000625, *E. coli* |

These scripts carry no `#SBATCH` headers; on a cluster, wrap whichever you want:

```bash
sbatch --job-name=protopure --cpus-per-task=10 --mem=30G --gpus=1 \
       --wrap="bash replication/clustering/run_clustering.sh"
```

### Inputs that do not ship

Article text cannot be redistributed, so the azoreductase and SAM PDFs are
absent; place them in `$PROTOPURE_PDFS/azo_reductases/` and
`$PROTOPURE_PDFS/sams/` as `<pmid>.pdf`. The application corpora are downloaded
by stage 1 of `run_applications.sh`. `reproducibility/input_checksums.csv`
records the SHA-256 of every extracted input, so a reconstruction can be proven
byte-identical to the one behind the paper.

---

## Utility Scripts (`protopure/common/`)

| Script | Description |
|---|---|
| `convert_csv_to_json_azo.py` | Convert Azoreductase ground truth CSV → JSON |
| `convert_csv_to_json_sam.py` | Convert SAM ground truth CSV → JSON |
| `convert_pdfs_to_json_*.py` | Build metadata JSONs from PDF directories |
| `get_list_papers_enzymology_sams.py` | Extract enzymology paper list for SAMs |
| `calculate_tokens.py` | Estimate exact token counts for a JSON using `cl100k_base` tokenizer (useful for API cost estimation) |
| `check_number_papers.py` | Report statistics on paper collections |
| `join_final_json.py` | Merge multiple extraction JSONs |
| `fetch_azo_uniprot.py` | Fetch UniProt IDs for azoreductase PMIDs missing them and update `test_uniprot_id.json` |

---

## Protein Families Covered

| Family | Abbreviation | Notes |
|---|---|---|
| Azoreductases | azo | Color-reduction enzymes; includes ground truth CSV |
| S-Adenosylmethionine-dependent enzymes | SAMs | — |
| Short-chain dehydrogenases/reductases | SDRs | — |
| Mycobacterium tuberculosis enzymes | MTB | — |
| Thermus thermophilus enzymes | TT | — |
| Escherichia coli proteins | EC | Used mainly as expression host |
| Heat shock proteins | HSP-70 | — |
| Small GTPase family | SGTPB | — |

---

## Dependencies

Key packages (see `environment.yml` for exact versions):

| Package | Use |
|---|---|
| `openai` | LLM extraction and evaluation |
| `langchain` / `langchain-openai` | LLM chains and prompt management |
| `langchain-chroma` / `chromadb` | RAG vector store |
| `llama-parse` | PDF classification |
| `sentence-transformers` | Embeddings for clustering |
| `umap-learn` | Dimensionality reduction |
| `pydantic` | Structured output schemas |
| `paperscraper` / `biopython` | Paper download from PubMed |
| `pymupdf` | PDF text extraction |
| `spacy` | NER for NLP metrics |
| `bert-score` / `rouge_score` / `sacrebleu` / `nltk` | Evaluation metrics |
| `plotly` / `matplotlib` / `seaborn` | Visualization |
| `pandas` / `scikit-learn` / `scipy` | Data analysis |

---

## Dashboard

An interactive dashboard for exploring extraction results is deployed at:

**[https://huggingface.co/spaces/richiam/ProtoPure](https://huggingface.co/spaces/richiam/ProtoPure)**

It includes:
- **Extraction Data** — browse all extracted purification conditions per PMID with UniProt metadata
- **Clustering Explorer** — interactive UMAP plots per field and embedding model with cluster labels and quality metrics
- **Evaluation Results** — LLM scoring and NLP metrics compared against ground truth for azoreductases and SAMs

The dashboard source is maintained separately in the `llm_dashboard` repository.

---

## Authors

Ricardo Almada Monter
José Martínez Lomelí

## License

See `LICENSE` for details.
