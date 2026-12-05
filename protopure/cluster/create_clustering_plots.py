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
import re
import argparse
from tqdm import tqdm
from evaluation_by_llm_2 import load_json
from sentence_transformers import SentenceTransformer, util
import pickle
import umap.umap_ as umap
import plotly.express as px
import pandas as pd
import numpy as np
from sklearn.metrics import silhouette_score, davies_bouldin_score
from sklearn.manifold import MDS
from sklearn.metrics.pairwise import cosine_similarity


def sanitize_for_filename(text: str) -> str:
    """Replace characters that are problematic in filenames."""
    text = text.strip().lower()
    text = re.sub(r'\s+', '_', text)                  # spaces -> underscores
    text = re.sub(r'[^0-9a-zA-Z_\-]+', '', text)      # keep only safe chars
    return text or "unknown"

def create_ag_parser():
    parser = argparse.ArgumentParser(description="Script to create and make clusters of embeddings from the extraction pipeline")
    parser.add_argument("-j", "--json", type=str, required=True, help="One or more JSON files with extraction results")
    parser.add_argument("-o","--output", type=str, required=True,help="Path/name of the output (file or directory)")
    parser.add_argument("-m", "--model", type=str, default="neuml/pubmedbert-base-embeddings", help="name of the Embedding model to use from SentenceTransformer Library")
    parser.add_argument("--clustering", action='store_true', help="Whether to perform clustering")
    parser.add_argument("-min", "--min_community_size", type=int, default=25 ,help="The minimum number of elements to consider a cluster")
    parser.add_argument("-t", "--threshold", type=float,default=0.75 ,help="The threshold to determine the similarity to be included in a cluster")
    return parser

