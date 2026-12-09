# Shared helper for the run_*_figures.sh scripts.  Sourced, not executed.
#
# Each script calls `figure <path> <description> [optional]` once per figure and
# `summary` at the end.  A figure whose input is missing is reported and skipped
# rather than aborting the run, so one absent input does not cost you the rest.

set -uo pipefail

ANALYSIS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(dirname "$ANALYSIS")"
PY="${PYTHON:-python}"

_ok=0; _skipped=0; _failed=0; _failed_names=()

# Fail early and clearly if the environment is not the project one.
if ! "$PY" -c "import plotly, pandas" >/dev/null 2>&1; then
    echo "The active python is $(command -v "$PY" || echo '<none>')" >&2
    echo "but plotly/pandas are not importable. Activate the project environment:" >&2
    echo "    conda activate protopure" >&2
    exit 1
fi

figure() {
    local script="$1" desc="$2" opt="${3:-}"
    printf '\n=== %s\n    %s\n' "$script" "$desc"
    local out rc
    out=$(cd "$REPO" && "$PY" "analysis/$script" 2>&1); rc=$?
    if (( rc == 0 )); then
        echo "    done"
        _ok=$((_ok + 1))
        return 0
    fi
    if grep -q "Missing input:" <<<"$out"; then
        grep -A2 "Missing input:" <<<"$out" | sed 's/^/    /'
        if [[ "$opt" == "optional" ]]; then
            echo "    skipped (input not available)"
            _skipped=$((_skipped + 1))
            return 0
        fi
    else
        tail -5 <<<"$out" | sed 's/^/    /'
    fi
    _failed=$((_failed + 1)); _failed_names+=("$script")
    return 0
}

summary() {
    local figdir="${PROTOPURE_FIGURES:-$REPO/outputs/figures}"
    printf '\n%s\n' "----------------------------------------------------------------"
    echo "drawn: $_ok   skipped: $_skipped   failed: $_failed"
    if (( _failed )); then
        for f in "${_failed_names[@]}"; do echo "    failed: $f"; done
    fi
    if [[ -d "$figdir" ]]; then
        echo "figures in $figdir: $(find "$figdir" -type f | wc -l)"
    fi
    (( _failed == 0 ))
}
