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
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from openai import OpenAI
import fitz
import xml.etree.ElementTree as ET
import glob
import argparse
import tqdm

client = OpenAI()

# ---------- Local text extraction (kept/used for fallback) ----------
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

# ---------- Upload to OpenAI Files ----------
def upload_file_to_openai(file_path: str, purpose: str = "user_data") -> str:
    """
    Uploads a local file (PDF or XML) to OpenAI Files and returns file_id.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"{file_path} does not exist.")
    with open(file_path, "rb") as f:
        uploaded = client.files.create(file=f, purpose=purpose)
    return uploaded.id

# ---------- Structured extraction via Responses API (newer SDKs) ----------
def _try_extract_with_responses_api(file_id: str, model: str) -> Optional[Dict[str, Any]]:
    """
    Tries to call the Responses API with JSON Schema structured outputs.
    Returns a dict if successful, or None if the SDK doesn't support it.
    """
    schema = MethodsSection.model_json_schema()

    try:
        response = client.responses.create(
            model=model,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": method_extraction_prompt},
                        {"type": "input_file", "file_id": file_id},
                    ],
                }
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "MethodsSection",
                    "schema": schema,
                    "strict": True,
                },
            },
        )
    except TypeError:
        # Your SDK likely doesn't support response_format yet
        return None

    # Prefer parsed output if available
    if getattr(response, "output_parsed", None):
        return response.output_parsed

    # Fallbacks for various SDK shapes
    try:
        text = response.output[0].content[0].text  # type: ignore[attr-defined]
        return json.loads(text)
    except Exception:
        pass

    try:
        return json.loads(response.output_text)  # type: ignore[attr-defined]
    except Exception as e:
        raise RuntimeError("Could not parse structured output from Responses API.") from e

# ---------- Fallback: Chat Completions with tools (works on all SDKs) ----------
def _extract_with_chat_completions_local_text(pdf_or_xml_path: str, model: str, file_id: str) -> Dict[str, Any]:
    """
    Extracts text locally, then calls chat.completions with a function tool
    to get a MethodsSection-structured result. Includes file_id in the prompt
    for traceability.
    """
    ext = os.path.splitext(pdf_or_xml_path)[1].lower()
    if ext == ".pdf":
        pages = extract_pdf_text(pdf_or_xml_path)
    else:
        pages = extract_xml_text(pdf_or_xml_path)

    combined_text = "\n\n".join([f"[Page {i}]\n{t}" for i, t in enumerate(pages)])

    tool = {
        "type": "function",
        "function": {
            "name": "extract_methods_info",
            "description": "Extract the Methods section from the provided paper pages.",
            "parameters": MethodsSection.model_json_schema(),
        },
    }

    # We include the file_id for provenance; the content is the locally extracted text
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "user", "content": f"{method_extraction_prompt}\n\n[file_id: {file_id}]"},
            {"role": "user", "content": combined_text},
        ],
        tools=[tool],
        tool_choice="auto",
    )

    tool_calls = response.choices[0].message.tool_calls
    if not tool_calls:
        raise RuntimeError("No tool call returned by the model.")

    args_json = json.loads(tool_calls[0].function.arguments)
    parsed = MethodsSection.model_validate(args_json)
    return parsed.model_dump()

# ---------- Unified extraction: upload + (Responses API OR fallback) ----------
def extract_methods_for_file(file_path: str, model: str) -> Dict[str, Any]:
    """
    1) Upload file to OpenAI (kept as you requested).
    2) Try Responses API structured outputs (if your SDK supports).
    3) If not supported, fall back to Chat Completions + tools using local text.
    Returns a dict that matches MethodsSection.
    """
    file_id = upload_file_to_openai(file_path, purpose="user_data")

    # Try new structured-output flow
    result = _try_extract_with_responses_api(file_id=file_id, model=model)
    if result is not None:
        return {"file_id": file_id, "methods": result}

    # Fallback path (your current SDK)
    methods = _extract_with_chat_completions_local_text(pdf_or_xml_path=file_path, model=model, file_id=file_id)
    return {"file_id": file_id, "methods": methods}

# ---------- Folder flow ----------
def extract_methods_folder(path: str, out_json: str, model: Optional[str] = None):
    model = model or "gpt-4.1-mini"
    files = glob.glob(f"{path}/*")
    results: Dict[str, Dict[str, Any]] = {}

    for file in tqdm.tqdm(files):
        name = os.path.splitext(os.path.basename(file))[0]
        print(f"Uploading + extracting: {name}")
        try:
            out = extract_methods_for_file(file, model)
            results[name] = out
        except Exception as e:
            print(f"Error processing {name}: {e}")

    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)

# ---------- JSON metadata flow ----------
def extract_methods_from_json_metadata(json_path: str, out_json: str, model: Optional[str] = None):
    model = model or "gpt-4.1-mini"
    with open(json_path, "r") as f:
        doc_data = json.load(f)

    results: Dict[str, Dict[str, Any]] = {}

    for pmid, metadata in tqdm.tqdm(doc_data.items()):
        file_path = metadata.get("Path")
        file_format = metadata.get("Format", "").lower()

        if not file_path or not os.path.exists(file_path):
            print(f"skpping {pmid}: path missing or does not exist.")
            continue

        print(f"processing {pmid}: {file_path}")
        try:
            out = extract_methods_for_file(file_path, model)
            # You can keep any extra metadata you want
            out.update({"format": file_format or "unknown"})
            results[pmid] = out
        except Exception as e:
            print(f"Error processing {pmid}: {e}")

    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)

# ---------- CLI ----------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Upload PDFs/XMLs to OpenAI and extract Methods (SDK-compatible)")
    ap.add_argument("-f", "--folder", help="Path to the folder containing PDFs or XMLs")
    ap.add_argument("-j", "--json_files", help="Path to the json with document information")
    ap.add_argument("-m", "--model", help="Model to use (default: gpt-4.1-mini)")
    ap.add_argument("--out", default="methods.json", help="Path to output JSON (MethodsSection per file)")
    args = ap.parse_args()

    if args.json_files:
        extract_methods_from_json_metadata(args.json_files, args.out, args.model)
    elif args.folder:
        extract_methods_folder(args.folder, args.out, args.model)
    else:
        raise ValueError("You must provide either --folder or --json_files as input.")
