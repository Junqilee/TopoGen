import csv
import json
import math
import os
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# =========================
# Edit Config Here
# =========================
DATASET_ROOT = "dataset"
EXPERIMENT_DIR = os.getenv(
    "TOPOGEN_EXPERIMENT_DIR",
    "experiment_results/Gemini_combined_with_aicheck_review_subset",
)
TOLERANCE = 1e-6
NODE_SIZES = [10, 20, 30, 40, 50]
SEEDS = [1, 2, 3, 4, 5]
REQUIRE_SUCCESS = True



def resolve_project_path(path_value):
    path = Path(path_value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def load_payload(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("payload"), dict):
        return data["payload"]
    return data


def floats_equal(a, b, tol):
    return math.isclose(float(a), float(b), rel_tol=0.0, abs_tol=tol)


def euclidean_distance(coord_a, coord_b):
    if (
        not isinstance(coord_a, (list, tuple))
        or not isinstance(coord_b, (list, tuple))
        or len(coord_a) != 2
        or len(coord_b) != 2
    ):
        return float("inf")
    try:
        return math.hypot(
            float(coord_a[0]) - float(coord_b[0]),
            float(coord_a[1]) - float(coord_b[1]),
        )
    except (TypeError, ValueError):
        return float("inf")


def minimum_cost_assignment(cost_matrix):
    """Return row/column pairs for a rectangular minimum-cost assignment.

    This is the O(n^3) Hungarian algorithm. It is implemented here to keep the
    evaluator independent of optional scientific-computing packages.
    """
    if not cost_matrix or not cost_matrix[0]:
        return []

    original_rows = len(cost_matrix)
    original_cols = len(cost_matrix[0])
    transposed = original_rows > original_cols
    costs = (
        [list(row) for row in zip(*cost_matrix)]
        if transposed
        else [list(row) for row in cost_matrix]
    )
    n = len(costs)
    m = len(costs[0])
    large = 1e18

    u = [0.0] * (n + 1)
    v = [0.0] * (m + 1)
    p = [0] * (m + 1)
    way = [0] * (m + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [large] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = large
            j1 = 0
            for j in range(1, m + 1):
                if used[j]:
                    continue
                value = costs[i0 - 1][j - 1]
                finite_value = value if math.isfinite(value) else large
                cur = finite_value - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta = minv[j]
                    j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    pairs = [(p[j] - 1, j - 1) for j in range(1, m + 1) if p[j] != 0]
    if transposed:
        return [(column, row) for row, column in pairs]
    return pairs


def align_nodes(gt_coords, pred_coords, tolerance):
    """Map predicted node indices to reference indices by Euclidean matching."""
    if not gt_coords or not pred_coords:
        return {}
    costs = [
        [euclidean_distance(pred_coord, gt_coord) for gt_coord in gt_coords]
        for pred_coord in pred_coords
    ]
    mapping = {}
    for pred_index, gt_index in minimum_cost_assignment(costs):
        if costs[pred_index][gt_index] <= tolerance:
            mapping[pred_index] = gt_index
    return mapping


def compute_f1(tp, fp, fn):
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 0.0 if (precision + recall) == 0 else 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def empty_metrics():
    return {
        "node_count_match": False,
        "matrix_shape_match": False,
        "coord_accuracy": 0.0,
        "node_precision": 0.0,
        "node_recall": 0.0,
        "node_f1": 0.0,
        "edge_precision": 0.0,
        "edge_recall": 0.0,
        "edge_f1": 0.0,
        "edge_attr_accuracy": 0.0,
        "exact_topology_match": False,
        "node_tp": 0,
        "node_fp": 0,
        "node_fn": 0,
        "tp": 0,
        "fp": 0,
        "fn": 0,
    }


def compare_payloads(gt_payload, pred_payload, tol=1e-6):
    gt_coords = gt_payload.get("node_coordinates", [])
    pred_coords = pred_payload.get("node_coordinates", [])
    gt_matrix = gt_payload.get("adjacency_matrix", [])
    pred_matrix = pred_payload.get("adjacency_matrix", [])

    node_count_match = len(gt_coords) == len(pred_coords)
    matrix_shape_match = bool(pred_matrix) and len(gt_matrix) == len(pred_matrix) and all(
        isinstance(row, list) and len(row) == len(pred_matrix)
        for row in pred_matrix
    )

    pred_to_gt = align_nodes(gt_coords, pred_coords, tolerance=tol)
    node_tp = len(pred_to_gt)
    node_fp = max(len(pred_coords) - node_tp, 0)
    node_fn = max(len(gt_coords) - node_tp, 0)
    coord_accuracy = node_tp / max(len(gt_coords), 1)
    node_precision, node_recall, node_f1 = compute_f1(node_tp, node_fp, node_fn)

    gt_edges = set()
    for i, row in enumerate(gt_matrix):
        if not isinstance(row, list):
            continue
        for j, cell in enumerate(row):
            if i != j and cell is not None:
                gt_edges.add((i, j))

    mapped_pred_edges = {}
    unmatched_pred_edge_count = 0
    for pred_i, row in enumerate(pred_matrix):
        if not isinstance(row, list):
            continue
        for pred_j, cell in enumerate(row):
            if pred_i == pred_j or cell is None:
                continue
            if pred_i not in pred_to_gt or pred_j not in pred_to_gt:
                unmatched_pred_edge_count += 1
                continue
            mapped_pred_edges[(pred_to_gt[pred_i], pred_to_gt[pred_j])] = cell

    pred_edge_set = set(mapped_pred_edges)
    tp_edges = pred_edge_set & gt_edges
    tp = len(tp_edges)
    fp = len(pred_edge_set - gt_edges) + unmatched_pred_edge_count
    fn = len(gt_edges - pred_edge_set)

    edge_attr_total = len(gt_edges)
    edge_attr_matches = 0
    for i, j in tp_edges:
        gt_cell = gt_matrix[i][j]
        pred_cell = mapped_pred_edges[(i, j)]
        try:
            same_speed = floats_equal(gt_cell[0], pred_cell[0], tol)
            same_lanes = floats_equal(gt_cell[1], pred_cell[1], tol)
        except (IndexError, TypeError, ValueError):
            same_speed = False
            same_lanes = False
        if same_speed and same_lanes:
            edge_attr_matches += 1

    edge_precision, edge_recall, edge_f1 = compute_f1(tp, fp, fn)
    edge_attr_accuracy = edge_attr_matches / max(edge_attr_total, 1)
    exact_topology = (
        node_count_match
        and matrix_shape_match
        and node_tp == len(gt_coords)
        and pred_edge_set == gt_edges
        and unmatched_pred_edge_count == 0
        and edge_attr_matches == edge_attr_total
    )

    return {
        "node_count_match": node_count_match,
        "matrix_shape_match": matrix_shape_match,
        "coord_accuracy": coord_accuracy,
        "node_precision": node_precision,
        "node_recall": node_recall,
        "node_f1": node_f1,
        "edge_precision": edge_precision,
        "edge_recall": edge_recall,
        "edge_f1": edge_f1,
        "edge_attr_accuracy": edge_attr_accuracy,
        "exact_topology_match": exact_topology,
        "node_tp": node_tp,
        "node_fp": node_fp,
        "node_fn": node_fn,
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def gt_path_for_sample(dataset_root, sample_id):
    match = re.match(r"nodes_(\d+)_seed_(\d+)$", sample_id)
    if not match:
        raise ValueError(f"Unexpected sample id format: {sample_id}")
    node_size, seed = match.groups()
    return resolve_project_path(dataset_root) / f"nodes_{node_size}" / "ground_truth_json" / f"random_seed_{seed}_gt.json"


def keep_sample(metadata):
    if NODE_SIZES and metadata.get("node_size") not in NODE_SIZES:
        return False
    if SEEDS and metadata.get("seed") not in SEEDS:
        return False
    if REQUIRE_SUCCESS and not metadata.get("success", metadata.get("payload_parsed", False)):
        return False
    return True



def compute_accessibility(success, attempt_count):
    if not success:
        return 0.0
    attempts = max(int(attempt_count or 0), 1)
    return 1.0 / attempts


def compute_iteration_rounds(metadata):
    if not isinstance(metadata, dict):
        return 0
    ai_check = metadata.get("ai_check", {}) if isinstance(metadata.get("ai_check"), dict) else {}
    logs = ai_check.get("logs", []) if isinstance(ai_check, dict) else []
    if not isinstance(logs, list):
        logs = []
    if logs:
        return len(logs)
    if ai_check.get("enabled") or metadata.get("enable_ai_check"):
        return 1
    return 0


def build_iteration_row(sample_id, node_size, seed, record_data, gt_payload, tolerance):
    metadata = record_data.get("metadata", {}) if isinstance(record_data, dict) else {}
    payload = record_data.get("payload") if isinstance(record_data, dict) else None
    metrics = compare_payloads(gt_payload, payload, tol=tolerance) if isinstance(payload, dict) else empty_metrics()
    return {
        "sample_id": sample_id,
        "node_size": node_size,
        "seed": seed,
        "scheme_label": metadata.get("scheme_label"),
        "agent": metadata.get("agent"),
        "round_num": metadata.get("round_num"),
        "time_scope": metadata.get("time_scope"),
        "is_final_total": metadata.get("is_final_total", False),
        "valid_payload": metadata.get("valid_payload", isinstance(payload, dict)),
        "response_time_sec": metadata.get("response_time_sec"),
        **metrics
    }


def evaluate_experiment(
    experiment_dir,
    dataset_root=DATASET_ROOT,
    tolerance=TOLERANCE,
    node_sizes=None,
    seeds=None,
    require_success=REQUIRE_SUCCESS
):
    experiment_dir = resolve_project_path(experiment_dir)
    sample_dirs = sorted([p for p in experiment_dir.iterdir() if p.is_dir()])
    if not sample_dirs:
        raise SystemExit(f"No sample directories found in {experiment_dir}")

    original_node_sizes = NODE_SIZES
    original_seeds = SEEDS
    original_require_success = REQUIRE_SUCCESS

    rows = []
    iteration_rows = []
    skipped_missing = 0
    skipped_unsuccessful = 0
    try:
        globals()["NODE_SIZES"] = node_sizes
        globals()["SEEDS"] = seeds
        globals()["REQUIRE_SUCCESS"] = require_success

        for sample_dir in sample_dirs:
            pred_path = sample_dir / "prediction_payload.json"
            metadata_path = sample_dir / "run_metadata.json"
            if not pred_path.exists() or not metadata_path.exists():
                skipped_missing += 1
                continue

            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if not keep_sample(metadata):
                if require_success and not metadata.get("success", metadata.get("payload_parsed", False)):
                    skipped_unsuccessful += 1
                continue

            sample_id = metadata["sample_id"]
            gt_path = gt_path_for_sample(dataset_root, sample_id)
            if not gt_path.exists():
                print(f"[SKIP] Missing ground truth: {gt_path}")
                skipped_missing += 1
                continue

            gt_payload = load_payload(gt_path)
            pred_payload = load_payload(pred_path)
            metrics = compare_payloads(gt_payload, pred_payload, tol=tolerance)
            success = metadata.get("success", metadata.get("payload_parsed", False))
            attempt_count = metadata.get("attempt_count", 1)
            row = {
                "sample_id": sample_id,
                "node_size": metadata.get("node_size"),
                "seed": metadata.get("seed"),
                "success": success,
                "attempt_count": attempt_count,
                "iteration_rounds": compute_iteration_rounds(metadata),
                "response_time_sec": metadata.get("response_time_sec"),
                "accessibility": compute_accessibility(success, attempt_count),
                **metrics
            }
            rows.append(row)

            iteration_dir = sample_dir / "iteration_payloads"
            if iteration_dir.exists():
                for record_path in sorted(iteration_dir.glob("*.json")):
                    record_data = json.loads(record_path.read_text(encoding="utf-8"))
                    iteration_row = build_iteration_row(sample_id, metadata.get("node_size"), metadata.get("seed"), record_data, gt_payload, tolerance)
                    iteration_rows.append(iteration_row)

            print(f"[{sample_id}] edge_f1={metrics['edge_f1']:.4f} exact={metrics['exact_topology_match']}")
    finally:
        globals()["NODE_SIZES"] = original_node_sizes
        globals()["SEEDS"] = original_seeds
        globals()["REQUIRE_SUCCESS"] = original_require_success

    if not rows:
        raise SystemExit("No comparable prediction/ground-truth pairs found.")

    summary = {
        "sample_count": len(rows),
        "skipped_missing": skipped_missing,
        "skipped_unsuccessful": skipped_unsuccessful,
        "exact_topology_accuracy": sum(1 for r in rows if r["exact_topology_match"]) / len(rows),
        "node_count_match_rate": sum(1 for r in rows if r["node_count_match"]) / len(rows),
        "matrix_shape_match_rate": sum(1 for r in rows if r["matrix_shape_match"]) / len(rows),
        "mean_coord_accuracy": sum(r["coord_accuracy"] for r in rows) / len(rows),
        "mean_node_precision": sum(r["node_precision"] for r in rows) / len(rows),
        "mean_node_recall": sum(r["node_recall"] for r in rows) / len(rows),
        "mean_node_f1": sum(r["node_f1"] for r in rows) / len(rows),
        "mean_edge_precision": sum(r["edge_precision"] for r in rows) / len(rows),
        "mean_edge_recall": sum(r["edge_recall"] for r in rows) / len(rows),
        "mean_edge_f1": sum(r["edge_f1"] for r in rows) / len(rows),
        "mean_edge_attr_accuracy": sum(r["edge_attr_accuracy"] for r in rows) / len(rows),
        "mean_attempt_count": sum(r["attempt_count"] for r in rows) / len(rows),
        "mean_iteration_rounds": sum(r["iteration_rounds"] for r in rows) / len(rows),
        "mean_accessibility": sum(r["accessibility"] for r in rows) / len(rows),
    }

    (experiment_dir / "evaluation_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with open(experiment_dir / "evaluation_details.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    seed_edgef1_rows = [
        {
            "seed": row["seed"],
            "node_f1": row["node_f1"],
            "edge_f1": row["edge_f1"],
            "iteration_rounds": row["iteration_rounds"],
            "response_time_sec": row["response_time_sec"],
            "accessibility": row["accessibility"]
        }
        for row in rows
    ]
    seed_edgef1_rows.append({
        "seed": "mean",
        "node_f1": summary["mean_node_f1"],
        "edge_f1": summary["mean_edge_f1"],
        "iteration_rounds": summary["mean_iteration_rounds"],
        "response_time_sec": sum((row["response_time_sec"] or 0) for row in rows) / len(rows),
        "accessibility": summary["mean_accessibility"],
    })
    with open(experiment_dir / "evaluation_seed_edgef1_time.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["seed", "node_f1", "edge_f1", "iteration_rounds", "response_time_sec", "accessibility"])
        writer.writeheader()
        writer.writerows(seed_edgef1_rows)

    if iteration_rows:
        final_iteration_rows = [row for row in iteration_rows if row.get("is_final_total")]
        mean_source_rows = final_iteration_rows or iteration_rows
        mean_iteration_row = {
            "sample_id": "mean_final_only",
            "node_size": None,
            "seed": None,
            "scheme_label": "mean_final_total",
            "agent": "system",
            "round_num": None,
            "time_scope": "total",
            "is_final_total": True,
            "valid_payload": None,
            "response_time_sec": sum((row.get("response_time_sec") or 0) for row in mean_source_rows) / len(mean_source_rows),
            **{
                key: sum((row.get(key) or 0) for row in mean_source_rows) / len(mean_source_rows)
                for key in [
                    "coord_accuracy", "node_precision", "node_recall", "node_f1",
                    "edge_precision", "edge_recall", "edge_f1", "edge_attr_accuracy",
                    "node_tp", "node_fp", "node_fn", "tp", "fp", "fn"
                ]
            }
        }
        mean_iteration_row["node_count_match"] = None
        mean_iteration_row["matrix_shape_match"] = None
        mean_iteration_row["exact_topology_match"] = None
        iteration_rows.append(mean_iteration_row)
        with open(experiment_dir / "evaluation_iteration_details.csv", "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(iteration_rows[0].keys()))
            writer.writeheader()
            writer.writerows(iteration_rows)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main():
    evaluate_experiment(
        experiment_dir=EXPERIMENT_DIR,
        dataset_root=DATASET_ROOT,
        tolerance=TOLERANCE,
        node_sizes=NODE_SIZES,
        seeds=SEEDS,
        require_success=REQUIRE_SUCCESS
    )


if __name__ == "__main__":
    main()
