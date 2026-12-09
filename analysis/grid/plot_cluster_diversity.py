"""
Generates cluster_diversity.svg

Two-panel horizontal bar chart, same house style as plot_dominant_clusters.py:
  • left panel  — number of distinct clusters per field
  • right panel — Shannon entropy (bits) of the cluster-size distribution,
                  labelled with the effective number of clusters (2^H)

Entropy and cluster count are different scales, so they get their own panel
rather than a shared axis. Fields are ranked most standardised (low entropy)
at the top. Entries whose cluster is a "not mentioned" placeholder are dropped,
so both metrics describe the protocols that were actually reported.
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import CLUSTERS, FIGURES, need
import math
import os
from collections import Counter

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

CSV = need(CLUSTERS, "The clustering reported in the paper (one row per field value).")
df = pd.read_csv(CSV)

FIELD_LABELS = {
    "enzyme_name":           "Protein name",
    "organism_source":       "Organism source",
    "expression_strain":     "Expression host",
    "strain":                "Strain (detail)",
    "plasmid":               "Plasmid",
    "medium_name":           "Growth medium",
    "inducer":               "Inducer",
    "induction_temperature": "Induction temp.",
    "lysis_buffer":          "Lysis buffer",
    "elution_buffer":        "Elution buffer",
    "desalting_process":     "Desalting",
    "molecular_weight":      "Molecular weight",
}

NM_PATTERN = "not mention|not specified|not reported|^none$"


def H_bits(counts):
    total = sum(counts.values())
    return -sum((n / total) * math.log2(n / total) for n in counts.values() if n > 0)


# ── Per-field cluster count + entropy ─────────────────────────────────────────
rows = []
for f, label in FIELD_LABELS.items():
    sub = df[df["field"] == f]
    if sub.empty:
        continue
    clustered = sub[sub["cluster_id"] != -1]
    clustered = clustered[
        ~clustered["cluster_label_short"].str.lower().str.contains(NM_PATTERN, na=False, regex=True)
    ]
    if len(clustered) == 0:
        continue
    sizes = Counter(clustered["cluster_id"])
    H = H_bits(sizes)
    rows.append({
        "label":      label,
        "n":          len(clustered),
        "n_clusters": len(sizes),
        "H":          H,
        "eff_n":      2 ** H,
    })

# Most standardised (lowest entropy) at the top
rows.sort(key=lambda r: r["H"])
labels = [r["label"] for r in rows]

print(f"{'field':<20}{'n':>8}{'clusters':>10}{'H (bits)':>10}{'Eff N':>9}")
for r in rows:
    print(f"{r['label']:<20}{r['n']:>8,}{r['n_clusters']:>10,}{r['H']:>10.2f}{r['eff_n']:>9.1f}")

# ── Figure ────────────────────────────────────────────────────────────────────
COUNT_COLOR   = "#1a3a5c"
ENTROPY_COLOR = "#1a73e8"

fig = make_subplots(
    rows=1, cols=2,
    shared_yaxes=True,
    column_widths=[0.46, 0.54],
    horizontal_spacing=0.045,
    subplot_titles=[
        "Number of distinct clusters",
        "Shannon entropy of cluster sizes",
    ],
)

fig.add_trace(go.Bar(
    y=labels,
    x=[r["n_clusters"] for r in rows],
    orientation="h",
    marker_color=COUNT_COLOR,
    marker_line=dict(color="white", width=1.2),
    text=[f"{r['n_clusters']:,}" for r in rows],
    textposition="outside",
    textfont=dict(size=10, family="Arial", color="#1a3a5c"),
    cliponaxis=False,
    customdata=[(r["n"],) for r in rows],
    hovertemplate="<b>%{y}</b><br>Clusters: %{x:,}<br>"
                  "Entries: %{customdata[0]:,}<extra></extra>",
    showlegend=False,
), row=1, col=1)

fig.add_trace(go.Bar(
    y=labels,
    x=[r["H"] for r in rows],
    orientation="h",
    marker_color=ENTROPY_COLOR,
    marker_line=dict(color="white", width=1.2),
    text=[f"{r['H']:.2f}  <span style='color:#6c757d'>(Eff N = {r['eff_n']:,.0f})</span>"
          for r in rows],
    textposition="outside",
    textfont=dict(size=10, family="Arial", color="#1a3a5c"),
    cliponaxis=False,
    hovertemplate="<b>%{y}</b><br>H = %{x:.2f} bits<extra></extra>",
    showlegend=False,
), row=1, col=2)

max_clusters = max(r["n_clusters"] for r in rows)
max_H        = max(r["H"] for r in rows)

fig.update_xaxes(
    title_text="Distinct clusters",
    range=[0, max_clusters * 1.18],
    showgrid=True, gridcolor="#eaecef",
    tickfont=dict(size=10),
    row=1, col=1,
)
fig.update_xaxes(
    title_text="Shannon entropy (bits, log₂)",
    range=[0, max_H * 1.42],
    showgrid=True, gridcolor="#eaecef",
    tickfont=dict(size=10),
    row=1, col=2,
)
fig.update_yaxes(
    autorange="reversed",
    tickfont=dict(size=11, family="Arial"),
    showgrid=False,
)

fig.add_annotation(
    x=0.0, y=-0.155, xref="paper", yref="paper", xanchor="left",
    text="Ranked most standardised (top) to most heterogeneous (bottom). "
         "Entries not reporting the field are excluded; "
         "Eff N = 2<sup>H</sup> is the diversity-adjusted cluster count.",
    showarrow=False,
    font=dict(size=9.5, family="Arial", color="#6c757d"),
)

fig.update_layout(
    title=dict(
        text="Cluster diversity per field  (BioSimCSE t=0.9, min=2)",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=1050, height=530,
    margin=dict(l=130, r=40, t=75, b=85),
    bargap=0.25,
)
fig.update_annotations(font_size=12, selector=dict(text="Number of distinct clusters"))
fig.update_annotations(font_size=12, selector=dict(text="Shannon entropy of cluster sizes"))

OUT = FIGURES
fig.write_image(os.path.join(OUT, "cluster_diversity.svg"))
fig.write_image(os.path.join(OUT, "cluster_diversity.png"), scale=2)
print("\nSaved cluster_diversity.svg")
