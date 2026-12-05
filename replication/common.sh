# Shared settings for every replication script.  Sourced, not executed.
#
#   REPO            repository root (auto-detected)
#   PROTOPURE_OUT   where results go          (default: $REPO/outputs)
#   PROTOPURE_PDFS  where downloaded PDFs go  (default: $PROTOPURE_OUT/pdfs)
#   PROTOPURE_USER  --user hint for extraction (default: $USER)
#
# Every stage below is resumable: re-running a script skips work whose output
# file already exists, so an interrupted run costs only the remainder.
#
# PROTOPURE_DRYRUN=1 checks a script without running it or spending anything:
# it verifies the environment, prints every command in order, reports which
# inputs are present or missing and which stages would be skipped, then exits
# non-zero if anything needed is absent.  Use it before committing to a run.

set -Eeuo pipefail

DRYRUN="${PROTOPURE_DRYRUN:-0}"
MISSING=()
PLANNED=0
SKIPPED=0

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PKG="$REPO/protopure"
DATA="$REPO/data"
OUT="${PROTOPURE_OUT:-$REPO/outputs}"
PDFS="${PROTOPURE_PDFS:-$OUT/pdfs}"
USER_HINT="${PROTOPURE_USER:-${USER:-protopure}}"

KEYS="$REPO/api_keys.txt"
KEYS_LLAMA="$REPO/api_keys_llama.txt"

# --- helpers ---------------------------------------------------------------

banner() { printf '\n=== %s\n' "$*"; }

need_file() {
    # need_file <path> <what it is / where to get it>
    if [[ -f "$1" ]]; then
        [[ "$DRYRUN" == "1" ]] && echo "  [input ok]      $1"
        return 0
    fi
    if [[ "$DRYRUN" == "1" ]]; then
        echo "  [INPUT MISSING] $1"
        echo "                  $2"
        MISSING+=("$1")
        return 0
    fi
    echo "MISSING: $1" >&2; echo "  $2" >&2; exit 1
}

need_dir() {
    # need_dir <path> <what it is / where to get it>
    if [[ -d "$1" ]]; then
        [[ "$DRYRUN" == "1" ]] && echo "  [input ok]      $1/ ($(ls -1 "$1" 2>/dev/null | wc -l) files)"
        return 0
    fi
    if [[ "$DRYRUN" == "1" ]]; then
        echo "  [INPUT MISSING] $1/"
        echo "                  $2"
        MISSING+=("$1/")
        return 0
    fi
    echo "MISSING: $1" >&2; echo "  $2" >&2; exit 1
}

check_env() {
    # The scripts call plain `python`; make sure it is the project environment
    # before a download runs for two minutes and then fails on an import.
    local missing_mods=()
    for m in openai paperscraper sentence_transformers pandas; do
        python -c "import $m" >/dev/null 2>&1 || missing_mods+=("$m")
    done
    if (( ${#missing_mods[@]} )); then
        echo "The active python is $(command -v python || echo '<none>')" >&2
        echo "but these modules are not importable: ${missing_mods[*]}" >&2
        echo "Activate the project environment first:" >&2
        echo "    conda activate llm_extractor_" >&2
        exit 1
    fi
    [[ "$DRYRUN" == "1" ]] && echo "  [env ok]        $(command -v python)"
    return 0
}

need_keys() {
    check_env
    need_file "$KEYS"       "OpenAI/scraper keys. Copy api_keys.txt.example and fill it in."
    if [[ "${1:-}" == "llama" ]]; then
        need_file "$KEYS_LLAMA" "LlamaParse key. Copy api_keys_llama.txt.example and fill it in."
    fi
    if [[ -z "${ENTREZ_EMAIL:-}" ]]; then
        if [[ "$DRYRUN" == "1" ]]; then
            echo "  [INPUT MISSING] \$ENTREZ_EMAIL is not set"
            echo "                  NCBI requires a contact address: export ENTREZ_EMAIL=you@example.edu"
            MISSING+=("ENTREZ_EMAIL")
            # Placeholder so `set -u` does not abort the dry-run walk at the
            # first command that expands it; it is never used for real.
            ENTREZ_EMAIL="<ENTREZ_EMAIL-NOT-SET>"
        else
            echo "set ENTREZ_EMAIL to your own address (NCBI requires a contact)" >&2
            exit 1
        fi
    fi
    return 0
}

mkdirs() {
    # Create output directories -- except in a dry run, which must not touch
    # the filesystem at all.
    [[ "$DRYRUN" == "1" ]] && return 0
    mkdir -p "$@"
}

run() {
    # Echo the command, then run it -- unless this is a dry run.
    PLANNED=$((PLANNED + 1))
    printf '  $ %s\n' "$*"
    [[ "$DRYRUN" == "1" ]] && return 0
    "$@"
}

skip_if_done() {
    # skip_if_done <output> ; returns 0 (skip) when the output already exists
    if [[ -s "$1" ]]; then
        SKIPPED=$((SKIPPED + 1))
        echo "  [have] $(basename "$1") -- skipping"
        return 0
    fi
    return 1
}

dryrun_summary() {
    [[ "$DRYRUN" == "1" ]] || return 0
    local rc=$?
    printf '\n%s\n' "----------------------------------------------------------------"
    echo "DRY RUN -- nothing was executed and nothing was spent."
    echo "  commands that would run : $PLANNED"
    echo "  stages already complete : $SKIPPED"
    if (( ${#MISSING[@]} )); then
        echo "  inputs missing          : ${#MISSING[@]}"
        for m in "${MISSING[@]}"; do echo "      - $m"; done
        echo
        echo "Resolve the above before running for real."
        exit 1
    fi
    echo "  inputs missing          : 0"
    echo
    echo "Everything needed is present. Re-run without PROTOPURE_DRYRUN to execute."
    exit 0
}
trap dryrun_summary EXIT
