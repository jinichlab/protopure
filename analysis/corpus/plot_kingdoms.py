"""
Generates kingdoms.svg

Horizontal bar chart showing the number of proteins per biological kingdom
in the full dataset, using the same kingdom() mapping as plot_diversity_collapse.py.
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, FIGURES, need
import json, gzip, os
from collections import Counter
import plotly.graph_objects as go

# ── Load ───────────────────────────────────────────────────────────────────────
JSON_PATH = need(RECORDS, "Extracted purification records (one entry per paper).")
with gzip.open(JSON_PATH, "rt") as f:
    raw = json.load(f)

# ── Kingdom mapping (same as plot_diversity_collapse.py) ──────────────────────
def kingdom(s):
    sl = s.lower()
    if any(x in sl for x in ["mycobacter", "coli", "bacillus", "thermus", "salmonella",
                               "staphylo", "streptomyces", "pseudomonas", "brucella",
                               "clostridium", "listeria", "haemophilus", "legionella"]):
        return "Bacteria"
    if any(x in sl for x in ["homo sapiens", "mus musculus", "rattus", "bos taurus",
                               "drosophila", "caenorhabditis", "danio", "xenopus",
                               "gallus", "spodoptera"]):
        return "Metazoa"
    if any(x in sl for x in ["saccharomyces", "candida", "aspergillus", "pichia"]):
        return "Fungi"
    if any(x in sl for x in ["arabidopsis", "oryza", "zea mays", "nicotiana", "glycine"]):
        return "Plants"
    if any(x in sl for x in ["plasmodium", "trypanosoma", "leishmania", "toxoplasma"]):
        return "Protists"
    return "Other"

# ── Count ─────────────────────────────────────────────────────────────────────
kg_counts   = Counter()
kg_species  = {}
for entry in raw.values():
    for p in (entry.get("proteins") or []):
        org = (p.get("organism_source") or "").strip()
        if org:
            kg = kingdom(org)
            kg_counts[kg] += 1
            kg_species.setdefault(kg, set()).add(org.lower())

total = sum(kg_counts.values())

KG_ORDER = ["Bacteria", "Metazoa", "Fungi", "Plants", "Protists", "Other"]
KG_COLORS = {
    "Bacteria": "#1a3a5c",
    "Metazoa":  "#e8711a",
    "Fungi":    "#1aa85c",
    "Plants":   "#27ae60",
    "Protists": "#8e1ae8",
    "Other":    "#adb5bd",
}

labels  = KG_ORDER[::-1]   # reversed for horizontal bar (top → bottom)
counts  = [kg_counts.get(k, 0) for k in labels]
pcts    = [kg_counts.get(k, 0) / total * 100 for k in labels]
colors  = [KG_COLORS[k] for k in labels]
n_sp    = [len(kg_species.get(k, set())) for k in labels]

# ── Figure ────────────────────────────────────────────────────────────────────
fig = go.Figure()

fig.add_trace(go.Bar(
    orientation="h",
    x=counts,
    y=labels,
    marker=dict(color=colors, line=dict(color="white", width=0.8)),
    customdata=list(zip(pcts, n_sp)),
    hovertemplate=(
        "<b>%{y}</b><br>"
        "Proteins: <b>%{x:,}</b>  (%{customdata[0]:.1f}%)<br>"
        "Unique species strings: %{customdata[1]}"
        "<extra></extra>"
    ),
    showlegend=False,
))

# Count + % label to the right of each bar
annotations = []
for i, (lbl, cnt, pct) in enumerate(zip(labels, counts, pcts)):
    annotations.append(dict(
        x=cnt,
        y=lbl,
        text=f"  {cnt:,}  <span style='color:#888'>({pct:.1f}%)</span>",
        showarrow=False,
        font=dict(size=10, family="Arial"),
        xanchor="left",
        yanchor="middle",
        xref="x", yref="y",
    ))

fig.update_layout(
    title=dict(
        text="Proteins by source organism kingdom",
        font=dict(size=14, family="Arial"),
        x=0.5,
    ),
    xaxis=dict(
        title="Number of proteins",
        showgrid=True,
        gridcolor="#eaecef",
        tickfont=dict(size=10),
        range=[0, max(counts) * 1.22],
    ),
    yaxis=dict(
        tickfont=dict(size=12, family="Arial"),
        showgrid=False,
    ),
    annotations=annotations,
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=720, height=380,
    margin=dict(l=90, r=120, t=65, b=60),
)

OUT = FIGURES
fig.write_image(os.path.join(OUT, "kingdoms.svg"))
print("Saved kingdoms.svg")
print(f"\n{'Kingdom':<12} {'Proteins':>9} {'%':>7} {'Unique species':>16}")
print("-" * 48)
for k in KG_ORDER:
    n  = kg_counts.get(k, 0)
    sp = len(kg_species.get(k, set()))
    print(f"{k:<12} {n:>9,} {n/total*100:>6.1f}% {sp:>16}")
print(f"{'TOTAL':<12} {total:>9,}")
