# --- repo-relative imports -------------------------------------------------
# These modules are run as scripts (python protopure/<stage>/<name>.py), not as
# an installed package, so the sibling stage directories are not on sys.path.
# Added here rather than rewriting every import to protopure.<stage>.<name>,
# which would break running a script from inside its own directory.
import os as _os, sys as _sys
_PKG = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _os.path.basename(_PKG) != "protopure":            # e.g. analysis/benchmark/
    _PKG = _os.path.join(_os.path.dirname(_PKG), "protopure")
for _d in ("prompts", "common", "retrieve"):
    _p = _os.path.join(_PKG, _d)
    if _os.path.isdir(_p) and _p not in _sys.path:
        _sys.path.insert(0, _p)
# ---------------------------------------------------------------------------

import argparse
import os
from pathlib import Path
import numpy as np
import plotly.graph_objects as go
from evaluation_by_llm_2 import load_json
import tqdm

def create_ag_parser():
    parser = argparse.ArgumentParser(description="Program to plot the results of the evaluation with LLMs")
    parser.add_argument("-j", "--json", type=str, required=True, help="The JSON with the results")
    parser.add_argument("-o","--output", type=str, required=True, help="The path and name of the output (file or directory)")
    parser.add_argument("-i", "--individual", action='store_true',
                        help="Whether to make the plot for all documents (default) or also for individual documents")
    return parser


def make_plot(json_path, output, individual=False):
    data = load_json(json_path)

    fields = [
        'enzyme_name','organism_source','strain','expression_strain','plasmid',
        'molecular_weight','medium_name','inducer','induction_temperature',
        'lysis_buffer','elution_buffer','desalting_process'
    ]

    # Resolve output mode
    output = Path(output)
    if output.suffix:  # looks like a file (has extension)
        out_dir = output.parent if output.parent.as_posix() != '' else Path('.')
        out_dir.mkdir(parents=True, exist_ok=True)
        global_path = output
        prefix = output.with_suffix('').name
    else:             # looks like a directory
        out_dir = output
        out_dir.mkdir(parents=True, exist_ok=True)
        global_path = out_dir / "evaluation_results_ALL.png"
        prefix = "evaluation_results"

    # Helper: compute and write a bar chart
    def _write_bar(scores_dict, title, out_path):
        labels, means, stds = [], [], []
        for f in fields:
            vals = scores_dict.get(f, [])
            vals = [float(v) for v in vals if v is not None]
            if len(vals) > 0:
                labels.append(f)
                means.append(np.mean(vals))
                stds.append(np.std(vals))

        if not labels:
            return

        fig = go.Figure(
            data=[go.Bar(
                x=labels,
                y=means,
                error_y=dict(type='data', array=stds, visible=True)
            )]
        )
        fig.update_layout(
            width=1000,
            height=500,
            yaxis_title="Similarity score",
            title=title,
            xaxis=dict(tickangle=45)
        )
        fig.write_image(str(out_path))

    # Aggregate across ALL keys
    global_scores = {f: [] for f in fields}

    # Iterate per top-level entry (key) in data
    for entry_key, entry in tqdm.tqdm(data.items()):
        entry_scores = {f: [] for f in fields}
        eval_list = entry.get("evaluated_protein_pairs", []) or []

        for ev in eval_list:
            er = ev.get("evaluation_result", {}) or {}
            for f in fields:
                val = er.get(f, {}).get("similarity_score")
                try:
                    if val is not None:
                        val = float(val)
                        entry_scores[f].append(val)
                        global_scores[f].append(val)
                except (TypeError, ValueError):
                    continue

        # Only save per-entry plot if requested
        if individual:
            out_path = out_dir / f"{prefix}_{entry_key}.png"
            _write_bar(entry_scores, f"Evaluation Results (mean ± std) — {entry_key}", out_path)

    # Write global aggregate plot
    _write_bar(global_scores, "Evaluation Results (mean ± std) — ALL", global_path)


if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()
    make_plot(args.json, args.output, args.individual)
