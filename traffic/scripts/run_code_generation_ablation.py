import csv
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from src.ai_logic import call_llm_engine, save_structured_payload
from evaluate_predictions import evaluate_experiment

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# =========================
# Edit Config Here
# =========================
DATASET_ROOT = "dataset"
OUTPUT_ROOT = "experiment_results"
RUN_NAME = "Gemini_direct_code_no_math_no_aicheck_20"
MODEL = "Gemini"
API_KEY = os.getenv("TOPOGEN_API_KEY", "YOUR_API_KEY")
TEMPERATURE = 0.1
SAVE_TRACE = False
AUTO_EVALUATE = True
EVAL_TOLERANCE = 1e-6
EVAL_REQUIRE_SUCCESS = True
RETRY_INTERVAL = 5.0
MAX_RETRIES = 3
SKIP_EXISTING_SUCCESS = False
NODE_SIZES = [20]
SEEDS = [1, 2, 3, 4, 5]
INPUT_MODE = "combined"
EXEC_TIMEOUT_SEC = 120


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
    raise ValueError(f"Unsupported input_mode for this ablation: {input_mode}")


def ensure_exists(path):
    if path is None:
        return
    if not Path(path).exists():
        raise FileNotFoundError(path)


def build_direct_executable_prompt(user_text=None, has_image=False):
    intro = (
        "You are a Traffic Simulation Python Engineer. Generate executable Python code that builds a SUMO .net.xml file from the provided visual and textual inputs."
        if has_image else
        "You are a Traffic Simulation Python Engineer. Generate executable Python code that builds a SUMO .net.xml file from the provided textual requirements."
    )
    body = (
        "Return Python code only. Do not output markdown fences, explanations, comments, or thinking process.\n"
        "The code will be executed directly. It must run successfully as a standalone script.\n"
        "The script must do all of the following:\n"
        "1. import sys\n"
        "2. import create_sumo_network from scripts.code_generation_ablation_runtime\n"
        "3. read the output .net.xml path from sys.argv[1]\n"
        "4. define node_coordinates and adjacency_matrix using Python literals\n"
        "5. optionally define edge_names and tls_config; if unused, set them to None\n"
        "6. call create_sumo_network(node_coordinates, adjacency_matrix, output_filename=output_net_file, keep_temp_files=False, edge_names=edge_names, tls_config=tls_config)\n"
        "7. if create_sumo_network returns False, raise SystemExit(1)\n\n"
        "Rules:\n"
        "- Preserve node numbering from the image when labels exist.\n"
        "- Maintain geometric proportions.\n"
        "- adjacency_matrix[i][j] is a directed road from i to j.\n"
        "- Use [speed_mps, num_lanes] for connected edges and None for missing edges.\n"
        "- Default speed is 13.9 and default lanes is 1 unless the input clearly specifies otherwise.\n"
        "- All variables must be plain Python literals, not function calls or placeholders.\n"
        "- The code must be complete and executable on its own.\n\n"
        "Expected variable names:\n"
        "node_coordinates = [...]\n"
        "adjacency_matrix = [...]\n"
        "edge_names = None\n"
        "tls_config = None\n\n"
        "The first executable lines of the script should resemble:\n"
        "import sys\n"
        "from scripts.code_generation_ablation_runtime import create_sumo_network\n"
        "output_net_file = sys.argv[1]\n"
    )
    if user_text:
        body += f"\nUSER REQUIREMENTS:\n{user_text}\n"
    return intro + "\n\n" + body


def strip_code_fences(text):
    if not text:
        return ""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()


