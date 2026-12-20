import json
import csv
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

import re
from typing import Dict, Any


def normalize_spice_value(val: str) -> str:
    """去物理单位，保留数量级"""
    if not isinstance(val, str):
        return str(val).strip()
    val = val.strip().lower()
    val = re.sub(r'(v|ohms?|f)$', '', val)
    return val


def normalize_node(node: str) -> str:
    """消除节点命名幻觉"""
    if not isinstance(node, str):
        node = str(node)
    node = node.strip().lower()
    if node in ["gnd", "ground", "node_0", "0"]:
        return "0"
    node = re.sub(r'^node_?', '', node)
    return node


def normalize_id(raw_id: str, comp_type: str) -> str:
    """
    【核心创新】：将各种千奇百怪的 ID 归一化为严格的标准排序键
    例如: 'RR1' -> 'R1', 'Capacitor_2' -> 'C2', 'V_in' -> 'V_in'
    """
    raw_id = str(raw_id).strip()
    # 提取 ID 中的所有数字
    numbers = re.findall(r'\d+', raw_id)
    if numbers:
        num = numbers[0]
        # 根据类型生成标准前缀
        if comp_type == 'Resistor': return f"R{num}"
        if comp_type == 'Capacitor': return f"C{num}"
        if comp_type == 'Voltage': return f"V{num}"
        if comp_type == 'Diode': return f"D{num}"
        if comp_type == 'OpAmp': return f"E{num}"
    return raw_id.upper()  # 如果没有数字（比如叫 V_bat），就转大写


def calculate_semantic_accuracy(gen_gir: Dict[str, Any], gt_gir: Dict[str, Any]) -> float:
    """
    基于用户指定的“排序规则对齐”思想重构的评测算法。
    通过归一化 ID 实现 1对1 精确对比，抛弃贪心算法。
    """
    try:
        raw_gen_entities = gen_gir.get("explicit_entity_tensor", [])
        raw_gt_entities = gt_gir.get("explicit_entity_tensor", [])
        gen_deps = gen_gir.get("logical_dependency_tensor", {})
        gt_deps = gt_gir.get("logical_dependency_tensor", {})

        if not raw_gt_entities:
            return 1.0 if not raw_gen_entities else 0.0

        # 1. 按照你的思想：重构/排序 Entities 和 Deps，建立标准索引字典
        # 键为标准化 ID (如 'R1', 'C2')，值为 (entity, norm_nodes)
        gt_aligned = {}
        for ent in raw_gt_entities:
            norm_id = normalize_id(ent["id"], ent["type"])
            nodes = [normalize_node(n) for n in gt_deps.get(ent["id"], []) if n != 'DC']
            gt_aligned[norm_id] = (ent, nodes)

        gen_aligned = {}
        for ent in raw_gen_entities:
            norm_id = normalize_id(ent["id"], ent["type"])
            nodes = [normalize_node(n) for n in gen_deps.get(ent["id"], []) if n != 'DC']
            gen_aligned[norm_id] = (ent, nodes)

        # 2. 严格的一对一比较 (Pairwise Comparison)
        SYMMETRIC_COMPONENTS = {"Resistor", "Capacitor", "Inductor"}
        entity_scores = []

        for norm_id, (gt_ent, gt_nodes) in gt_aligned.items():
            # 如果 Gen 里根本没有生成这个标准 ID 的元件
            if norm_id not in gen_aligned:
                entity_scores.append(0.0)
                continue

            gen_ent, gen_nodes = gen_aligned[norm_id]

            # 类型比较
            if gt_ent.get("type") != gen_ent.get("type"):
                entity_scores.append(0.0)
                continue

            score = 0.4  # ID 对齐且类型匹配，得基础分

            # 数值比较 (如你的第3点所说，对齐后只需比较 value 和 连线)
            if normalize_spice_value(gt_ent.get("value")) == normalize_spice_value(gen_ent.get("value")):
                score += 0.3

            # 连线比较
            if len(gt_nodes) == len(gen_nodes) and len(gt_nodes) > 0:
                if gt_ent.get("type") in SYMMETRIC_COMPONENTS:
                    if sorted(gt_nodes) == sorted(gen_nodes):
                        score += 0.3
                else:
                    if gt_nodes == gen_nodes:
                        score += 0.3

            entity_scores.append(round(score, 2))

        # 3. 计算最终得分
        final_score = sum(entity_scores) / len(gt_aligned)

        # 幻觉惩罚：如果生成了多余的 ID
        extra_entities = len(gen_aligned) - len(gt_aligned)
        if extra_entities > 0:
            penalty = (extra_entities / len(gen_aligned)) * 0.1
            final_score = max(0.0, final_score - penalty)

        return final_score

    except Exception as e:
        print(f"[WARN] Error calculating accuracy: {e}")
        return 0.0


