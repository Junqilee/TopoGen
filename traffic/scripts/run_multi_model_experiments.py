import csv
import json
import os
import time
import itertools
from pathlib import Path

from src.ai_logic import run_generation_once
from evaluate_predictions import evaluate_experiment

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# =========================
# Edit Config Here
# =========================
DATASET_ROOT = "dataset"
OUTPUT_ROOT = "experiment_results"
SAVE_TRACE = False
AUTO_EVALUATE = True
AUTO_COMPARE = True
EVAL_TOLERANCE = 1e-6
EVAL_REQUIRE_SUCCESS = True
RETRY_INTERVAL = 5.0
MAX_RETRIES = 3
SKIP_EXISTING_SUCCESS = False
DEFAULT_NODE_SIZES = [10]
SEEDS = [1,2,3,4,5]
REPEAT_RUNS = 1
BATCH_DIR_PREFIX = "batch"

# By default, run the enabled model configurations with the Auditor enabled.
MODEL_CONFIGS = [
    # {
    #     "model_name": "DeepSeek",
    #     "api_key": os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY"),
    #     "auditor_api_key": os.getenv("TOPOGEN_AUDITOR_API_KEY", os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")),
    #     "temperature": 0.1,
    #     "enabled": True,
    # },
    {
        "model_name": "Qwen-Open",
        "api_key": os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY"),
        "auditor_api_key": os.getenv("TOPOGEN_AUDITOR_API_KEY", os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")),
        "temperature": 0.1,
        "enabled": True,
    },
    # {
    #     "model_name": "GPT",
    #     "api_key": os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY"),
    #     "auditor_api_key": os.getenv("TOPOGEN_AUDITOR_API_KEY", os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")),
    #     "temperature": 0.1,
    #     "enabled": True,
    # },
    # {
    #     "model_name": "Grok",
    #     "api_key": os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY"),
    #     "auditor_api_key": os.getenv("TOPOGEN_AUDITOR_API_KEY", os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")),
    #     "temperature": 0.1,
    #     "enabled":True,
    # },
]

# Final output directories are named as model_name + run_suffix.
EXPERIMENT_RUNS = [
    {
        "run_suffix": "combined_with_aicheck_10",
        "input_mode": "combined",
        "node_sizes": [10],
        "enable_ai_check": True,
    },
]


def resolve_project_path(path_value):
    path = Path(path_value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def read_text_file(path):
    if path is None:
        return ""
    return Path(path).read_text(encoding="utf-8").strip()


def resolve_sample_inputs(dataset_root, node_size, seed, input_mode):
    size_dir = Path(dataset_root) / f"nodes_{node_size}"
    seed_str = str(seed)

    if input_mode == "combined":
        sample_dir = size_dir / "Combined Modalities" / f"random_seed_{seed_str}"
        return {
            "text_path": sample_dir / f"random_seed_{seed_str}_CM.txt",
            "image_path": sample_dir / f"random_seed_{seed_str}_CM.png",
        }
    if input_mode == "natural_language":
        return {
            "text_path": size_dir / "Natural Language" / f"random_seed_{seed_str}_NL.txt",
            "image_path": None,
        }
    if input_mode == "digital_plus_nl":
        return {
            "text_path": None,
            "image_path": size_dir / "Digital Schematics" / f"random_seed_{seed_str}_DS.png",
        }
    if input_mode == "manual_plus_nl":
        return {
            "text_path": None,
            "image_path": size_dir / "Manual Sketches" / f"random_seed_{seed_str}_MS.png",
        }
    raise ValueError(f"Unsupported input_mode: {input_mode}")


def ensure_exists(path):
    if path is None:
        return
    if not Path(path).exists():
        raise FileNotFoundError(path)


def attempt_generation(model_cfg, sample_id, run_cfg, text_path, image_path, sample_dir, experiment_name, batch_index=1):
    user_text = read_text_file(text_path)
    return run_generation_once(
        model_brand=model_cfg["model_name"],
        api_key=model_cfg["api_key"],
        user_text=user_text,
        image_file=str(image_path) if image_path else None,
        temperature=model_cfg.get("temperature", 0.1),
        save_trace=SAVE_TRACE,
        output_json_path=str(sample_dir / "prediction_payload.json"),
        file_prefix=sample_id,
        extra_metadata={
            "sample_id": sample_id,
            "node_size": int(sample_id.split("_")[1]),
            "seed": int(sample_id.split("_")[-1]),
            "experiment_name": experiment_name,
            "batch_index": batch_index,
            "input_mode": run_cfg["input_mode"],
            "model": model_cfg["model_name"],
            "text_path": str(text_path) if text_path else None,
            "image_path": str(image_path) if image_path else None,
        },
        enable_ai_check=run_cfg.get("enable_ai_check", False),
        auditor_api_key=model_cfg.get("auditor_api_key") if run_cfg.get("enable_ai_check", False) else None,
        ui_feedback=False,
    )


def run_single_experiment(model_cfg, run_cfg, batch_index=1, model_index=None, model_count=None, run_index=None, run_count=None):
    experiment_name = f"{model_cfg['model_name']}_{run_cfg['run_suffix']}"
    batch_dir = resolve_project_path(OUTPUT_ROOT) / f"{BATCH_DIR_PREFIX}_{batch_index}"
    output_root = batch_dir / experiment_name
    output_root.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    run_node_sizes = run_cfg.get("node_sizes", DEFAULT_NODE_SIZES)
    total_samples = len(run_node_sizes) * len(SEEDS)
    sample_counter = 0

    model_prefix = f"[MODEL {model_index}/{model_count}] " if model_index is not None and model_count is not None else ""
    run_prefix = f"[RUN {run_index}/{run_count}] " if run_index is not None and run_count is not None else ""
    print()
    print("=" * 80)
    print(f"{model_prefix}{run_prefix}Starting experiment: {experiment_name}")
    print(f"Input mode={run_cfg['input_mode']} | node_sizes={run_node_sizes} | seeds={SEEDS} | ai_check={run_cfg.get('enable_ai_check', False)}")
    print("=" * 80)

    for node_size in run_node_sizes:
        for seed in SEEDS:
            sample_counter += 1
            sample_id = f"nodes_{node_size}_seed_{seed}"
            print()
            print(f"[SAMPLE {sample_counter}/{total_samples}] {experiment_name} -> {sample_id}")
            sample_inputs = resolve_sample_inputs(resolve_project_path(DATASET_ROOT), node_size, seed, run_cfg["input_mode"])
            text_path = sample_inputs["text_path"]
            image_path = sample_inputs["image_path"]
            ensure_exists(text_path)
            ensure_exists(image_path)

            sample_dir = output_root / sample_id
            sample_dir.mkdir(parents=True, exist_ok=True)
            metadata_path = sample_dir / "run_metadata.json"

            if SKIP_EXISTING_SUCCESS and metadata_path.exists():
                old_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
                if old_meta.get("success"):
                    print(f"[SKIP] {experiment_name} / {sample_id} already succeeded")
                    summary_rows.append(old_meta)
                    continue

            attempts = []
            result = None
            success = False
            last_error = None
            total_attempts = MAX_RETRIES + 1

            for attempt_idx in range(1, total_attempts + 1):
                print(f"  [ATTEMPT {attempt_idx}/{total_attempts}] model={model_cfg['model_name']} sample={sample_id} ai_check={run_cfg.get('enable_ai_check', False)}")
                try:
                    result = attempt_generation(model_cfg, sample_id, run_cfg, text_path, image_path, sample_dir, experiment_name, batch_index=batch_index)
                    parsed = result.get("payload") is not None
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": result.get("response_time_sec"),
                        "payload_parsed": parsed,
                        "ai_check": result.get("ai_check"),
                    })
                    if parsed:
                        success = True
                        print(f"    -> SUCCESS in attempt {attempt_idx}/{total_attempts}, total_time={result.get('response_time_sec')}")
                        break
                    last_error = "payload_not_parsed"
                    print(f"    -> FAILED to parse payload in attempt {attempt_idx}/{total_attempts}, total_time={result.get('response_time_sec')}")
                except Exception as exc:
                    last_error = str(exc)
                    print(f"    -> EXCEPTION in attempt {attempt_idx}/{total_attempts}: {last_error}")
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": None,
                        "payload_parsed": False,
                        "error": last_error,
                    })
                if attempt_idx < total_attempts:
                    print(f"    -> Waiting {RETRY_INTERVAL} seconds before retry")
                    time.sleep(max(0.0, RETRY_INTERVAL))

            metadata = {
                "sample_id": sample_id,
                "node_size": node_size,
                "seed": seed,
                "model": model_cfg["model_name"],
                "experiment_name": experiment_name,
                "batch_index": batch_index,
                "input_mode": run_cfg["input_mode"],
                "enable_ai_check": run_cfg.get("enable_ai_check", False),
                "response_time_sec": result.get("response_time_sec") if result else None,
                "payload_parsed": result.get("payload") is not None if result else False,
                "text_path": str(text_path) if text_path else None,
                "image_path": str(image_path) if image_path else None,
                "saved_payload_path": result.get("saved_path") if result else None,
                "iteration_payload_paths": result.get("iteration_saved_paths", []) if result else [],
                "success": success,
                "attempt_count": len(attempts),
                "max_retries": MAX_RETRIES,
                "retry_interval": RETRY_INTERVAL,
                "last_error": last_error,
                "attempts": attempts,
                "ai_check": result.get("ai_check") if result else {"enabled": run_cfg.get("enable_ai_check", False), "agreed": False},
            }
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            summary_rows.append(metadata)
            print(
                f"[{experiment_name}][{sample_id}] success={success} parsed={metadata['payload_parsed']} "
                f"attempts={metadata['attempt_count']} response_time_sec={metadata['response_time_sec']}"
            )

    summary_csv = output_root / "summary.csv"
    with open(summary_csv, "w", encoding="utf-8-sig", newline="") as f:
        fieldnames = list(summary_rows[0].keys()) if summary_rows else [
            "sample_id", "node_size", "seed", "model", "experiment_name", "input_mode", "enable_ai_check",
            "response_time_sec", "payload_parsed", "text_path", "image_path", "saved_payload_path",
            "success", "attempt_count", "max_retries", "retry_interval", "last_error", "attempts", "ai_check",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    (output_root / "summary.json").write_text(
        json.dumps(summary_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved summary to {summary_csv}")

    if AUTO_EVALUATE:
        try:
            evaluate_experiment(
                experiment_dir=output_root,
                dataset_root=DATASET_ROOT,
                tolerance=EVAL_TOLERANCE,
                node_sizes=run_node_sizes,
                seeds=SEEDS,
                require_success=EVAL_REQUIRE_SUCCESS,
            )
            print(f"Auto evaluation finished for {experiment_name}")
        except Exception as exc:
            print(f"[WARN] Auto evaluation failed for {experiment_name}: {exc}")

    return experiment_name, output_root


def parse_float(value, default=0.0):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def parse_int(value, default=0):
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except Exception:
        return default


def load_model_rows(model_name, experiment_dir):
    details_path = Path(experiment_dir) / "evaluation_details.csv"
    if not details_path.exists():
        raise FileNotFoundError(f"Missing evaluation_details.csv for {model_name}: {details_path}")

    rows = []
    with open(details_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sample_id = row.get("sample_id")
            if not sample_id:
                continue
            rows.append({
                "model": model_name,
                "sample_id": sample_id,
                "node_size": parse_int(row.get("node_size")),
                "seed": parse_int(row.get("seed")),
                "node_f1": parse_float(row.get("node_f1")),
                "edge_f1": parse_float(row.get("edge_f1")),
                "response_time_sec": parse_float(row.get("response_time_sec")),
                "accessibility": parse_float(row.get("accessibility")),
                "iteration_rounds": parse_float(row.get("iteration_rounds")),
            })
    return rows


def mean_of(rows, key):
    if not rows:
        return 0.0
    return sum(parse_float(row.get(key)) for row in rows) / len(rows)


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def export_all_data_summary(experiment_outputs):
    rows = []
    for item in experiment_outputs:
        experiment_dir = Path(item["output_dir"])
        details_path = experiment_dir / "evaluation_details.csv"
        if not details_path.exists():
            continue
        with open(details_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                sample_id = row.get("sample_id")
                if not sample_id:
                    continue
                rows.append({
                    "batch_index": item["batch_index"],
                    "model": item["model_name"],
                    "run_suffix": item["run_suffix"],
                    "experiment_name": item["experiment_name"],
                    "sample_id": sample_id,
                    "node_size": parse_int(row.get("node_size")),
                    "seed": parse_int(row.get("seed")),
                    "success": row.get("success"),
                    "attempt_count": parse_int(row.get("attempt_count"), 0),
                    "node_f1": parse_float(row.get("node_f1")),
                    "edge_f1": parse_float(row.get("edge_f1")),
                    "response_time_sec": parse_float(row.get("response_time_sec")),
                    "accessibility": parse_float(row.get("accessibility")),
                    "iteration_rounds": parse_float(row.get("iteration_rounds")),
                })

    output_path = resolve_project_path(OUTPUT_ROOT) / "model_comparison" / "all_data_summary.csv"
    write_csv(
        output_path,
        rows,
        [
            "batch_index",
            "model",
            "run_suffix",
            "experiment_name",
            "sample_id",
            "node_size",
            "seed",
            "success",
            "attempt_count",
            "node_f1",
            "edge_f1",
            "response_time_sec",
            "accessibility",
            "iteration_rounds",
        ],
    )
    print(f"Saved all data summary CSV to: {output_path}")


def compare_model_group(run_suffix, model_output_dirs, batch_index=1):
    output_dir = resolve_project_path(OUTPUT_ROOT) / "model_comparison" / f"{BATCH_DIR_PREFIX}_{batch_index}" / run_suffix
    output_dir.mkdir(parents=True, exist_ok=True)

    model_to_rows = {
        model_name: load_model_rows(model_name, experiment_dir)
        for model_name, experiment_dir in model_output_dirs.items()
    }

    summary_rows = []
    for model_name, rows in model_to_rows.items():
        summary_rows.append({
            "model": model_name,
            "sample_count": len(rows),
            "mean_node_f1": mean_of(rows, "node_f1"),
            "mean_edge_f1": mean_of(rows, "edge_f1"),
            "mean_response_time_sec": mean_of(rows, "response_time_sec"),
            "mean_accessibility": mean_of(rows, "accessibility"),
            "mean_iteration_rounds": mean_of(rows, "iteration_rounds"),
        })

    pairwise_rows = []
    summary_by_model = {row["model"]: row for row in summary_rows}
    for left_name, right_name in itertools.combinations(summary_by_model.keys(), 2):
        left = summary_by_model[left_name]
        right = summary_by_model[right_name]
        pairwise_rows.append({
            "left_model": left_name,
            "right_model": right_name,
            "delta_mean_node_f1": right["mean_node_f1"] - left["mean_node_f1"],
            "delta_mean_edge_f1": right["mean_edge_f1"] - left["mean_edge_f1"],
            "delta_mean_response_time_sec": right["mean_response_time_sec"] - left["mean_response_time_sec"],
            "delta_mean_accessibility": right["mean_accessibility"] - left["mean_accessibility"],
            "delta_mean_iteration_rounds": right["mean_iteration_rounds"] - left["mean_iteration_rounds"],
        })


    write_csv(
        output_dir / "model_summary_comparison.csv",
        summary_rows,
        [
            "model",
            "sample_count",
            "mean_node_f1",
            "mean_edge_f1",
            "mean_response_time_sec",
            "mean_accessibility",
            "mean_iteration_rounds",
        ],
    )
    write_csv(
        output_dir / "model_pairwise_mean_differences.csv",
        pairwise_rows,
        [
            "left_model",
            "right_model",
            "delta_mean_node_f1",
            "delta_mean_edge_f1",
            "delta_mean_response_time_sec",
            "delta_mean_accessibility",
            "delta_mean_iteration_rounds",
        ],
    )
    print(f"Saved model comparison CSV files to: {output_dir}")


def validate_config():
    dataset_root = resolve_project_path(DATASET_ROOT)
    if not dataset_root.exists():
        raise FileNotFoundError(f"Dataset root not found: {dataset_root}")

    enabled_models = [cfg for cfg in MODEL_CONFIGS if cfg.get("enabled", True)]
    if not enabled_models:
        raise ValueError("Please enable at least one model in MODEL_CONFIGS.")

    for model_cfg in enabled_models:
        if not model_cfg.get("api_key") or model_cfg.get("api_key") == "YOUR_API_KEY":
            raise ValueError(f"Please set api_key for model {model_cfg['model_name']} in scripts/run_multi_model_experiments.py.")
        for run_cfg in EXPERIMENT_RUNS:
            if run_cfg.get("enable_ai_check") and (not model_cfg.get("auditor_api_key") or model_cfg.get("auditor_api_key") == "YOUR_API_KEY"):
                raise ValueError(f"auditor_api_key must be set for model {model_cfg['model_name']} when AI self-check is enabled.")
    if REPEAT_RUNS < 1:
        raise ValueError("REPEAT_RUNS must be >= 1.")


def main():
    validate_config()
    enabled_models = [cfg for cfg in MODEL_CONFIGS if cfg.get("enabled", True)]
    total_models = len(enabled_models)
    total_runs = len(EXPERIMENT_RUNS)
    experiment_outputs = []

    for batch_index in range(1, REPEAT_RUNS + 1):
        comparison_groups = {}
        if REPEAT_RUNS > 1:
            print()
            print("=" * 80)
            print(f"[BATCH {batch_index}/{REPEAT_RUNS}] Starting multi-model batch run")
            print("=" * 80)
        for model_pos, model_cfg in enumerate(enabled_models, start=1):
            for run_pos, run_cfg in enumerate(EXPERIMENT_RUNS, start=1):
                experiment_name, output_dir = run_single_experiment(
                    model_cfg,
                    run_cfg,
                    batch_index=batch_index,
                    model_index=model_pos,
                    model_count=total_models,
                    run_index=run_pos,
                    run_count=total_runs,
                )
                comparison_groups.setdefault(run_cfg["run_suffix"], {})[model_cfg["model_name"]] = output_dir
                experiment_outputs.append({
                    "batch_index": batch_index,
                    "model_name": model_cfg["model_name"],
                    "run_suffix": run_cfg["run_suffix"],
                    "experiment_name": experiment_name,
                    "output_dir": output_dir,
                })

        if AUTO_COMPARE:
            for run_suffix, model_output_dirs in comparison_groups.items():
                if len(model_output_dirs) >= 2:
                    compare_model_group(run_suffix, model_output_dirs, batch_index=batch_index)

    if experiment_outputs:
        export_all_data_summary(experiment_outputs)


if __name__ == "__main__":
    main()