def extract_payload_from_net_xml(net_file):
    tree = ET.parse(net_file)
    root = tree.getroot()

    node_map = {}
    for junction in root.findall("junction"):
        node_id = junction.get("id")
        if node_id is None or not node_id.isdigit():
            continue
        node_map[int(node_id)] = [float(junction.get("x", 0.0)), float(junction.get("y", 0.0))]

    if not node_map:
        return None

    n = max(node_map.keys()) + 1
    node_coordinates = [node_map.get(i) for i in range(n)]
    if any(coord is None for coord in node_coordinates):
        return None

    adjacency_matrix = [[None for _ in range(n)] for _ in range(n)]
    for edge in root.findall("edge"):
        edge_id = edge.get("id", "")
        src = edge.get("from")
        dst = edge.get("to")
        if edge_id.startswith(":"):
            continue
        if src is None or dst is None or not src.isdigit() or not dst.isdigit():
            continue
        i = int(src)
        j = int(dst)
        speed = float(edge.get("speed", 13.9))
        lanes = float(edge.get("numLanes", 1))
        adjacency_matrix[i][j] = [speed, lanes]

    return {
        "node_coordinates": node_coordinates,
        "adjacency_matrix": adjacency_matrix,
        "traffic_flows": [],
        "tls_settings": {},
        "vtype_params": {},
    }


