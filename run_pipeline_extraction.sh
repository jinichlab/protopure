#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage:
  run_pipeline.sh \
    -s /path/to/protopure \         # Path to the protopure/ package (it has retrieve/, classify/, ...)
    -u /path/to/uniprot_table.tsv.gz \ # Path to UniProt table (input .tsv or .tsv.gz file)
    -a /path/to/api_keys.txt \       # API keys file for paper scraper
    -l /path/to/api_keys_llama.txt \ # API keys file for llama classification
    -e  email@server.com.edu \       # Contact email used by the downloader
    -U  user_or_email_id \           # Stable user hint for extraction (--user)
    -j /path/to/json_outdir \        # Output directory for JSON results
    -o /path/to/other_outdir \       # Output directory for other artifacts (PDFs, vectorstore, etc.)
    -g [rag|norag] \                 # Choose extraction mode: "rag" uses vectorstore, "norag" skips it
    [-m 15] \                        # (Optional) Max concurrent downloads / scraping limit (default: 15)
    [-M gpt-4.1-mini]                # (Optional) Model to use for extraction steps (default: gpt-4.1-mini)

Examples:
  ./run_pipeline.sh \
    -s protopure \
    -u data/uniprot/test_table.tsv.gz \
    -a api_keys.txt \
    -l api_keys_llama.txt \
    -e "email@server.com.edu" \
    -U "ricardo@ucsd.edu" \
    -j outputs/test_jsons \
    -o ../artifacts \
    -g rag
EOF
}

# Defaults
MAX_DL=15
MODEL="gpt-4.1-mini"

# Parse args
while getopts ":s:u:a:l:e:U:j:o:g:m:M:h" opt; do
  case $opt in
    s) PKG_DIR="$OPTARG" ;;
    u) UNIPROT_TABLE="$OPTARG" ;;
    a) API_KEYS_FILE="$OPTARG" ;;
    l) LLAMA_KEYS_FILE="$OPTARG" ;;
    e) EMAIL_ARG="$OPTARG" ;;
    U) USER_HINT="$OPTARG" ;;
    j) JSON_OUTDIR="$OPTARG" ;;
    o) OTHER_OUTDIR="$OPTARG" ;;
    g) RAG_MODE="$OPTARG" ;;
    m) MAX_DL="$OPTARG" ;;
    M) MODEL="$OPTARG" ;;
    h) usage; exit 0 ;;
    \?) echo "Error: Invalid option -$OPTARG" >&2; usage; exit 1 ;;
    :) echo "Error: Option -$OPTARG requires an argument." >&2; usage; exit 1 ;;
  esac
done

# Validate required args
: "${PKG_DIR:?Missing -s protopure package dir}"
: "${UNIPROT_TABLE:?Missing -u UniProt table}"
: "${API_KEYS_FILE:?Missing -a api_keys.txt}"
: "${LLAMA_KEYS_FILE:?Missing -l api_keys_llama.txt}"
: "${EMAIL_ARG:?Missing -e email}"
: "${USER_HINT:?Missing -U user_or_email_id}"
: "${JSON_OUTDIR:?Missing -j json outdir}"
: "${OTHER_OUTDIR:?Missing -o other outdir}"
: "${RAG_MODE:?Missing -g rag|norag}"

if [[ "$RAG_MODE" != "rag" && "$RAG_MODE" != "norag" ]]; then
  echo "Error: -g must be 'rag' or 'norag'" >&2
  usage
  exit 1
fi

# normalize to absolute paths
normalize() {
  if command -v realpath &>/dev/null; then
    realpath "$1"
  else
    readlink -f "$1"
  fi
}

PKG_DIR=$(normalize "$PKG_DIR")
UNIPROT_TABLE=$(normalize "$UNIPROT_TABLE")
API_KEYS_FILE=$(normalize "$API_KEYS_FILE")
LLAMA_KEYS_FILE=$(normalize "$LLAMA_KEYS_FILE")
JSON_OUTDIR=$(normalize "$JSON_OUTDIR")
OTHER_OUTDIR=$(normalize "$OTHER_OUTDIR")

# Ensure dirs exist
[[ -d "$PKG_DIR" ]] || { echo "Error: package dir not found: $PKG_DIR"; exit 1; }
for _stage in retrieve classify methods purification; do
  [[ -d "$PKG_DIR/$_stage" ]] || { echo "Error: $PKG_DIR/$_stage not found -- -s must point at the protopure/ package, not a flat script dir"; exit 1; }
