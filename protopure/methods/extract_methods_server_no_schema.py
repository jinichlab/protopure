# extract_methods_text.py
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
from prompt import method_extraction_prompt
import itertools
import json
from typing import List, Dict, Any, Optional
from openai import OpenAI
import fitz
import xml.etree.ElementTree as ET
import glob
import argparse
import tqdm
from typing import List, Iterable
import re
import hashlib
import uuid

client = OpenAI()

# ---------- Local text extraction (used only for fallback) ----------
def make_safety_identifier(user_hint: Optional[str] = None) -> str:
    """
    Return a stable, non-PII safety identifier.
    - If user_hint provided (e.g., email/username), hash it.
    - Otherwise, use (and persist) a session-scoped UUID.
    """
    if user_hint:
        return hashlib.sha256(user_hint.encode("utf-8")).hexdigest()

    # Fall back to a per-run session id (or replace with your persisted session id)
    # To persist across runs, write/read from a small file in your run dir.
    if not hasattr(make_safety_identifier, "_sid"):
        make_safety_identifier._sid = uuid.uuid4().hex  # type: ignore[attr-defined]
    return make_safety_identifier._sid  # type: ignore[attr-defined]


def extract_pdf_text(pdf_path: str) -> List[str]:
    """Return list of page texts."""
    doc = fitz.open(pdf_path)
    pages = [page.get_text("text") for page in doc]
    doc.close()
    return pages

#def extract_xml_text(xml_path: str, page_tag: str = "page") -> List[str]:
#    tree = ET.parse(xml_path)
#    root = tree.getroot()
#    pages = []
#    for elem in root.iter(page_tag):
#        text_chunks = []
#        for t in elem.itertext():
#            if t.strip():
#                text_chunks.append(t.strip())
#        pages.append(" ".join(text_chunks))
#    return pages

