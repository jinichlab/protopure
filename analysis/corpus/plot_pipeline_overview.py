"""
Generates pipeline_overview.svg

Grouped bar chart showing for each of the 6 groups:
  • Total papers scanned
  • Papers with proteins extracted (positive)
  • Number of proteins extracted
Groups split into Proteomes (blue) and Protein families (orange).
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, CORPUS_METADATA, FIGURES, need
import json, gzip, os
from collections import defaultdict
import plotly.graph_objects as go

# ── Data sources ───────────────────────────────────────────────────────────────
META_PATH = need(CORPUS_METADATA, "Per-paper corpus metadata (title, date, journal, collections).")
PROT_PATH = need(RECORDS, "Extracted purification records (one entry per paper).")

import gzip as _gzip
with (_gzip.open(META_PATH, "rt") if str(META_PATH).endswith(".gz") else open(META_PATH)) as f:
    meta = json.load(f)
with gzip.open(PROT_PATH, "rt") as f:
    prot = json.load(f)

# ── Group definitions ──────────────────────────────────────────────────────────
GROUPS = [
    ("escherichia_coli",    "E. coli",           "proteome"),
    ("mtuberculosis",       "M. tuberculosis",    "proteome"),
    ("thermus_thermophilus","T. thermophilus",    "proteome"),
    ("sgtpb",               "SgtPB",              "family"),
    ("sdrs",                "SDRs",               "family"),
    ("hsp_70",              "HSP-70",             "family"),
]

# ── Compute counts ─────────────────────────────────────────────────────────────
scanned  = defaultdict(int)
positive = defaultdict(int)
proteins = defaultdict(int)

for entry in meta.values():
    for g in entry.get("groups", []):
        if any(g == gk for gk, _, _ in GROUPS):
            scanned[g] += 1

for entry in prot.values():
    n = len(entry.get("proteins") or [])
    for g in entry.get("groups", []):
        if any(g == gk for gk, _, _ in GROUPS):
            positive[g] += 1
            proteins[g] += n

# ── Colour scheme ──────────────────────────────────────────────────────────────
# Proteomes → blues, Families → oranges
GROUP_COLORS = {
    "escherichia_coli":     "#1a3a5c",
    "mtuberculosis":        "#1a73e8",
    "thermus_thermophilus": "#7ab3f0",
    "sgtpb":                "#c0392b",
    "sdrs":                 "#e8711a",
    "hsp_70":               "#f4a55a",
}

SCANNED_ALPHA  = "rgba(180,180,180,0.45)"   # light grey for scanned bars
BAR_GAP        = 0.22

labels   = [lbl for _, lbl, _ in GROUPS]
gkeys    = [gk  for gk, _, _ in GROUPS]
types    = [t   for _, _, t  in GROUPS]
colors   = [GROUP_COLORS[gk] for gk in gkeys]

n_scanned  = [scanned[g]  for g in gkeys]
n_positive = [positive[g] for g in gkeys]
n_proteins = [proteins[g] for g in gkeys]

# ── Build figure ───────────────────────────────────────────────────────────────
fig = go.Figure()

# Background bands
fig.add_vrect(x0=-0.5, x1=2.5,
              fillcolor="rgba(26,115,232,0.05)",
              layer="below", line_width=0)
fig.add_vrect(x0=2.5, x1=5.5,
              fillcolor="rgba(232,113,26,0.05)",
              layer="below", line_width=0)

# Divider
fig.add_shape(type="line",
              x0=2.5, x1=2.5, y0=0, y1=1,
              xref="x", yref="paper",
              line=dict(color="#adb5bd", width=1.5, dash="dot"))

# ── Three bar traces ───────────────────────────────────────────────────────────
# 1. Papers scanned — light grey
fig.add_trace(go.Bar(
    name="Papers scanned",
    x=labels,
    y=n_scanned,
    marker=dict(color="#ced4da", line=dict(color="#adb5bd", width=1.0)),
    offsetgroup=0,
    hovertemplate="<b>%{x}</b><br>Papers scanned: <b>%{y:,}</b><extra></extra>",
))

# 2. Positive papers — group color
fig.add_trace(go.Bar(
    name="Papers with proteins",
    x=labels,
    y=n_positive,
    marker=dict(color=colors, line=dict(color="white", width=0.8)),
    offsetgroup=1,
    hovertemplate="<b>%{x}</b><br>Papers with proteins: <b>%{y:,}</b><extra></extra>",
))

# 3. Proteins extracted — group color, semi-transparent
fig.add_trace(go.Bar(
    name="Proteins extracted",
    x=labels,
    y=n_proteins,
    marker=dict(
        color=colors,
        opacity=0.55,
        pattern_shape="/",
        pattern_fgcolor="white",
        pattern_size=5,
        line=dict(color="white", width=0.8),
    ),
    offsetgroup=2,
    hovertemplate="<b>%{x}</b><br>Proteins extracted: <b>%{y:,}</b><extra></extra>",
))

# ── Annotations: counts above bars ────────────────────────────────────────────
annotations = []
for i, lbl in enumerate(labels):
    for j, (vals, y_offset) in enumerate([
        (n_scanned,  0),
        (n_positive, 0),
        (n_proteins, 0),
    ]):
        v = vals[i]
        annotations.append(dict(
            x=lbl,
            y=v,
            text=f"{v:,}",
            showarrow=False,
            font=dict(size=8, family="Arial", color="#555"),
            xanchor="center",
            yanchor="bottom",
            yshift=3,
            xshift=-24 + j * 24,   # offset per bar group slot
        ))

# Group type labels
annotations += [
    dict(x=1, y=1.07, xref="x", yref="paper",
         text="<b>Proteomes</b>",
         showarrow=False, font=dict(size=11, color="#1a3a5c", family="Arial"),
         xanchor="center"),
    dict(x=4, y=1.07, xref="x", yref="paper",
         text="<b>Protein families</b>",
         showarrow=False, font=dict(size=11, color="#e8711a", family="Arial"),
         xanchor="center"),
]

fig.update_layout(
    title=dict(
        text="Pipeline overview — papers scanned, positive, and proteins extracted",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    barmode="group",
    bargroupgap=0.08,
    bargap=BAR_GAP,
    xaxis=dict(
        tickfont=dict(size=11, family="Arial"),
        showgrid=False,
    ),
    yaxis=dict(
        title="Count",
        showgrid=True,
        gridcolor="#eaecef",
        tickfont=dict(size=10),
    ),
    legend=dict(
        orientation="h",
        x=0.5, y=-0.18,
        xanchor="center",
        font=dict(size=10, family="Arial"),
        bgcolor="rgba(255,255,255,0.9)",
        bordercolor="#dee2e6",
        borderwidth=1,
    ),
    annotations=annotations,
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=980, height=500,
    margin=dict(l=70, r=40, t=80, b=90),
)

OUT = FIGURES
fig.write_image(os.path.join(OUT, "pipeline_overview.svg"))
print("Saved pipeline_overview.svg")
print(f"\n{'Group':<22} {'Scanned':>9} {'Positive':>10} {'Proteins':>10} {'Hit rate':>10}")
print("-" * 65)
for gk, lbl, t in GROUPS:
    hit = positive[gk] / scanned[gk] * 100 if scanned[gk] else 0
    print(f"{lbl:<22} {scanned[gk]:>9,} {positive[gk]:>10,} {proteins[gk]:>10,} {hit:>9.1f}%")
