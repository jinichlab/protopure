#!/usr/bin/env bash
#
# Azoreductase benchmark, beginning to end.
#
# This is the primary ground-truth benchmark of the paper.  31 azoreductase
# PDFs were selected by hand; 28 of them have hand-curated purification
# conditions covering 44 protein records (data/ground_truth/azo_gt.json), and
# those 28 are what the LLM judge scores against.  Extraction runs over all 31
# with three models, with and without RAG.
#
# INPUT that does not ship with this repository:
#   the 31 PDFs.  They were selected by hand from the literature and cannot be
#   redistributed.  Put them in $PROTOPURE_PDFS/azo_reductases/ named
#   <pmid>.pdf; the PMIDs are listed in
#   data/ground_truth/papers_metadata_azoreductase_bacteria_pubmed_complete.csv
#   and reproducibility/input_checksums.csv records the SHA-256 of each
#   extracted methods section, so a reconstruction can be proven identical.
#
# Usage:  ENTREZ_EMAIL=you@example.edu bash azo/run_azo.sh

source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"

TARGET="azo"
DIR="$OUT/$TARGET"
AZO_PDFS="$PDFS/azo_reductases"
GT="$DATA/ground_truth/azo_gt.json"
VSTORE="$OUT/vectorstores/azo_600_100"
MODELS=(gpt-5-mini gpt-4.1 gpt-5)

mkdirs "$DIR/purification" "$DIR/evaluation" "$DIR/nlp_metrics" "$DIR/plots" "$DIR/extra"
need_keys
need_file "$GT" "Ships with the repo -- data/ground_truth/azo_gt.json"
need_dir "$AZO_PDFS" "The 31 azoreductase PDFs do not ship -- see the header of this script."

METHODS="$DIR/extracted_methods.json"

# --- 1. methods sections ---------------------------------------------------
banner "1/5  Extracting methods sections from $(ls "$AZO_PDFS" 2>/dev/null | wc -l) PDFs"
skip_if_done "$METHODS" || run python "$PKG/methods/extract_methods_server_no_schema.py" \
    -f "$AZO_PDFS" -m gpt-5 --out "$METHODS" --user "$USER_HINT"

# --- 2. purification conditions, 3 models x {no RAG, RAG} ------------------
banner "2/5  Extracting purification conditions"
for m in "${MODELS[@]}"; do
    o="$DIR/purification/azo_${m}.json"
    skip_if_done "$o" || run python "$PKG/purification/get_purification_methods_no_rag.py" \
        -j "$METHODS" -m "$m" -o "$o" -jn methods_text
done
for m in "${MODELS[@]}"; do
    o="$DIR/purification/azo_${m}_rag_600_100.json"
    skip_if_done "$o" || run python "$PKG/purification/get_purification_methods_rag.py" \
        -j "$METHODS" -m "$m" -v "$VSTORE" -o "$o" -jn methods_text
done

# --- 3. LLM-judge evaluation against the curation --------------------------
banner "3/5  Scoring against the ground truth (judge: gpt-5-mini)"
for v in "" "_rag_600_100"; do
    for m in "${MODELS[@]}"; do
        o="$DIR/evaluation/results_azo_${m}${v}.json"
        skip_if_done "$o" || run python "$PKG/common/evaluation_by_llm_2.py" \
            -j "$DIR/purification/azo_${m}${v}.json" -gt "$GT" -m gpt-5-mini -o "$o"
    done
done

# --- 4. drop duplicated comparisons, then clean ----------------------------
banner "4/5  Removing duplicated comparisons"
for v in "" "_rag_600_100"; do
    for m in "${MODELS[@]}"; do
        extra="$DIR/extra/azo_${m}${v}_extra.csv"
        clean="$DIR/evaluation/cleaned/results_azo_${m}${v}_cleaned.json"
        mkdirs "$DIR/evaluation/cleaned"
        skip_if_done "$extra" || run python "$PKG/common/show_extra_comparissons.py" \
            -j "$DIR/evaluation/results_azo_${m}${v}.json" -o "$extra"
        skip_if_done "$clean" || run python "$PKG/purification/clean_json_purification.py" \
            -j "$DIR/evaluation/results_azo_${m}${v}.json" -d "$extra" -o "$clean"
    done
done

# --- 5. NLP metrics and figures --------------------------------------------
banner "5/5  NLP metrics and figures"
for v in "" "_rag_600_100"; do
    for m in "${MODELS[@]}"; do
        o="$DIR/nlp_metrics/azo_purification_${m}${v}_cleaned.json"
        skip_if_done "$o" || run python "$PKG/common/get_metrics_nlp.py" \
            -j "$GT" -jl "$DIR/evaluation/cleaned/results_azo_${m}${v}_cleaned.json" \
            -o "$o" -t Purification
    done
done
for m in "${MODELS[@]}"; do
    run python "$REPO/analysis/benchmark/plot_scores_llm_evaluation_multiple.py" \
        -j "$DIR/evaluation/cleaned/results_azo_${m}_cleaned.json" \
           "$DIR/evaluation/cleaned/results_azo_${m}_rag_600_100_cleaned.json" \
        -o "$DIR/plots/results_azo_${m}_together.png" \
        -l "$m" "$m RAG"
done

# Method-extraction quality (BERTScore etc. of the extracted methods section
# against the real one) needs azo_metadata.json, which embeds the verbatim
# Materials and Methods text of all 31 papers and therefore cannot be
# redistributed.  Reconstruct it from your own PDF copies and point
# PROTOPURE_AZO_METADATA at it to enable this stage.
if [[ -n "${PROTOPURE_AZO_METADATA:-}" ]]; then
    banner "5b/5  Method-extraction NLP metrics"
    o="$DIR/nlp_metrics/azo_method_extraction.json"
    skip_if_done "$o" || run python "$PKG/common/get_metrics_nlp.py" \
        -j "$PROTOPURE_AZO_METADATA" -jl "$METHODS" -o "$o" -t Extraction
    run python "$REPO/analysis/benchmark/plot_scores_llm_evaluation_multiple.py" \
        -j "$o" -l chatgpt5 -o "$DIR/plots/method_extraction_metrics" -t Extraction
else
    banner "5b/5  Method-extraction NLP metrics -- SKIPPED"
    echo "  Set PROTOPURE_AZO_METADATA to enable (see note in this script)."
fi

banner "azo done -> $DIR"
