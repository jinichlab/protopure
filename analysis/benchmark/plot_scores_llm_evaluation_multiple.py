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

import os
from pathlib import Path
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from evaluation_by_llm_2 import load_json
import tqdm
import argparse  # <-- already added

def create_ag_parser():
    parser = argparse.ArgumentParser(description="Plot results of multiple LLM evaluations on one chart")
    # allow multiple JSONs
    parser.add_argument(
        "-j", "--json", type=str, required=True, nargs="+",
        help="One or more JSON files with results"
    )
    parser.add_argument(
        "-l", "--label", type=str, nargs="+",
        help="Optional labels for each JSON (must match the number of JSONs)"
    )
    parser.add_argument(
        "-o","--output", type=str, required=True,
        help="Path/name of the output (file or directory)"
    )
    parser.add_argument(
        "-i", "--individual", action='store_true',
        help="Also make per-entry plots (per JSON, like the original)"
    )
    # types as you requested (you can extend this string freely)
    parser.add_argument(
        "-t", "--type",
        help="Type of analysis: Extraction, Purification_LLM, Protein_LLM",
        required=True
    )
    return parser


FIELDS = [
    'enzyme_name','organism_source','strain','expression_strain','plasmid',
    'molecular_weight','medium_name','inducer','induction_temperature',
    'lysis_buffer','elution_buffer','desalting_process'
]


def resolve_output(output):
    output = Path(output)
    if output.suffix:  # file-like
        out_dir = output.parent if output.parent.as_posix() != '' else Path('.')
        out_dir.mkdir(parents=True, exist_ok=True)
        global_path = output
        prefix = output.with_suffix('').name
    else:             # directory-like
        out_dir = output
        out_dir.mkdir(parents=True, exist_ok=True)
        global_path = out_dir / "evaluation_results_ALL.png"
        prefix = "evaluation_results"
    return out_dir, global_path, prefix


def compute_scores_for_json(data):
    """Return (global_scores: dict[field]->list[float], per_entry_scores: dict[entry_key]->dict[field]->list[float])"""
    global_scores = {f: [] for f in FIELDS}
    per_entry_scores = {}

    for entry_key, entry in data.items():
        entry_scores = {f: [] for f in FIELDS}
        eval_list = entry.get("evaluated_protein_pairs", []) or []

        for ev in eval_list:
            er = ev.get("evaluation_result", {}) or {}
            for f in FIELDS:
                val = er.get(f, {}).get("similarity_score")
                try:
                    if val is not None:
                        v = float(val)
                        entry_scores[f].append(v)
                        global_scores[f].append(v)
                except (TypeError, ValueError):
                    continue

        per_entry_scores[entry_key] = entry_scores

    return global_scores, per_entry_scores


def bar_for_dataset(field_means, field_stds, dataset_label, x_labels):
    """Create a Bar trace aligned to x_labels."""
    y = []
    err = []
    for f in x_labels:
        y.append(field_means.get(f, np.nan))
        err.append(field_stds.get(f, 0.0))
    return go.Bar(
        name=dataset_label,
        x=x_labels,
        y=y,
        error_y=dict(type='data', array=err, visible=True)
    )


def write_grouped_bar(global_results, labels, title, out_path):
    """
    global_results: list of dict(field->list of values)
    labels: list of dataset labels
    """
    x_labels = [f for f in FIELDS if any(len([v for v in gr.get(f, []) if v is not None]) > 0 for gr in global_results)]
    if not x_labels:
        return

    traces = []
    for gr, lab in zip(global_results, labels):
        means = {f: (np.mean(gr[f]) if len(gr[f]) > 0 else np.nan) for f in x_labels}
        stds  = {
            f: (np.std(gr[f]) / np.sqrt(len(gr[f])) if len(gr[f]) > 0 else 0.0)
            for f in x_labels
           }
        traces.append(bar_for_dataset(means, stds, lab, x_labels))

    fig = go.Figure(data=traces)
    fig.update_layout(
        barmode='group',
        width=1200,
        height=600,
        yaxis_title="Similarity score",
        title=title,
        xaxis=dict(tickangle=45)
    )
    fig.write_image(str(out_path))


