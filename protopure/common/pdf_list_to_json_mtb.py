# --- repo-relative imports -------------------------------------------------
# These modules are run as scripts (python protopure/<stage>/<name>.py), not as
# an installed package, so the sibling stage directories are not on sys.path.
# Added here rather than rewriting every import to protopure.<stage>.<name>,
# which would break running a script from inside its own directory.
import os as _os, sys as _sys
_PKG = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _os.path.basename(_PKG) != "protopure":            # e.g. analysis/benchmark/
    _PKG = _os.path.join(_os.path.dirname(_PKG), "protopure")
for _d in ("prompts", "common", "retrieve"):
    _p = _os.path.join(_PKG, _d)
    if _os.path.isdir(_p) and _p not in _sys.path:
        _sys.path.insert(0, _p)
# ---------------------------------------------------------------------------

# download_from_paperscraper is importable via the repo-relative shim above.
from download_from_paperscraper import check_downloaded, fetch_data

fetch_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
paper_metadata = check_downloaded("../pdfs/mtubercolosis/")
paper_metadata[["title", "pub_date", "source", "url"]] = paper_metadata.progress_apply(fetch_data, axis=1)
paper_metadata.set_index("PMID").to_json("../jsons/mtubercolosis/mtubercolosis_pdfs.json", orient="index", indent=2)


