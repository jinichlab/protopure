import json

merged = {}

def load_json(json_):
        with open(json_, "r") as f:
            raw_data = json.load(f)
        return raw_data

jsons = ["../jsons/purification_collection/no_rag/azo_gpt-5.json", "../jsons/sams/sams_gpt-5.json", "../jsons/sdrs/sdrs_gpt-5.json", "../jsons/mtubercolosis/mtb_gpt-5.json", 
         "../jsons/escherichia_coli/escherichia_coli_gpt-5.json", "../jsons/thermus_thermophilus/thermus_thermophilus_gpt-5.json", "../jsons/hsp_70/hsp_70_gpt-5.json", "../jsons/sgtpb/sgtpb_gpt-5.json"]

total_proteins = 0
for d in jsons:
    json_ = load_json(d)
    merged.update(json_)
    for key in json_.keys():
         n = len(json_[key]["proteins"])
         total_proteins = total_proteins + n

print(len(merged.keys()))
unique_keys = set(merged.keys())
print(len(unique_keys))
print("Total proteins", total_proteins)

with open("../jsons/joint_json_all_groups/purification_azo-sams-sdrs-mtb-ec-tt-hsp_70-.json", "w") as f:
    json.dump(merged, f, indent=2)