def write_individual_per_json(per_entry_scores, out_dir, prefix, label):
    """Write per-entry plots for a single dataset (keeps original behavior)."""
    for entry_key, entry_scores in per_entry_scores.items():
        labels, means, stds = [], [], []
        for f in FIELDS:
            vals = entry_scores.get(f, [])
            vals = [float(v) for v in vals if v is not None]
            if len(vals) > 0:
                labels.append(f)
                means.append(np.mean(vals))
                stds.append(np.std(vals) / np.sqrt(len(vals)))
        if not labels:
            continue
        fig = go.Figure(
            data=[go.Bar(
                x=labels,
                y=means,
                error_y=dict(type='data', array=stds, visible=True),
                name=label
            )]
        )
        fig.update_layout(
            width=1000,
            height=500,
            yaxis_title="Similarity score",
            title=f"Evaluation Results (mean ± se) — {entry_key} [{label}]",
            xaxis=dict(tickangle=45)
        )
        out_path = out_dir / f"{prefix}_{entry_key}_{slugify(label)}.png"
        fig.write_image(str(out_path))


def write_histograms_by_field(global_results, out_dir, prefix):
    """
    Make one histogram per FIELD, aggregating all similarity scores
    from all JSON datasets (global_results).
    """
    for field in FIELDS:
        # collect all values for this field across all datasets
        vals = []
        for gr in global_results:
            vals.extend([float(v) for v in gr.get(field, []) if v is not None])

        if len(vals) < 2:
            # nothing to plot (or too few points)
            continue

        arr = np.array(vals, dtype=float)
        mean_val = float(np.mean(arr))
        median_val = float(np.median(arr))

        fig = go.Figure()
        fig.add_trace(go.Histogram(x=arr, nbinsx=30, opacity=0.7))

        fig.update_layout(
            shapes=[
                dict(
                    type="line",
                    x0=mean_val, x1=mean_val,
                    y0=0, y1=1,
                    xref="x", yref="paper",
                    line=dict(dash="dash")
                ),
                dict(
                    type="line",
                    x0=median_val, x1=median_val,
                    y0=0, y1=1,
                    xref="x", yref="paper",
                    line=dict(dash="dot")
                ),
            ],
            annotations=[
                dict(
                    x=mean_val, y=1,
                    xref="x", yref="paper",
                    text=f"Mean={mean_val:.3f}",
                    showarrow=False, yshift=10,
                ),
                dict(
                    x=median_val, y=1,
                    xref="x", yref="paper",
                    text=f"Median={median_val:.3f}",
                    showarrow=False, yshift=25,
                ),
            ],
            title=f"Distribution of similarity scores — {field}",
            width=900,
            height=500,
            xaxis_title="Similarity score",
            yaxis_title="Count",
        )

        out_path = out_dir / f"{prefix}_dist_{slugify(field)}.png"
        fig.write_image(str(out_path))


def slugify(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)


def make_plot(json_paths, output, labels=None, individual=False):
    """Original behavior (now mapped to Purification_LLM in routing)."""
    out_dir, global_path, prefix = resolve_output(output)

    # Default labels from filenames if not provided
    if labels is None or len(labels) != len(json_paths):
        labels = [Path(p).stem for p in json_paths]

    global_results = []
    per_json_per_entry = []

    # Load and compute for each JSON
    for p in tqdm.tqdm(json_paths, desc="Loading JSONs"):
        data = load_json(p)
        gr, per_entry = compute_scores_for_json(data)
        global_results.append(gr)
        per_json_per_entry.append(per_entry)

    # Write grouped global plot with multiple colors (one per JSON)
    title = "Evaluation Results (mean ± se) — ALL"
    write_grouped_bar(global_results, labels, title, global_path)

    write_histograms_by_field(global_results, out_dir, prefix)

    # Optional: per-entry plots (one JSON at a time)
    if individual:
        for (per_entry, lab) in zip(per_json_per_entry, labels):
            write_individual_per_json(per_entry, out_dir, prefix, lab)


