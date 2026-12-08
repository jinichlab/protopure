#!/usr/bin/env python3
"""Upload the ProtoPure data deposit to Zenodo.

Creates (or resumes) a Zenodo deposition, uploads every file in
submission_data/, verifies each one against the MD5 Zenodo computed, and prints
the reserved DOI.

It deliberately does NOT publish. Publishing is irreversible -- the files can
never be changed again under that DOI -- so the last step is yours, in the
browser, after you have looked at the landing page.

Usage
-----
    # always rehearse on the sandbox first; it is a throwaway copy of Zenodo
    python zenodo_upload.py --sandbox

    # the real thing
    python zenodo_upload.py

    # add a file / fix metadata on a deposition that already exists
    python zenodo_upload.py --deposition 1234567

    # link the record to the code archive and the paper once those exist
    python zenodo_upload.py --code-doi 10.5281/zenodo.XXXXXXX \
                            --article-doi 10.1016/j.xxxxx.2026.xxxxxx

Token
-----
A personal access token with scope `deposit:write` (and `deposit:actions` if you
later publish from the API). Get one at zenodo.org/account/settings/applications
-- and a SEPARATE one at sandbox.zenodo.org, the two are not interchangeable.

Put it in a file rather than on the command line, so it stays out of your shell
history and out of `ps`:

    install -m 600 /dev/null ~/.zenodo_token
    $EDITOR ~/.zenodo_token          # paste the token, nothing else
    install -m 600 /dev/null ~/.zenodo_token_sandbox

The script refuses to read a token file that is group- or world-readable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DATA = HERE / "submission_data"
ZENODO_JSON = HERE / ".zenodo.json"

TITLE = ("ProtoPure: extracted protein purification conditions, field-value "
         "clusters and sentence embeddings")

DESCRIPTION = """\
<p>Data deposit for <em>ProtoPure: Literature Mining and Analysis of Protein
Purification Protocols at Proteome Scale</em>.</p>

<p>ProtoPure mines protein purification protocols from the primary literature:
it retrieves publications associated with UniProt entries, classifies those that
report purification protocols, extracts the methods section, reconstructs the
conditions against a structured twelve-field schema with a large language model,
and groups semantically equivalent conditions using contextual biological
sentence embeddings.</p>

<p>This record contains:</p>
<ul>
<li><strong>Purification records</strong> &mdash; 12,179 protein records from
4,539 publications, with the twelve extracted fields, as JSON (keyed by PubMed
ID), as a flat CSV, and as a second JSON with UniProt annotation (accession, EC
number, protein family, localization, keywords, cofactors, length, mass) joined
on.</li>
<li><strong>Field-value clusters</strong> &mdash; 96,270 extracted strings with
their cluster assignment and representative label, for the configuration used in
every analysis in the paper (BioSimCSE-BioLinkBERT-BASE, minimum community size
2, cosine threshold 0.9).</li>
<li><strong>Sentence embeddings</strong> &mdash; one file per encoder for all
fourteen encoders evaluated in the grid search, 38,408 vectors each (one per
distinct value string), L2-normalised, in <code>.npz</code> that opens with
<code>allow_pickle=False</code>.</li>
<li><strong>Grid-search metrics</strong> &mdash; silhouette, Davies&ndash;Bouldin,
cluster counts and entropy for every (model, minimum community size, threshold,
field) cell.</li>
<li><strong>Corpus manifest</strong> &mdash; the 10,521 publications the pipeline
screened, with bibliographic metadata and the screening funnel per collection.
Bibliographic metadata only; no full text is redistributed.</li>
</ul>

