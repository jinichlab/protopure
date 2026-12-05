# --- repo-relative imports -------------------------------------------------
# These modules are run as scripts (python protopure/<stage>/<name>.py), not as
# an installed package, so the sibling stage directories are not on sys.path.
# Added here rather than rewriting every import to protopure.<stage>.<name>,
# which would break running a script from inside its own directory.
import os as _os, sys as _sys
_PKG = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _os.path.basename(_PKG) != "protopure":            # e.g. analysis/benchmark/
    _PKG = _os.path.join(_os.path.dirname(_PKG), "protopure")
for _d in ("prompts", "common", "retrieve"):
    _p = _os.path.join(_PKG, _d)
    if _os.path.isdir(_p) and _p not in _sys.path:
        _sys.path.insert(0, _p)
# ---------------------------------------------------------------------------

import json
import argparse
import sys
sys.path.append("../prompts_class")
from evaluator import evaluation_prompt
from langchain.prompts import PromptTemplate
from langchain.schema.runnable import RunnablePassthrough
from langchain_openai import ChatOpenAI
from langchain.output_parsers.openai_functions import JsonOutputFunctionsParser
import tqdm
import re


def create_ag_parser():
        parser = argparse.ArgumentParser(description="Program to evaluate the results of a purification extraction from its groundtruths")
        parser.add_argument("-j", "--json", type=str, required=True, help="The JSON to compare againts the GT")
        parser.add_argument("-gt", "--ground_truth_json", type=str, required=True, help="The JSON containing the GroundTruths")
        parser.add_argument("-m","--model", type=str, required=True, help="The name of chatgpt model to use to make the comparisson")
        parser.add_argument("-o","--output", type=str, required=True, help="The path and name of the JSON output")

        return parser

def load_json(json_):
        with open(json_, "r") as f:
            raw_data = json.load(f)
        return raw_data

def extract_json_from_content(content: str):
    # 1) Strip markdown code fences like ```json ... ``` or ``` ... ```
    fence = re.search(r"```(?:json|JSON)?\s*(.*?)```", content, flags=re.S)
    if fence:
        content = fence.group(1)

    # 2) Extract the first JSON object or array block
    m = re.search(r"(\{.*\}|\[.*\])", content, flags=re.S)
    if not m:
        raise ValueError("No JSON object or array found in content.")
    s = m.group(1).strip()

    # 3) Parse JSON
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        # Helpful diagnostics
        snippet = s[:120].replace("\n", "\\n")
        raise ValueError(f"Could not parse JSON. {e}; starts with: {snippet!r}")

def evaluator(json_input, json_gt, model, json_output):
    PROMPT = PromptTemplate(input_variables=["gt_info", "llm_response"], template=evaluation_prompt)
    llm = ChatOpenAI(model_name=model, temperature=0.0)
    chain = PROMPT | llm

    gt_data = load_json(json_gt)
    llm_data = load_json(json_input)

    final_results = {}

    gt_keys = set(gt_data.keys())
    llm_keys = set(llm_data.keys())
    shared_keys = gt_keys & llm_keys
    gt_only_keys = gt_keys - llm_keys
    llm_only_keys = llm_keys - gt_keys

    for key in tqdm.tqdm(shared_keys, desc="Processing shared keys"):
        gt_proteins = gt_data[key]["proteins"]
        llm_proteins = llm_data[key]["proteins"]
        pairwise_results = []

        for gt_protein in gt_proteins:
            for llm_protein in llm_proteins:
                try:
                    output = chain.invoke({
                        "gt_info": gt_protein,
                        "llm_response": llm_protein
                    })
                    result_json = extract_json_from_content(output.content)
                    pairwise_results.append({
                        "gt_protein": gt_protein,
                        "llm_protein": llm_protein,
                        "evaluation_result": result_json
                    })
                except Exception as e:
                    pairwise_results.append({
                        "gt_protein": gt_protein,
                        "llm_protein": llm_protein,
                        "error": str(e)
                    })

        final_results[key] = {
            "evaluated_protein_pairs": pairwise_results
        }

    # Mark GT keys missing from LLM response
    for key in gt_only_keys:
        final_results[key] = {
            "error": "Key not found in LLM response"
        }

    # Mark LLM keys missing from GT
    for key in llm_only_keys:
        final_results[key] = {
            "error": "Key not found in ground truth"
        }

    # Write output
    with open(json_output, "w") as f:
        json.dump(final_results, f, indent=2)




if __name__ == "__main__":
        parser = create_ag_parser()
        args = parser.parse_args()
        evaluator(args.json, args.ground_truth_json, args.model, args.output)
