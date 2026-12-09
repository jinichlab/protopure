"""
Generates the clustering grid-search figures.

  embedding_grid_summary.svg   all four panels on one sheet
  embedding_grid_A_silhouette.svg
  embedding_grid_B_davies_bouldin.svg
  embedding_grid_C_total_clusters.svg
  embedding_grid_D_effective_clusters.svg

Each panel is the response of one quantity to the cosine similarity threshold,
one line per embedding model, over 12 purification fields. Only the models
trained for sentence similarity are drawn: the plain masked-LM encoders put
whole fields into a single cluster over much of the threshold range, so their
curves carry no information about the partition and are omitted here. Their
behaviour is documented per model in the heatmaps from plot_grid_heatmaps.py.
The quantities are:

  A  silhouette (cosine)      internal compactness, higher is tighter
  B  Davies-Bouldin           internal compactness, lower is tighter
  C  total clusters           partition size, summed over the fields
  D  effective clusters 2^H   partition size discounted by cluster-size skew

A and B are the two internal validity indices; C and D show what the partition
they are scoring actually looks like. All move monotonically with the threshold,
so neither index identifies an interior optimum on this grid.

All panels are drawn at min_community_size = 2, the setting the downstream
analyses use. Larger values shift every curve down and flatten C and D.

source_key is excluded throughout: it is a record identifier, not a semantic
field. Following plot_cluster_diversity.py, C and D drop noise and
"not mentioned" clusters, and entropy is taken over record counts per cluster.

Inputs are the tables written by grid_eval/build_grid_table.py and
grid_eval/build_diversity_table.py.
"""

# --- shared input/output paths ---------------------------------------------
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import FIGURES
import math
import os

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = os.path.dirname(os.path.abspath(__file__))
# The grid tables ship alongside this script (grid_internal.csv,
# grid_diversity.csv), written there by build_grid_table.py and
# build_diversity_table.py.  They used to live in a grid_eval/ subdirectory.
EVAL = HERE

INK = "#1a3a5c"
MUTED = "#6c757d"
SURFACE = "#f9fafc"

MIN_SIZE = 2
N_FIELDS = 12

# The models drawn: those trained for sentence similarity, in legend order,
# with their colours. The six plain masked-LM encoders in the grid (SciBERT,
# BioBERT v1.1, BioBERT-large, BiomedBERT, BioMed-RoBERTa, Bioformer-8L) are
# not drawn: nearly every pairwise cosine clears the threshold, so whole fields
# land in one cluster and the internal indices are undefined.
SENT_MODELS = {
    "NeuML__pubmedbert-base-embeddings":              ("PubMedBERT-emb",        "#1a73e8"),
    "cambridgeltl__SapBERT-from-PubMedBERT-fulltext": ("SapBERT",               "#d64545"),
    "sentence-transformers__all-MiniLM-L6-v2":        ("all-MiniLM-L6",         "#2e9e6b"),
    "sentence-transformers__all-mpnet-base-v2":       ("all-mpnet-base",        "#7b4fa8"),
    "FremyCompany__BioLORD-2023-C":                   ("BioLORD-2023-C",        "#17a2b8"),
    "kamalkraj__BioSimCSE-BioLinkBERT-BASE":          ("BioSimCSE-BioLinkBERT", "#8b6914"),
}
SHORT = {k: v[0] for k, v in SENT_MODELS.items()}

# The configuration the downstream analyses currently use.
CURRENT = ("kamalkraj__BioSimCSE-BioLinkBERT-BASE", 2, 0.9)

# C and D share a log range so the gap between a model's two curves is readable
# as the share of clusters carried by a long tail of small ones.
COUNT_RANGE = [1.9, 4.05]
COUNT_TICKS = [100, 1000, 10000]
COUNT_TICKTEXT = ["100", "1,000", "10,000"]