def calculate_semantic_accuracy_deprecated(gen_gir: Dict[str, Any], gt_gir: Dict[str, Any]) -> float:
    """Calculate semantic accuracy between generated and ground truth GIR."""
    try:
        gen_entities = {e["id"]: e for e in gen_gir.get("explicit_entity_tensor", [])}
        gt_entities = {e["id"]: e for e in gt_gir.get("explicit_entity_tensor", [])}
        gen_deps = gen_gir.get("logical_dependency_tensor", {})
        gt_deps = gt_gir.get("logical_dependency_tensor", {})

        if not gt_entities:
            return 1.0 if not gen_entities else 0.0

        entity_scores = []
        matched_gen_ids = set()

        for gt_id, gt_entity in gt_entities.items():
            best_match_score = 0.0
            best_gen_id = None

            for gen_id, gen_entity in gen_entities.items():
                if gen_id in matched_gen_ids:
                    continue

                id_match = (gt_id.upper() in gen_id.upper() or gen_id.upper() in gt_id.upper())
                if not id_match:
                    continue

                type_match = gen_entity.get("type") == gt_entity.get("type")
                gen_val_raw = gen_entity.get("value", "")
                gt_val_raw = gt_entity.get("value", "")
                value_match = (normalize_spice_value(gen_val_raw) == normalize_spice_value(gt_val_raw))

                gen_nodes = gen_deps.get(gen_id, [])
                # Filter 'DC' as in the baseline script update
                gen_nodes = [i for i in gen_nodes if i != 'DC']
                gt_nodes = gt_deps.get(gt_id, [])
                gen_nodes = ["0" if n.lower() in ["gnd", "ground"] else n for n in gen_nodes]
                gt_nodes = ["0" if n.lower() in ["gnd", "ground"] else n for n in gt_nodes]
                conn_match = (set(gen_nodes) == set(gt_nodes))

                score = (0.4 if type_match else 0.0) + \
                        (0.3 if value_match else 0.0) + \
                        (0.3 if conn_match else 0.0)

                if score > best_match_score:
                    best_match_score = score
                    best_gen_id = gen_id

            if best_gen_id:
                matched_gen_ids.add(best_gen_id)
                entity_scores.append(best_match_score)
            else:
                entity_scores.append(0.0)

        if not entity_scores:
            return 0.0

        final_score = sum(entity_scores) / len(gt_entities)
        if len(gen_entities) > len(gt_entities):
            penalty = (len(gen_entities) - len(gt_entities)) / len(gen_entities) * 0.1
            final_score = max(0.0, final_score - penalty)
        return final_score
    except Exception as e:
        print(f"[WARN] Error calculating accuracy: {e}")
        return 0.0

