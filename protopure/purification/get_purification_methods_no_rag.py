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

import sys
import os
import time
sys.path.append("../prompts_class")
from extractor import InformationProteins
from prompt import make_prompt
import json
import argparse
from openai import OpenAI
import tqdm
import pydantic

def create_ag_parser():
        parser = argparse.ArgumentParser(description="Program to get the purifications methos from a json file")
        parser.add_argument("-j", "--json", type=str, required=True, help="The JSON with the material methods")
        parser.add_argument("-m","--model", type=str, required=True, help="The name of chatgpt model")
        parser.add_argument("-jn", "--json_name", type=str, default="Materials and Methods", help="The name of the key with the materials and methodos in the JSON")
        parser.add_argument("-o","--output", type=str, required=True, help="The path and name of the JSON output")
        parser.add_argument("--batch", action="store_true", help="Use OpenAI Batch API (50%% cost reduction, up to 24h turnaround).")

        return parser


# ─────────────────────────────────────────────
# Sequential mode (original behaviour)
# ─────────────────────────────────────────────

def get_purification_methods(json_path, model, json_name, output):
    tool = {
    "type": "function",
    "function": {
        "name": "extract_protein_info_list",
        "description": InformationProteins.__doc__,
        "parameters": InformationProteins.model_json_schema()
      }
    }

    with open(json_path, "r") as f:
        data = json.load(f)
    client = OpenAI()

    # Load existing results to allow resuming an interrupted run
    results = {}
    if os.path.exists(output):
        try:
            with open(output, "r") as f:
                results = json.load(f)
            print(f"Resuming: loaded {len(results)} existing results from {output}")
        except Exception:
            print(f"Warning: could not load existing output at {output}, starting fresh.")

    def _save(path, data):
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    keys_to_process = [k for k in data.keys() if k not in results]
    print(f"Entries to process: {len(keys_to_process)} (skipping {len(results)} already done)")

    try:
        for key in tqdm.tqdm(keys_to_process, desc="Processing keys in the JSON"):
            try:
                input_text = data[key].get(json_name, "").strip()
                if not input_text:
                    print(f"Skipping {key}: No {json_name} found.")
                    continue

                prompt_template = make_prompt(input_text)

                response = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt_template}],
                    tools=[tool],
                    tool_choice="auto"
                    )

                tool_call = response.choices[0].message.tool_calls[0]
                args_json = json.loads(tool_call.function.arguments)

                parsed = InformationProteins.model_validate(args_json)

                parsed_dict = parsed.model_dump()
                for protein in parsed_dict["proteins"]:
                    protein["source_key"] = key

                results[key] = parsed_dict

            except (IndexError, KeyError, json.JSONDecodeError) as api_error:
                print(f"API error on {key}: {api_error}")
                results[key] = {"source_key": key, "error": "API response issue"}

            except pydantic.ValidationError as pydantic_error:
                print(f"Pydantic validation error on {key}: {pydantic_error}")

            except Exception as e:
                print(f"Unexpected error on {key}: {e}")
                results[key] = {"source_key": key, "error": "Unexpected error", "details": str(e)}

            # Save incrementally after every entry
            _save(output, results)

    finally:
        # Always save on exit, even if interrupted
        _save(output, results)
        print(f"Saved {len(results)} results to {output}")


# ─────────────────────────────────────────────
# Batch mode (50 % cheaper, async, up to 24 h)
# ─────────────────────────────────────────────

