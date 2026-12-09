"""
Generates two publication figures:
  1. diversity_sankey.png   — source organism → expression host system
  2. diversity_collapse.png — per-kingdom host breakdown (stacked bars)
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, FIGURES, need
import json, gzip, os
from collections import Counter, defaultdict
import plotly.graph_objects as go

# ── Load data ──────────────────────────────────────────────────────────────────
JSON_PATH = need(RECORDS, "Extracted purification records (one entry per paper).")
with gzip.open(JSON_PATH, "rt") as f:
    raw = json.load(f)

pairs = []
for pmid, entry in raw.items():
    for p in (entry.get("proteins") or []):
        org  = (p.get("organism_source")  or "").strip()
        host = (p.get("expression_strain") or "").strip()
        if org and host:
            pairs.append((org, host))

# ── Normalisation helpers ──────────────────────────────────────────────────────
def norm_org(s):
    sl = s.lower()
    if "tuberculosis" in sl:                                  return "M. tuberculosis"
    if "smegmatis"    in sl:                                  return "M. smegmatis"
    if "mycobacter"   in sl:                                  return "Other Mycobacterium"
    if "escherichia"  in sl or "e. coli" in sl:              return "E. coli"
    if "homo sapiens" in sl or "human"   in sl:              return "H. sapiens"
    if "mus musculus" in sl:                                  return "M. musculus"
    if "rattus"       in sl:                                  return "R. norvegicus"
    if "thermus"      in sl:                                  return "T. thermophilus"
    if "saccharomyces"in sl:                                  return "S. cerevisiae"
    if "bacillus"     in sl:                                  return "B. subtilis"
    if "arabidopsis"  in sl:                                  return "A. thaliana"
    return None   # drop low-frequency organisms

def norm_host(s):
    sl = s.lower()
    if "bl21"    in sl:                                       return "BL21(DE3)"
    if "rosetta" in sl:                                       return "Rosetta"
    if "c41"     in sl or "c43" in sl:                       return "C41/C43"
    if "coli"    in sl or "dh5" in sl or "jm109" in sl or \
       "origami" in sl or "tuner" in sl:                     return "Other E. coli"
    if "hek"     in sl or "cho" in sl or "293" in sl:        return "Human cells"
    if "sf9"     in sl or "sf21" in sl or "spodoptera" in sl: return "Insect cells"
    if "pichia"  in sl or "saccharomyces" in sl or \
       "yeast"   in sl:                                       return "Yeast"
    return "Other"

def kingdom(s):
    sl = s.lower()
    if any(x in sl for x in ["mycobacter","coli","bacillus","thermus","salmonella",
                               "staphylo","streptomyces","pseudomonas","brucella",
                               "clostridium","listeria","haemophilus","legionella"]):
        return "Bacteria"
    if any(x in sl for x in ["homo sapiens","mus musculus","rattus","bos taurus",
                               "drosophila","caenorhabditis","danio","xenopus",
                               "gallus","spodoptera"]):
        return "Metazoa"
    if any(x in sl for x in ["saccharomyces","candida","aspergillus","pichia"]):
        return "Fungi"
    if any(x in sl for x in ["arabidopsis","oryza","zea mays","nicotiana","glycine"]):
        return "Plants"
    if any(x in sl for x in ["plasmodium","trypanosoma","leishmania","toxoplasma"]):
        return "Protists"
    return None

# ── Build normalised pair lists ────────────────────────────────────────────────
norm_pairs = [(norm_org(o), norm_host(h)) for o, h in pairs]
norm_pairs = [(o, h) for o, h in norm_pairs if o is not None]

# ── Colours ───────────────────────────────────────────────────────────────────
HOST_COLORS = {
    "BL21(DE3)":      "#1a73e8",
    "Rosetta":        "#4db8ff",
    "C41/C43":        "#80ccff",
    "Other E. coli":  "#b3e0ff",
    "Human cells":    "#e8711a",
    "Insect cells":   "#f4a55a",
    "Yeast":          "#1aa85c",
    "Other":          "#adb5bd",
}

ORG_COLORS = {
    "E. coli":             "#1a3a5c",
    "M. tuberculosis":     "#c0392b",
    "H. sapiens":          "#e8711a",
    "M. musculus":         "#f4a55a",
    "R. norvegicus":       "#f9c98a",
    "S. cerevisiae":       "#1aa85c",
    "T. thermophilus":     "#8e1ae8",
    "B. subtilis":         "#2ecc71",
    "A. thaliana":         "#27ae60",
    "M. smegmatis":        "#e74c3c",
    "Other Mycobacterium": "#c0392b",
}

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 1 — SANKEY
# ══════════════════════════════════════════════════════════════════════════════
pair_counts  = Counter(norm_pairs)
org_totals   = Counter(o for o, _ in norm_pairs)
host_totals  = Counter(h for _, h in norm_pairs)

top_orgs  = [k for k, _ in org_totals.most_common(10)]
host_order = ["BL21(DE3)", "Rosetta", "C41/C43", "Other E. coli",
              "Human cells", "Insect cells", "Yeast", "Other"]

# Node labels with counts
org_labels  = [f"{o}  ({org_totals[o]:,})"  for o in top_orgs]
host_labels = [f"{h}  ({host_totals[h]:,})" for h in host_order]
nodes       = org_labels + host_labels
node_idx    = {n: i for i, n in enumerate(top_orgs + host_order)}  # keyed by bare name
node_colors = [ORG_COLORS.get(n, "#6c757d") for n in top_orgs] + \
              [HOST_COLORS[h] for h in host_order]

def hex_to_rgba(h, a=0.4):
    h = h.lstrip("#")
    r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
    return f"rgba({r},{g},{b},{a})"

sources, targets, values, link_colors, link_labels = [], [], [], [], []
total_pairs = sum(pair_counts.values())
for org in top_orgs:
    for host in host_order:
        v = pair_counts.get((org, host), 0)
        if v == 0:
            continue
        sources.append(node_idx[org])
        targets.append(node_idx[host])
        values.append(v)
        link_colors.append(hex_to_rgba(HOST_COLORS[host]))
        pct = v / org_totals[org] * 100
        link_labels.append(f"{v:,}  ({pct:.0f}%)")

sankey_fig = go.Figure(go.Sankey(
    arrangement="snap",
    node=dict(
        pad=18, thickness=22,
        label=nodes,
        color=node_colors,
        line=dict(color="white", width=0.5),
    ),
    link=dict(
        source=sources, target=targets, value=values,
        color=link_colors,
        label=link_labels,
        hovertemplate="%{source.label} → %{target.label}<br>"
                      "%{label}<extra></extra>",
    ),
))
sankey_fig.update_layout(
    title=dict(
        text="Source organism → Expression host system",
        font=dict(size=15, family="Arial"),
        x=0.5,
    ),
    font=dict(size=11, family="Arial"),
    paper_bgcolor="white",
    width=900, height=600,
    margin=dict(l=20, r=20, t=60, b=20),
)

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 2 — expression host breakdown by source kingdom (100% stacked)
# ══════════════════════════════════════════════════════════════════════════════
kg_pairs = [(kingdom(o), norm_host(h)) for o, h in pairs if kingdom(o)]
kg_counts = defaultdict(Counter)
for kg, h in kg_pairs:
    kg_counts[kg][h] += 1

kg_order  = ["Bacteria", "Metazoa", "Fungi", "Plants", "Protists"]
kg_totals = {kg: sum(kg_counts[kg].values()) for kg in kg_order}

ECOLI_HOSTS = ["BL21(DE3)", "Rosetta", "C41/C43", "Other E. coli"]

# In-segment label ink: white only on the dark fills, dark ink on the light ones.
LABEL_INK = {
    "BL21(DE3)":     "white",
    "Rosetta":       "#0d3b66",
    "C41/C43":       "#0d3b66",
    "Other E. coli": "#0d3b66",
    "Human cells":   "white",
    "Insect cells":  "#5c3a12",
    "Yeast":         "white",
    "Other":         "#343a40",
}

# Kingdoms top-to-bottom; y is categorical so the list is reversed for plotting.
kg_plot   = kg_order[::-1]
kg_labels = [f"{kg}<br><span style='font-size:10px;color:#6c757d'>"
             f"n = {kg_totals[kg]:,}</span>" for kg in kg_plot]

fig2 = go.Figure()

# Segments are drawn in host_order so the E. coli blues stay adjacent.
for host in host_order:
    fracs = [kg_counts[kg].get(host, 0) / kg_totals[kg] * 100 for kg in kg_plot]
    ns    = [kg_counts[kg].get(host, 0) for kg in kg_plot]
    # Label only segments wide enough to hold the text; the rest read off hover.
    fig2.add_trace(go.Bar(
        name=host,
        y=kg_labels,
        x=fracs,
        orientation="h",
        marker_color=HOST_COLORS[host],
        marker_line=dict(color="white", width=2),
        customdata=ns,
        text=[f"{f:.1f}%" if f >= 7 else "" for f in fracs],
        textposition="inside",
        insidetextanchor="middle",
        constraintext="inside",
        textfont=dict(size=11, family="Arial", color=LABEL_INK[host]),
        hovertemplate="%{y} → " + host +
                      "<br>%{x:.1f}% (%{customdata:,} proteins)<extra></extra>",
    ))

# Right-hand column: share of each kingdom expressed in any E. coli host.
fig2.add_annotation(
    x=107.5, y=1.045, xref="x", yref="paper",
    text="<b>Total in<br>E. coli</b>", showarrow=False,
    font=dict(size=11, family="Arial", color="#1a3a5c"),
    align="center", yanchor="bottom",
)
for kg, label in zip(kg_plot, kg_labels):
    ec = sum(kg_counts[kg].get(h, 0) for h in ECOLI_HOSTS) / kg_totals[kg] * 100
    fig2.add_annotation(
        x=107.5, y=label, xref="x", yref="y",
        text=f"<b>{ec:.1f}%</b>", showarrow=False,
        font=dict(size=13, family="Arial", color="#1a3a5c"),
        align="center",
    )

fig2.update_layout(
    barmode="stack",
    title=dict(
        text="Expression host breakdown by source kingdom",
        font=dict(size=15, family="Arial", color="#1a3a5c"), x=0.5,
    ),
    xaxis=dict(
        title="Percentage of proteins (%)",
        range=[0, 115],
        tickvals=[0, 25, 50, 75, 100],
        tickfont=dict(size=11),
        showgrid=False,
    ),
    yaxis=dict(
        tickfont=dict(size=12, family="Arial"),
        showgrid=False,
    ),
    legend=dict(
        title="Expression host",
        orientation="h",
        x=0.0, y=-0.20,
        font=dict(size=11),
        bgcolor="rgba(255,255,255,0.85)",
        bordercolor="#dee2e6",
        borderwidth=1,
        traceorder="normal",
    ),
    paper_bgcolor="white",
    plot_bgcolor="white",
    font=dict(family="Arial", size=12),
    width=1000, height=470,
    margin=dict(l=110, r=30, t=70, b=110),
    bargap=0.30,
)

# ── Save ──────────────────────────────────────────────────────────────────────
OUT = FIGURES
sankey_fig.write_image(os.path.join(OUT, "diversity_sankey.svg"))
fig2.write_image(      os.path.join(OUT, "diversity_collapse.svg"))
fig2.write_image(      os.path.join(OUT, "diversity_collapse.png"), scale=2)
print("Saved diversity_sankey.svg and diversity_collapse.svg")
print(f"Sankey: {len(top_orgs)} source organisms × {len(host_order)} host systems")
for kg in kg_order:
    ec = sum(kg_counts[kg].get(h, 0) for h in ECOLI_HOSTS)
    print(f"  {kg:<9} n={kg_totals[kg]:>5,}  E. coli {ec/kg_totals[kg]*100:5.1f}%  "
          f"BL21(DE3) {kg_counts[kg].get('BL21(DE3)',0)/kg_totals[kg]*100:5.1f}%")
