import os
import json
import argparse
import re
from rouge_score import rouge_scorer
import sacrebleu
from nltk.translate.meteor_score import meteor_score
from nltk.translate.bleu_score import sentence_bleu, SmoothingFunction
from nltk.tokenize import word_tokenize
from bert_score import score
import nltk
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import spacy
from tqdm import tqdm

from evaluation_by_llm_2 import load_json

# Ensure NLTK tokenizer/corpora are available (safe no-op if already present)
for pkg, path in [
    ("punkt", "tokenizers/punkt"),
    ("wordnet", "corpora/wordnet"),
    ("omw-1.4", "corpora/omw-1.4"),
    ("punkt_tab", "tokenizers/punkt_tab")
]:
    try:
        nltk.data.find(path)
    except LookupError:
        nltk.download(pkg, quiet=True)

# Cache spaCy model so it's not reloaded on every call
_SPACY = None
def _nlp():
    global _SPACY
    if _SPACY is None:
        try:
            _SPACY = spacy.load("en_core_web_sm")
        except Exception as e:
            raise RuntimeError(
                "spaCy model 'en_core_web_sm' not found. Install with:\n"
                "python -m spacy download en_core_web_sm"
            ) from e
    return _SPACY

def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()

def norm_ent_text(t: str) -> str:
    return normalize(t).lower()

def ents_as_set(doc, include_label=True, normalize_text=True):
    if include_label:
        if normalize_text:
            return {(norm_ent_text(ent.text), ent.label_) for ent in doc.ents}
        else:
            return {(ent.text, ent.label_) for ent in doc.ents}
    else:
        if normalize_text:
            return {norm_ent_text(ent.text) for ent in doc.ents}
        else:
            return {ent.text for ent in doc.ents}

def calculate_bleu(sys: str, ref: str) -> dict:
    bleu_weights = (1, 0, 0, 0)
    ref_tok = word_tokenize(ref) if ref else []
    hyp_tok = word_tokenize(sys) if sys else []
    smoother = SmoothingFunction().method1

    # If both are empty, define BLEU as 1.0 (identical empties); if one empty, 0.0
    if not ref_tok and not hyp_tok:
        return 1.0
    if not ref_tok or not hyp_tok:
        return 0.0

    return {"bleu": float(sentence_bleu([ref_tok], hyp_tok, weights=bleu_weights, smoothing_function=smoother))*100}


def calculate_meteor(sys: str, ref: str) -> dict:
    if not sys and not ref:
        return {"meteor": 100.0}

    try:
        hyp_tokens = word_tokenize(sys or "")
        ref_tokens = word_tokenize(ref or "")
        m = meteor_score([ref_tokens], hyp_tokens) * 100.0
    except TypeError:
        m = meteor_score([ref or ""], sys or "") * 100.0

    return {"meteor": float(m)}

def calculate_ner(sys: str, ref: str) -> dict:
    nlp = _nlp()
    ref_ents = ents_as_set(nlp(ref), include_label=True, normalize_text=True)
    sys_ents = ents_as_set(nlp(sys), include_label=True, normalize_text=True)

    tp = len(ref_ents & sys_ents)
    fp = len(sys_ents - ref_ents)
    fn = len(ref_ents - sys_ents)

    prec = tp / (tp + fp) if (tp + fp) else (1.0 if len(ref_ents) == 0 and len(sys_ents) == 0 else 0.0)
    rec  = tp / (tp + fn) if (tp + fn) else (1.0 if len(ref_ents) == 0 and len(sys_ents) == 0 else 0.0)
    f1   = (2 * prec * rec / (prec + rec)) if (prec + rec) else (1.0 if len(ref_ents) == 0 and len(sys_ents) == 0 else 0.0)
    return {"precision": prec, "recall": rec, "ner_f1": f1, "ner_tp": tp, "ner_fp": fp, "ner_fn": fn}

def calculate_cosine_similarity(sys: str, ref: str) -> dict:
    if not ref and not sys:
        cos_sim = 1.0
    elif not ref or not sys:
        cos_sim = 0.0
    else:
        vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), use_idf=True,
                              sublinear_tf=True, norm="l2", min_df=1)
        X = vec.fit_transform([ref, sys])
        cos_sim = float(cosine_similarity(X[0], X[1])[0, 0])
    return {"cosine_similarity": cos_sim}

def calculate_rouge(sys: str, ref: str) -> dict:
    scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeLsum"], use_stemmer=True)
    scores = scorer.score(ref, sys)  # (target/ref, prediction/sys)
    r1, r2, rL = scores["rouge1"], scores["rouge2"], scores["rougeLsum"]
    return {
        "rouge1_p": float(r1.precision), "rouge1_r": float(r1.recall), "rouge1_f": float(r1.fmeasure),
        "rouge2_p": float(r2.precision), "rouge2_r": float(r2.recall), "rouge2_f": float(r2.fmeasure),
        "rougeL_p": float(rL.precision), "rougeL_r": float(rL.recall), "rougeL_f": float(rL.fmeasure)
    }

def calculate_bert_score(
    sys: str,
    ref: str,
    model_type: str = "microsoft/deberta-xlarge-mnli",
    prefix: str = "bertscore",
) -> dict:
    P, R, F1 = score(
        [sys], [ref],
        lang="en",
        model_type=model_type,
        rescale_with_baseline=True,
    )
    return {
        f"{prefix}_p": float(P[0]),
        f"{prefix}_r": float(R[0]),
        f"{prefix}_f1": float(F1[0]),
    }

