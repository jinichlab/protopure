import argparse
import json
import pandas as pd
from tqdm import tqdm

def create_ag_parser():
    parser = argparse.ArgumentParser(description="Clean specified evaluated_protein_pairs from a JSON file")
    parser.add_argument("-j", "--json", type=str, required=True, help="The JSON of the results")
    parser.add_argument("-d", "--delete", type=str, required=True, help="A CSV file with the comparisons to delete")
    parser.add_argument("-o", "--output", type=str, required=True, help="The path and name of the JSON output")
    return parser

def load_json(json_path):
    with open(json_path, "r") as f:
        return json.load(f)

def save_json(data, output_path):
    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)

def remove_comparisons(data, delete_df):
    """
    Removes entries from data[key]["evaluated_protein_pairs"][index] as specified
    in the delete_df DataFrame, which should have columns 'key' and 'index'
    """
    # Group deletions by JSON key
    deletions_by_key = delete_df.groupby("key")["index"].apply(set).to_dict()

    for key in tqdm(deletions_by_key):
        if key in data and "evaluated_protein_pairs" in data[key]:
            original = data[key]["evaluated_protein_pairs"]
        # Filter out the indices marked for deletion
            to_delete = deletions_by_key[key]
            data[key]["evaluated_protein_pairs"] = [
                pair for idx, pair in enumerate(original) if idx not in to_delete
            ]
        else:
            print(f"key '{key}' not found in JSON or missing 'evaluated_protein_pairs'.")

    return data

if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()

    # Load input files
    data = load_json(args.json)
    print(data.keys())
    delete_df = pd.read_csv(args.delete)
    delete_df["key"] = delete_df["key"].astype(str)  # 🔧 This is essential

    # Input validation
    if not {'key', 'index'}.issubset(delete_df.columns):
        raise ValueError("The CSV must contain 'key' and 'index' columns.")

    # Remove specified comparisons
    cleaned_data = remove_comparisons(data, delete_df)

    # Save the cleaned JSON
    save_json(cleaned_data, args.output)