# ---------------------------------------------------------------------------
# Extraction: flat metrics at top level per entry (your “new” metrics JSON)
# ---------------------------------------------------------------------------
def plot_extraction_metrics(json_paths, output, labels=None):
    """
    Reads one or more 'metrics-style' JSONs (metrics at entry root),
    discovers all numeric metrics, and writes two plots per metric:
      (1) grouped bar across entries (one trace per JSON)
      (2) histogram distribution with mean/median lines (aggregated across all entries)
    """
    out_dir, _, prefix = resolve_output(output)

    # Default labels from filenames if not provided
    if labels is None or len(labels) != len(json_paths):
        labels = [Path(p).stem for p in json_paths]

    # Load data
    datasets = []
    for p in tqdm.tqdm(json_paths, desc="Loading metrics JSONs"):
        data = load_json(p)
        datasets.append(data)
    # Discover numeric metric keys across datasets
    numeric_metrics = set()
    for data in datasets:
        for _, entry in (data or {}).items():
            if not isinstance(entry, dict):
                continue
            for k, v in entry.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    numeric_metrics.add(k)

    if not numeric_metrics:
        return "No numeric keys found"

    # Unified entry IDs for x-axis
    all_ids = set()
    for data in datasets:
        all_ids.update(list((data or {}).keys()))
    x_ids = sorted(all_ids, key=lambda z: str(z))

    # Per metric, grouped bars and distribution plots
    for metric in tqdm.tqdm(sorted(numeric_metrics), desc="Making a plot per metric"):
        # --- Grouped bar plot (per JSON per entry) ---
        traces = []
        metric_all_vals = []  # For combined distribution
        for data, lab in zip(datasets, labels):
            y_vals = []
            for eid in x_ids:
                val = None
                if data and isinstance(data.get(eid, {}), dict):
                    raw = data[eid].get(metric, None)
                    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                        val = float(raw)
                        metric_all_vals.append(val)
                y_vals.append(val if val is not None else np.nan)

            traces.append(go.Bar(name=lab, x=x_ids, y=y_vals))

        fig = go.Figure(data=traces)
        fig.update_layout(
            barmode='group',
            width=1400,
            height=600,
            xaxis_title="Entry ID",
            yaxis_title=metric,
            title=f"Extraction Metrics — {metric}",
            xaxis=dict(tickangle=45)
        )
        out_path = out_dir / f"{prefix}_extraction_{slugify(metric)}.png"
        fig.write_image(str(out_path))

        # --- Distribution plot (histogram + mean/median) ---
        if len(metric_all_vals) > 1:
            df_metric = {"value": metric_all_vals}
            fig2 = px.histogram(
                df_metric, x="value", nbins=25, marginal="box",
                labels={"value": f"{metric}"},
                title=f"Distribution of {metric} values"
            ).update_layout(template="plotly_white")

            mean_val = np.mean(metric_all_vals)
            median_val = np.median(metric_all_vals)
            fig2.add_vline(
                x=mean_val, line_dash="dash", line_color="red",
                annotation_text=f"Mean: {mean_val:.2f}", annotation_position="top left"
            )
            fig2.add_vline(
                x=median_val, line_dash="dot", line_color="green",
                annotation_text=f"Median: {median_val:.2f}", annotation_position="top right"
            )

            out_path_hist = out_dir / f"{prefix}_extraction_{slugify(metric)}_dist.png"
            fig2.write_image(str(out_path_hist))