<p><code>README.md</code> in this record documents every file, the twelve fields,
how to join the embeddings to the cluster table, and how to reproduce the
screening funnel. The records are also browsable interactively at
<a href="https://huggingface.co/spaces/richiam/ProtoPure">huggingface.co/spaces/richiam/ProtoPure</a>.</p>
"""


def explain(r, what: str) -> None:
    """Raise with the server's own message; a bare status code says too little."""
    if r.ok:
        return
    body = ""
    try:
        j = r.json()
        body = j.get("message") or ""
        for e in j.get("errors") or []:
            body += f"\n    {e.get('field', '?')}: {e.get('message', '')}"
        if not body:
            body = json.dumps(j)[:1500]
    except Exception:
        body = r.text[:1500]
    hint = ""
    if r.status_code in (401, 403):
        hint = ("\n\nA 401/403 here is almost always one of:\n"
                "  1. the token is missing the `deposit:write` scope -- the "
                "scope boxes must be\n     ticked when the token is created; "
                "editing them afterwards is not enough,\n     create a fresh "
                "token instead\n"
                "  2. the token belongs to the other host -- sandbox.zenodo.org "
                "and zenodo.org\n     issue separate tokens that are not "
                "interchangeable\n"
                "  3. the account's email address has never been confirmed, "
                "which blocks\n     deposit creation while leaving reads "
                "working\n")
    sys.exit(f"{what} failed: HTTP {r.status_code}\n  {body}{hint}")


def read_token(path: Path) -> str:
    if not path.exists():
        sys.exit(f"no token file at {path}\n"
                 "    install -m 600 /dev/null " + str(path) + "\n"
                 "    then paste a deposit:write token into it")
    mode = path.stat().st_mode
    if mode & (stat.S_IRGRP | stat.S_IROTH):
        sys.exit(f"{path} is readable by group or others ({oct(stat.S_IMODE(mode))});\n"
                 f"    chmod 600 {path}")
    tok = path.read_text().strip()
    if not tok:
        sys.exit(f"{path} is empty")
    return tok


