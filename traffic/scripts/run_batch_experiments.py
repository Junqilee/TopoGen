import csv
import json
import os
import time
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from src.ai_logic import run_generation_once
from evaluate_predictions import evaluate_experiment

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# =========================
# Edit Config Here
# =========================
DATASET_ROOT = "dataset"
OUTPUT_ROOT = "experiment_results"
MODEL = "Gemini"
API_KEY = os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")
AUDITOR_API_KEY = os.getenv("TOPOGEN_AUDITOR_API_KEY", API_KEY)
TEMPERATURE = 0.1
SAVE_TRACE = False
AUTO_EVALUATE = True
EVAL_TOLERANCE = 1e-6
EVAL_REQUIRE_SUCCESS = True
RETRY_INTERVAL = 5.0
MAX_RETRIES = 1
SKIP_EXISTING_SUCCESS = False
NODE_SIZES = [20,40]
SEEDS = [1, 2, 3, 4, 5]
REPEAT_RUNS =3
BATCH_DIR_PREFIX = "batch"
EXPORT_AGGREGATE_EVAL_XLS = True
AGGREGATE_EVAL_XLS_NAME = "evaluation_seed_edgef1_time_total.xlsx"

# You can list multiple experiment groups here and run them all in one click.
EXPERIMENT_RUNS = [
    # {
    #     "run_name": "Gemini_combined_with_aicheck_10",
    #     "input_mode": "combined",
    #     "node_sizes": [10],
    #     "enable_ai_check": True,
    # },
    {
        "run_name": "Gemini_natural_language_with_aicheck_20",
        "input_mode": "natural_language",
        "node_sizes": [20],
        "enable_ai_check": True,
    },
    {
        "run_name": "Gemini_digital_plus_nl_with_aicheck_20",
        "input_mode": "digital_plus_nl",
        "node_sizes": [20],
        "enable_ai_check": True,
    },
    {
        "run_name": "Gemini_manual_plus_nl_with_aicheck_20",
        "input_mode": "manual_plus_nl",
        "node_sizes": [20],
        "enable_ai_check": True,
    },
    # {
    #     "run_name": "Gemini_combined_no_aicheck_10",
    #     "input_mode": "combined",
    #     "node_sizes": [10],
    #     "enable_ai_check": False,
    # },
    # {
    #     "run_name": "Gemini_combined_with_aicheck_15",
    #     "input_mode": "combined",
    #     "node_sizes": [15],
    #     "enable_ai_check": True,
    # },
    # {
    #     "run_name": "Gemini_combined_no_aicheck_15",
    #     "input_mode": "combined",
    #     "node_sizes": [15],
    #     "enable_ai_check": False,
    # },
    # {
    #     "run_name": "Gemini_combined_with_aicheck_20",
    #     "input_mode": "combined",
    #     "node_sizes": [20],
    #     "enable_ai_check": True,
    # },
    # {
    #     "run_name": "Gemini_combined_no_aicheck_20",
    #     "input_mode": "combined",
    #     "node_sizes": [20],
    #     "enable_ai_check": False,
    # },
    # {
    #     "run_name": "Gemini_combined_with_aicheck_25",
    #     "input_mode": "combined",
    #     "node_sizes": [25],
    #     "enable_ai_check": True,
    # },
    # {
    #     "run_name": "Gemini_combined_no_aicheck_25",
    #     "input_mode": "combined",
    #     "node_sizes": [25],
    #     "enable_ai_check": False,
    # },
    # {
    #     "run_name": "Gemini_combined_with_aicheck_30",
    #     "input_mode": "combined",
    #     "node_sizes": [30],
    #     "enable_ai_check": True,
    # },
    # {
    #     "run_name": "Gemini_combined_no_aicheck_30",
    #     "input_mode": "combined",
    #     "node_sizes": [30],
    #     "enable_ai_check": False,
    # }
    {
        "run_name": "Gemini_combined_with_aicheck_40",
        "input_mode": "combined",
        "node_sizes": [40],
        "enable_ai_check": True,
    },
    {
        "run_name": "Gemini_combined_no_aicheck_40",
        "input_mode": "combined",
        "node_sizes": [40],
        "enable_ai_check": False,
    },
#     {
#         "run_name": "Gemini_combined_with_aicheck_50",
#         "input_mode": "combined",
#         "node_sizes": [50],
#         "enable_ai_check": True,
#     },
#     {
#         "run_name": "Gemini_combined_no_aicheck_50",
#         "input_mode": "combined",
#         "node_sizes": [50],
#         "enable_ai_check": False,
#     }
 ]