def run_direct_code_generation(sample_id, user_text, image_path, sample_dir):
    prompt = build_direct_executable_prompt(user_text=user_text, has_image=image_path is not None)

    started = time.perf_counter()
    raw_response, _ = call_llm_engine(
        model_brand=MODEL,
        api_key=API_KEY,
        prompt=prompt,
        image_file=str(image_path) if image_path else None,
        log_label=f"{sample_id}_direct_code_exec",
        temperature=TEMPERATURE,
        save_trace=SAVE_TRACE,
    )
    llm_elapsed = time.perf_counter() - started

    code_text = strip_code_fences(raw_response)
    code_path = sample_dir / "generated_model_code.py"
    code_path.write_text(code_text, encoding="utf-8")

    net_path = sample_dir / "generated_model.net.xml"
    exec_started = time.perf_counter()
    exec_result = subprocess.run(
        [sys.executable, str(code_path), str(net_path)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=EXEC_TIMEOUT_SEC,
    )
    exec_elapsed = time.perf_counter() - exec_started
    total_elapsed = llm_elapsed + exec_elapsed

    (sample_dir / "generated_model_code.stdout.txt").write_text(exec_result.stdout or "", encoding="utf-8")
    (sample_dir / "generated_model_code.stderr.txt").write_text(exec_result.stderr or "", encoding="utf-8")

    payload = None
    saved_path = None
    if exec_result.returncode == 0 and net_path.exists():
        payload = extract_payload_from_net_xml(net_path)
        if payload is not None:
            saved_path = save_structured_payload(
                payload,
                output_path=str(sample_dir / "prediction_payload.json"),
                file_prefix=sample_id,
                metadata={
                    "sample_id": sample_id,
                    "experiment_name": RUN_NAME,
                    "mode": "direct_code_no_math_xml_execution",
                    "llm_response_time_sec": llm_elapsed,
                    "execution_time_sec": exec_elapsed,
                    "response_time_sec": total_elapsed,
                    "prompt": prompt,
                    "image_path": str(image_path) if image_path else None,
                    "generated_code_path": str(code_path),
                    "generated_net_path": str(net_path),
                },
                raw_response=raw_response,
            )

    return {
        "prompt": prompt,
        "raw_response": raw_response,
        "payload": payload,
        "response_time_sec": total_elapsed,
        "llm_response_time_sec": llm_elapsed,
        "execution_time_sec": exec_elapsed,
        "saved_path": saved_path,
        "generated_code_path": str(code_path),
        "generated_net_path": str(net_path),
        "execution_returncode": exec_result.returncode,
    }


def run_experiment():
    output_root = resolve_project_path(OUTPUT_ROOT) / RUN_NAME
    output_root.mkdir(parents=True, exist_ok=True)
    summary_rows = []

    for node_size in NODE_SIZES:
        for seed in SEEDS:
            sample_id = f"nodes_{node_size}_seed_{seed}"
            sample_inputs = resolve_sample_inputs(resolve_project_path(DATASET_ROOT), node_size, seed, INPUT_MODE)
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
                    print(f"[SKIP] {RUN_NAME} / {sample_id} already succeeded")
                    summary_rows.append(old_meta)
                    continue

            user_text = read_text_file(text_path)
            attempts = []
            result = None
            success = False
            last_error = None
            total_attempts = MAX_RETRIES + 1

            for attempt_idx in range(1, total_attempts + 1):
                try:
                    result = run_direct_code_generation(sample_id, user_text, image_path, sample_dir)
                    parsed = result.get("payload") is not None
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": result.get("response_time_sec"),
                        "llm_response_time_sec": result.get("llm_response_time_sec"),
                        "execution_time_sec": result.get("execution_time_sec"),
                        "payload_parsed": parsed,
                        "execution_returncode": result.get("execution_returncode"),
                    })
                    if parsed:
                        success = True
                        break
                    last_error = "payload_not_parsed"
                    print(f"[{RUN_NAME}][{sample_id}] executable-code pipeline failed in attempt {attempt_idx}/{total_attempts}")
                except Exception as exc:
                    last_error = str(exc)
                    attempts.append({
                        "attempt": attempt_idx,
                        "response_time_sec": None,
                        "payload_parsed": False,
                        "error": last_error,
                    })
                    print(f"[{RUN_NAME}][{sample_id}] attempt {attempt_idx}/{total_attempts} failed: {last_error}")
                if attempt_idx < total_attempts:
                    time.sleep(max(0.0, RETRY_INTERVAL))

            metadata = {
                "sample_id": sample_id,
                "node_size": node_size,
                "seed": seed,
                "model": MODEL,
                "experiment_name": RUN_NAME,
                "input_mode": INPUT_MODE,
                "enable_ai_check": False,
                "response_time_sec": result.get("response_time_sec") if result else None,
                "llm_response_time_sec": result.get("llm_response_time_sec") if result else None,
                "execution_time_sec": result.get("execution_time_sec") if result else None,
                "payload_parsed": result.get("payload") is not None if result else False,
                "text_path": str(text_path) if text_path else None,
                "image_path": str(image_path) if image_path else None,
                "saved_payload_path": result.get("saved_path") if result else None,
                "generated_code_path": result.get("generated_code_path") if result else None,
                "generated_net_path": result.get("generated_net_path") if result else None,
                "iteration_payload_paths": [],
                "success": success,
                "attempt_count": len(attempts),
                "max_retries": MAX_RETRIES,
                "retry_interval": RETRY_INTERVAL,
                "last_error": last_error,
                "attempts": attempts,
                "ai_check": {"enabled": False, "agreed": False, "logs": []},
            }
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            summary_rows.append(metadata)
            print(
                f"[{RUN_NAME}][{sample_id}] success={success} parsed={metadata['payload_parsed']} "
                f"attempts={metadata['attempt_count']} response_time_sec={metadata['response_time_sec']}"
            )

    summary_csv = output_root / "summary.csv"
    with open(summary_csv, "w", encoding="utf-8-sig", newline="") as f:
        fieldnames = list(summary_rows[0].keys()) if summary_rows else [
            "sample_id", "node_size", "seed", "model", "experiment_name", "input_mode", "enable_ai_check",
            "response_time_sec", "payload_parsed", "text_path", "image_path", "saved_payload_path",
            "success", "attempt_count", "max_retries", "retry_interval", "last_error", "attempts", "ai_check"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    (output_root / "summary.json").write_text(json.dumps(summary_rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved summary to {summary_csv}")

    if AUTO_EVALUATE:
        evaluate_experiment(
            experiment_dir=output_root,
            dataset_root=DATASET_ROOT,
            tolerance=EVAL_TOLERANCE,
            node_sizes=NODE_SIZES,
            seeds=SEEDS,
            require_success=EVAL_REQUIRE_SUCCESS,
        )
        print(f"Auto evaluation finished for {RUN_NAME}")


def validate_config():
    if not API_KEY or API_KEY == "YOUR_API_KEY":
        raise ValueError("Please set API_KEY in scripts/run_code_generation_ablation.py before running.")
    dataset_root = resolve_project_path(DATASET_ROOT)
    if not dataset_root.exists():
        raise FileNotFoundError(f"Dataset root not found: {dataset_root}")


def main():
    validate_config()
    run_experiment()


if __name__ == "__main__":
    main()