FOOTNOTE = (f"{len(SENT_MODELS)} sentence-embedding models × 5 cosine thresholds × "
            f"{N_FIELDS} fields, at min_community_size = {MIN_SIZE}; source_key excluded.")

internal = pd.read_csv(f"{EVAL}/grid_internal.csv")
diversity = pd.read_csv(f"{EVAL}/grid_diversity.csv")

idx = ["model", "min_size", "threshold"]
# a field with no surviving cluster contributes 0, not a missing row
totals = (diversity.groupby(idx)[["n_clusters", "eff_n"]].sum()
                   .rename(columns={"n_clusters": "total_clusters", "eff_n": "total_eff"}))
cfg = (internal.groupby(idx)[["silhouette_cosine", "davies_bouldin"]].mean()
               .join(totals).reset_index())
cfg = cfg[(cfg.min_size == MIN_SIZE) & (cfg.model.isin(SHORT))]
missing = set(SHORT) - set(cfg.model.unique())
if missing:
    raise SystemExit(f"models absent from the grid: {sorted(missing)}")

# letter, column, panel title, y-axis title, log?, standalone file stem
PANELS = [
    ("A", "silhouette_cosine", "Silhouette (cosine) — higher is tighter",
     "silhouette (mean over fields)", False, "A_silhouette"),
    ("B", "davies_bouldin", "Davies–Bouldin — lower is tighter",
     "Davies–Bouldin (mean over fields)", False, "B_davies_bouldin"),
    ("C", "total_clusters", "Total number of clusters",
     "clusters (sum over fields)", True, "C_total_clusters"),
    ("D", "total_eff", "Effective number of clusters (2<sup>H</sup>)",
     "effective clusters 2<sup>H</sup> (sum over fields)", True, "D_effective_clusters"),
]

cur = cfg[(cfg.model == CURRENT[0]) & (cfg.threshold == CURRENT[2])].iloc[0]


def add_lines(fig, ycol, show_legend, row=None, col=None):
    """Draw the model curves for one quantity onto fig."""
    at = dict(row=row, col=col) if row else {}
    for n, (model, (label, colour)) in enumerate(SENT_MODELS.items()):
        sub = cfg[cfg.model == model].sort_values("threshold")
        fig.add_trace(go.Scatter(
            x=sub.threshold, y=sub[ycol], mode="lines+markers",
            line=dict(color=colour, width=2), marker=dict(size=6),
            name=label, legendgroup=label, showlegend=show_legend,
            legendgrouptitle_text="Model" if n == 0 else None,
            hovertemplate=f"{label}<br>t=%{{x}}<br>%{{y:,.3g}}<extra></extra>",
        ), **at)


def style_axes(fig, ytitle, logy, row=None, col=None):
    at = dict(row=row, col=col) if row else {}
    fig.update_xaxes(title_text="cosine threshold t", tickvals=[0.5, 0.6, 0.7, 0.8, 0.9],
                     showgrid=True, gridcolor="#e8edf2", zeroline=False,
                     linecolor="#c9d3dc", tickfont=dict(size=10), **at)
    fig.update_yaxes(title_text=ytitle, type="log" if logy else "linear",
                     range=COUNT_RANGE if logy else None,
                     # decades only; plotly's minor log labels read as 2/5/2/5
                     tickvals=COUNT_TICKS if logy else None,
                     ticktext=COUNT_TICKTEXT if logy else None,
                     showgrid=True, gridcolor="#e8edf2", zeroline=False,
                     linecolor="#c9d3dc", tickfont=dict(size=10), **at)


def production_marker(fig, ycol, logy, xref="x", yref="y", ax=-38, ay=30):
    """Annotate the configuration the downstream analyses use.

    Annotations on a log axis take the log10 of the value, not the value.
    """
    y = math.log10(cur[ycol]) if logy else cur[ycol]
    fig.add_annotation(
        x=CURRENT[2], y=y, xref=xref, yref=yref, text="production",
        showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor=INK,
        ax=ax, ay=ay, xanchor="right", font=dict(size=9, color=INK))