done
[[ -f "$UNIPROT_TABLE" ]] || { echo "Error: UniProt table not found: $UNIPROT_TABLE"; exit 1; }
[[ -f "$API_KEYS_FILE" ]] || { echo "Error: api_keys.txt not found: $API_KEYS_FILE"; exit 1; }
[[ -f "$LLAMA_KEYS_FILE" ]] || { echo "Error: api_keys_llama.txt not found: $LLAMA_KEYS_FILE"; exit 1; }
mkdir -p "$JSON_OUTDIR" "$OTHER_OUTDIR"

# Derive base name
base="$(basename "$UNIPROT_TABLE")"
if [[ "$base" == *.tsv.gz ]]; then
  base_noext="${base%.tsv.gz}"
elif [[ "$base" == *.tsv ]]; then
  base_noext="${base%.tsv}"
else
  base_noext="${base%.*}"
fi

# Output paths
PAPERS_JSON="$JSON_OUTDIR/${base_noext}_papers.json"
CLASSIF_JSON="$JSON_OUTDIR/df_classification_llama_cloud_${base_noext}_papers.json"
FILTERED_JSON="$JSON_OUTDIR/filtered_${base_noext}.json"
METHODS_JSON="$JSON_OUTDIR/${base_noext}_method_extraction.json"
PURIF_JSON_NORAG="$JSON_OUTDIR/${base_noext}_purification_methods_no_rag.json"
PURIF_JSON_RAG="$JSON_OUTDIR/${base_noext}_purification_methods_rag.json"

PDF_OUTDIR="$OTHER_OUTDIR/pdfs_${base_noext}"
mkdir -p "$PDF_OUTDIR"

if [[ "$RAG_MODE" == "rag" ]]; then
  VECTORSTORE="$OTHER_OUTDIR/vectorstore_${base_noext}"
  mkdir -p "$VECTORSTORE"
fi

echo "=== Downloading papers ==="
python "${PKG_DIR}/retrieve/download_from_paperscraper.py" \
  -c "$UNIPROT_TABLE" \
  -a "$API_KEYS_FILE" \
  -e "$EMAIL_ARG" \
  -j "$PAPERS_JSON" \
  -o "$PDF_OUTDIR" \
  -m "$MAX_DL"

echo "=== Classifying papers (llama) ==="
python "${PKG_DIR}/classify/llama_classification_v2.py" \
  "$PAPERS_JSON" \
  "$LLAMA_KEYS_FILE" \
  --outdir "$JSON_OUTDIR"

echo "=== Filtering positives ==="
python "${PKG_DIR}/classify/extract_classified_as_enzymology_v2.py" \
  "$CLASSIF_JSON" \
  -o "$FILTERED_JSON"

echo "=== Extracting methods from papers ==="
# Updated call: pass PDF folder AND filtered JSON, plus --user
python "${PKG_DIR}/methods/extract_methods_server_no_schema.py" \
  -f "$PDF_OUTDIR" \
  -j "$FILTERED_JSON" \
  --user "$USER_HINT" \
  -m "$MODEL" \
  --out "$METHODS_JSON"

if [[ "$RAG_MODE" == "norag" ]]; then
  echo "=== Extracting Purification Methods (NO RAG) ==="
  python "${PKG_DIR}/purification/get_purification_methods_no_rag.py" \
    -j "$METHODS_JSON" \
    -m "$MODEL" \
    -o "$PURIF_JSON_NORAG" \
    -jn methods_text
else
  echo "=== Extracting Purification Methods (RAG) ==="
  python "${PKG_DIR}/purification/get_purification_methods_rag.py" \
    -j "$METHODS_JSON" \
    -m "$MODEL" \
    -v "$VECTORSTORE" \
    -o "$PURIF_JSON_RAG" \
    -jn methods_text
fi

echo "=== Done ==="
echo "Papers JSON:            $PAPERS_JSON"
echo "Classification JSON:    $CLASSIF_JSON"
echo "Filtered JSON:          $FILTERED_JSON"
echo "Methods JSON:           $METHODS_JSON"
echo "PDF directory:          $PDF_OUTDIR"
if [[ "$RAG_MODE" == "norag" ]]; then
  echo "Purification (no RAG):  $PURIF_JSON_NORAG"
else
  echo "Purification (RAG):     $PURIF_JSON_RAG"
  echo "Vectorstore:            $VECTORSTORE"
fi