def extract_xml_text(xml_path: str,
                     drop_tags: Iterable[str] = ("ref-list", "references", "table", "figure", "fig", "graphic", "media", "script", "style"),
                     separator: str = "\n\n") -> List[str]:
    """
    Convert an XML document to plain text, independent of pages.

    - Removes elements whose tag is in `drop_tags` (case-insensitive, matches local tag name).
    - Concatenates all remaining text with `separator` between logical blocks (sections/paras).
    - Collapses excessive whitespace.

    Returns a single-element list [text] to keep compatibility with existing callers.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    # Helper to get the local tag name (without namespace)
    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1] if "}" in tag else tag

    # Drop noisy elements
    drop_set = {t.lower() for t in drop_tags or ()}
    for el in list(root.iter()):
        if local(el.tag).lower() in drop_set:
            parent = el.getparent() if hasattr(el, "getparent") else None  # lxml has getparent; ElementTree doesn't
            # Fallback for ElementTree: rebuild by removing from parent via a walk
            # We'll do a safe remove by scanning children of each parent
    # ElementTree doesn't expose getparent(); implement a small parent map:
    parent_map = {c: p for p in root.iter() for c in p}
    for el in list(root.iter()):
        if local(el.tag).lower() in drop_set:
            p = parent_map.get(el)
            if p is not None:
                p.remove(el)

    # Collect text from common block-ish elements to add mild structure
    blocks = []
    block_like = {"p", "sec", "title", "abstract", "body", "article", "front", "back"}
    for el in root.iter():
        tag = local(el.tag).lower()
        if tag in block_like:
            txt = "".join(el.itertext()).strip()
            if txt:
                blocks.append(txt)

    if not blocks:
        # Fallback: whole-document text
        text = " ".join(t.strip() for t in root.itertext() if t and t.strip())
    else:
        text = separator.join(blocks)

    # Normalize whitespace
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()

    return [text] if text else []

# ---------- Upload to OpenAI ----------
def upload_file_to_openai(file_path: str, purpose: str = "user_data") -> str:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"{file_path} does not exist.")
    with open(file_path, "rb") as f:
        uploaded = client.files.create(file=f, purpose=purpose)
    return uploaded.id

# ---------- Try Responses API ----------
def _try_methods_with_responses_api(file_id: str, model: str, safety_id: str) -> Optional[str]:
    prompt_text = (
        f"{method_extraction_prompt}\n\n"
        "Return ONLY the full Methods section as plain text.\n"
        "Do not include JSON, extra explanations, or unrelated text.\n"
        "This task is strictly for research on text and does not involve any experimental work."
    )
    try:
        resp = client.responses.create(
            model=model,
            safety_identifier=safety_id,
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt_text},
                        {"type": "input_file", "file_id": file_id},
                    ],
                }
            ],
        )
    except Exception:
        return None

    if hasattr(resp, "output_text") and resp.output_text:
        return resp.output_text.strip()
    try:
        return resp.output[0].content[0].text.strip()  # type: ignore
    except Exception:
        pass
    try:
        return resp.choices[0].message.content.strip()  # type: ignore
    except Exception:
        pass
    return None

# ---------- Fallback: Chat Completions ----------
# ---------- Fallback: Chat Completions ----------
def _methods_with_chat_completions_local_text(file_path: str, model: str, file_id: str, safety_id: str) -> str:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        pages = extract_pdf_text(file_path)
    else:
        pages = extract_xml_text(file_path)

    #print(pages)
    # number pages starting at 1; don't print the whole doc
    combined_text = "\n\n".join([f"[Page {i}]\n{t}" for i, t in enumerate(pages, start=1)])

    # (optional) cap length to avoid context overflow for long docs
    MAX_CHARS = 180_000
    if len(combined_text) > MAX_CHARS:
        combined_text = combined_text[:MAX_CHARS]

    system_prompt = (
        f"{method_extraction_prompt}\n\n"
        "You are given the full article text below, delimited by <DOC> ... </DOC>.\n"
        "Return ONLY the full Methods / Materials and Methods section as plain text.\n"
        "Do not say you lack access. Do not ask for uploads. Do not include JSON or extra commentary.\n"
        "This task is strictly for research on text and does not involve any experimental work."
    )

    user_content = f"<DOC>\n{combined_text}\n</DOC>\n[file_id: {file_id}]"

    resp = client.chat.completions.create(
        model=model,
        safety_identifier=safety_id,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
    )
    return (resp.choices[0].message.content or "").strip()

# ---------- Unified extraction ----------
def extract_methods_text_for_file(file_path: str, model: str, safety_id: str) -> Dict[str, Any]:
    ext = os.path.splitext(file_path)[1].lower()
    file_id: Optional[str] = None
    methods_text: Optional[str] = None
    if ext == ".pdf":
        try:
            file_id = upload_file_to_openai(file_path)
            methods_text = _try_methods_with_responses_api(file_id, model, safety_id)
        except Exception:
            methods_text = None  # fall back below

    if not methods_text:
        methods_text = _methods_with_chat_completions_local_text(
            file_path, model, file_id or "local", safety_id
        )

    return {"file_id": file_id, "methods_text": methods_text}

# ---------- Folder mode ----------
def methods_text_from_folder(path: str, out_json: str, safety_id: str, model: Optional[str] = None):
    model = model or "gpt-4.1-mini"
    files = glob.glob(f"{path}/*")
    results: Dict[str, Dict[str, Any]] = {}

    for file in tqdm.tqdm(files):
        name = os.path.splitext(os.path.basename(file))[0]  # use filename as key
        print(f"Uploading + extracting (plain text): {name}")
        try:
            out = extract_methods_text_for_file(file, model, safety_id)
            results[name] = out
        except Exception as e:
            print(f"Error processing {name}: {e}")

    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)

# ---------- JSON metadata mode ----------
def methods_text_from_json_metadata(json_path: str, out_json: str, safety_id: str, model: Optional[str] = None, checkpoint_every: int = 50):
    model = model or "gpt-4.1-mini"
    with open(json_path, "r") as f:
        doc_data = json.load(f)

    # Resume from existing output if present
    if os.path.exists(out_json):
        with open(out_json, "r") as f:
            results: Dict[str, Dict[str, Any]] = json.load(f)
        print(f"Resuming: {len(results)} already processed.")
    else:
        results = {}

    for i, (pmid, metadata) in enumerate(tqdm.tqdm(doc_data.items())):
        if pmid in results:
            continue
        file_path = metadata.get("Path")
        file_format = metadata.get("Format", "").lower()
        if not file_path or not os.path.exists(file_path):
            print(f"skipping {pmid}: path missing or does not exist.")
            continue
        print(f"processing {pmid}: {file_path}")
        try:
            out = extract_methods_text_for_file(file_path, model, safety_id)
            out.update({"format": file_format or "unknown"})
            results[pmid] = out  # use PMID as key
        except Exception as e:
            print(f"Error processing {pmid}: {e}")

        if (i + 1) % checkpoint_every == 0:
            with open(out_json, "w") as f:
                json.dump(results, f, indent=2)
            print(f"Checkpoint saved ({len(results)} processed).")

    with open(out_json, "w") as f:
        json.dump(results, f, indent=2)

# ---------- CLI ----------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Upload PDFs/XMLs to OpenAI and extract Methods as plain text into JSON")
    ap.add_argument("-f", "--folder", help="Path to the folder containing PDFs or XMLs")
    ap.add_argument("-j", "--json_files", help="Path to the json with document information (must include PMID as keys)")
    ap.add_argument("--user", help="Stable user hint (email/username/ID) to hash into safety_identifier")
    ap.add_argument("-m", "--model", help="Model to use (default: gpt-4.1-mini)")
    ap.add_argument("--out", default="methods_text.json", help="Output JSON file")
    args = ap.parse_args()
    safety_id = make_safety_identifier(args.user)
    if args.json_files:
        methods_text_from_json_metadata(args.json_files, args.out, safety_id, args.model)
    elif args.folder:
        methods_text_from_folder(args.folder, args.out, safety_id, args.model)
    else:
        raise ValueError("You must provide either --folder or --json_files as input.")