PREFERRED_EVAL_COLUMNS = [
    "base_run_name",
    "run_name",
    "repeat_index",
    "seed",
    "node_f1",
    "edge_f1",
    "iteration_rounds",
    "response_time_sec",
    "accessibility",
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
            "image_path": sample_dir / f"random_seed_{seed_str}_CM.png"
        }
    if input_mode == "natural_language":
        return {
            "text_path": size_dir / "Natural Language" / f"random_seed_{seed_str}_NL.txt",
            "image_path": None
        }
    if input_mode == "digital_plus_nl":
        return {
            "text_path": None,
            "image_path": size_dir / "Digital Schematics" / f"random_seed_{seed_str}_DS.png"
        }
    if input_mode == "manual_plus_nl":
        return {
            "text_path": None,
            "image_path": size_dir / "Manual Sketches" / f"random_seed_{seed_str}_MS.png"
        }
    raise ValueError(f"Unsupported input_mode: {input_mode}")


def ensure_exists(path):
    if path is None:
        return
    if not Path(path).exists():
        raise FileNotFoundError(path)


def build_effective_run_name(base_run_name, repeat_index):
    return base_run_name


def attempt_generation(sample_id, run_cfg, text_path, image_path, sample_dir, run_name, base_run_name, repeat_index, batch_index=1):
    user_text = read_text_file(text_path)
    return run_generation_once(
        model_brand=MODEL,
        api_key=API_KEY,
        user_text=user_text,
        image_file=str(image_path) if image_path else None,
        temperature=TEMPERATURE,
        save_trace=SAVE_TRACE,
        output_json_path=str(sample_dir / "prediction_payload.json"),
        file_prefix=sample_id,
        extra_metadata={
            "sample_id": sample_id,
            "node_size": int(sample_id.split("_")[1]),
            "seed": int(sample_id.split("_")[-1]),
            "experiment_name": run_name,
            "base_experiment_name": base_run_name,
            "repeat_index": repeat_index,
            "batch_index": batch_index,
            "input_mode": run_cfg["input_mode"],
            "text_path": str(text_path) if text_path else None,
            "image_path": str(image_path) if image_path else None
        },
        enable_ai_check=run_cfg.get("enable_ai_check", False),
        auditor_api_key=AUDITOR_API_KEY if run_cfg.get("enable_ai_check", False) else None,
        ui_feedback=False
    )


