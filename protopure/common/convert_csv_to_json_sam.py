import json
import pandas as pd

df = pd.read_csv("../ground_truths/sam_enzyme_purification_conditions.csv")
df = df.where(pd.notna(df), None)

def row_to_dict(row):
    return {
        "enzyme_name": row["Enzyme Name"],
        "organism_source": row["Organism Source"],
        "strain": row["Strain"] if row["Strain"] != "No Mentioned" else None,
        "expression_strain": row["Expression strain"] if row["Expression strain"] != "No Mentioned" else None,
        "plasmid": row["Plasmid"] if row["Plasmid"] != "No Mentioned" else None,
        "molecular_weight": row["Molecular Weight"] if row["Molecular Weight"] != "No Mentioned" else None,
        "medium_name": row["Medium Name"] if row["Medium Name"] != "No Mentioned" else None,
        "inducer": row["Induction conditions"] if row["Induction conditions"] != "Not Mentioned" else None,
        "induction_temperature": row["Induction Temperature"],   # not in your sheet, placeholder
        "lysis_buffer": row["Lysis Buffer"] if row["Lysis Buffer"] != "Not Mentioned" else None,
        "elution_buffer": row["Elution Buffer"] if row["Elution Buffer"] != "Not Mentioned" else None,
        "desalting_process": row["Buffer exchange"] if row["Buffer exchange"] != "Not Mentioned" else None,
        "source_key": str(row["PubMedID"])
    }

# Group and build JSON
result = {}
for pmid, group in df.groupby("PubMedID"):
    result[str(pmid)] = {"proteins": [row_to_dict(row) for _, row in group.iterrows()]}

with open("../jsons/sams/sams_purification_gt.json", "w") as f:
        json.dump(result, f, indent=2)