def md5(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def creators() -> list[dict]:
    """Reuse the author block from .zenodo.json so there is one source of truth."""
    if not ZENODO_JSON.exists():
        sys.exit(f"{ZENODO_JSON} not found; it holds the author list")
    return json.loads(ZENODO_JSON.read_text())["creators"]


def metadata(args) -> dict:
    rel = [{"identifier": "https://huggingface.co/spaces/richiam/ProtoPure",
            "relation": "isIdenticalTo", "resource_type": "other"},
           {"identifier": "https://github.com/jinichlab/llm_extractor",
            "relation": "isSupplementTo", "resource_type": "software"}]
    if args.code_doi:
        rel.append({"identifier": args.code_doi, "relation": "isSupplementTo",
                    "resource_type": "software"})
    if args.article_doi:
        rel.append({"identifier": args.article_doi, "relation": "isSupplementTo",
                    "resource_type": "publication-article"})
    return {
        "upload_type": "dataset",
        "title": TITLE,
        "description": DESCRIPTION,
        "creators": creators(),
        "access_right": "open",
        "license": "cc-by-4.0",
        "version": args.version,
        "language": "eng",
        "keywords": ["protein purification", "literature mining",
                     "information extraction", "large language models",
                     "sentence embeddings", "proteome-scale analysis",
                     "UniProt", "protein expression", "chromatography"],
        "related_identifiers": rel,
        "notes": ("Supported by the HHMI Hanna Gray Fellowship and the NIH FIRST "
                  "Program Fellowship (U54CA272220)."),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DATA,
                    help="directory to upload (default: submission_data/)")
    ap.add_argument("--sandbox", action="store_true",
                    help="use sandbox.zenodo.org -- do this first")
    ap.add_argument("--deposition", type=int,
                    help="resume an existing draft instead of creating one")
    ap.add_argument("--token-file", type=Path,
                    help="default ~/.zenodo_token, or ~/.zenodo_token_sandbox")
    ap.add_argument("--version", default="1.0.0")
    ap.add_argument("--code-doi", help="DOI of the GitHub release archive")
    ap.add_argument("--article-doi", help="DOI of the published article")
    ap.add_argument("--dry-run", action="store_true",
                    help="print what would be uploaded and exit")
    ap.add_argument("--check", action="store_true",
                    help="test the token against the API and exit")
    ap.add_argument("--list", action="store_true",
                    help="list your depositions with their DOIs and exit")
    args = ap.parse_args()

    base = "https://sandbox.zenodo.org" if args.sandbox else "https://zenodo.org"
    tf = args.token_file or Path.home() / (
        ".zenodo_token_sandbox" if args.sandbox else ".zenodo_token")

    files = sorted((p for p in args.dir.rglob("*") if p.is_file()),
                   key=lambda p: (p.stat().st_size, p.name))
    if not files:
        sys.exit(f"no files under {args.dir}")

    # Zenodo records are flat. Two files in different subdirectories that share
    # a basename would silently overwrite each other, so check before uploading.
    names: dict[str, Path] = {}
    for p in files:
        if p.name in names:
            sys.exit(f"name collision in a flat record: {p} and {names[p.name]}")
        names[p.name] = p

    total = sum(p.stat().st_size for p in files)
    print(f"{base}")
    print(f"{len(files)} files, {total / 2**20:,.0f} MiB from {args.dir}")
    if args.dry_run:
        for p in files:
            print(f"  {p.stat().st_size / 2**20:8.1f} MiB  {p.name}"
                  f"{'   (from ' + str(p.parent.name) + '/)' if p.parent != args.dir else ''}")
        return 0

    token = read_token(tf)
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {token}"
    print(f"token       : {tf} ({len(token)} chars)")

    if args.list:
        r = s.get(f"{base}/api/deposit/depositions",
                  params={"size": 50, "sort": "mostrecent"}, timeout=60)
        explain(r, "listing your depositions")
        deps = r.json()
        if not deps:
            print("no depositions on this account")
            return 0
        print(f"\n{'id':>10s}  {'state':9s}  {'files':>14s}  {'DOI':28s}  title")
        for d in deps:
            m = d.get("metadata", {}) or {}
            doi = (d.get("doi") or (m.get("prereserve_doi") or {}).get("doi")
                   or "(none reserved)")
            state = "published" if d.get("submitted") else "DRAFT"
            # the LIST response omits the files array; ask the deposition's own
            # files endpoint, or this silently reports every record as empty
            fr = s.get(f"{base}/api/deposit/depositions/{d['id']}/files",
                       timeout=60)
            if fr.ok:
                fl = fr.json()
                sz = sum(x.get("filesize") or 0 for x in fl) / 2**20
                files = f"{len(fl):3d}, {sz:7,.0f} MiB"
            else:
                files = f"  (HTTP {fr.status_code})"
            print(f"{d['id']:>10d}  {state:9s}  {files:>14s}  "
                  f"{doi:28s}  {str(m.get('title'))[:52]}")
            print(f"{'':10s}  {d['links'].get('html', '')}")
        print("\nA reserved DOI is already final: it activates on publish and "
              "can be cited now.")
        return 0

    if args.check:
        # Zenodo treats an unrecognised token as an anonymous request and
        # answers 403, exactly as it answers a recognised-but-unscoped token.
        # So probe both hosts, and compare against a deliberately bogus token:
        # if ours behaves like the bogus one, it is not being recognised at all
        # (wrong host, truncated paste), rather than lacking a scope.
        ep = "/api/deposit/depositions"
        print()
        for host in ("https://zenodo.org", "https://sandbox.zenodo.org"):
            out = []
            for label, hdr in (("your token", {"Authorization": f"Bearer {token}"}),
                               ("bogus token", {"Authorization": "Bearer " + "0" * 60}),
                               ("no token", {})):
                try:
                    rr = requests.get(host + ep, headers=hdr,
                                      params={"size": 1}, timeout=30)
                    out.append((label, rr.status_code))
                except Exception as e:
                    out.append((label, type(e).__name__))
            res = ", ".join(f"{l}={c}" for l, c in out)
            mine = out[0][1]
            same = mine == out[1][1]
            verdict = ("NOT RECOGNISED here (same answer as a bogus token)"
                       if same and mine != 200 else
                       "RECOGNISED, but refused -> scope or unconfirmed email"
                       if mine != 200 else "WORKS")
            mark = "<==" if mine == 200 else "   "
            print(f"{mark} {host:30s} {res:46s} {verdict}")
        print()
        if len(token) != 64:
            print(f"note: the token is {len(token)} characters. Zenodo personal "
                  "access tokens are\n      longer; a short one usually means "
                  "the paste was truncated or wrapped.\n      Re-copy it and "
                  "check the file holds one line and nothing else.")
        return 0

    # ── deposition ──────────────────────────────────────────────────────────
    if args.deposition:
        r = s.get(f"{base}/api/deposit/depositions/{args.deposition}", timeout=60)
        if r.status_code == 404:
            sys.exit(f"deposition {args.deposition} not found on {base} "
                     "(sandbox and production are separate)")
        r.raise_for_status()
        dep = r.json()
        print(f"resuming draft {dep['id']}")
    else:
        r = s.post(f"{base}/api/deposit/depositions", json={}, timeout=60)
        explain(r, "creating the draft")
        dep = r.json()
        print(f"created draft {dep['id']}")

    if dep.get("submitted"):
        sys.exit(f"deposition {dep['id']} is already published; to change it, "
                 "start a new version from the web interface")

    meta = metadata(args)
    meta["prereserve_doi"] = True        # so the paper can cite it before publish
    r = s.put(f"{base}/api/deposit/depositions/{dep['id']}",
              json={"metadata": meta}, timeout=60)
    explain(r, "setting the metadata")
    dep = r.json()
    print("metadata set")

    # ── files ───────────────────────────────────────────────────────────────
    bucket = dep["links"]["bucket"]
    r = s.get(f"{base}/api/deposit/depositions/{dep['id']}/files", timeout=60)
    r.raise_for_status()
    have = {f["filename"]: f.get("checksum", "").replace("md5:", "")
            for f in r.json()}

    for p in files:
        size = p.stat().st_size
        local = md5(p)
        if have.get(p.name) == local:
            print(f"  = {p.name}  ({size / 2**20:,.1f} MiB, already uploaded)")
            continue
        if p.name in have:
            print(f"  ! {p.name} is on the record with a different checksum; "
                  "delete it in the web interface first, then rerun")
            continue
        print(f"  > {p.name}  ({size / 2**20:,.1f} MiB) ...", end="", flush=True)
        with p.open("rb") as fh:                      # streamed, never read whole
            r = s.put(f"{bucket}/{p.name}", data=fh, timeout=(30, 1800))
        if not r.ok:
            print()
            print(r.text[:2000], file=sys.stderr)
            r.raise_for_status()
        remote = r.json().get("checksum", "").replace("md5:", "")
        if remote != local:
            sys.exit(f"\nchecksum mismatch for {p.name}: "
                     f"local {local} != zenodo {remote}")
        print(" ok, md5 verified")

    # ── report ──────────────────────────────────────────────────────────────
    r = s.get(f"{base}/api/deposit/depositions/{dep['id']}", timeout=60)
    r.raise_for_status()
    dep = r.json()
    doi = (dep.get("metadata", {}).get("prereserve_doi") or {}).get("doi") \
        or dep.get("doi") or "(not reserved)"
    print(f"\nreserved DOI : {doi}")
    print(f"draft        : {dep['links'].get('html', base)}")
    print(f"files on rec : {len(dep.get('files', []))}")
    print("\nNOT published. Open the draft, check the landing page and the file "
          "list, then press Publish there.\nPublishing is irreversible: the "
          "files can never be changed under that DOI afterwards.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
