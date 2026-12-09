"""Build the SAM corpus manifest from a directory of PDFs.

Historical corpus builder, superseded by protopure/retrieve/download_from_paperscraper.py,
which produces the same manifest as part of the pipeline. The manifest this
produced ships in data/corpus/. Kept for provenance.

Its PubMed metadata export is not redistributed; supply one:

    PROTOPURE_SAM_PUBMED_CSV=/path/to/pubmed_export.csv \
    PROTOPURE_SAM_PDFS=/path/to/sam/pdfs \
      python protopure/common/convert_pdfs_to_json_sams.py
"""
import os
import sys

_CSV = os.environ.get("PROTOPURE_SAM_PUBMED_CSV")
_PDFS = os.environ.get("PROTOPURE_SAM_PDFS", "../pdfs/SAMs")
if not _CSV:
    sys.exit("Set PROTOPURE_SAM_PUBMED_CSV to a PubMed metadata export "
             "(columns: pmid, PMCID, title, pub_date, source, url).\n"
             "See this script's docstring -- it does not ship with the repo.")

import json
import pandas as pd
import glob
import os


pdf_paths = glob.glob(os.path.join(_PDFS, "*.pdf"))
pdf_map = {int(os.path.splitext(os.path.basename(p))[0]): os.path.abspath(p) for p in pdf_paths}

df = pd.read_csv(_CSV)
df["pmid"] = pd.to_numeric(df["pmid"], errors="coerce")

df = df.dropna(subset=["pmid"])
df["pmid"] = df["pmid"].astype(int)

df_filtered = df[df["pmid"].isin(pdf_map.keys())][["pmid", "title", "pub_date", "source", "url"]]
print(df_filtered)

df_filtered["Format"] = "pdf"
df_filtered["Path"] = df_filtered["pmid"].map(pdf_map)

#df_filtered = df_filtered.set_index("pmid")
#df_filtered.index = df_filtered.index.astype(int)

df_filtered.set_index("pmid").to_json("../jsons/sams/sam_pdfs.json", orient="index", indent=2)
