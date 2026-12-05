#!/usr/bin/env bash
#
# S-adenosylmethionine (SAM) enzyme benchmark, beginning to end.
#
# The second ground-truth benchmark.  The corpus is 292 SAM-enzyme papers
# (data/corpus/sam_pdfs.json); of those, 43 have hand-curated purification
# conditions covering 59 protein records
# (data/ground_truth/sams_purification_gt.json), and those 43 are what the LLM
# judge scores against.  Extraction runs over the whole corpus with three
# models, with and without RAG.
#
# Note: 4 of the 43 curated PMIDs are not in the corpus manifest, so at most 39
# can be scored from a run that starts from sam_pdfs.json.
#
# INPUT that does not ship with this repository:
#   the PDFs.  They were collected by hand.  Put them in
#   $PROTOPURE_PDFS/sams/ named <pmid>.pdf; the PMIDs are the keys of
#   data/corpus/sam_pdfs.json, and reproducibility/input_checksums.csv
#   records the SHA-256 of each extracted methods section.
#
# Usage:  ENTREZ_EMAIL=you@example.edu bash sams/run_sams.sh

source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"

TARGET="sams"
DIR="$OUT/$TARGET"
SAM_PDFS="$PDFS/sams"
CORPUS="$DATA/corpus/sam_pdfs.json"
GT="$DATA/ground_truth/sams_purification_gt.json"
VSTORE="$OUT/vectorstores/sams_600_100"
MODELS=(gpt-5-mini gpt-4.1 gpt-5)

mkdirs "$DIR/purification" "$DIR/evaluation/cleaned" "$DIR/nlp_metrics" "$DIR/plots" "$DIR/extra"
need_keys llama
need_file "$CORPUS" "Ships with the repo -- data/corpus/sam_pdfs.json"
need_file "$GT"     "Ships with the repo -- data/ground_truth/sams_purification_gt.json"
need_dir "$SAM_PDFS" "The SAM PDFs do not ship -- see the header of this script."

CLASSIF="$DIR/df_classification_llama_cloud_sam_pdfs.json"
FILTERED="$DIR/filtered.json"
METHODS="$DIR/extracted_methods.json"

# The shipped manifest records the published corpus; its Path values point at
# the machine the paper was produced on, so rewrite them onto the local copies.
banner "0/5  Rebasing the corpus manifest onto $SAM_PDFS"
LOCAL_CORPUS="$DIR/sam_pdfs.json"
skip_if_done "$LOCAL_CORPUS" || run python - "$CORPUS" "$SAM_PDFS" "$LOCAL_CORPUS" <<'PY'
import json, os, sys
src, pdfdir, dst = sys.argv[1:4]
d = json.load(open(src))
kept, missing = {}, []
for pmid, rec in d.items():
    p = os.path.join(pdfdir, f"{pmid}.pdf")
    if os.path.exists(p):
        rec = dict(rec); rec["Path"] = p
        kept[pmid] = rec
    else:
        missing.append(pmid)
json.dump(kept, open(dst, "w"), indent=2)
print(f"  {len(kept)}/{len(d)} PDFs found locally; {len(missing)} missing")
if not kept:
    sys.exit("  no PDFs matched -- check PROTOPURE_PDFS")
PY

# --- 1. classify, then keep the enzymology positives -----------------------
banner "1/5  Classifying papers"
skip_if_done "$CLASSIF" || run python "$PKG/classify/llama_classification_v2.py" \
    "$LOCAL_CORPUS" "$KEYS_LLAMA" --outdir "$DIR"

banner "1b/5 Filtering positives"
skip_if_done "$FILTERED" || run python "$PKG/classify/extract_classified_as_enzymology_v2.py" \
    "$CLASSIF" -o "$FILTERED"

# --- 2. methods sections ---------------------------------------------------
banner "2/5  Extracting methods sections"
skip_if_done "$METHODS" || run python "$PKG/methods/extract_methods_server_no_schema.py" \
    -f "$SAM_PDFS" -j "$FILTERED" --out "$METHODS" -m gpt-5 --user "$USER_HINT"

# --- 3. purification conditions, 3 models x {no RAG, RAG} ------------------
banner "3/5  Extracting purification conditions"
for m in "${MODELS[@]}"; do
    o="$DIR/purification/sams_${m}.json"
    skip_if_done "$o" || run python "$PKG/purification/get_purification_methods_no_rag.py" \
        -j "$METHODS" -m "$m" -o "$o" -jn methods_text
done
for m in "${MODELS[@]}"; do
    o="$DIR/purification/sams_${m}_rag_600_100.json"
    skip_if_done "$o" || run python "$PKG/purification/get_purification_methods_rag.py" \
        -j "$METHODS" -m "$m" -v "$VSTORE" -o "$o" -jn methods_text
done

# --- 4. LLM-judge evaluation, then drop duplicated comparisons -------------
banner "4/5  Scoring against the ground truth (judge: gpt-5-mini)"
for v in "" "_rag_600_100"; do
    for m in "${MODELS[@]}"; do
        o="$DIR/evaluation/evaluation_sams_${m}${v}.json"
        skip_if_done "$o" || run python "$PKG/common/evaluation_by_llm_2.py" \
            -j "$DIR/purification/sams_${m}${v}.json" -gt "$GT" -m gpt-5-mini -o "$o"
        extra="$DIR/extra/sams_${m}${v}_extra.csv"
        clean="$DIR/evaluation/cleaned/sams_${m}${v}_cleaned.json"
        skip_if_done "$extra" || run python "$PKG/common/show_extra_comparissons.py" \
            -j "$o" -o "$extra"
        skip_if_done "$clean" || run python "$PKG/purification/clean_json_purification.py" \
            -j "$o" -d "$extra" -o "$clean"
    done
done

# --- 5. NLP metrics and figures --------------------------------------------
banner "5/5  NLP metrics and figures"
for v in "" "_rag_600_100"; do
    for m in "${MODELS[@]}"; do
        o="$DIR/nlp_metrics/sams_purification_${m}${v}_cleaned.json"
        skip_if_done "$o" || run python "$PKG/common/get_metrics_nlp.py" \
            -j "$GT" -jl "$DIR/evaluation/cleaned/sams_${m}${v}_cleaned.json" \
            -o "$o" -t Purification
    done
done
for m in "${MODELS[@]}"; do
    run python "$REPO/analysis/benchmark/plot_scores_llm_evaluation_multiple.py" \
        -j "$DIR/evaluation/cleaned/sams_${m}_cleaned.json" \
           "$DIR/evaluation/cleaned/sams_${m}_rag_600_100_cleaned.json" \
        -o "$DIR/plots/results_sams_${m}_together.png" \
        -l "$m" "$m RAG"
done

banner "sams done -> $DIR"
