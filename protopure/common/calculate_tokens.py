import tiktoken
import argparse
import json
import tiktoken

def create_ag_parser():
    parser = argparse.ArgumentParser(description="Script to estimate the total number of tokens to send to an llm")
    parser.add_argument("-j", "--json", type=str, required=True,help="One or more JSON files with results")
    parser.add_argument("-p", "--prompt", type=str, help="Prompt to use")
    return parser

def load_json(json_):
    with open(json_, "r") as f:
        raw_data = json.load(f)
    return raw_data

def encode_tokens(obj):
    encoding = tiktoken.get_encoding("cl100k_base")
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return len(encoding.encode(text))

if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()
    text = load_json(args.json)
    tokens = encode_tokens(text)
    print(tokens)