def read_csv_rows(csv_path):
    path = Path(csv_path)
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def try_float(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def sort_seed_key(seed_value):
    text_value = str(seed_value).strip().lower()
    if text_value == "mean":
        return (1, 10**9)
    try:
        return (0, int(float(seed_value)))
    except (TypeError, ValueError):
        return (0, str(seed_value))


def mean_numeric(values):
    valid = [v for v in values if v is not None]
    if not valid:
        return None
    return sum(valid) / len(valid)


def build_wide_aggregate_rows(run_results):
    metric_fields = [
        "node_f1",
        "edge_f1",
        "iteration_rounds",
        "response_time_sec",
        "accessibility",
    ]
    grouped = {}

    for run_result in run_results:
        evaluation_csv = run_result.get("evaluation_csv")
        rows = read_csv_rows(evaluation_csv)
        for row in rows:
            base_run_name = run_result["base_run_name"]
            seed = row.get("seed", "")
            key = (base_run_name, seed)
            if key not in grouped:
                grouped[key] = {
                    "base_run_name": base_run_name,
                    "seed": seed,
                    "repeat_values": {},
                }
            repeat_index = int(run_result["repeat_index"])
            grouped[key]["repeat_values"][repeat_index] = {
                field: try_float(row.get(field))
                for field in metric_fields
            }

    sorted_keys = sorted(grouped.keys(), key=lambda item: (item[0], sort_seed_key(item[1])))
    rows = []
    for key in sorted_keys:
        item = grouped[key]
        output_row = {
            "base_run_name": item["base_run_name"],
            "seed": item["seed"],
        }
        for repeat_index in range(1, REPEAT_RUNS + 1):
            repeat_metrics = item["repeat_values"].get(repeat_index, {})
            for field in metric_fields:
                output_row[f"rep{repeat_index}_{field}"] = repeat_metrics.get(field)

        for field in metric_fields:
            values = []
            for repeat_index in range(1, REPEAT_RUNS + 1):
                repeat_metrics = item["repeat_values"].get(repeat_index, {})
                values.append(repeat_metrics.get(field))
            output_row[f"mean_{field}"] = mean_numeric(values)
        rows.append(output_row)

    return rows, metric_fields


def write_grouped_header_sheet(sheet, rows, metric_fields):
    header_fill = PatternFill(fill_type="solid", fgColor="C0C0C0")
    header_font = Font(bold=True)

    sheet.merge_cells(start_row=1, start_column=1, end_row=2, end_column=1)
    cell = sheet.cell(row=1, column=1, value="base_run_name")
    cell.fill = header_fill
    cell.font = header_font

    sheet.merge_cells(start_row=1, start_column=2, end_row=2, end_column=2)
    cell = sheet.cell(row=1, column=2, value="seed")
    cell.fill = header_fill
    cell.font = header_font

    current_col = 3
    block_names = [f"rep{i}" for i in range(1, REPEAT_RUNS + 1)] + ["mean"]
    for block_name in block_names:
        start_col = current_col
        end_col = current_col + len(metric_fields) - 1
        sheet.merge_cells(start_row=1, start_column=start_col, end_row=1, end_column=end_col)
        block_cell = sheet.cell(row=1, column=start_col, value=block_name)
        block_cell.fill = header_fill
        block_cell.font = header_font

        for offset, metric_field in enumerate(metric_fields):
            sub_cell = sheet.cell(row=2, column=current_col + offset, value=metric_field)
            sub_cell.fill = header_fill
            sub_cell.font = header_font
            sheet.column_dimensions[sub_cell.column_letter].width = max(14, min(22, len(metric_field) + 2))
        current_col += len(metric_fields)

    sheet.column_dimensions['A'].width = 34
    sheet.column_dimensions['B'].width = 12

    for row_idx, row in enumerate(rows, start=3):
        sheet.cell(row=row_idx, column=1, value=row.get("base_run_name", ""))
        sheet.cell(row=row_idx, column=2, value=row.get("seed", ""))
        current_col = 3
        for repeat_index in range(1, REPEAT_RUNS + 1):
            for metric_field in metric_fields:
                sheet.cell(row=row_idx, column=current_col, value=row.get(f"rep{repeat_index}_{metric_field}"))
                current_col += 1
        for metric_field in metric_fields:
            sheet.cell(row=row_idx, column=current_col, value=row.get(f"mean_{metric_field}"))
            current_col += 1


def export_aggregate_eval_xls(run_results):
    rows, metric_fields = build_wide_aggregate_rows(run_results)
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "summary"
    write_grouped_header_sheet(summary_sheet, rows, metric_fields)
    output_path = resolve_project_path(OUTPUT_ROOT) / AGGREGATE_EVAL_XLS_NAME
    workbook.save(str(output_path))
    print(f"Saved aggregate evaluation xlsx to {output_path}")
    return output_path


def run_single_experiment(run_cfg, repeat_index=1, batch_index=1):
    base_run_name = run_cfg["run_name"]
    run_name = build_effective_run_name(base_run_name, repeat_index)
    batch_dir = resolve_project_path(OUTPUT_ROOT) / f"{BATCH_DIR_PREFIX}_{batch_index}"
    output_root = batch_dir / run_name
    output_root.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    run_node_sizes = run_cfg.get("node_sizes", NODE_SIZES)

    for node_size in run_node_sizes:
        for seed in SEEDS:
            sample_id = f"nodes_{node_size}_seed_{seed}"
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
                    print(f"[SKIP] {run_name} / {sample_id} already succeeded")
                    summary_rows.append(old_meta)
                    continue

            attempts = []
            result = None
            success = False
            last_error = None
            total_attempts = MAX_RETRIES + 1

            for attempt_idx in range(1, total_attempts + 1):
                try:
                    result = attempt_generation(
                        sample_id,
                        run_cfg,
                        text_path,
                        image_path,
                        sample_dir,
                        run_name,
                        base_run_name,
                        repeat_index,
                        batch_index=batch_index,
                    )
                    parsed = result.get("payload") is not None
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": result.get("response_time_sec"),
                        "payload_parsed": parsed,
                        "ai_check": result.get("ai_check")
                    })
                    if parsed:
                        success = True
                        break
                    last_error = "payload_not_parsed"
                except Exception as exc:
                    last_error = str(exc)
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": None,
                        "payload_parsed": False,
                        "error": last_error
                    })
                if attempt_idx < total_attempts:
                    time.sleep(max(0.0, RETRY_INTERVAL))

            metadata = {
                "sample_id": sample_id,
                "node_size": node_size,
                "seed": seed,
                "model": MODEL,
                "experiment_name": run_name,
                "base_experiment_name": base_run_name,
                "repeat_index": repeat_index,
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
                "ai_check": result.get("ai_check") if result else {"enabled": run_cfg.get("enable_ai_check", False), "agreed": False}
            }
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            summary_rows.append(metadata)
            print(
                f"[{run_name}][{sample_id}] success={success} parsed={metadata['payload_parsed']} "
                f"attempts={metadata['attempt_count']} response_time_sec={metadata['response_time_sec']}"
            )

    summary_csv = output_root / "summary.csv"
    with open(summary_csv, "w", encoding="utf-8-sig", newline="") as f:
        fieldnames = list(summary_rows[0].keys()) if summary_rows else [
            "sample_id", "node_size", "seed", "model", "experiment_name", "base_experiment_name", "repeat_index",
            "input_mode", "enable_ai_check", "response_time_sec", "payload_parsed", "text_path", "image_path",
            "saved_payload_path", "success", "attempt_count", "max_retries", "retry_interval", "last_error",
            "attempts", "ai_check"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    (output_root / "summary.json").write_text(
        json.dumps(summary_rows, ensure_ascii=False, indent=2),
        encoding="utf-8"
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
                require_success=EVAL_REQUIRE_SUCCESS
            )
            print(f"Auto evaluation finished for {run_name}")
        except Exception as exc:
            print(f"[WARN] Auto evaluation failed for {run_name}: {exc}")

    return {
        "base_run_name": base_run_name,
        "run_name": run_name,
        "repeat_index": repeat_index,
        "output_root": output_root,
        "evaluation_csv": output_root / "evaluation_seed_edgef1_time.csv",
    }


def validate_config():
    if not API_KEY or API_KEY == "YOUR_API_KEY":
        raise ValueError("Please set API_KEY in scripts/run_batch_experiments.py before running.")
    for run_cfg in EXPERIMENT_RUNS:
        if run_cfg.get("enable_ai_check") and (not AUDITOR_API_KEY or AUDITOR_API_KEY == "YOUR_AUDITOR_API_KEY"):
            raise ValueError("AUDITOR_API_KEY must be set when an experiment enables AI self-check.")
    dataset_root = resolve_project_path(DATASET_ROOT)
    if not dataset_root.exists():
        raise FileNotFoundError(f"Dataset root not found: {dataset_root}")
    if REPEAT_RUNS < 1:
        raise ValueError("REPEAT_RUNS must be >= 1.")


def main():
    validate_config()
    run_results = []

    for repeat_index in range(1, REPEAT_RUNS + 1):
        batch_index = repeat_index
        if REPEAT_RUNS > 1:
            print("=" * 80)
            print(f"[BATCH {batch_index}/{REPEAT_RUNS}] Starting repeated experiment batch")
            print("=" * 80)
        for run_cfg in EXPERIMENT_RUNS:
            run_results.append(run_single_experiment(run_cfg, repeat_index=repeat_index, batch_index=batch_index))

    if EXPORT_AGGREGATE_EVAL_XLS and run_results:
        export_aggregate_eval_xls(run_results)


if __name__ == "__main__":
    main()