# ---------------------------------------------------------------------------
# Protein_LLM: nested metrics under evaluation_result[FIELD][METRIC]
# Makes one plot per METRIC, averaging that metric across all FIELDS per entry
# ---------------------------------------------------------------------------
def plot_protein_llm_metrics_(json_paths, output, labels=None):
    """
    Aggregate by FIELD (like make_plot):
      For each METRIC (e.g., bleu, meteor, rouge1_f, ...),
      compute per-FIELD mean ± se across all entries/pairs,
      and plot a grouped bar chart (one trace per JSON, x = fields).
    One PNG per metric.
    """
    out_dir, _, prefix = resolve_output(output)

    # Default labels from filenames if not provided
    if labels is None or len(labels) != len(json_paths):
        labels = [Path(p).stem for p in json_paths]

    # Load datasets
    datasets = []
    print(datasets)
    for p in tqdm.tqdm(json_paths, desc="Loading Protein_LLM JSONs"):
        data = load_json(p)
        datasets.append(data)

    # Discover metric names and fields from evaluation_result[field][metric]
    metric_names = set()
    discovered_fields = set()
    for data in datasets:
        if not isinstance(data, dict):
            continue
        for _, entry in data.items():
            ev_list = (entry or {}).get("evaluated_protein_pairs", []) or []
            for ev in ev_list:
                er = (ev or {}).get("evaluation_result", {}) or {}
                for field, fd in er.items():
                    if not isinstance(fd, dict):
                        continue
                    discovered_fields.add(field)
                    for mk, mv in fd.items():
                        if isinstance(mv, (int, float)) and not isinstance(mv, bool):
                            metric_names.add(mk)

    if not metric_names:
        return

    # Order fields: keep your predefined FIELDS order first, then any extras found
    extras = sorted([f for f in discovered_fields if f not in FIELDS])
    x_fields = [f for f in FIELDS if f in discovered_fields] + extras
    if not x_fields:
        return

    # Helper: collect all numeric values for a given (field, metric) in a dataset
    def collect_vals_for_field_metric(data_obj, field, metric):
        vals = []
        if not isinstance(data_obj, dict):
            return vals
        for _, entry in data_obj.items():
            ev_list = (entry or {}).get("evaluated_protein_pairs", []) or []
            for ev in ev_list:
                er = (ev or {}).get("evaluation_result", {}) or {}
                fd = er.get(field, {})
                if isinstance(fd, dict):
                    v = fd.get(metric, None)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        vals.append(float(v))
        return vals

    # Plot one chart per METRIC: x = fields, traces = datasets, error bars = se
    for metric in sorted(metric_names):
        traces = []
        for data, lab in zip(datasets, labels):
            y_means = []
            y_stds = []
            for fld in x_fields:
                vals = collect_vals_for_field_metric(data, fld, metric)
                if len(vals) == 0:
                    y_means.append(np.nan)
                    y_stds.append(0.0)
                else:
                    y_means.append(float(np.mean(vals)))
                    y_stds.append(float(np.std(vals) / np.sqrt(len(vals))))
            traces.append(
                go.Bar(
                    name=lab,
                    x=x_fields,
                    y=y_means,
                    error_y=dict(type='data', array=y_stds, visible=True)
                )
            )

        fig = go.Figure(data=traces)
        fig.update_layout(
            barmode='group',
            width=1400,
            height=600,
            xaxis_title="Field",
            yaxis_title=metric,
            title=f"Protein_LLM — {metric} (aggregated by field; mean ± se)",
            xaxis=dict(tickangle=45)
        )
        out_path = out_dir / f"{prefix}_protein_llm_byfield_{slugify(metric)}.png"
        fig.write_image(str(out_path))


