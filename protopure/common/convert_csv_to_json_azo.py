import json
import pandas as pd

df = pd.read_csv("../ground_truths/Master_File_Azoreductases_Collection.csv")
df = df.where(pd.notna(df), "Not mentioned")

def row_to_dict(row):
    return {
        "enzyme_name": row["Enzyme Name"],
        "organism_source": row["Organism Source"],
        "strain": row["Strain"],
        "expression_strain": row["Expression strain"],
        "plasmid": row["Plasmid"],
        "molecular_weight": row["Molecular Weight"],
        "medium_name": row["Medium Name"],
        "inducer": row["Induction conditions"],
        "induction_temperature": row["Induction Temperature"],
        "lysis_buffer": row["Lysis Buffer"],
        "elution_buffer": row["Elution Buffer"],
        "desalting_process": row["Buffer exchange"],
        "source_key": str(row["PubMedID"])
    }

result = {}
for pmid, group in df.groupby("PubMedID"):
    result[str(pmid)] = {"proteins": [row_to_dict(row) for _, row in group.iterrows()]}

with open("../jsons/azoreductases_gt/azo_gt.json", "w") as f:
        json.dump(result, f, indent=2)
