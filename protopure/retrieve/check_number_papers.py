import os
import json
import matplotlib.pyplot as plt
import glob
import tqdm
import pandas as pd
import re
import requests

def load_json(json_):
        with open(json_, "r") as f:
            raw_data = json.load(f)
        return raw_data

data = load_json("../jsons/joint_json_all_groups/purification_azo-sams-sdrs-mtb-ec-tt-hsp_70-.json")


# Proteins per PubMedID
for key, value in tqdm.tqdm(data.items(), desc="nummbering proteins collected"):
    num_proteins = len(data[key]["proteins"])
    data[key]["Number_of_proteins_collected"] = num_proteins

values = [data[key]["Number_of_proteins_collected"] for key in data]

plt.hist(values, bins=30)
plt.xlabel("Number_of_proteins_collected")
plt.ylabel("Frequency")
plt.title("Distribution of Number of Proteins Collected")
plt.savefig("proteins_extracted.svg", dpi=300)

#PubmedID referenced by Uniprot ID

dfs = [pd.read_csv(csv, sep="\t", compression="infer") for csv in glob.glob("../data/uniprot/*.tsv.gz")]
# Optional extra UniProt ID-mapping export, if you have one. The six shipped
# tables above are sufficient; this only widens the PubMed -> UniProt map.
_extra = os.environ.get("PROTOPURE_UNIPROT_IDMAPPING")
if _extra:
    dfs.append(pd.read_csv(_extra, sep="\t"))
df = pd.concat(dfs, ignore_index=True)
print(df.columns)

# Explode once: split semicolon-separated PubMed IDs and build pubmed -> uniprot mapping
pubmed_exploded = df[["Entry", "PubMed ID", "Protein names", "Organism"]].copy()
pubmed_exploded["PubMed ID"] = pubmed_exploded["PubMed ID"].str.split(r";\s*")
pubmed_exploded = pubmed_exploded.explode("PubMed ID")
pubmed_exploded["PubMed ID"] = pubmed_exploded["PubMed ID"].str.strip()

pubmed_to_uniprot = (
    pubmed_exploded.groupby("PubMed ID")
    .apply(lambda g: g[["Entry", "Protein names", "Organism"]].to_dict(orient="records"))
    .to_dict()
)

for key, value in tqdm.tqdm(data.items(), desc="collecting uniprot ids"):
    records = pubmed_to_uniprot.get(str(key), [])
    data[key]["Uniprot_IDS"] = [r["Entry"] for r in records]
    data[key]["Protein_names"] = [r["Protein names"] for r in records]
    data[key]["Organisms"] = [r["Organism"] for r in records]

# Fetch sequences from UniProt REST API in batches
def fetch_sequences(accessions):
    seq_map = {}
    session = requests.Session()
    for acc in tqdm.tqdm(accessions, desc="fetching sequences"):
        try:
            r = session.get(f"https://rest.uniprot.org/uniprotkb/{acc}.fasta")
            if r.ok:
                lines = r.text.strip().split("\n")
                seq_map[acc] = "".join(lines[1:])
            else:
                seq_map[acc] = None
        except Exception:
            seq_map[acc] = None
    return seq_map

all_entries = list({acc for key in data for acc in data[key]["Uniprot_IDS"]})
sequence_map = fetch_sequences(all_entries)

for key in data:
    seen = set()
    unique = [(acc, data[key]["Protein_names"][i], data[key]["Organisms"][i], sequence_map.get(acc))
              for i, acc in enumerate(data[key]["Uniprot_IDS"]) if not (acc in seen or seen.add(acc))]
    data[key]["Uniprot_IDS"]   = [r[0] for r in unique]
    data[key]["Protein_names"] = [r[1] for r in unique]
    data[key]["Organisms"]     = [r[2] for r in unique]
    data[key]["Sequences"]     = [r[3] for r in unique]

with open("test_uniprot_id.json", "w") as f:
    json.dump(data, f, indent=2)

values = [len(data[key]["Uniprot_IDS"]) for key in data]

plt.figure()
plt.hist(values, bins=30)
plt.xlabel("Number_of_proteins_collected_per_pubmedid")
plt.ylabel("Frequency")
plt.title("Distribution of Number of Proteins Collected")
plt.savefig("uniprotid_per_pubmedid.svg", dpi=300)