def plot_protein_llm_metrics(json_paths, output, labels=None):
    """
    For each METRIC:
      (1) Grouped bar chart of mean ± se per field per JSON.
      (2) Histogram of all metric values across ALL fields and ALL datasets.
      (3) Histogram per field (aggregated across all datasets).

    Writes:
       <prefix>_protein_llm_byfield_<metric>.png
       <prefix>_protein_llm_dist_<metric>.png
       <prefix>_protein_llm_dist_<metric>_<field>.png
    """
    out_dir, _, prefix = resolve_output(output)

    # Default labels from filenames if not provided
    if labels is None or len(labels) != len(json_paths):
        labels = [Path(p).stem for p in json_paths]

    # Load datasets
    datasets = []
    print(datasets)
    for p in tqdm.tqdm(json_paths, desc="Loading Protein_LLM JSONs"):
        datasets.append(load_json(p))

    # Discover metrics + fields
    metric_names = set()
    discovered_fields = set()
    for data in datasets:
        if not isinstance(data, dict):
            continue
        for _, entry in data.items():
            ev_list = (entry or {}).get("evaluated_protein_pairs", []) or []
            for ev in ev_list:
                er = (ev or {}).get("evaluation_result", {}) or {}
                for field, fd in er.items():
                    if isinstance(fd, dict):
                        discovered_fields.add(field)
                        for mk, mv in fd.items():
                            if isinstance(mv, (int, float)) and not isinstance(mv, bool):
                                metric_names.add(mk)

    if not metric_names:
        return

    extras = sorted([f for f in discovered_fields if f not in FIELDS])
    x_fields = [f for f in FIELDS if f in discovered_fields] + extras

    if not x_fields:
        return

    # Helper to collect values
    def collect_vals_for_field_metric(data_obj, field, metric):
        vals = []
        if not isinstance(data_obj, dict):
            return vals
        for _, entry in data_obj.items():
            ev_list = (entry or {}).get("evaluated_protein_pairs", []) or []
            for ev in ev_list:
                er = (ev or {}).get("evaluation_result", {}) or {}
                fd = er.get(field, {})
                if isinstance(fd, dict):
                    v = fd.get(metric, None)
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        vals.append(float(v))
        return vals

    # === MAIN LOOP: Each METRIC ===
    for metric in sorted(metric_names):
        traces = []
        metric_all_vals = []          # All fields, all datasets
        per_field_vals = {f: [] for f in x_fields}  # Store distributions per field

        # Gather bar plot stats and distributions
        for data, lab in zip(datasets, labels):
            y_means = []
            y_stds = []
            for fld in x_fields:
                vals = collect_vals_for_field_metric(data, fld, metric)

                if len(vals) == 0:
                    y_means.append(np.nan)
                    y_stds.append(0.0)
                else:
                    vals = list(map(float, vals))
                    y_means.append(float(np.mean(vals)))
                    y_stds.append(float(np.std(vals)))

                    metric_all_vals.extend(vals)
                    per_field_vals[fld].extend(vals)

            traces.append(
                go.Bar(
                    name=lab,
                    x=x_fields,
                    y=y_means,
                    error_y=dict(type="data", array=y_stds, visible=True),
                )
            )

        # -------- (1) GROUPED BAR PLOT --------
        fig = go.Figure(data=traces)
        fig.update_layout(
            barmode="group",
            width=1400,
            height=600,
            xaxis_title="Field",
            yaxis_title=metric,
            title=f"Protein_LLM — {metric} (aggregated by field: mean ± se)",
            xaxis=dict(tickangle=45),
        )
        fig.write_image(str(out_dir / f"{prefix}_protein_llm_byfield_{slugify(metric)}.png"))

        # -------- (2) OVERALL DISTRIBUTION HISTOGRAM --------
        if len(metric_all_vals) > 0:
            arr = np.array(metric_all_vals)
            mean_val = float(np.mean(arr))
            median_val = float(np.median(arr))

            fig_dist = go.Figure()
            fig_dist.add_trace(go.Histogram(x=arr, nbinsx=30, opacity=0.7))

            # Lines
            fig_dist.update_layout(
                shapes=[
                    dict(type="line", x0=mean_val, x1=mean_val, y0=0, y1=1, xref="x", yref="paper", line=dict(dash="dash")),
                    dict(type="line", x0=median_val, x1=median_val, y0=0, y1=1, xref="x", yref="paper", line=dict(dash="dot")),
                ],
                annotations=[
                    dict(x=mean_val, y=1, xref="x", yref="paper", text=f"Mean={mean_val:.3f}", showarrow=False, yshift=10),
                    dict(x=median_val, y=1, xref="x", yref="paper", text=f"Median={median_val:.3f}", showarrow=False, yshift=25),
                ],
                title=f"Protein_LLM — {metric} distribution (ALL fields)",
                width=1000,
                height=600,
                xaxis_title=metric,
                yaxis_title="Count",
            )

            fig_dist.write_image(str(out_dir / f"{prefix}_protein_llm_dist_{slugify(metric)}.png"))

        # -------- (3) PER-FIELD HISTOGRAMS --------
        for fld in x_fields:
            fld_vals = per_field_vals[fld]
            if len(fld_vals) == 0:
                continue

            arr = np.array(fld_vals)
            mean_val = float(np.mean(arr))
            median_val = float(np.median(arr))

            fig_fld = go.Figure()
            fig_fld.add_trace(go.Histogram(x=arr, nbinsx=25, opacity=0.7))

            fig_fld.update_layout(
                shapes=[
                    dict(type="line", x0=mean_val, x1=mean_val, y0=0, y1=1, xref="x", yref="paper", line=dict(dash="dash")),
                    dict(type="line", x0=median_val, x1=median_val, y0=0, y1=1, xref="x", yref="paper", line=dict(dash="dot")),
                ],
                annotations=[
                    dict(x=mean_val, y=1, xref="x", yref="paper", text=f"Mean={mean_val:.3f}", showarrow=False, yshift=10),
                    dict(x=median_val, y=1, xref="x", yref="paper", text=f"Median={median_val:.3f}", showarrow=False, yshift=25),
                ],
                title=f"{metric} distribution — Field: {fld}",
                width=900,
                height=500,
                xaxis_title=metric,
                yaxis_title="Count",
            )

            fname = f"{prefix}_protein_llm_dist_{slugify(metric)}_{slugify(fld)}.png"
            fig_fld.write_image(str(out_dir / fname))


if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()

    atype = str(args.type).strip().lower()
    if atype.startswith("ext"):
        # New flat-metrics JSONs
        plot_extraction_metrics(args.json, args.output, args.label)
    elif atype == "purification_llm".lower():
        # Old/original behavior routed here
        make_plot(args.json, args.output, args.label, args.individual)
    elif atype == "protein_llm".lower():
        # New nested metrics aggregator
        plot_protein_llm_metrics(args.json, args.output, args.label)
    else:
        # Fallback: keep original behavior
        make_plot(args.json, args.output, args.label, args.individual)
