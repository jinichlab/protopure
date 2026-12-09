"""
Generates classification_performance.svg

Performance of the LlamaCloud paper-classification step
(enzymology vs. non-enzymology), scored against human ground truth.

Left  : confusion matrix, row-normalised, counts + % in each cell
Right : derived metrics (precision, recall, F1, specificity, accuracy)

Ground truth = "Count_Enzymology" flag in the *_enzymology.json metadata.
Prediction   = paper survived the classification filter (present in filtered.json).

NOTE ON GROUPS
--------------
Only SAMs has a labelled classification ground truth. The azoreductase set was
hand-curated from a master file of known purification papers, so it never went
through a scored classification screen — there is no Count_Enzymology label for
it anywhere in the project. GROUPS below is keyed by group so azo can be added
later by simply supplying the two paths.
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import FIGURES, REPO, OUTPUTS, need
import os
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── Data sources ───────────────────────────────────────────────────────────────

GROUPS = {
    "SAMs": {
        "gt":   _os.path.join(REPO, "data", "ground_truth",
                              "sams_classification_labels.json"),
        "pred": _os.path.join(OUTPUTS, "sams", "filtered.json"),
        # ^ the classification stage's output. Produce it with
        #   replication/sams/run_sams.sh (stages 1 and 1b).
    },
    # "Azoreductases": {"gt": ..., "pred": ...},   # no labelled ground truth yet
}

OUT = FIGURES

# ── House palette (matches the other plot_*.py figures) ────────────────────────
INK        = "#1a3a5c"     # primary text / dark end of the sequential ramp
INK_MUTED  = "#6c757d"
SURFACE    = "white"
GRID       = "#dee2e6"

# Single-hue sequential ramp, light → dark (never a rainbow for magnitude)
SEQ = [[0.0, "#eaf0f6"], [0.35, "#9fb8ce"], [0.7, "#4a6a8c"], [1.0, INK]]

BAR_COLOR = "#1a73e8"      # one series → one hue, no legend needed


def score(gt_path, pred_path):
    """Return (tp, fn, fp, tn) for one group."""
    import json
    need(gt_path, "Hand-labelled classification ground truth (ships with the repo).")
    need(pred_path, "Classification output. Run replication/sams/run_sams.sh "
                    "to produce it, or set PROTOPURE_OUT to where it already is.")
    with open(gt_path) as f:
        gt = json.load(f)
    with open(pred_path) as f:
        pred = json.load(f)

    tp = fn = fp = tn = 0
    for k, v in gt.items():
        truth = bool(v.get("Count_Enzymology", False))
        guess = k in pred
        if truth and guess:
            tp += 1
        elif truth and not guess:
            fn += 1
        elif not truth and guess:
            fp += 1
        else:
            tn += 1
    return tp, fn, fp, tn


def metrics(tp, fn, fp, tn):
    precision   = tp / (tp + fp) if tp + fp else 0.0
    recall      = tp / (tp + fn) if tp + fn else 0.0
    f1          = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    specificity = tn / (tn + fp) if tn + fp else 0.0
    accuracy    = (tp + tn) / (tp + fn + fp + tn)
    return {
        "Precision":   precision,
        "Recall":      recall,
        "F1":          f1,
        "Specificity": specificity,
        "Accuracy":    accuracy,
    }


def build(group):
    tp, fn, fp, tn = score(GROUPS[group]["gt"], GROUPS[group]["pred"])
    n = tp + fn + fp + tn
    m = metrics(tp, fn, fp, tn)

    print(f"{group}: n={n}  TP={tp} FN={fn} FP={fp} TN={tn}")
    for k, v in m.items():
        print(f"   {k:<12} {v*100:5.1f}%")

    # ── Confusion matrix, row-normalised ──────────────────────────────────────
    # rows = human truth (Enzymology, Non-enzymology); cols = LLM prediction
    counts = [[tp, fn],
              [fp, tn]]
    row_sums = [max(tp + fn, 1), max(fp + tn, 1)]
    pct = [[counts[i][j] / row_sums[i] * 100 for j in range(2)] for i in range(2)]

    cell_text = [
        [f"<b>{counts[i][j]}</b><br>{pct[i][j]:.1f}%" for j in range(2)]
        for i in range(2)
    ]
    # white ink on the dark cells, navy on the light ones
    text_colors = [
        ["white" if pct[i][j] > 55 else INK for j in range(2)]
        for i in range(2)
    ]

    x_labels = ["Enzymology", "Non-enzymology"]
    y_labels = ["Enzymology", "Non-enzymology"]

    fig = make_subplots(
        rows=1, cols=2,
        column_widths=[0.52, 0.48],
        horizontal_spacing=0.14,
        subplot_titles=("<b>Confusion matrix</b>", "<b>Performance metrics</b>"),
    )

    fig.add_trace(
        go.Heatmap(
            z=pct,
            x=x_labels,
            y=y_labels,
            colorscale=SEQ,
            zmin=0, zmax=100,
            xgap=2, ygap=2,                      # 2px surface gap between cells
            showscale=False,                     # every cell is labelled; ramp adds nothing
            customdata=counts,
            hovertemplate=("Human: %{y}<br>LLM: %{x}"
                           "<br>Papers: %{customdata}"
                           "<br>Row share: %{z:.1f}%<extra></extra>"),
        ),
        row=1, col=1,
    )

    # counts + % drawn into each cell
    for i, yl in enumerate(y_labels):
        for j, xl in enumerate(x_labels):
            fig.add_annotation(
                x=xl, y=yl, text=cell_text[i][j],
                showarrow=False, xref="x1", yref="y1",
                font=dict(size=15, family="Arial", color=text_colors[i][j]),
            )

    # ── Metrics bars ──────────────────────────────────────────────────────────
    names = list(m.keys())
    vals = [m[k] * 100 for k in names]

    fig.add_trace(
        go.Bar(
            x=vals, y=names, orientation="h",
            marker=dict(color=BAR_COLOR, line=dict(width=0)),
            width=0.58,
            text=[f"{v:.1f}%" for v in vals],
            textposition="outside",
            textfont=dict(size=13, family="Arial", color=INK),
            cliponaxis=False,
            hovertemplate="%{y}: %{x:.1f}%<extra></extra>",
        ),
        row=1, col=2,
    )

    # ── Axes ──────────────────────────────────────────────────────────────────
    fig.update_xaxes(
        title_text="Predicted by LLM", row=1, col=1,
        side="bottom", tickfont=dict(size=13, color=INK),
        title_font=dict(size=13, color=INK_MUTED), showgrid=False,
    )
    fig.update_yaxes(
        title_text="Human ground truth", row=1, col=1,
        autorange="reversed", tickfont=dict(size=13, color=INK),
        title_font=dict(size=13, color=INK_MUTED), showgrid=False,
    )
    fig.update_xaxes(
        range=[0, 108], row=1, col=2, ticksuffix="%",
        tickfont=dict(size=11, color=INK_MUTED),
        gridcolor=GRID, zeroline=False,
    )
    fig.update_yaxes(
        row=1, col=2, autorange="reversed",
        tickfont=dict(size=13, color=INK), showgrid=False,
    )

    fig.update_layout(
        title=dict(
            text=(f"Paper classification performance — {group}"
                  "<br><span style='font-size:13px;color:#6c757d'>"
                  "Enzymology vs. non-enzymology screen, LLM vs. human ground truth"
                  "</span>"),
            font=dict(size=19, family="Arial", color=INK),
            x=0.5, xanchor="center",
        ),
        annotations=list(fig.layout.annotations) + [dict(
            x=0.5, y=-0.28, xref="paper", yref="paper",
            text=(f"n = {n} papers  ·  {tp+fn} enzymology, {fp+tn} non-enzymology "
                  f"by human review  ·  {tp+fp} retained by the classifier"),
            showarrow=False, xanchor="center",
            font=dict(size=12, family="Arial", color=INK_MUTED),
        )],
        font=dict(family="Arial", size=13),
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE,
        showlegend=False,
        width=1000, height=460,
        margin=dict(l=110, r=60, t=95, b=80),
    )

    for a in fig.layout.annotations[:2]:
        a.font.update(size=14, color=INK, family="Arial")

    return fig


if __name__ == "__main__":
    for group in GROUPS:
        fig = build(group)
        slug = group.lower().replace(" ", "_")
        path = os.path.join(OUT, f"classification_performance_{slug}.svg")
        fig.write_image(path)
        print(f"Saved {path}")