def get_purification_methods_batch(json_path, model, json_name, output):
    """
    Submit all requests as a single OpenAI Batch job.
    Saves a <output>.batch_id file so the run can be resumed if interrupted
    while waiting for the batch to complete.
    """
    tool = {
        "type": "function",
        "function": {
            "name": "extract_protein_info_list",
            "description": InformationProteins.__doc__,
            "parameters": InformationProteins.model_json_schema()
        }
    }

    with open(json_path, "r") as f:
        data = json.load(f)
    client = OpenAI()

    batch_id_file = output + ".batch_id"
    jsonl_file    = output + ".batch_input.jsonl"

    def _save_results(path, res):
        with open(path, "w") as f:
            json.dump(res, f, indent=2)

    # ── Step 1: submit batch (skip if already submitted) ──────────────────
    if os.path.exists(batch_id_file):
        batch_id = open(batch_id_file).read().strip()
        print(f"Found existing batch_id: {batch_id}  — skipping submission.")
    else:
        print("Building batch JSONL …")
        lines_written = 0
        with open(jsonl_file, "w", encoding="utf-8") as fout:
            for key, entry in data.items():
                input_text = entry.get(json_name, "") or ""
                input_text = input_text.strip()
                if not input_text:
                    continue
                request = {
                    "custom_id": str(key),
                    "method": "POST",
                    "url": "/v1/chat/completions",
                    "body": {
                        "model": model,
                        "messages": [{"role": "user", "content": make_prompt(input_text)}],
                        "tools": [tool],
                        "tool_choice": "auto",
                    },
                }
                fout.write(json.dumps(request) + "\n")
                lines_written += 1

        print(f"Uploading {lines_written} requests …")
        with open(jsonl_file, "rb") as f:
            batch_file = client.files.create(file=f, purpose="batch")

        batch = client.batches.create(
            input_file_id=batch_file.id,
            endpoint="/v1/chat/completions",
            completion_window="24h",
        )
        batch_id = batch.id
        with open(batch_id_file, "w") as f:
            f.write(batch_id)
        print(f"Batch submitted. ID: {batch_id}")
        print(f"Batch ID saved to: {batch_id_file}")

    # ── Step 2: poll until done ────────────────────────────────────────────
    print("Polling for batch completion (checking every 60 s) …")
    while True:
        batch = client.batches.retrieve(batch_id)
        status = batch.status
        completed  = batch.request_counts.completed  if batch.request_counts else "?"
        total      = batch.request_counts.total      if batch.request_counts else "?"
        failed     = batch.request_counts.failed     if batch.request_counts else "?"
        print(f"  status={status}  completed={completed}/{total}  failed={failed}")

        if status == "completed":
            break
        if status in ("failed", "expired", "cancelled"):
            print(f"Batch ended with status: {status} — attempting to save partial results.")
            if batch.output_file_id:
                print(f"Partial output file found: {batch.output_file_id}")
                break  # fall through to download whatever was completed
            else:
                raise RuntimeError(f"Batch ended with status '{status}' and no output file was produced.")

        time.sleep(60)

    # ── Step 3: download and parse results ────────────────────────────────
    print("Downloading results …")
    result_content = client.files.content(batch.output_file_id).text

    results = {}
    errors  = {}

    for line in result_content.splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        key    = record["custom_id"]
        resp   = record.get("response", {})

        if resp.get("status_code") != 200:
            errors[key] = record.get("error") or resp
            continue

        try:
            message    = resp["body"]["choices"][0]["message"]
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                errors[key] = "no tool_calls in response"
                continue

            args_json = json.loads(tool_calls[0]["function"]["arguments"])
            parsed    = InformationProteins.model_validate(args_json)
            parsed_dict = parsed.model_dump()
            for protein in parsed_dict["proteins"]:
                protein["source_key"] = key
            results[key] = parsed_dict

        except (IndexError, KeyError, json.JSONDecodeError) as e:
            errors[key] = f"parse error: {e}"
        except pydantic.ValidationError as e:
            errors[key] = f"validation error: {e}"

    _save_results(output, results)
    print(f"Saved {len(results)} results to {output}")

    if errors:
        error_path = output + ".errors.json"
        _save_results(error_path, errors)
        print(f"  {len(errors)} errors saved to {error_path}")

    # Only clean up temp files on full success; keep them on partial run
    # so the user can inspect or resume manually
    if batch.status == "completed":
        for tmp in (jsonl_file, batch_id_file):
            if os.path.exists(tmp):
                os.remove(tmp)
    else:
        print(f"Partial run — keeping {batch_id_file} and {jsonl_file} for inspection.")
        print(f"  Re-run with the same command to attempt a fresh batch for the missing entries.")


if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()
    if args.batch:
        get_purification_methods_batch(args.json, args.model, args.json_name, args.output)
    else:
        get_purification_methods(args.json, args.model, args.json_name, args.output)
