import json
import pandas as pd
import glob
import os


pdf_paths = glob.glob("../pdfs/azo_reductases/*.pdf")
pdf_map = {int(os.path.splitext(os.path.basename(p))[0]): os.path.abspath(p) for p in pdf_paths}

df = pd.read_csv("../ground_truths/papers_metadata_azoreductase_bacteria_pubmed_complete.csv")
df["PubMed"] = pd.to_numeric(df["PubMed"], errors="coerce")

df = df.dropna(subset=["PubMed"])
df["PubMed"] = df["PubMed"].astype(int)

def read_file(row):
    id = row["PubMed"]
    name = f"../ground_truths/methods_azo/{id}.txt"
    with open(name, "r", encoding="utf-8") as file:
        text = file.read().strip()
    return text

df["Materials and Methods"] = df.apply(read_file, axis=1 )


df_filtered = df[df["PubMed"].isin(pdf_map.keys())][["PubMed", "title", "pub_date", "source", "url", "Materials and Methods"]]
print(df_filtered)

df_filtered["Format"] = "pdf"
df_filtered["Path"] = df_filtered["PubMed"].map(pdf_map)

#df_filtered = df_filtered.set_index("pmid")
#df_filtered.index = df_filtered.index.astype(int)

df_filtered.set_index("PubMed").to_json("../jsons/azoreductases_gt/azo_metadata.json", orient="index", indent=2)
