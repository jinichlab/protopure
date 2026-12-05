import argparse
import json
import os


def load_json(path: str):
    with open(path, "r") as f:
        return json.load(f)


def save_json(obj, path: str):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


def create_ag_parser():
    parser = argparse.ArgumentParser(
        description="Filter keys from multiple JSONs, removing keys already present in the main JSON and duplicates across input JSONs. Writes one output per input."
    )
    parser.add_argument(
        "-jt", "--json_t", type=str, required=True,
        help="Main JSON with extracted information (keys already processed)"
    )
    parser.add_argument(
        "-js", "--jsons", type=str, required=True, nargs="+",
        help="One or more JSONs to compare (space-separated paths)"
    )
    parser.add_argument(
        "-od", "--out_dir", type=str, required=True, nargs="+",
        help="Output directories (one per input JSON, same order as --jsons)"
    )
    parser.add_argument(
        "--suffix", type=str, default="_filtered",
        help="Suffix appended to each output filename (before .json)"
    )
    return parser


def out_path_for(in_path: str, out_dir: str, suffix: str) -> str:
    base = os.path.basename(in_path)
    stem, ext = os.path.splitext(base)
    if ext.lower() != ".json":
        ext = ".json"
    return os.path.join(out_dir, f"{stem}{suffix}{ext}")


def main(jt: str, js_list: list[str], out_dirs: list[str], suffix: str):
    if len(js_list) != len(out_dirs):
        raise ValueError(
            f"Number of --jsons ({len(js_list)}) must match number of --out_dir ({len(out_dirs)})"
        )

    main_json = load_json(jt)
    main_keys = set(main_json.keys())

    # Track everything we've already emitted
    seen_keys = set(main_keys)

    for path, out_dir in zip(js_list, out_dirs):
        new_json = load_json(path)

        filtered = {}
        skipped_main = 0
        skipped_prev_inputs = 0

        for k, v in new_json.items():
            if k in seen_keys:
                if k in main_keys:
                    skipped_main += 1
                else:
                    skipped_prev_inputs += 1
                continue

            filtered[k] = v
            seen_keys.add(k)

        os.makedirs(out_dir, exist_ok=True)
        out_path = out_path_for(path, out_dir, suffix)
        save_json(filtered, out_path)

        print(f"\nInput:   {path}")
        print(f"Out dir: {out_dir}")
        print(f"Output:  {out_path}")
        print(f"Original keys: {len(new_json)}")
        print(f"Kept keys:     {len(filtered)}")
        print(f"Skipped (in main):        {skipped_main}")
        print(f"Skipped (prev inputs):   {skipped_prev_inputs}")


if __name__ == "__main__":
    parser = create_ag_parser()
    args = parser.parse_args()
    main(args.json_t, args.jsons, args.out_dir, args.suffix)