def save(fig, stem):
    """SVG for the manuscript, PNG at 2x for the supplementary include."""
    for ext, kw in (("svg", {}), ("png", dict(scale=2))):
        path = os.path.join(FIGURES, f"embedding_grid_{stem}.{ext}")
        fig.write_image(path, **kw)
        print(f"saved {path}")


# ── combined sheet ────────────────────────────────────────────────────────────
fig = make_subplots(
    rows=2, cols=2,
    subplot_titles=[f"<b>{letter}</b>  {title}" for letter, _, title, _, _, _ in PANELS],
    horizontal_spacing=0.10, vertical_spacing=0.14,
)

for n, (_, ycol, _, ytitle, logy, _) in enumerate(PANELS):
    row, col = n // 2 + 1, n % 2 + 1
    add_lines(fig, ycol, show_legend=(n == 0), row=row, col=col)
    style_axes(fig, ytitle, logy, row=row, col=col)
    axis = "" if n == 0 else str(n + 1)
    production_marker(fig, ycol, logy, xref=f"x{axis}", yref=f"y{axis}")

for ann in fig.layout.annotations[:4]:
    ann.update(font=dict(size=12.5, family="Arial", color=INK), xanchor="center")

fig.add_annotation(
    x=0, y=-0.10, xref="paper", yref="paper", xanchor="left", showarrow=False,
    text=FOOTNOTE + " C and D are log-scaled and share their range, so the vertical "
         "gap between them is the share of clusters carried by a long tail of small ones.",
    font=dict(size=9.5, family="Arial", color=MUTED))

fig.update_layout(
    title=dict(text="Clustering grid search: response to the similarity threshold",
               font=dict(size=15, family="Arial", color=INK), x=0.5, xanchor="center"),
    paper_bgcolor="white", plot_bgcolor=SURFACE,
    font=dict(family="Arial", size=11, color=INK),
    width=1180, height=820,
    margin=dict(l=75, r=40, t=90, b=95),
    legend=dict(orientation="v", x=1.005, y=1.0, font=dict(size=9.5),
                bgcolor="rgba(255,255,255,0.85)", bordercolor="#dde4ea", borderwidth=1,
                tracegroupgap=2),
)
save(fig, "summary")

# ── one sheet per panel ───────────────────────────────────────────────────────
for _, ycol, title, ytitle, logy, stem in PANELS:
    one = go.Figure()
    add_lines(one, ycol, show_legend=True)
    style_axes(one, ytitle, logy)
    production_marker(one, ycol, logy, ax=-45, ay=34)

    one.add_annotation(
        x=0, y=-0.155, xref="paper", yref="paper", xanchor="left", showarrow=False,
        text=FOOTNOTE, font=dict(size=9.5, family="Arial", color=MUTED))

    one.update_layout(
        title=dict(text=title, font=dict(size=14, family="Arial", color=INK),
                   x=0.5, xanchor="center"),
        paper_bgcolor="white", plot_bgcolor=SURFACE,
        font=dict(family="Arial", size=11, color=INK),
        width=760, height=520,
        margin=dict(l=80, r=40, t=60, b=85),
        legend=dict(orientation="v", x=1.005, y=1.0, font=dict(size=9.5),
                    bgcolor="rgba(255,255,255,0.85)", bordercolor="#dde4ea",
                    borderwidth=1, tracegroupgap=2),
    )
    save(one, stem)

print(f"\n{'model':<24}{'t':>5}{'silh':>8}{'DB':>8}{'clusters':>10}{'eff 2^H':>10}")
for _, r in cfg.sort_values(["model", "threshold"]).iterrows():
    print(f"{SHORT[r.model]:<24}{r.threshold:>5}{r.silhouette_cosine:>8.3f}"
          f"{r.davies_bouldin:>8.3f}{r.total_clusters:>10,.0f}{r.total_eff:>10,.0f}")
