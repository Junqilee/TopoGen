import argparse
import ast
import json
import re
from pathlib import Path


def extract_literal_block(source_text, variable_name, stop_marker=None):
    start_pattern = rf"{variable_name}\s*=\s*"
    start_match = re.search(start_pattern, source_text)
    if not start_match:
        raise ValueError(f"Could not find literal block for {variable_name}")

    start_idx = start_match.end()
    if stop_marker:
        stop_match = re.search(re.escape(stop_marker), source_text[start_idx:])
        if not stop_match:
            raise ValueError(f"Could not find stop marker for {variable_name}")
        end_idx = start_idx + stop_match.start()
        return source_text[start_idx:end_idx].strip()
    return source_text[start_idx:].strip()


def parse_ground_truth_from_py(py_file):
    text = py_file.read_text(encoding="utf-8")
    coords_block = extract_literal_block(text, "node_coordinates", "adjacency_matrix")
    matrix_block = extract_literal_block(text, "adjacency_matrix", "create_sumo_network(")
    coords = ast.literal_eval(coords_block.replace("null", "None"))
    matrix = ast.literal_eval(matrix_block.replace("null", "None"))
    return {
        "node_coordinates": coords,
        "adjacency_matrix": matrix,
        "traffic_flows": [],
        "tls_settings": {},
        "vtype_params": {}
    }


def main():
    parser = argparse.ArgumentParser(description="Backfill ground-truth JSON files from dataset py files.")
    parser.add_argument("--dataset-root", default="dataset", help="Dataset root folder.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing ground-truth JSON files.")
    args = parser.parse_args()

    dataset_root = Path(args.dataset_root)
    py_files = sorted(dataset_root.glob("nodes_*\\py\\random_seed_*_py.py"))
    if not py_files:
        raise SystemExit(f"No dataset py files found under {dataset_root}")

    created = 0
    skipped = 0
    for py_file in py_files:
        size_dir = py_file.parent.parent
        gt_dir = size_dir / "ground_truth_json"
        gt_dir.mkdir(parents=True, exist_ok=True)

        seed_match = re.search(r"random_seed_(\d+)_py\.py$", py_file.name)
        if not seed_match:
            continue
        seed = seed_match.group(1)
        out_file = gt_dir / f"random_seed_{seed}_gt.json"
        if out_file.exists() and not args.force:
            skipped += 1
            continue

        payload = parse_ground_truth_from_py(py_file)
        out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        created += 1
        print(f"[OK] {out_file}")

    print(f"Finished. created={created}, skipped={skipped}")


if __name__ == "__main__":
    main()
