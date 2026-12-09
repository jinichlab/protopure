"""Build the SAM enzymology label list from a directory of PDFs.

Historical corpus builder, superseded by protopure/retrieve/download_from_paperscraper.py,
which produces the same manifest as part of the pipeline. The manifest this
produced ships in data/corpus/. Kept for provenance.

Its PubMed metadata export is not redistributed; supply one:

    PROTOPURE_SAM_PUBMED_CSV=/path/to/pubmed_export.csv \
    PROTOPURE_SAM_PDFS=/path/to/sam/pdfs \
      python protopure/retrieve/get_list_papers_enzymology_sams.py
"""
import os
import sys

_CSV = os.environ.get("PROTOPURE_SAM_PUBMED_CSV")
_PDFS = os.environ.get("PROTOPURE_SAM_PDFS", "../pdfs/SAMs")
if not _CSV:
    sys.exit("Set PROTOPURE_SAM_PUBMED_CSV to a PubMed metadata export "
             "(columns: pmid, PMCID, title, pub_date, source, url).\n"
             "See this script's docstring -- it does not ship with the repo.")

import pandas as pd
import glob
import os

pdf_paths = glob.glob(os.path.join(_PDFS, "*.pdf"))
pdf_map = {int(os.path.splitext(os.path.basename(p))[0]): os.path.abspath(p) for p in pdf_paths}


df = pd.read_csv("../ground_truths/sams_metadata.csv")

df_ = pd.read_csv(_CSV)
df_["pmid"] = pd.to_numeric(df_["pmid"], errors="coerce")

df_ = df_.dropna(subset=["pmid"])
df_["pmid"] = df_["pmid"].astype(int)

df_final = df.merge(df_[["PMCID","pmid"]], on="PMCID" ,how="right")
df_final = df_final[df_final["Annotated?"] == 1]
print(df.columns)

df_filtered = df_final[["pmid", "title", "pub_date", "source", "url", "Count_Enzymology"]].copy()

df_filtered['Count_Enzymology'] = df_filtered['Count_Enzymology'].replace(1, True)
df_filtered['Count_Enzymology'] = df_filtered['Count_Enzymology'].fillna(False)

df_filtered["Format"] = "pdf"
df_filtered["Path"] = df_filtered["pmid"].map(pdf_map)

# Create txt for method section
#def make_txt_file(row):
#    enz = row["Count_Enzymology"]
#    id = row["pmid"]
#    path = f"../ground_truths/methods_sams/{id}.txt"
#    if enz == True:
#        with open(path, "w") as file:
#            file.write("This file is to be filled manually \n")

#df_filtered.apply(make_txt_file, axis=1)

# The Method section was written in these txt files manually

# read txt for method section
def read_file(row):
    enz = row["Count_Enzymology"]
    id = row["pmid"]
    name = f"../ground_truths/methods_sams/{id}.txt"
    try:
        with open(name, "r", encoding="utf-8") as file:
            text = file.read().strip()
            return text
    except( FileNotFoundError, UnicodeDecodeError, OSError):
        return None

df_filtered["Materials and Methods"] = df_filtered.apply(read_file, axis=1)

print(df_filtered)
df_filtered.set_index("pmid").to_json("../jsons/sams/sam_pdfs_enzymology.json", orient="index", indent=2)
