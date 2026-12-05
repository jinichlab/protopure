# extract_methods_local.py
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

import os
import sys
sys.path.append("../prompts_class")
from extract_methods import MethodsSection
from prompt import method_extraction_prompt
import json
from typing import List
from pydantic import BaseModel, Field
from openai import OpenAI
import fitz
import xml.etree.ElementTree as ET
import glob
import argparse
import tqdm


# ---------- Extract text locally ----------
def extract_pdf_text(pdf_path: str) -> List[str]:
    """Return list of page texts."""
    doc = fitz.open(pdf_path)
    pages = [page.get_text("text") for page in doc]
    doc.close()
    return pages

def extract_xml_text(xml_path: str, page_tag: str = "page") -> List[str]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    pages = []
    for elem in root.iter(page_tag):
        text_chunks = []
        for t in elem.itertext():
            if t.strip():
                text_chunks.append(t.strip())
        pages.append(" ".join(text_chunks))
    return pages

# ---------- Core function ----------
def extract_methods_from_pdf(pdf_path: str, model: str | None = None):
    # ensure a real model always goes in
    model = model or "gpt-4.1-mini"

    client = OpenAI()

    # 1. Extract locally
    ext = os.path.splitext(pdf_path)[1].lower()
    if ext == ".pdf":
        pages = extract_pdf_text(pdf_path)
    else:
        pages = extract_xml_text(pdf_path)

    combined_text = "\n\n".join([f"[Page {i}]\n{t}" for i, t in enumerate(pages)])

    # 3. Call OpenAI with structured output (tools)
    tool = {
        "type": "function",
        "function": {
            "name": "extract_methods_info",
            "description": "Extract the Methods section from the provided paper pages.",
            "parameters": MethodsSection.model_json_schema(),
        },
    }

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "user", "content": method_extraction_prompt},
            {"role": "user", "content": combined_text},  # <-- include the pages
        ],
        tools=[tool],
        tool_choice="auto",
    )

    tool_calls = response.choices[0].message.tool_calls
    if not tool_calls:
        raise RuntimeError("No tool call returned by the model.")

    args_json = json.loads(tool_calls[0].function.arguments)
    parsed = MethodsSection.model_validate(args_json)
    return parsed.model_dump()  # return as dict for JSON-serializable

def extract_methods_folder(path: str, out_json: str, model: str | None = None):
    # ensure a real model always goes in
    model = model or "gpt-4.1-mini"

    files = glob.glob(f"{path}/*")
    results = {}
    for file in tqdm.tqdm(files):
        name = os.path.splitext(os.path.basename(file))[0]
        methods = extract_methods_from_pdf(file, model)
        results[name] = methods
    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)

def extract_methods_from_json_metadata(json_path: str, out_json: str, model: str | None = None):
    with open(json_path, "r") as f:
        doc_data = json.load(f)

    model = model or "gpt-4.1-mini"
    results = {}

    for pmid, metadata in tqdm.tqdm(doc_data.items()):
        file_path = metadata.get("Path")
        file_format = metadata.get("Format", "").lower()

        if not file_path or not os.path.exists(file_path):
            print(f"skpping {pmid}: path missing or does not exist.")
            continue

        print(f"processing {pmid}: {file_path}")
        try:
            methods = extract_methods_from_pdf(file_path, model)
            results[pmid] = methods
        except Exception as e:
            print(f"Error processing {pmid}: {e}")

    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Extract Methods from a PDF locally using ChatGPT")
    ap.add_argument("-f", "--folder", help="Path to the folder containing PDFs or XMLs")
    ap.add_argument("-j","--json_files", help="Path to the json with document information")
    ap.add_argument("-m","--model", help="Model of ChatGPT to use")
    ap.add_argument("--out", default="methods.json", help="Path to output JSON")
    args = ap.parse_args()
    
    if args.json_files:
        extract_methods_from_json_metadata(args.json_files, args.out, args.model)

    elif args.folder:
        extract_methods_folder(args.folder, args.out, args.model)

    else:
        raise ValueError("You must provide either --folder or --json_files as input.")

