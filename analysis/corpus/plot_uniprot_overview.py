"""
Generates uniprot_overview.svg / .png

Everything the Swiss-Prot mapping contributes to the corpus, in one figure.
Sources: protein_uniprot_localization.csv (mapping produced by
map_uniprot_localization.py) joined to uniprot_cache/uniprot_annotations.tsv.gz
(keywords, cofactor, family, length/mass, EC, lineage).

All panels are record-weighted: one purification record = one count, so a
protein purified in ten papers counts ten times.

  A  Mapping coverage: how many records reach a Swiss-Prot entry, and how.
  B  Cellular localization (confident assignments).
  C  Enzyme class from the EC number.
  D  Functional / structural keywords, curation artefacts removed.
  E  Cofactors.
  F  Chain length, soluble vs membrane-associated.
"""

# --- shared input/output paths ---------------------------------------------
# Inputs come from the published dataset record; see analysis/_paths.py.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import LOCALIZATION_CSV, UNIPROT_CACHE, FIGURES, need
import os, re
from collections import Counter
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HERE = os.path.dirname(os.path.abspath(__file__))
MAP  = need(LOCALIZATION_CSV,
            "Swiss-Prot mapping table. Produced by "
            "protopure/uniprot/map_uniprot_localization.py.")
ANN  = need(os.path.join(UNIPROT_CACHE, "uniprot_annotations.tsv.gz"),
            "Per-accession UniProt annotations. Produced by "
            "protopure/uniprot/fetch_uniprot_annotations.py.")
OUT  = FIGURES

NAVY, ORANGE, GREEN, PURPLE, RED, GREY = (
    "#1a3a5c", "#e8711a", "#1aa85c", "#8e1ae8", "#c0392b", "#adb5bd")

m   = pd.read_csv(MAP)
ann = pd.read_csv(ANN, sep="\t", dtype=str)
d   = m.merge(ann, left_on="uniprot_accession", right_on="Entry", how="left")

N_ALL  = len(d)
mapped = d[d.uniprot_accession.notna()]
N_MAP  = len(mapped)
conf   = mapped[mapped.localization.notna() & mapped.localization_confident.fillna(False)]
N_CONF = len(conf)

# ── B: localization ───────────────────────────────────────────────────────────
loc = Counter(conf.localization)
B_top = [k for k, _ in loc.most_common(9)]
B_items = [(k, loc[k]) for k in B_top]
rest = sum(v for k, v in loc.items() if k not in B_top)
if rest:
    B_items.append(("All other classes", rest))
B_items = B_items[::-1]
B_lab, B_cnt = [t[0] for t in B_items], [t[1] for t in B_items]
LOC_COL = {"Cytoplasm / cytosol": NAVY, "Cell membrane": ORANGE,
           "Cell inner membrane": "#f0964e", "Cell outer membrane": "#f7bc8a",
           "Secreted": GREEN, "Periplasm": "#7fd1ae", "Endoplasmic reticulum": PURPLE,
           "Nucleus": "#b06ae8", "Mitochondrion": RED, "Golgi": "#d98cc8"}
B_col = [LOC_COL.get(l, GREY) for l in B_lab]

# ── C: EC class ───────────────────────────────────────────────────────────────
EC_NAME = {"1": "1  Oxidoreductases", "2": "2  Transferases", "3": "3  Hydrolases",
           "4": "4  Lyases", "5": "5  Isomerases", "6": "6  Ligases",
           "7": "7  Translocases"}
ec = Counter()
n_ec_records = 0
for s in d["EC number"].dropna():
    tops = {e.strip()[0] for e in s.split(";") if e.strip() and e.strip()[0] in EC_NAME}
    if tops:
        n_ec_records += 1
    for t in tops:
        ec[t] += 1
C_keys = sorted(EC_NAME, reverse=True)
C_lab  = [EC_NAME[k] for k in C_keys]
C_cnt  = [ec.get(k, 0) for k in C_keys]
EC_COL = {"1": "#1a3a5c", "2": "#245c8c", "3": "#e8711a", "4": "#1aa85c",
          "5": "#8e1ae8", "6": "#c0392b", "7": "#7f8c8d"}
C_col  = [EC_COL[k] for k in C_keys]

