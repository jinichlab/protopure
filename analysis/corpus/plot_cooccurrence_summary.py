"""
Generates cooccurrence_summary.svg — the readable replacement for the full
29 x 29 conditional-probability heatmap.

  Panel A — field-level coupling: Cramer's V for each of the 15 field pairs.
            Answers "are protocol parameters chosen independently?" directly.
  Panel B — the category pairs behind it: baseline prevalence P(Y) versus the
            conditional P(Y | X), so the enrichment is the visible quantity
            rather than the raw percentage.

The full matrix stays as a supplementary figure (plot_cooccurrence.py --lift).
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, FIGURES, need
import gzip
import itertools
import json
import math
import os
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

JSON_PATH = need(RECORDS, "Extracted purification records (one entry per paper).")
with gzip.open(JSON_PATH, "rt") as f:
    raw = json.load(f)

FIELDS = ["expression_strain", "inducer", "medium_name",
          "plasmid", "lysis_buffer", "elution_buffer"]

FIELD_LABELS = {
    "expression_strain": "Expression host",
    "inducer":           "Inducer",
    "medium_name":       "Growth medium",
    "plasmid":           "Plasmid",
    "lysis_buffer":      "Lysis buffer",
    "elution_buffer":    "Elution buffer",
}

EMPTY = {"", "none", "n/a"}


def grp(field, s):
    """Same category mapping as plot_cooccurrence.py, kept in sync by hand."""
    sl = s.lower()
    if field == "expression_strain":
        if "bl21" in sl:                                     return "BL21(DE3)"
        if "rosetta" in sl:                                  return "Rosetta"
        if "c41" in sl or "c43" in sl:                       return "C41/C43"
        if "hek" in sl or "cho" in sl or "293" in sl:        return "Human/CHO"
        if "sf9" in sl or "sf21" in sl:                      return "Insect (Sf9)"
        if "yeast" in sl or "pichia" in sl:                  return "Yeast"
        return "Other host"
    if field == "inducer":
        if "not mentioned" in sl: return "Not reported"
        if "iptg" in sl:          return "IPTG"
        if "arabinose" in sl:     return "Arabinose"
        return "Other inducer"
    if field == "medium_name":
        if re.search(r"\blb\b|luria.bertani|luria broth", sl): return "LB"
        if "terrific" in sl:                                 return "TB"
        if "2xyt" in sl or "2x yt" in sl:                     return "2xYT"
        if "minimal" in sl or "m9" in sl:                     return "Minimal"
        return "Other medium"
    if field == "plasmid":
        if re.search(r"\bpet", sl):                          return "pET"
        if "pgex" in sl:                                     return "pGEX"
        if "pqe" in sl:                                      return "pQE"
        if "pmal" in sl:                                     return "pMAL"
        return "Other plasmid"
    if field == "lysis_buffer":
        if "not mentioned" in sl:                            return None
        if re.search(r"\btris\b", sl):                       return "Tris"
        if "pbs" in sl:                                      return "PBS"
        if "hepes" in sl:                                    return "HEPES"
        if re.search(r"\bphosphate\b", sl):                  return "Phosphate"
        return "Other lysis"
    if field == "elution_buffer":
        if "not mentioned" in sl:                            return None
        if "imidazole" in sl:                                return "Imidazole"
        if "glutathione" in sl:                              return "Glutathione"
        if "maltose" in sl:                                  return "Maltose"
        return "Other elution"
    return None


records = []
for entry in raw.values():
    for p in (entry.get("proteins") or []):
        d = {}
        for f in FIELDS:
            v = (p.get(f) or "").strip()
            if v.lower() in EMPTY:
                continue
            g = grp(f, v)
            if g:
                d[f] = g
        if d:
            records.append(d)
df = pd.DataFrame(records)
print(f"proteins with at least one categorised field: {len(df):,}")


# ── Panel A data — Cramer's V ─────────────────────────────────────────────────
def cramers_v(a, b):
    sub = df[[a, b]].dropna()
    ct = pd.crosstab(sub[a], sub[b])
    if min(ct.shape) < 2:
        return None, 0
    n = ct.values.sum()
    exp = np.outer(ct.values.sum(axis=1), ct.values.sum(axis=0)) / n
    chi2 = ((ct.values - exp) ** 2 / exp).sum()
    return math.sqrt(chi2 / (n * (min(ct.shape) - 1))), n


V = {}
for a, b in itertools.combinations(FIELDS, 2):
    v, n = cramers_v(a, b)
    V[(a, b)] = V[(b, a)] = (v, n)
    print(f"  V({FIELD_LABELS[a]}, {FIELD_LABELS[b]}) = {v:.3f}  n={n:,}")

# Lower triangle only; the measure is symmetric so the mirror adds nothing.
z, txt, hov = [], [], []
for i, fr in enumerate(FIELDS):
    zr, tr, hr = [], [], []
    for j, fc in enumerate(FIELDS):
        if j >= i:
            zr.append(None); tr.append(""); hr.append("")
        else:
            v, n = V[(fr, fc)]
            zr.append(v); tr.append(f"{v:.2f}")
            hr.append(f"{FIELD_LABELS[fr]} × {FIELD_LABELS[fc]}"
                      f"<br>Cramér's V = {v:.3f}<br>n = {n:,}")
    z.append(zr); txt.append(tr); hov.append(hr)

# ── Panel B data — baseline vs conditional ───────────────────────────────────
PAIRS = [
    ("plasmid", "pGEX",        "elution_buffer",    "Glutathione"),
    ("medium_name", "TB",      "inducer",           "IPTG"),
    ("plasmid", "pQE",         "elution_buffer",    "Imidazole"),
    ("plasmid", "pET",         "expression_strain", "BL21(DE3)"),
    ("medium_name", "LB",      "inducer",           "IPTG"),
    ("plasmid", "pET",         "elution_buffer",    "Imidazole"),
    ("expression_strain", "BL21(DE3)", "inducer",   "IPTG"),
    ("elution_buffer", "Imidazole",   "lysis_buffer", "Tris"),
    ("expression_strain", "BL21(DE3)", "lysis_buffer", "Tris"),
]

pair_rows = []
for fa, ca, fb, cb in PAIRS:
    sub = df[[fa, fb]].dropna()
    base = (sub[fb] == cb).mean() * 100
    g = sub[sub[fa] == ca]
    cond = (g[fb] == cb).mean() * 100
    pair_rows.append({
        "label": f"{ca} → {cb}",
        "base": base, "cond": cond, "lift": cond / base, "n": len(g),
    })
pair_rows.sort(key=lambda r: r["lift"])
print("\nbaseline vs conditional:")
for r in pair_rows:
    print(f"  {r['label']:<28} {r['cond']:5.1f}% vs {r['base']:5.1f}%  "
          f"{r['lift']:5.2f}x  n={r['n']:,}")

# ── Figure ────────────────────────────────────────────────────────────────────
INK      = "#1a3a5c"
ACCENT   = "#1a73e8"
BASELINE = "#adb5bd"

fig = make_subplots(
    rows=1, cols=2,
    column_widths=[0.40, 0.60],
    horizontal_spacing=0.135,
    subplot_titles=[
        "<b>A</b>  Coupling between protocol fields",
        "<b>B</b>  Enrichment of specific category pairs",
    ],
)

fig.add_trace(go.Heatmap(
    z=z,
    x=[FIELD_LABELS[f] for f in FIELDS],
    y=[FIELD_LABELS[f] for f in FIELDS],
    text=txt, texttemplate="%{text}",
    textfont=dict(size=11, family="Arial"),
    customdata=hov, hovertemplate="%{customdata}<extra></extra>",
    colorscale=[[0.0, "#eef4fb"], [0.25, "#b3d1f0"],
                [0.55, "#4a90d9"], [1.0, "#12365c"]],
    zmin=0, zmax=0.65,
    xgap=3, ygap=3,
    showscale=False,   # every cell carries its value; the bar only crowds panel B
), row=1, col=1)

y_lab = [r["label"] for r in pair_rows]

for r in pair_rows:
    fig.add_shape(
        type="line", x0=r["base"], x1=r["cond"], y0=r["label"], y1=r["label"],
        line=dict(color="#c8d4e0", width=2.5),
        xref="x2", yref="y2", layer="below",
    )

fig.add_trace(go.Scatter(
    x=[r["base"] for r in pair_rows], y=y_lab,
    mode="markers", name="Baseline  P(Y)",
    marker=dict(size=10, color="white", line=dict(color=BASELINE, width=2.5)),
    hovertemplate="Baseline: %{x:.1f}%<extra></extra>",
), row=1, col=2)

fig.add_trace(go.Scatter(
    x=[r["cond"] for r in pair_rows], y=y_lab,
    mode="markers", name="Conditional  P(Y | X)",
    marker=dict(size=11, color=ACCENT, line=dict(color="white", width=1.5)),
    customdata=[(r["lift"], r["n"]) for r in pair_rows],
    hovertemplate="P(Y|X) = %{x:.1f}%<br>%{customdata[0]:.2f}× baseline"
                  "<br>n = %{customdata[1]:,}<extra></extra>",
), row=1, col=2)

for r in pair_rows:
    fig.add_annotation(
        x=max(r["cond"], r["base"]) + 2.5, y=r["label"],
        text=f"<b>{r['lift']:.2f}×</b>",
        showarrow=False, xanchor="left",
        font=dict(size=10, family="Arial",
                  color=INK if r["lift"] >= 1.15 else "#8b98a5"),
        xref="x2", yref="y2",
    )

fig.update_xaxes(tickfont=dict(size=10.5, family="Arial"),
                 tickangle=-25, showgrid=False, row=1, col=1)
fig.update_yaxes(tickfont=dict(size=10.5, family="Arial"),
                 autorange="reversed", showgrid=False, row=1, col=1)

fig.update_xaxes(title_text="% of proteins", range=[0, 108],
                 ticksuffix="%", tickfont=dict(size=10),
                 showgrid=True, gridcolor="#eaecef", row=1, col=2)
fig.update_yaxes(tickfont=dict(size=10, family="Arial"),
                 showgrid=False, row=1, col=2)

fig.add_annotation(
    x=0.0, y=-0.255, xref="paper", yref="paper", xanchor="left",
    text="<b>A</b> Cramér's V over the categorised protocol fields; darker cells "
         "mark parameters that are not chosen independently.<br>"
         "<b>B</b> How often category Y occurs overall versus given category X; "
         "the multiplier is the enrichment over baseline.",
    showarrow=False, align="left",
    font=dict(size=9.5, family="Arial", color="#6c757d"),
)

fig.update_layout(
    title=dict(text="Protocol parameters are chosen jointly, not independently",
               font=dict(size=14, family="Arial", color=INK), x=0.5),
    legend=dict(orientation="h", x=0.50, y=-0.155, font=dict(size=10),
                bgcolor="rgba(255,255,255,0)"),
    paper_bgcolor="white",
    plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=11),
    width=1180, height=540,
    margin=dict(l=110, r=25, t=75, b=135),
)

OUT = FIGURES
fig.write_image(os.path.join(OUT, "cooccurrence_summary.svg"))
fig.write_image(os.path.join(OUT, "cooccurrence_summary.png"), scale=2)
print("\nSaved cooccurrence_summary.svg")