def process_results():
    base_dir = Path("outputs/spice")
    data_dir = Path("data/spice")
    methods = ["TopoGen", "CoT", "E2E", "ReAct"]  # "TopoGen", "CoT", "E2E", "ReAct"
    all_results = []

    for method in methods:
        method_dir = base_dir / method
        if not method_dir.exists():
            print(f"[ERROR] Method directory not found: {method_dir}")
            continue

        # Find testX folders (specifically test16 to test30)
        for i in range(1, 31):
            # if i <= 23:  # 筛选
            #     continue
            case_name = f"test{i}"
            case_dir = method_dir / case_name
            if not case_dir.exists():
                continue

            for mode in ["text", "image"]:
                results_dir = case_dir / mode
                if not results_dir.exists():
                    continue

                # Load Ground Truth
                gt_input_file = data_dir / case_name / "input.json"
                if not gt_input_file.exists():
                    print(f"[WARN] GT input not found for {case_name}")
                    continue
                with open(gt_input_file, 'r', encoding='utf-8') as f:
                    gt_data = json.load(f)
                    gt_gir = gt_data.get("gt_gir", {})

                # Load existing feasibility and execution metrics
                metrics_data = {}
                if method == "TopoGen":
                    metrics_path = results_dir / "metrics.json"
                else:
                    metrics_path = results_dir / "trace.json"

                if not metrics_path.exists():
                    print(f"[ERROR] Metrics/trace file missing in {results_dir}")
                    continue

                with open(metrics_path, 'r', encoding='utf-8') as f:
                    metrics_raw = json.load(f)
                    # Field mapping
                    metrics_data["feasible"] = metrics_raw.get("feasible") if method == "TopoGen" else metrics_raw.get("feasibility")
                    metrics_data["execution_time"] = metrics_raw.get("execution_time", 0.0)
                    # Copy other fields for TopoGen if needed
                    for k, v in metrics_raw.items():
                        if k not in ["feasible", "feasibility", "semantic_accuracy", "execution_time"]:
                            metrics_data[k] = v

                # Recalculate semantic accuracy if feasible
                accuracy = 0.0
                if metrics_data.get("feasible"):
                    gir_path = results_dir / "GIR.json"
                    if gir_path.exists():
                        with open(gir_path, 'r', encoding='utf-8') as f:
                            gen_gir = json.load(f)
                        accuracy = calculate_semantic_accuracy(gen_gir, gt_gir)
                    else:
                        print(f"  [WARN] GIR.json missing for feasible case {case_name} ({method}/{mode})")

                metrics_data["semantic_accuracy"] = accuracy
                
                # Save new_metrics.json
                with open(results_dir / "new_metrics.json", "w", encoding='utf-8') as f:
                    json.dump(metrics_data, f, indent=2)

                # Store result for CSV
                all_results.append({
                    "case_ID": case_name,
                    "method": method if mode == "text" else f"{method}_image",
                    "feasible_Rate": 1.0 if metrics_data.get("feasible") else 0.0,
                    "semantic_accuracy": accuracy,
                    "execution_time": metrics_data.get("execution_time", 0.0),
                    "num_components": len(gt_gir.get("explicit_entity_tensor", []))
                })

    # Generate total_results.csv
    with open("total_results.csv", "w", newline='') as f:
        writer = csv.DictWriter(f, fieldnames=["case_ID", "method", "feasible_Rate", "semantic_accuracy", "execution_time", "num_components"])
        writer.writeheader()
        writer.writerows(all_results)

    # Generate average_results.csv
    # Mapping based on user request:
    # 16-18: 5, 19-21: 10, 22-24: 15, 25-27: 20, 28-30: 25
    # I'll just use the actual count from gt_gir for more accuracy, but let's follow the user's mapping for consistency.
    comp_map = {
        "16": 5, "17": 5, "18": 5,
        "19": 10, "20": 10, "21": 10,
        "22": 15, "23": 15, "24": 15,
        "25": 20, "26": 20, "27": 20,
        "28": 25, "29": 25, "30": 25
    }
    
    avg_data = {} # (comp_count, method) -> stats
    for res in all_results:
        case_num = res["case_ID"].replace("test", "")
        if case_num not in comp_map:
            continue
        
        comp_count = comp_map[case_num]
        method = res["method"]
        key = (comp_count, method)
        
        if key not in avg_data:
            avg_data[key] = {"feasible_total": 0, "accuracy_sum": 0, "feasible_count": 0, "time_sum": 0, "total_count": 0}
        
        avg_data[key]["total_count"] += 1
        avg_data[key]["feasible_total"] += res["feasible_Rate"]
        avg_data[key]["time_sum"] += res["execution_time"]
        
        if res["feasible_Rate"] > 0:
            avg_data[key]["accuracy_sum"] += res["semantic_accuracy"]
            avg_data[key]["feasible_count"] += 1

    with open("average_results.csv", "w", newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["number_of_components", "method", "average_feasible_Rate", "average_semantic_accuracy", "average_response_time"])
        for (comp_count, method), stats in sorted(avg_data.items()):
            avg_feasible = stats["feasible_total"] / stats["total_count"]
            # avg_accuracy = (stats["accuracy_sum"] / stats["feasible_count"]) if stats["feasible_count"] > 0 else "N/A"
            avg_accuracy = (stats["accuracy_sum"] / stats["total_count"]) if stats["total_count"] > 0 else "N/A"

            avg_time = stats["time_sum"] / stats["total_count"]
            writer.writerow([comp_count, method, f"{avg_feasible:.1%}", f"{avg_accuracy:.1%}" if isinstance(avg_accuracy, float) else "N/A", f"{avg_time:.2f}"])

if __name__ == "__main__":
    process_results()
    print("Batch evaluation complete. CSV files generated.")