# ── D: keywords ───────────────────────────────────────────────────────────────
# Curation artefacts (they describe how well-studied an entry is, not the protein)
# and keywords that merely restate panel B are dropped.
KW_DROP = {
    "Reference proteome", "3D-structure", "Direct protein sequencing",
    "Proteomics identification", "Alternative splicing", "Polymorphism",
    "Disease variant", "Complete proteome", "Sequencing",
    # compartment keywords — already panel B
    "Cytoplasm", "Cell membrane", "Cell inner membrane", "Cell outer membrane",
    "Membrane", "Secreted", "Periplasm", "Nucleus", "Mitochondrion",
    "Endoplasmic reticulum", "Golgi apparatus", "Peroxisome", "Lysosome",
    "Vacuole", "Chloroplast", "Plastid", "Cytoplasmic vesicle", "Endosome",
    "Cell projection", "Cell junction", "Mitochondrion inner membrane",
    "Mitochondrion outer membrane", "Cell wall", "Lipid droplet",
}
kw = Counter()
for s in d.Keywords.dropna():
    for k in s.split(";"):
        k = k.strip()
        if k and k not in KW_DROP:
            kw[k] += 1
D_items = kw.most_common(14)[::-1]
D_lab, D_cnt = [t[0] for t in D_items], [t[1] for t in D_items]
KW_GROUP = {  # colour by what the keyword is about
    "Metal-binding": ORANGE, "Magnesium": ORANGE, "Zinc": ORANGE, "Calcium": ORANGE,
    "Iron": ORANGE, "Manganese": ORANGE,
    "Nucleotide-binding": PURPLE, "ATP-binding": PURPLE, "GTP-binding": PURPLE,
    "DNA-binding": PURPLE, "RNA-binding": PURPLE,
    "Hydrolase": NAVY, "Transferase": NAVY, "Oxidoreductase": NAVY,
    "Isomerase": NAVY, "Ligase": NAVY, "Lyase": NAVY,
    "Transmembrane": GREEN, "Transmembrane helix": GREEN, "Signal": GREEN,
    "Lipoprotein": GREEN, "Transport": GREEN,
}
D_col = [KW_GROUP.get(l, GREY) for l in D_lab]

# ── E: cofactors ──────────────────────────────────────────────────────────────
NAME = re.compile(r"Name=([^;]+);")
cof = Counter()
n_cof_records = 0
for s in d.Cofactor.dropna():
    names = {n.strip() for n in NAME.findall(s)}
    if names:
        n_cof_records += 1
    for n in names:
        cof[n] += 1
E_items = cof.most_common(12)[::-1]
E_lab, E_cnt = [t[0] for t in E_items], [t[1] for t in E_items]
def cof_color(n):
    if re.search(r"Fe-\dS|\[\dFe", n):        return RED
    if "heme" in n.lower():                   return "#8c1a1a"
    if n.startswith(("FAD", "FMN")):          return "#e8c31a"
    if re.search(r"\(\d\+\)|\(\+\)|cation", n): return ORANGE
    return PURPLE
E_col = [cof_color(l) for l in E_lab]

# ── F: protein families ───────────────────────────────────────────────────────
def fam_short(f):
    """Keep the superfamily and the immediate family, drop deeper qualifiers."""
    parts = [p.strip() for p in f.split(",")]
    return ", ".join(parts[:2]) if len(parts) > 1 else parts[0]

fam = Counter(fam_short(f) for f in d["Protein families"].dropna())
n_fam_records = int(d["Protein families"].notna().sum())
F_items = fam.most_common(12)[::-1]

def wrap(label, width=34):
    """Wrap on word boundaries instead of truncating.

    Family names reach 101 characters ("TRAFAC class translation factor GTPase
    superfamily, Classic translation factor GTPase family"), and the previous
    elide() cut them at 50 with an ellipsis - which hid exactly the part that
    distinguishes one GTPase family from another. Wrapping keeps every word;
    a wide enough left margin would too, but it would waste that width on the
    other five panels.
    """
    words, lines, cur = label.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "<br>".join(lines)

F_lab = [wrap(l) for l, _ in F_items]
F_cnt = [c for _, c in F_items]
F_col = [NAVY] * len(F_lab)

# median chain length, reported in the console rather than plotted
MEMBRANE = {"Cell membrane", "Cell inner membrane", "Cell outer membrane"}
conf_len = conf.copy()
conf_len["Length"] = pd.to_numeric(conf_len["Length"], errors="coerce")
sol = conf_len[conf_len.localization == "Cytoplasm / cytosol"].Length.dropna()
mem = conf_len[conf_len.localization.isin(MEMBRANE)].Length.dropna()

