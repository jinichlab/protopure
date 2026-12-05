#!/usr/bin/env bash
#
# The six application corpora, beginning to end: three protein families
# (SDRs, small GTP-binding, HSP70) and three proteomes (M. tuberculosis,
# T. thermophilus, E. coli).  See targets.tsv.
#
# Every target runs the same five stages:
#   download -> classify -> filter -> methods -> purification (gpt-5, Batch API)
#
# Usage:
#   ENTREZ_EMAIL=you@example.edu bash applications/run_applications.sh
#   ENTREZ_EMAIL=you@example.edu bash applications/run_applications.sh sdrs hsp_70
#   PROTOPURE_MODEL=gpt-4.1-mini ... bash applications/run_applications.sh sdrs
#
# With no arguments it runs all six, in the order listed in targets.tsv.
#
# COST: these are the paper's largest runs -- thousands of papers per proteome,
# gpt-5 on every methods section.  Purification uses the OpenAI Batch API
# (--batch: half price, up to 24 h).  Every stage is resumable, so an
# interrupted run re-pays only for what it had not finished.

source "$(dirname "${BASH_SOURCE[0]}")/../common.sh"

TARGETS_TSV="${PROTOPURE_TARGETS:-$(dirname "${BASH_SOURCE[0]}")/targets.tsv}"
MODEL="${PROTOPURE_MODEL:-gpt-5}"
MAX_DL="${PROTOPURE_MAX_DOWNLOADS:-1000000}"
# Purification uses the OpenAI Batch API by default (half price, up to 24 h).
# Set PROTOPURE_BATCH=0 for a synchronous run -- the right choice when you are
# verifying the pipeline on a handful of papers rather than running a corpus.
BATCH_FLAG=()
[[ "${PROTOPURE_BATCH:-1}" != "0" ]] && BATCH_FLAG=(--batch)

need_keys llama
need_file "$TARGETS_TSV" "Ships with the repo -- replication/applications/targets.tsv"

# ---------------------------------------------------------------------------
run_target() {
    local name="$1" kind="$2" table="$3" manifest="$4"
    local dir="$OUT/$name"
    local pdfdir="$PDFS/$name"
    local tsv="$DATA/uniprot/$table"

    need_file "$tsv" "Ships with the repo, or re-fetch with replication/download_uniprot_tables.sh"
    mkdirs "$dir" "$pdfdir"

    local papers="$dir/${name}_papers.json"
    local classif="$dir/df_classification_llama_cloud_${name}_papers.json"
    local filtered="$dir/filtered.json"
    local methods="$dir/extracted_methods.json"
    local purif="$dir/${name}_${MODEL}.json"

    banner "[$name] ($kind)  table=$table"

    # 1. download -- resumable: skips any PMID whose PDF/XML is already on disk
    banner "[$name] 1/5  Downloading papers"
    run python "$PKG/retrieve/download_from_paperscraper.py" \
        -c "$tsv" -a "$KEYS" -e "$ENTREZ_EMAIL" \
        -j "$papers" -o "$pdfdir" -m "$MAX_DL"

    if [[ "$manifest" != "-" && -f "$DATA/corpus/$manifest" ]]; then
        run python - "$DATA/corpus/$manifest" "$papers" <<'PY'
import json, sys
pub, got = (set(json.load(open(p))) for p in sys.argv[1:3])
print(f"  published corpus: {len(pub)} PMIDs; downloaded now: {len(got)}; "
      f"overlap {len(pub & got)} ({100*len(pub & got)/max(len(pub),1):.1f}% of published)")
PY
    fi

    # 2. classify
    banner "[$name] 2/5  Classifying papers"
    skip_if_done "$classif" || run python "$PKG/classify/llama_classification_v2.py" \
        "$papers" "$KEYS_LLAMA" --outdir "$dir"

    # 3. filter to the enzymology positives
    banner "[$name] 3/5  Filtering positives"
    skip_if_done "$filtered" || run python "$PKG/classify/extract_classified_as_enzymology_v2.py" \
        "$classif" -o "$filtered"

    # 4. methods sections
    banner "[$name] 4/5  Extracting methods sections"
    skip_if_done "$methods" || run python "$PKG/methods/extract_methods_server_no_schema.py" \
        -f "$pdfdir" -j "$filtered" --out "$methods" -m "$MODEL" --user "$USER_HINT"

    # 5. purification conditions
    if (( ${#BATCH_FLAG[@]} )); then
        banner "[$name] 5/5  Extracting purification conditions (Batch API)"
    else
        banner "[$name] 5/5  Extracting purification conditions (synchronous)"
    fi
    skip_if_done "$purif" || run python "$PKG/purification/get_purification_methods_no_rag.py" \
        -j "$methods" -m "$MODEL" -o "$purif" -jn methods_text "${BATCH_FLAG[@]}"

    banner "[$name] done -> $dir"
}

# ---------------------------------------------------------------------------
# Read targets.tsv into parallel arrays (ignoring comments and blank lines).
names=() kinds=() tables=() manifests=()
while read -r name kind table manifest _rest; do
    [[ -z "${name:-}" || "${name:0:1}" == "#" ]] && continue
    names+=("$name"); kinds+=("$kind"); tables+=("$table"); manifests+=("${manifest:--}")
done < "$TARGETS_TSV"

if [[ $# -gt 0 ]]; then
    wanted=("$@")
    for w in "${wanted[@]}"; do
        found=0
        for n in "${names[@]}"; do [[ "$n" == "$w" ]] && found=1; done
        (( found )) || { echo "Unknown target: $w" >&2
            echo "Known: ${names[*]}" >&2; exit 1; }
    done
else
    wanted=("${names[@]}")
fi

echo "Running ${#wanted[@]} target(s): ${wanted[*]}"
echo "Model: $MODEL   Output root: $OUT"

for w in "${wanted[@]}"; do
    for i in "${!names[@]}"; do
        if [[ "${names[$i]}" == "$w" ]]; then
            run_target "${names[$i]}" "${kinds[$i]}" "${tables[$i]}" "${manifests[$i]}"
        fi
    done
done

banner "all requested application targets done"