def calculate_embeddings(json_file, model, output):
    data = load_json(json_file)
    model_ = SentenceTransformer(f"{model}")

    records = []
    texts = []

    for key, entry in tqdm(data.items(), desc="Processing Files"):
        proteins = entry.get("proteins", [])
        for i, protein in enumerate(proteins):
            for field, val in protein.items():
                if val is None:
                    continue
                # Optional: if val is not a string, cast to string
                if not isinstance(val, str):
                    val = str(val)

                records.append({
                    "key": key,
                    "protein_index": i,
                    "field": field,
                    "value": val
                })
                texts.append(val)

    embeddings = model_.encode(
        texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    with open(f"{output}.pkl", "wb") as f:
        pickle.dump({
            "records": records,
            "embeddings": embeddings
        }, f)

    return embeddings, records

def plot_histogram_for_field(df_field: pd.DataFrame, out_prefix: str, field_name: str):
    """Histogram of cluster sizes for a single field."""
    counts = (
        df_field.groupby("cluster_code")
        .agg(
            count=("cluster_code", "size"),
            cluster_label_short=("cluster_label_short", "first"),
        )
        .reset_index()
        .sort_values("cluster_code")
    )

    fig = px.bar(
        counts,
        x="cluster_code",
        y="count",
        title=f"Cluster distribution for field = {field_name}",
        hover_data=["cluster_label_short"]
    )
    fig.update_layout(
        xaxis_title="cluster_code",
        yaxis_title="Count",
        bargap=0.2,
    )

    field_safe = sanitize_for_filename(str(field_name))
    html_path = f"{out_prefix}_clusters_distribution_{field_safe}.html"
    png_path = f"{out_prefix}_clusters_distribution_{field_safe}.png"
    svg_path = f"{out_prefix}_clusters_distribution_{field_safe}.svg"

    fig.write_html(html_path)
    # NOTE: requires kaleido installed for write_image
    fig.write_image(png_path, scale=3, width=1600, height=900)
    fig.write_image(svg_path, scale=3, width=1600, height=900)

    print(f"Saved: {html_path}")
    print(f"Saved: {png_path}")
    print(f"Saved: {svg_path}")

def compute_cluster_metrics(X: np.ndarray, labels: np.ndarray):
    """
    Compute silhouette (cosine) and Davies–Bouldin for non-noise points.
    Returns dict.
    """
    mask = labels != -1
    Xn = X[mask]
    yn = labels[mask]

    n_used = Xn.shape[0]
    n_clusters = len(np.unique(yn))

    if n_used < 3 or n_clusters < 2:
        return {
            "n_used": n_used,
            "n_clusters": n_clusters,
            "silhouette_cosine": np.nan,
            "davies_bouldin": np.nan,
        }

    sil = silhouette_score(Xn, yn, metric="cosine")
    db = davies_bouldin_score(Xn, yn)

    return {
        "n_used": n_used,
        "n_clusters": n_clusters,
        "silhouette_cosine": float(sil),
        "davies_bouldin": float(db),
    }


def cluster_and_plot_by_field(
    embeddings: np.ndarray,
    records: list,
    min_community_size: int = 25,
    threshold: float = 0.75,
    random_state: int = 42,
    out_prefix: str = "clusters"
):
    """
    Perform clustering separately for each `field` and generate:
      - UMAP+plotly html per field
      - csv per field
      - histogram per field
    """
    base_df = pd.DataFrame({
        "idx": np.arange(len(records)),
        "key": [r["key"] for r in records],
        "protein_index": [r["protein_index"] for r in records],
        "field": [r["field"] for r in records],
        "value": [r["value"] for r in records],
    })

    all_outputs = []
    metrics_rows = []

    for field_name, df_f in base_df.groupby("field"):
        idxs = df_f["idx"].to_numpy()
        if len(idxs) < max(2, min_community_size):
            print(f"[SKIP] field='{field_name}' has only {len(idxs)} items (< min_community_size={min_community_size}).")
            continue

        emb_f = embeddings[idxs]

        clusters = util.community_detection(
            emb_f,
            min_community_size=min_community_size,
            threshold=threshold,
            show_progress_bar=True
        )

        n_samples = emb_f.shape[0]
        labels = np.full(n_samples, -1, dtype=int)
        cluster_rep_idx = np.full(n_samples, -1, dtype=int)
        for cluster in clusters:
            rep = int(min(cluster))
            for idx in cluster:
                labels[idx] = rep
                cluster_rep_idx[idx] = rep

        #calcualte metrics
        metrics = compute_cluster_metrics(emb_f, labels)
        metrics_rows.append({
            "field": field_name,
            "n_total": int(len(emb_f)),
            **metrics,
            "min_community_size": min_community_size,
            "threshold": threshold,
        })
        print(
            f"[METRICS] field='{field_name}' "
            f"clusters={metrics['n_clusters']} "
            f"silhouette={metrics['silhouette_cosine']:.3f} "
            f"davies_bouldin={metrics['davies_bouldin']:.3f}"
        )


        # UMAP's default spectral initialisation solves for n_components+1
        # eigenvectors and raises "k >= N" when a field has only a handful of
        # values (as on the shipped 3-paper test table).  Fall back to a random
        # init there.  n_neighbors=min(15, n-1) equals UMAP's own default of 15
        # for any field with >16 values, so corpus-scale runs -- and therefore
        # the published figures -- are unaffected.
        if n_samples < 4:
            # UMAP cannot build a neighbour graph from 2-3 points at all (the
            # fuzzy simplicial set comes out empty).  Use PCA so the field still
            # gets a 2-D layout and a CSV instead of aborting the whole run.
            from sklearn.decomposition import PCA
            comps = PCA(n_components=min(2, n_samples - 1),
                        random_state=random_state).fit_transform(emb_f)
            emb_2d = np.zeros((n_samples, 2), dtype=float)
            emb_2d[:, :comps.shape[1]] = comps
            print(f"[LAYOUT] field='{field_name}' has {n_samples} items; "
                  f"laid out with PCA (UMAP needs >=4).")
        else:
            umap_kwargs = dict(
                n_components=2,
                n_neighbors=min(15, max(2, n_samples - 1)),
                random_state=random_state,
                verbose=True,
            )
            if n_samples < 10:
                umap_kwargs["init"] = "random"
                print(f"[LAYOUT] field='{field_name}' has {n_samples} items; "
                      f"UMAP with random init instead of spectral.")
            reducer = umap.UMAP(**umap_kwargs)
            emb_2d = reducer.fit_transform(emb_f)

        df_out = df_f.copy()
        df_out["x"] = emb_2d[:, 0]
        df_out["y"] = emb_2d[:, 1]
        df_out["cluster_id"] = labels

        # Save interactive plot
        field_safe = sanitize_for_filename(str(field_name))
        html_path = f"{out_prefix}_{field_safe}_cluster.html"
        svg_path = f"{out_prefix}_{field_safe}_cluster.svg"
        
        df_out["cluster_rep_idx"] = cluster_rep_idx
        df_out["cluster_label"] = np.where(
            df_out["cluster_rep_idx"] >= 0,
            df_out["cluster_rep_idx"].map(lambda i: df_out.iloc[int(i)]["value"]),
            "NOISE"
        )
        df_out["cluster_label_short"] = df_out["cluster_label"].astype(str).str.slice(0, 80)
        df_out["cluster_code"] = pd.factorize(df_out["cluster_label"])[0]
        df_out.loc[df_out["cluster_label"] == "NOISE", "cluster_code"] = np.nan


        fig = px.scatter(
            df_out,
            x="x",
            y="y",
            color="cluster_code",
            color_continuous_scale="Turbo",
            hover_data=["key", "protein_index", "field", "value", "cluster_label_short", "cluster_rep_idx"],
            opacity=0.7,
            width=900,
            height=900,
            title=f"UMAP projection (field={field_name}) with community clusters"
        )
        fig.update_layout(
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False)
        )
        fig.write_html(html_path, include_plotlyjs="cdn")
        fig.write_image(svg_path)      # SVG
        print(f"Saved interactive plot to {html_path}")

        # Save CSV
        csv_path = f"{out_prefix}_{field_safe}.csv"
        df_out.drop(columns=["idx"]).to_csv(csv_path, index=False)
        print(f"Saved CSV to {csv_path}")

        # Histogram per field
        plot_histogram_for_field(df_out, out_prefix, field_name)

        all_outputs.append(df_out.drop(columns=["idx"]))

    df_metrics = pd.DataFrame(metrics_rows)
    metrics_path = f"{out_prefix}_FIELD_CLUSTER_METRICS.csv"
    if not df_metrics.empty:
        df_metrics = df_metrics.sort_values("silhouette_cosine", ascending=False)
        df_metrics.to_csv(metrics_path, index=False)
        print(f"Saved cluster metrics to {metrics_path}")
    else:
        df_metrics.to_csv(metrics_path, index=False)
        print(f"[WARN] No fields produced metrics. Wrote empty metrics file to {metrics_path}")

    # Combined dataframe across all fields (only those processed)
    if all_outputs:
        df_all = pd.concat(all_outputs, ignore_index=True)
        df_all.to_csv(f"{out_prefix}_ALL_FIELDS.csv", index=False)
        print(f"Saved combined CSV to {out_prefix}_ALL_FIELDS.csv")
        return df_all

    return pd.DataFrame()

if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()

    embeddings, records = calculate_embeddings(args.json, args.model, args.output)

    if args.clustering:
        df_all = cluster_and_plot_by_field(
            embeddings,
            records,
            min_community_size=args.min_community_size,
            threshold=args.threshold,
            random_state=42,
            out_prefix=args.output
        )
