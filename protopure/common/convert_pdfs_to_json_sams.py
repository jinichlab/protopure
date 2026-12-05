import json
import pandas as pd
import glob
import os


pdf_paths = glob.glob("../pdfs/SAMs/*.pdf")
pdf_map = {int(os.path.splitext(os.path.basename(p))[0]): os.path.abspath(p) for p in pdf_paths}

df = pd.read_csv("/home/ralmadamonter/Desktop/methods_llm/SMAD_PMC_PUBMED.csv")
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
