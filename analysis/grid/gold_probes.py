"""Rule-based gold synonym set for four purification fields.

Each gold class is one real entity; its members are notational variants of that
entity (spacing, hyphenation, supplier parenthetical, dose annotation).  A config
that merges the variants gets recall; one that keeps different entities apart
gets precision.  Regexes are fullmatch and deliberately conservative: derivative
constructs (pET28a-azored2) and multi-strain strings are left unlabelled.
"""
import re

GOLD = {
    "plasmid": {
        "pET-28a":  r"pET[\s\-]?28a(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-28b":  r"pET[\s\-]?28b(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-15b":  r"pET[\s\-]?15b(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-22b":  r"pET[\s\-]?22b(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-21a":  r"pET[\s\-]?21a(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-11a":  r"pET[\s\-]?11a(\s*\(\+\))?(\s*\(Novagen\))?",
        "pET-32a":  r"pET[\s\-]?32a(\s*\(\+\))?(\s*\(Novagen\))?",
        "pGEX-4T-1": r"pGEX[\s\-]?4T[\s\-]?1",
        "pGEX-6P-1": r"pGEX[\s\-]?6P[\s\-]?1",
        "pGEX-2T":   r"pGEX[\s\-]?2T",
        "pQE-30":    r"pQE[\s\-]?30",
        "pMAL-c2":   r"pMAL[\s\-]?c2(x|X)?",
        "pBAD":      r"pBAD(\s*/?\s*(Myc[\s\-]?His|HisA|TOPO))?",
    },
    "expression_strain": {
        "BL21(DE3)":       r"BL21\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "BL21":            r"BL21\s*\(Escherichia coli\)",
        "BL21(DE3)pLysS":  r"BL21\s*\(?\s*DE3\s*\)?\s*pLysS\s*\(Escherichia coli\)",
        "BL21(DE3)pLysE":  r"BL21\s*\(?\s*DE3\s*\)?\s*pLysE\s*\(Escherichia coli\)",
        "BL21 Star(DE3)":  r"BL21\s*Star\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "Rosetta(DE3)":    r"Rosetta\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "Rosetta 2(DE3)":  r"Rosetta[\s\-]?2\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "Origami(DE3)":    r"Origami\s*(B\s*)?\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "C41(DE3)":        r"C41\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "C43(DE3)":        r"C43\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "DH5alpha":        r"DH5\s*[αa]\s*\(Escherichia coli\)",
        "JM109":           r"JM109\s*\(Escherichia coli\)",
        "M15":             r"M15\s*(\[pREP4\]\s*)?\(Escherichia coli\)",
        "Tuner(DE3)":      r"Tuner\s*\(?\s*DE3\s*\)?\s*\(Escherichia coli\)",
        "SHuffle":         r"SHuffle\s*(T7\s*)?(Express\s*)?(\(?\s*DE3\s*\)?\s*)?\(Escherichia coli\)",
        "Sf9":             r"Sf9\s*\(Spodoptera frugiperda\)",
        "HEK293T":         r"HEK[\s\-]?293T\s*\(Homo sapiens\)",
    },
    "medium_name": {
        # notational variants of the bare medium name; anything carrying
        # antibiotics or extra components is left unlabelled
        "LB":  r"(LB|Luria[\s\-–]?Bertani|Luria Broth|Lysogeny Broth)"
               r"(\s*\((LB|Luria[\s\-–]?Bertani)\))?"
               r"(\s*(medium|media|broth|liquid medium))?",
        "TB":  r"(TB|Terrific[\s\-]?Broth)(\s*\((TB|Terrific Broth)\))?"
               r"(\s*(medium|media|broth))?",
        "2xYT": r"2\s*[xX×]\s*YT(\s*(medium|media|broth))?",
        "M9":  r"M9(\s*minimal)?(\s*(medium|media|salts|broth))?",
        "SOC": r"SOC(\s*(medium|media|broth))?",
        "SOB": r"SOB(\s*(medium|media|broth))?",
        "auto-induction": r"(ZYM[\s\-]?5052|auto[\s\-]?induction(\s*(medium|media))?)",
    },
    "inducer": {
        # same chemical inducer, dose/duration recorded as free text
        "IPTG":       r"IPTG\b[^;]*",
        "arabinose":  r"(L[\s\-]?)?arabinose\b[^;]*",
        "lactose":    r"lactose\b[^;]*",
        "none":       r"(Not [Mm]entioned|None|none|N/A|no inducer)",
    },
}

# strings that mention a second entity are ambiguous -> never labelled
_MULTI = re.compile(r"[;,]|\band\b|\bor\b", re.I)
# an IPTG string that also names another inducer is ambiguous
_OTHER_INDUCER = re.compile(r"arabinose|lactose|rhamnose|tetracycline|IPTG", re.I)


def label(field: str, value: str):
    """Return the gold class of `value`, or None if it is not in the gold set."""
    classes = GOLD.get(field)
    if not classes or not isinstance(value, str):
        return None
    v = value.strip()
    if field == "inducer":
        # keep dose annotations, but reject strings naming two inducers
        if len(_OTHER_INDUCER.findall(v)) > 1:
            return None
    elif _MULTI.search(v):
        return None
    hits = [name for name, pat in classes.items()
            if re.fullmatch(pat, v, flags=re.I)]
    return hits[0] if len(hits) == 1 else None
