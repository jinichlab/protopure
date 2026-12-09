"""
Generates dominant_clusters.svg

Stacked horizontal bar chart showing the top 3 clusters per field:
  • each segment   — one cluster (ranked by size)
  • segment length — dominance % of all field entries
  • label inside   — cluster name (if segment wide enough)
  • right label    — top-3 combined coverage
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import CLUSTERS, FIGURES, need
import pandas as pd, os
import plotly.graph_objects as go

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

FIELDS = [f for f in FIELD_LABELS if f in df["field"].unique()]
N_TOP  = 3   # number of clusters to show per field

# ── Collect top-N clusters per field ─────────────────────────────────────────
field_data = []
for f in FIELDS:
    sub      = df[df["field"] == f]
    total    = len(sub)
    clustered = sub[sub["cluster_id"] != -1]
    if len(clustered) == 0:
        continue
    top = (clustered.groupby("cluster_label_short")
           .size().sort_values(ascending=False).head(N_TOP))
    clusters = []
    for name, count in top.items():
        clusters.append({
            "name":      name,
            "count":     int(count),
            "dom":       count / total * 100,
            "is_nm":     "not mention" in name.lower(),
        })
    field_data.append({
        "field":    f,
        "label":    FIELD_LABELS[f],
        "total":    total,
        "clusters": clusters,
        "top1_dom": clusters[0]["dom"],
    })

# Sort by rank-1 dominance descending
field_data.sort(key=lambda r: r["top1_dom"], reverse=True)
field_labels = [r["label"] for r in field_data]

# ── Colour scheme ─────────────────────────────────────────────────────────────
# Rank colours for non-NM clusters
RANK_COLORS  = ["#1a3a5c", "#1a73e8", "#7ab3f0"]
NM_COLOR     = "#adb5bd"

def seg_color(cluster, rank):
    return NM_COLOR if cluster["is_nm"] else RANK_COLORS[rank]

def trunc(s, n=28):
    return s if len(s) <= n else s[:n - 1] + "…"

# ── Build one Bar trace per rank slot ────────────────────────────────────────
fig = go.Figure()

for rank in range(N_TOP):
    xs, ys, colors, customdata = [], [], [], []
    for r in field_data:
        if rank < len(r["clusters"]):
            c = r["clusters"][rank]
            xs.append(c["dom"])
            ys.append(r["label"])
            colors.append(seg_color(c, rank))
            customdata.append((c["name"], c["count"], r["total"], c["dom"]))
        else:
            xs.append(0)
            ys.append(r["label"])
            colors.append("rgba(0,0,0,0)")
            customdata.append(("—", 0, r["total"], 0.0))

    fig.add_trace(go.Bar(
        name=f"Rank {rank + 1}",
        orientation="h",
        x=xs,
        y=ys,
        marker_color=colors,
        marker_line=dict(color="white", width=1.2),
        customdata=customdata,
        hovertemplate=(
            "<b>%{y}</b> — rank %{meta}<br>"
            "Cluster: %{customdata[0]}<br>"
            "n = %{customdata[1]:,} / %{customdata[2]:,} total<br>"
            "Dominance: %{customdata[3]:.1f}%"
            "<extra></extra>"
        ),
        meta=rank + 1,
        showlegend=False,
    ))

# ── Annotations: labels inside segments + combined total on right ─────────────
MIN_SEG_FOR_LABEL = 4.5   # % width below which we skip the inside label

annotations = []
for r in field_data:
    # Running x offset for segment midpoints
    x_start = 0.0
    for rank, c in enumerate(r["clusters"]):
        seg = c["dom"]
        mid = x_start + seg / 2
        if seg >= MIN_SEG_FOR_LABEL:
            txt_color = "white" if not c["is_nm"] else "#444"
            annotations.append(dict(
                x=mid, y=r["label"],
                text=f"<i>{trunc(c['name'])}</i>",
                showarrow=False,
                font=dict(size=8.5, color=txt_color, family="Arial"),
                xref="x", yref="y",
                xanchor="center", yanchor="middle",
            ))
        x_start += seg

    # Combined coverage label on the right
    top3_dom   = sum(c["dom"] for c in r["clusters"])
    top3_count = sum(c["count"] for c in r["clusters"])
    annotations.append(dict(
        x=x_start + 0.6, y=r["label"],
        text=f"n={top3_count:,}  ({top3_dom:.1f}%)",
        showarrow=False,
        font=dict(size=9, color="#444", family="Arial"),
        xref="x", yref="y",
        xanchor="left", yanchor="middle",
    ))

# Legend
legend_items = [
    (RANK_COLORS[0], "#1 cluster"),
    (RANK_COLORS[1], "#2 cluster"),
    (RANK_COLORS[2], "#3 cluster"),
    (NM_COLOR,       '"Not mentioned"'),
]
for i, (color, lbl) in enumerate(legend_items):
    annotations.append(dict(
        x=0.0 + i * 0.26, y=-0.10,
        text=f"<span style='color:{color}'>■</span> {lbl}",
        showarrow=False,
        font=dict(size=10, family="Arial"),
        xref="paper", yref="paper",
        xanchor="left",
    ))

fig.update_layout(
    barmode="stack",
    title=dict(
        text=f"Top {N_TOP} clusters per field  (BioSimCSE t=0.9, min=2)",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    xaxis=dict(
        title="Dominance — % of all field entries",
        range=[0, 75],
        ticksuffix="%",
        showgrid=True, gridcolor="#eaecef",
        tickfont=dict(size=10),
    ),
    yaxis=dict(
        tickfont=dict(size=11, family="Arial"),
        autorange="reversed",
        showgrid=False,
    ),
    annotations=annotations,
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=1050, height=530,
    margin=dict(l=130, r=230, t=65, b=70),
    bargap=0.25,
)

OUT = FIGURES
fig.write_image(os.path.join(OUT, "dominant_clusters.svg"))
print("Saved dominant_clusters.svg")

print(f"\n{'Field':<20} {'#1 cluster':<40} {'#2 cluster':<40} {'#3 cluster':<35}")
print("-" * 140)
for r in field_data:
    cols = []
    for c in r["clusters"]:
        cols.append(f"{c['name'][:35]} ({c['dom']:.1f}%)")
    while len(cols) < 3:
        cols.append("—")
    print(f"{r['label']:<20} {cols[0]:<40} {cols[1]:<40} {cols[2]}")
