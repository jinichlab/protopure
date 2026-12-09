"""
Generates two figures for data completeness:
  1. completeness_histogram.svg  — distribution of # fields filled per protein
  2. completeness_per_field.svg  — for each field, % present vs % missing
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, FIGURES, need
import gzip, json, os
from collections import Counter
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── Load ───────────────────────────────────────────────────────────────────────
JSON_PATH = need(RECORDS, "Extracted purification records (one entry per paper).")
with gzip.open(JSON_PATH, "rt") as f:
    raw = json.load(f)

DATA_FIELDS = [
    "enzyme_name",
    "organism_source",
    "expression_strain",
    "strain",
    "plasmid",
    "medium_name",
    "inducer",
    "induction_temperature",
    "lysis_buffer",
    "elution_buffer",
    "desalting_process",
    "molecular_weight",
]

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

# Categorise fields for colour coding
META_FIELDS    = {"enzyme_name", "organism_source", "molecular_weight"}
ID_FIELDS      = {"strain"}
PROTOCOL_FIELDS = set(DATA_FIELDS) - META_FIELDS - ID_FIELDS

# ── Tally completeness ─────────────────────────────────────────────────────────
field_present = {f: 0 for f in DATA_FIELDS}
fields_per_protein = []
total_proteins = 0

EMPTY = {"", "not mentioned", "none", "n/a"}

for pmid, entry in raw.items():
    for p in (entry.get("proteins") or []):
        total_proteins += 1
        n = 0
        for f in DATA_FIELDS:
            v = (p.get(f) or "").strip().lower()
            if v not in EMPTY:
                field_present[f] += 1
                n += 1
        fields_per_protein.append(n)

print(f"Total proteins: {total_proteins:,}")
for f in DATA_FIELDS:
    pct = field_present[f] / total_proteins * 100
    print(f"  {FIELD_LABELS[f]:<25}  {field_present[f]:>6,}  ({pct:.1f}%)")

dist = Counter(fields_per_protein)

OUT = FIGURES

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 1 — Histogram: # fields filled per protein
# ══════════════════════════════════════════════════════════════════════════════
x_vals   = list(range(0, 13))
y_counts = [dist.get(x, 0) for x in x_vals]
y_pct    = [c / total_proteins * 100 for c in y_counts]

# Colour bars from light (0 fields) to dark blue (12 fields)
palette = [
    "#dee2e6", "#c8d6e5", "#b3c8d9", "#9db9cc", "#88aabf",
    "#729bb2", "#5c8ba5", "#4a7a96", "#3a6a87", "#2a5a78",
    "#1a4a69", "#1a73e8", "#1a3a5c",
]

fig1 = go.Figure()
fig1.add_trace(go.Bar(
    x=x_vals,
    y=y_counts,
    marker_color=palette,
    marker_line=dict(color="white", width=1.2),
    text=[f"{p:.1f}%" for p in y_pct],
    textposition="outside",
    textfont=dict(size=9, family="Arial"),
    hovertemplate="Fields filled: %{x}<br>Proteins: %{y:,}<br>%{text}<extra></extra>",
))

# Median line
import statistics
median_val = statistics.median(fields_per_protein)
fig1.add_vline(
    x=median_val,
    line=dict(color="#e8711a", width=2, dash="dash"),
    annotation_text=f"  median = {median_val:.1f}",
    annotation_font=dict(size=10, color="#e8711a", family="Arial"),
    annotation_position="top right",
)

fig1.update_layout(
    title=dict(
        text=f"How many protocol fields are filled per protein  (n = {total_proteins:,})",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    xaxis=dict(
        title="Number of fields filled (out of 12)",
        tickvals=x_vals,
        tickfont=dict(size=11, family="Arial"),
        showgrid=False,
    ),
    yaxis=dict(
        title="Number of proteins",
        showgrid=True, gridcolor="#eaecef",
        tickfont=dict(size=10),
    ),
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=800, height=460,
    margin=dict(l=60, r=40, t=70, b=60),
    bargap=0.10,
)
fig1.write_image(os.path.join(OUT, "completeness_histogram.svg"))
print("\nSaved completeness_histogram.svg")

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 2 — Per-field: present vs missing (stacked bar, sorted by % present)
# ══════════════════════════════════════════════════════════════════════════════
# Sort fields by % present descending
order = sorted(DATA_FIELDS, key=lambda f: field_present[f], reverse=True)

pct_present = [field_present[f] / total_proteins * 100 for f in order]
pct_missing = [100 - p for p in pct_present]
labels      = [FIELD_LABELS[f] for f in order]

# Colour present bar by field type
def field_color(f):
    if f in META_FIELDS:    return "#4a6a8c"
    if f in ID_FIELDS:      return "#7090ac"
    return "#1a73e8"

colors_present = [field_color(f) for f in order]

fig2 = go.Figure()

fig2.add_trace(go.Bar(
    name="Present",
    y=labels,
    x=pct_present,
    orientation="h",
    marker_color=colors_present,
    marker_line=dict(color="white", width=0.8),
    text=[f"{p:.1f}%" for p in pct_present],
    textposition="inside",
    insidetextanchor="start",
    textfont=dict(size=10, color="white", family="Arial"),
    hovertemplate="%{y}<br>Present: %{x:.1f}%<extra></extra>",
))

fig2.add_trace(go.Bar(
    name="Missing / not mentioned",
    y=labels,
    x=pct_missing,
    orientation="h",
    marker_color="#dee2e6",
    marker_line=dict(color="white", width=0.8),
    text=[f"{p:.1f}%" if p > 3 else "" for p in pct_missing],
    textposition="inside",
    insidetextanchor="end",
    textfont=dict(size=9, color="#6c757d", family="Arial"),
    hovertemplate="%{y}<br>Missing: %{x:.1f}%<extra></extra>",
))

# Reference lines at 25 / 50 / 75 %
for xv in [25, 50, 75]:
    fig2.add_vline(x=xv, line=dict(color="#adb5bd", width=1, dash="dot"))

fig2.update_layout(
    barmode="stack",
    title=dict(
        text="Data completeness by field  (% of proteins with field reported)",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    xaxis=dict(
        title="Percentage of proteins (%)",
        range=[0, 105],
        tickfont=dict(size=10),
        showgrid=False,
    ),
    yaxis=dict(
        tickfont=dict(size=11, family="Arial"),
        autorange="reversed",
    ),
    legend=dict(
        orientation="h", x=0.5, y=-0.13, xanchor="center",
        font=dict(size=10),
        bgcolor="rgba(255,255,255,0)",
    ),
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=820, height=520,
    margin=dict(l=145, r=30, t=70, b=80),
    bargap=0.18,
)
fig2.write_image(os.path.join(OUT, "completeness_per_field.svg"))
print("Saved completeness_per_field.svg")

print(f"\nMedian fields filled per protein: {median_val:.1f}")
print(f"Proteins with all 12 fields:  {dist.get(12, 0):,} ({dist.get(12,0)/total_proteins*100:.1f}%)")
print(f"Proteins with ≥8 fields:      {sum(v for k,v in dist.items() if k>=8):,} ({sum(v for k,v in dist.items() if k>=8)/total_proteins*100:.1f}%)")
