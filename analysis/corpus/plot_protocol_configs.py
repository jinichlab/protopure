"""
Two figures for the most common protocol configurations:
  1. protocol_configs_parcats.html  — interactive parallel-categories (alluvial) diagram
  2. protocol_configs_matrix.svg    — static publication figure (ranked config matrix)
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import RECORDS, CLUSTERS, FIGURES, need
import pandas as pd, re, os, math
from collections import Counter
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── Re-build wide table ────────────────────────────────────────────────────────
import gzip, json

with gzip.open(need(RECORDS, "Extracted purification records (one entry per paper)."), "rt") as f:
    raw_json = json.load(f)
pmid_to_year = {}
for pmid, entry in raw_json.items():
    pmid_to_year[int(pmid)] = entry.get("year")

df = pd.read_csv(need(CLUSTERS, "The clustering reported in the paper (one row per field value)."))

def cat_host(s):
    sl = s.lower()
    if "noise" in sl: return None
    if "bl21" in sl:  return "BL21(DE3)"
    if "rosetta" in sl: return "Rosetta"
    if "c41" in sl or "c43" in sl: return "C41/C43"
    if "hek" in sl or "cho" in sl or "293" in sl: return "Human/CHO"
    if "sf9" in sl or "sf21" in sl: return "Insect (Sf9)"
    if "yeast" in sl or "pichia" in sl or "saccharo" in sl: return "Yeast"
    return "Other E. coli"

def cat_inducer(s):
    sl = s.lower()
    if "noise" in sl: return None
    if "not mentioned" in sl: return "Not reported"
    if "iptg" in sl:  return "IPTG"
    if "arabinose" in sl: return "Arabinose"
    return "Other"

def cat_medium(s):
    sl = s.lower()
    if "noise" in sl: return None
    if re.search(r"\blb\b|luria.bertani|luria broth", sl): return "LB"
    if "terrific" in sl: return "TB"
    if "2xyt" in sl or "2x yt" in sl: return "2xYT"
    if "auto" in sl and "induct" in sl: return "Auto-ind."
    if "minimal" in sl or "m9" in sl: return "Minimal"
    return "Other"

def cat_plasmid(s):
    sl = s.lower()
    if "noise" in sl: return None
    if re.search(r"\bpet", sl): return "pET"
    if "pgex" in sl: return "pGEX"
    if "pqe" in sl:  return "pQE"
    if "pmal" in sl: return "pMAL"
    return "Other"

def cat_lysis(s):
    sl = s.lower()
    if "noise" in sl: return None
    if "not mentioned" in sl: return "N.M."
    if re.search(r"\btris\b", sl): return "Tris"
    if "pbs" in sl:   return "PBS"
    if "hepes" in sl: return "HEPES"
    if re.search(r"\bphosphate\b", sl): return "Phosphate"
    return "Other"

def cat_elution(s):
    sl = s.lower()
    if "noise" in sl: return None
    if "not mentioned" in sl: return "N.M."
    if "imidazole" in sl:    return "Imidazole"
    if "glutathione" in sl:  return "Glutathione"
    if "maltose" in sl:      return "Maltose"
    return "Other"

cat_fns = {
    "expression_strain": cat_host,
    "inducer":           cat_inducer,
    "medium_name":       cat_medium,
    "plasmid":           cat_plasmid,
    "lysis_buffer":      cat_lysis,
    "elution_buffer":    cat_elution,
}
FIELD_LABELS = {
    "expression_strain": "Expression\nhost",
    "inducer":           "Inducer",
    "medium_name":       "Growth\nmedium",
    "plasmid":           "Plasmid",
    "lysis_buffer":      "Lysis\nbuffer",
    "elution_buffer":    "Elution\nbuffer",
}
protocol_fields = list(cat_fns.keys())

sub = df[df["field"].isin(protocol_fields)].copy()
sub["category"] = sub.apply(lambda r: cat_fns[r["field"]](r["cluster_label_short"]), axis=1)
sub_clean = sub[sub["category"].notna()]
wide = sub_clean.pivot_table(
    index=["key", "protein_index"], columns="field",
    values="category", aggfunc="first"
).reset_index()

# ── Colour palette per category value ─────────────────────────────────────────
CAT_COLORS = {
    # hosts
    "BL21(DE3)":     "#1a73e8",
    "Rosetta":       "#4db8ff",
    "C41/C43":       "#80ccff",
    "Other E. coli": "#b3e0ff",
    "Human/CHO":     "#e8711a",
    "Insect (Sf9)":  "#f4a55a",
    "Yeast":         "#1aa85c",
    # inducers
    "IPTG":          "#1a3a5c",
    "Not reported":  "#adb5bd",
    "Arabinose":     "#f4a55a",
    "Other":         "#6c757d",
    # media
    "LB":            "#1a3a5c",
    "TB":            "#4a6a8c",
    "2xYT":          "#7090ac",
    "Auto-ind.":     "#9eb0c0",
    "Minimal":       "#c0d0dc",
    # plasmids
    "pET":           "#1a3a5c",
    "pGEX":          "#1aa85c",
    "pQE":           "#4db8ff",
    "pMAL":          "#f4a55a",
    # lysis
    "Tris":          "#1a3a5c",
    "PBS":           "#4a6a8c",
    "HEPES":         "#7090ac",
    "Phosphate":     "#9eb0c0",
    "N.M.":          "#dee2e6",
    # elution
    "Imidazole":     "#1a3a5c",
    "Glutathione":   "#1aa85c",
    "Maltose":       "#f4a55a",
}
DEFAULT_COLOR = "#adb5bd"

OUT = FIGURES

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 1 — Parallel Categories (interactive HTML)
# ══════════════════════════════════════════════════════════════════════════════
w4 = wide.dropna(subset=protocol_fields[:4])   # need at least first 4 fields
# Color lines by expression host
host_vals = w4["expression_strain"].tolist()
host_color_list = [CAT_COLORS.get(h, DEFAULT_COLOR) for h in host_vals]

dims = []
for field in protocol_fields:
    if field not in w4.columns:
        continue
    col_data = w4[field].fillna("N/A").tolist()
    # order categories by frequency
    cnt = Counter(col_data)
    cat_order = [c for c, _ in cnt.most_common() if c != "N/A"] + ["N/A"]
    dims.append(go.parcats.Dimension(
        values=col_data,
        label=FIELD_LABELS[field].replace("\n", " "),
        categoryorder="array",
        categoryarray=cat_order,
    ))

parcats_fig = go.Figure(go.Parcats(
    dimensions=dims,
    line=dict(
        color=host_color_list,
        colorscale=[[0, "#1a73e8"], [1, "#1a73e8"]],
        shape="hspline",
    ),
    labelfont=dict(size=13, family="Arial"),
    tickfont=dict(size=10, family="Arial"),
    arrangement="freeform",
    hoverinfo="count+probability",
))
parcats_fig.update_layout(
    title=dict(
        text="Protocol configuration flows (BioSimCSE t=0.9, min=2)",
        font=dict(size=14, family="Arial"), x=0.5,
    ),
    paper_bgcolor="white",
    font=dict(family="Arial", size=11),
    width=1050, height=560,
    margin=dict(l=80, r=80, t=60, b=40),
)
parcats_fig.write_html(os.path.join(OUT, "protocol_configs_parcats.html"))
print("Saved protocol_configs_parcats.html")

# ══════════════════════════════════════════════════════════════════════════════
# FIGURE 2 — Configuration matrix (static, publication)
# ══════════════════════════════════════════════════════════════════════════════
# Left panel ranks the configurations by count; right panel shows one coloured,
# directly-labelled cell per field so every protocol column is legible. The two
# panels are separate subplots — the previous single-axis version drew the cells
# beyond the x-range, so only the first column was visible.
N_TOP = 15


def ink_for(hex_color):
    """Black or white label text, whichever contrasts with the fill."""
    r, g, b = (int(hex_color[k:k + 2], 16) / 255 for k in (1, 3, 5))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#1a1a1a" if lum > 0.55 else "white"


def build_matrix(fields, out_name, title, width):
    w = wide.dropna(subset=fields)
    combos = Counter(tuple(r) for r in w[fields].itertuples(index=False))
    total = sum(combos.values())
    top = combos.most_common(N_TOP)

    rows = [{"rank": i + 1, "count": c, "pct": c / total * 100,
             **dict(zip(fields, combo))}
            for i, (combo, c) in enumerate(top)]

    y_pos = [N_TOP - 1 - i for i in range(len(rows))]

    fig = make_subplots(
        rows=1, cols=2,
        column_widths=[0.34, 0.66],
        shared_yaxes=True,
        horizontal_spacing=0.02,
    )

    fig.add_trace(go.Bar(
        x=[r["count"] for r in rows],
        y=y_pos,
        orientation="h",
        marker_color=[CAT_COLORS.get(r[fields[0]], DEFAULT_COLOR) for r in rows],
        marker_line=dict(color="white", width=0.6),
        text=[f"{r['count']:,} ({r['pct']:.1f}%)" for r in rows],
        textposition="outside",
        textfont=dict(size=9, color="#1a3a5c"),
        cliponaxis=False,
        hovertemplate="n = %{x:,}<extra></extra>",
        showlegend=False,
    ), row=1, col=1)

    # Invisible trace to give the matrix panel its coordinate system.
    fig.add_trace(go.Scatter(
        x=[0], y=[0], mode="markers", marker=dict(opacity=0),
        hoverinfo="skip", showlegend=False,
    ), row=1, col=2)

    pad = 0.06
    for j, field in enumerate(fields):
        for r, yc in zip(rows, y_pos):
            cat = r[field]
            color = CAT_COLORS.get(cat, DEFAULT_COLOR)
            fig.add_shape(
                type="rect",
                x0=j + pad, x1=j + 1 - pad,
                y0=yc - 0.36, y1=yc + 0.36,
                fillcolor=color, line=dict(color="white", width=1.5),
                xref="x2", yref="y2", layer="below",
            )
            fig.add_annotation(
                x=j + 0.5, y=yc,
                text=f"<b>{cat}</b>",
                showarrow=False,
                font=dict(size=8.5, family="Arial", color=ink_for(color)),
                xref="x2", yref="y2",
            )
        fig.add_annotation(
            x=j + 0.5, y=N_TOP - 0.35,
            text=f"<b>{FIELD_LABELS[field].replace(chr(10), '<br>')}</b>",
            showarrow=False,
            font=dict(size=9.5, family="Arial", color="#1a3a5c"),
            xref="x2", yref="y2", xanchor="center", yanchor="bottom",
        )

    fig.update_xaxes(
        title_text="Proteins", tickfont=dict(size=9),
        showgrid=True, gridcolor="#eaecef",
        range=[0, max(r["count"] for r in rows) * 1.30],
        row=1, col=1,
    )
    fig.update_xaxes(
        range=[0, len(fields)], showgrid=False, zeroline=False,
        showticklabels=False, row=1, col=2,
    )
    fig.update_yaxes(
        tickvals=y_pos, ticktext=[f"#{r['rank']}" for r in rows],
        tickfont=dict(size=9.5), range=[-0.75, N_TOP + 0.15],
        showgrid=False, zeroline=False, row=1, col=1,
    )
    fig.update_yaxes(range=[-0.75, N_TOP + 0.15], showgrid=False,
                     zeroline=False, showticklabels=False, row=1, col=2)

    fig.add_annotation(
        x=0.0, y=-0.185, xref="paper", yref="paper", xanchor="left",
        text=f"n = {total:,} proteins reporting all {len(fields)} fields; "
             f"{len(combos):,} distinct configurations. "
             f"Top {N_TOP} shown, covering "
             f"{sum(r['count'] for r in rows) / total * 100:.1f}%.",
        showarrow=False,
        font=dict(size=9.5, family="Arial", color="#6c757d"),
    )

    fig.update_layout(
        title=dict(text=title, font=dict(size=13, family="Arial",
                                         color="#1a3a5c"), x=0.5),
        paper_bgcolor="white",
        plot_bgcolor="#f9fafc",
        font=dict(family="Arial", size=10),
        width=width, height=580,
        margin=dict(l=52, r=20, t=70, b=92),
        bargap=0.28,
    )
    fig.write_image(os.path.join(OUT, out_name + ".svg"))
    fig.write_image(os.path.join(OUT, out_name + ".png"), scale=2)

    print(f"\n{out_name}: n={total:,}  configs={len(combos):,}")
    for r in rows[:5]:
        print(f"  #{r['rank']:<3}{r['count']:>5,} ({r['pct']:4.1f}%)  "
              + " | ".join(str(r[f]) for f in fields))
    return rows


expr_fields = ["expression_strain", "inducer", "medium_name", "plasmid"]
full_fields = expr_fields + ["lysis_buffer", "elution_buffer"]

build_matrix(expr_fields, "protocol_configs_matrix",
             "Most common expression configurations (BioSimCSE t=0.9, min=2)", 1050)
build_matrix(full_fields, "protocol_configs_matrix_full",
             "Most common expression and purification configurations "
             "(BioSimCSE t=0.9, min=2)", 1280)