def calculate_metrics(sys: str, ref: str) -> dict:
    sys_n = normalize(sys)
    ref_n = normalize(ref)
    results = {}

    def _safe_update(fn, *args, label=None, **kwargs):
        try:
            out = fn(*args, **kwargs)
            results.update(out)
        except Exception as e:
            results[(label or fn.__name__) + "_error"] = str(e)

    _safe_update(calculate_bleu, sys_n, ref_n, label="bleu")
    _safe_update(calculate_meteor, sys_n, ref_n, label="meteor")
    _safe_update(calculate_rouge, sys_n, ref_n, label="rouge")
    _safe_update(calculate_cosine_similarity, sys_n, ref_n, label="cosine")
    _safe_update(calculate_ner, sys_n, ref_n, label="ner")
    _safe_update(calculate_bert_score, sys_n, ref_n, label="bertscore")
    _safe_update(calculate_bert_score, sys_n, ref_n, model_type="allenai/scibert_scivocab_uncased", label="bertscore_scibert")

    return results

def check_json_keys(json_gt_path, json_llm_path):
    gt = load_json(json_gt_path)
    json_jl = load_json(json_llm_path)

    gt_keys = set(gt.keys())
    llm_keys = set(json_jl.keys())
    shared_keys = gt_keys & llm_keys
    gt_only_keys = gt_keys - llm_keys
    llm_only_keys = llm_keys - gt_keys
    return gt, json_jl, shared_keys, gt_only_keys, llm_only_keys

def calculate_method_extraction(gt, json_jl, shared_keys, gt_only_keys, llm_only_keys, outpath):
    # If outpath includes a directory, ensure it exists
    d = os.path.dirname(outpath)
    if d:
        os.makedirs(d, exist_ok=True)

    results = {}

    for key in tqdm(shared_keys, desc="Processing shared keys"):
        text_gt = normalize(gt.get(key, {}).get("Materials and Methods"))
        text_jl = normalize(json_jl.get(key, {}).get("methods_text"))

        metrics = calculate_metrics(text_jl, text_gt)
        metrics["len_gt"] = len(text_gt or "")
        metrics["len_jl"] = len(text_jl or "")
        metrics["GT"] = text_gt
        metrics["LLM"] = text_jl
        results[key] = metrics

    for key in tqdm(gt_only_keys, desc="Only in GT"):
        results[key] = {"error": "Key not found in LLM response"}

    for key in tqdm(llm_only_keys, desc="Only in LLM"):
        results[key] = {"error": "Key not found in ground truth"}

    with open(outpath, "w") as f:
        json.dump(results, f, indent=2)

    print(f"Metrics saved to: {outpath}")
    print(f"Processed {len(results)} entries.")

def calculate_purification_extraction(json_jl, outpath):
    # If outpath includes a directory, ensure it exists
    d = os.path.dirname(outpath)
    if d:
        os.makedirs(d, exist_ok=True)

    results = {}

    fields = [
        'enzyme_name','organism_source','strain','expression_strain','plasmid',
        'molecular_weight','medium_name','inducer','induction_temperature',
        'lysis_buffer','elution_buffer','desalting_process'
    ]

    for paper_id, node in tqdm(json_jl.items(), desc="Procesing Files"):
        pairs = node.get("evaluated_protein_pairs", [])
        if not isinstance(pairs, list):
            # Defensive: if structure is unexpected, record an error and continue
            results[paper_id] = {"error": "evaluated_protein_pairs not a list"}
            continue
        
        paper_res = {}
        pairwise_results = []
        for idx, pair in enumerate(pairs):
            gt_prot  = pair.get("gt_protein", {})  or {}
            llm_prot = pair.get("llm_protein", {}) or {}

            field_res = {}
            for field in fields:
                text_gt = normalize(gt_prot.get(field) or "Not mentioned")
                if text_gt == "Not Mentioned":
                    text_gt = "Not mentioned"
                text_jl = normalize(llm_prot.get(field) or "Not mentioned")

                metrics = calculate_metrics(text_jl, text_gt)
                metrics["GT"]  = text_gt
                metrics["LLM"] = text_jl
                field_res[field] = metrics

            pairwise_results.append({
                "gt_protein": gt_prot,
                "llm_protein": llm_prot,
                "evaluation_result": field_res
            })
        results[paper_id] = {"evaluated_protein_pairs": pairwise_results}

    with open(outpath, "w") as f:
        json.dump(results, f, indent=2)

    print(f"Metrics saved to: {outpath}")
    print(f"Processed {len(results)} entries.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Calculate metrics of method sections between Ground truths and extracted with LLMs"
    )
    ap.add_argument("-j", "--json_gt", required=False,
                    help="Path to the JSON with document information (Ground Truths)")
    ap.add_argument("-jl", "--json_llm", required=True,
                    help="Path to the JSON with document information (From LLM pipeline)")
    ap.add_argument("-o", "--output", required=True,
                    help="Output JSON file path (e.g., out/metrics_methods_summary.json)")
    ap.add_argument("-t", "--type", help="Type of analysis: Extraction or Purification", required=True)
    args = ap.parse_args()


    if args.type == "Extraction":
        gt, json_jl, shared_keys, gt_only_keys, llm_only_keys = check_json_keys(args.json_gt, args.json_llm)
        calculate_method_extraction(gt, json_jl, shared_keys, gt_only_keys, llm_only_keys, args.output)
    elif args.type == "Purification":
        json_jl = load_json(args.json_llm)
        calculate_purification_extraction(json_jl, args.output)
    else:
        raise SystemExit("Error: --type must be either 'Extraction' or 'Purification'.")