# ── Figure ────────────────────────────────────────────────────────────────────
# Five panels: the mapping-coverage panel was removed. Protein family spans the
# full width of the last row because its labels are the long ones.
fig = make_subplots(
    rows=3, cols=2,
    vertical_spacing=0.085, horizontal_spacing=0.24,
    specs=[[{}, {}], [{}, {}], [{"colspan": 2}, None]],
    row_heights=[0.27, 0.30, 0.43],
    subplot_titles=(
        f"<b>A</b>  Cellular localization (n = {N_CONF:,})",
        f"<b>B</b>  Enzyme class from EC number (n = {n_ec_records:,})",
        f"<b>C</b>  Keywords (n = {N_MAP:,} mapped records)",
        f"<b>D</b>  Cofactor (n = {n_cof_records:,})",
        f"<b>E</b>  Protein family (n = {n_fam_records:,})",
    ),
)

def bar(lab, cnt, col, row, c, denom):
    pct = [x / denom * 100 for x in cnt]
    fig.add_trace(go.Bar(
        orientation="h", x=cnt, y=lab,
        marker=dict(color=col, line=dict(color="white", width=0.7)),
        customdata=pct,
        hovertemplate="<b>%{y}</b><br>%{x:,} records (%{customdata:.1f}%)<extra></extra>",
        text=[f"  {x:,} ({p:.1f}%)" for x, p in zip(cnt, pct)],
        textposition="outside", textfont=dict(size=15, family="Arial", color="#555"),
        cliponaxis=False, showlegend=False,
    ), row=row, col=c)
    fig.update_xaxes(range=[0, max(cnt) * 1.55], row=row, col=c)

bar(B_lab, B_cnt, B_col, 1, 1, N_CONF)          # was B -> now A
bar(C_lab, C_cnt, C_col, 1, 2, n_ec_records)    # was C -> now B
bar(D_lab, D_cnt, D_col, 2, 1, N_MAP)           # was D -> now C
bar(E_lab, E_cnt, E_col, 2, 2, n_cof_records)   # was E -> now D
bar(F_lab, F_cnt, F_col, 3, 1, n_fam_records)   # was F -> now E, full width

for _r, _c in ((1, 1), (1, 2), (2, 1), (2, 2), (3, 1)):
    fig.update_xaxes(title_text="Records", row=_r, col=_c, gridcolor="#eaecef",
                     tickfont=dict(size=16), title_font=dict(size=18))
# The family panel's wrapped labels need their own room and their own line height.

fig.update_yaxes(showgrid=False, tickfont=dict(size=17, family="Arial"))
fig.update_yaxes(tickfont=dict(size=16, family="Arial"), row=3, col=1)

fig.update_layout(
    showlegend=False,
    paper_bgcolor="white", plot_bgcolor="#f9fafc",
    font=dict(family="Arial", size=17),
    width=1500, height=2000,
    margin=dict(l=330, r=60, t=60, b=80),
)
for a in fig.layout.annotations:
    a.font = dict(size=21, family="Arial")
    a.xanchor = "left"
    a.x = 0.0 if a.x <= 0.5 else 0.575

fig.write_image(os.path.join(OUT, "uniprot_overview.svg"), width=1500, height=2000)
fig.write_image(os.path.join(OUT, "uniprot_overview.png"), width=1500, height=2000, scale=2)
print("Saved uniprot_overview.svg / uniprot_overview.png")

print(f"\nrecords {N_ALL:,}   mapped {N_MAP:,} ({N_MAP/N_ALL*100:.1f}%)   "
      f"confident localization {N_CONF:,} ({N_CONF/N_ALL*100:.1f}%)")
print(f"EC number {n_ec_records:,} ({n_ec_records/N_MAP*100:.1f}% of mapped)   "
      f"cofactor {n_cof_records:,} ({n_cof_records/N_MAP*100:.1f}%)")
print(f"protein family annotated {n_fam_records:,} ({n_fam_records/N_MAP*100:.1f}%)")
print(f"median chain length: cytoplasmic {sol.median():.0f} aa, "
      f"membrane {mem.median():.0f} aa (not plotted — the two distributions coincide)")
