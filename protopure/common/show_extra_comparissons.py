import argparse
import tqdm
import re
import pandas as pd
import json


def create_ag_parser():
        parser = argparse.ArgumentParser(description="Program to print and check possible double comparissons")
        parser.add_argument("-j", "--json", type=str, required=True, help="The JSON of the results")
        parser.add_argument("-o","--output", type=str, required=True, help="The path and name of the csv with the possible double counting")

        return parser

def load_json(json_):
        with open(json_, "r") as f:
            raw_data = json.load(f)
        return raw_data


def show_double(json_):
        data = load_json(json_)
        df_dict = {"key":[], "index":[]}
        for key, value in data.items():
            pairs = value.get("evaluated_protein_pairs")
            if pairs and len(pairs) > 1:
                for i, pair in enumerate(pairs):
                    print(f"element: {key}, {i}")
                    print(pair["gt_protein"]["enzyme_name"])
                    print(pair["llm_protein"]["enzyme_name"])
                    df_dict["key"].append(key)
                    df_dict["index"].append(i)
        df = pd.DataFrame(df_dict)
        return df


if __name__ == "__main__":
        parser = create_ag_parser()
        args = parser.parse_args()
        df = show_double(args.json)
        df.to_csv(args.output, index=False)


