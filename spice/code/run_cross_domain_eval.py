"""
TopoGen Cross-Domain Evaluation Script (Headless)
Supports batch evaluation across multiple domains (SUMO, SPICE) with structured output

Output Structure:
outputs/
  spice/
    summary.json              # Overall metrics
    test1/
      GIR.json                # Generated GIR
      result.cir              # Compiled circuit
      result.log              # Simulation log
      metrics.json            # Test-specific metrics
    test2/
      ...
"""
import re
import json
import time
import argparse
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
import sys

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.domain_config import DOMAIN_REGISTRY, DomainConfig
from src.ai_logic import call_google_ai_vision, clean_and_parse_json, ai_cross_verification, build_multimodal_prompt
from src.skill_library.compiler import execute_compilation
from src.config import get_config
from src.skill_library.spice.enhanced_skill_library import EnhancedSpiceSkillLibrary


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

class CrossDomainEvaluator:
    """Enhanced evaluator with structured output organization"""

    def __init__(self, domain: str, api_key: str = None, auditor_key: str = None, output_base: str = "outputs"):
        """
        Initialize evaluator

        Args:
            domain: Domain name ('sumo', 'spice')
            api_key: LLM API key (optional)
            auditor_key: Auditor API key (optional)
            output_base: Base output directory
        """
        self.domain = domain
        self.api_key = api_key
        self.auditor_key = auditor_key
        self.output_base = Path(output_base) / domain
        self.output_base.mkdir(parents=True, exist_ok=True)

        # Get domain configuration
        self.domain_config = DOMAIN_REGISTRY.get_domain(domain)
        if not self.domain_config:
            raise ValueError(f"Unknown domain: {domain}")

        print(f"[OK] Initialized evaluator for domain: {domain}")
        print(f"  Output directory: {self.output_base}")
        print(f"  Active skills: {len(self.domain_config.active_skills)}")  # TODO: Add active skills

    def load_case_from_directory(self, test_dir: str) -> Dict[str, Any]:
        """
        Load test case from organized directory

        Args:
            test_dir: Test case directory (e.g., "data/spice/test1")

        Returns:
            Test case dictionary with optional 'image_file' field
        """
        test_dir = Path(test_dir)
        input_file = test_dir / "input.json"

        if not input_file.exists():
            raise FileNotFoundError(f"Input file not found: {input_file}")

        with open(input_file, 'r') as f:
            case = json.load(f)

        # Check for image file (picture.jpg or circuit.jpg or circuit_diagram.jpg)
        possible_image_names = ["picture.jpg", "circuit.jpg", "circuit_diagram.jpg"]
        image_file = None
        for img_name in possible_image_names:
            img_path = test_dir / img_name
            if img_path.exists():
                image_file = img_path
                print(f"  [INFO] Found image: {img_name}")
                break

        if image_file:
            case["image_file"] = str(image_file)

        return case

    def evaluate_single_case(self, test_dir: str, use_audit: bool = True, has_image: bool = False) -> Dict[str, Any]:
        """
        Evaluate a single test case with structured output

        Args:
            test_dir: Test case directory
            use_audit: Whether to use generator-auditor negotiation

        Returns:
            Evaluation results
        """
        # Load test case
        case = self.load_case_from_directory(test_dir)
        case_id = case.get("id", "unknown")
        difficulty = case.get("difficulty", "Unknown")

        print(f"\n{'='*60}")
        print(f"Evaluating Case {case_id}: {difficulty}")
        print(f"{'='*60}")

        # Create output directory for this test
        # Check for image file
        # image_file = case.get("image_file")
        # has_image = image_file is not None

        if has_image:
            image_file = case.get("image_file")
            print(f"  [INFO] Using image input: {image_file}")
            test_output_dir = self.output_base / f"test{case_id}" / "image"
        else:
            image_file = None
            print("  [INFO] No image input")
            test_output_dir = self.output_base / f"test{case_id}"
        test_output_dir.mkdir(exist_ok=True)

        start_time = time.time()
        result = {
            "id": case_id,
            "difficulty": difficulty,
            "prompt": case.get("prompt", ""),  #  case.get("prompt", "")[:100] + "..."
            "success": False,
            "feasible": False,
            "semantic_accuracy": 0.0,
            "execution_time": 0.0,
            "error": None,
            "output_dir": str(test_output_dir)
        }

        try:
            # Step 1: Generate GIR using LLM
            print("\n[Step 1] Generating GIR from prompt...")
            prompt = case.get("prompt", "")

            if has_image:
                print(f"  [INFO] Using image input: {image_file}")
                # Load image file
                from pathlib import Path
                img_path = Path(image_file)
                if img_path.exists():
                    with open(img_path, 'rb') as f:
                        image_data = f.read()
                else:
                    print(f"  [WARN] Image file not found: {image_file}")
                    image_data = None
                    has_image = False
            else:
                image_data = None

            if use_audit:
                # Build multimodal prompt
                mm_prompt = build_multimodal_prompt(prompt, has_image=has_image, domain_config=self.domain_config)

                # Initial generation
                initial_gir_text, history = call_google_ai_vision(
                    self.api_key,
                    text_prompt=mm_prompt,
                    image_file=image_data
                )

                if not initial_gir_text:
                    raise Exception("Failed to generate initial GIR")

                # Run negotiation
                data1, data2, agreed, _, _, logs = ai_cross_verification(
                    self.api_key,
                    self.auditor_key,
                    prompt,
                    initial_gir_text,
                    image_file=image_data
                )

                if not agreed:
                    print("⚠️  Generator-Auditor did not reach consensus")

            else:
                # Direct generation without audit
                mm_prompt = build_multimodal_prompt(prompt, has_image=has_image, domain_config=self.domain_config)
                gir_text, _ = call_google_ai_vision(
                    self.api_key,
                    text_prompt=mm_prompt,
                    image_file=image_data
                )

                if not gir_text:
                    raise Exception("Failed to generate GIR")

                data1, data2 = clean_and_parse_json(gir_text)

            # Store generated GIR
            if self.domain == "spice":
                gir_data = {
                    "explicit_entity_tensor": data1,
                    "logical_dependency_tensor": data2
                }
            else:
                gir_data = {
                    "node_coordinates": data1,
                    "adjacency_matrix": data2
                }

            # Save GIR to file
            gir_file = test_output_dir / "GIR.json"
            with open(gir_file, 'w') as f:
                json.dump(gir_data, f, indent=2)

            result["generated_gir"] = gir_data
            print(f"[OK] GIR generated and saved to: {gir_file}")

            # Step 2: Compile and execute based on domain
            print("\n[Step 2] Compiling and executing...")

            if self.domain == "spice":
                # Use EnhancedSpiceSkillLibrary
                lib = EnhancedSpiceSkillLibrary(
                    sim_name=f"Case_{case_id}_{difficulty}",
                    ngspice_path=get_config().ngspice_path
                )

                # Compile from GIR
                lib.compile_from_gir(gir_data)
                lib.set_dc_analysis()

                # Execute
                circuit_file = test_output_dir / "result.cir"
                success, output = lib.execute(str(circuit_file))

                result["feasible"] = success
                result["compilation_result"] = {
                    "circuit_file": str(circuit_file),
                    "log_file": str(circuit_file.with_suffix('.log')),
                    "success": success
                }

                if success:
                    print(f"[OK] Circuit simulation successful")
                    print(f"  Circuit: {circuit_file}")
                    print(f"  Log: {circuit_file.with_suffix('.log')}")
                else:
                    print(f"[FAIL] Circuit simulation failed")
                    result["error"] = output

            else:
                # SUMO domain (placeholder)
                # TODO: Implement SUMO compilation and execution
                result["feasible"] = True
                print("⚠️  SUMO execution not yet implemented")

            # Step 3: Calculate semantic accuracy (if ground truth available)
            print("\n[Step 3] Calculating semantic accuracy...")

            if "gt_gir" in case:
                semantic_acc = self._calculate_semantic_accuracy(
                    gir_data,
                    case["gt_gir"]
                )
                result["semantic_accuracy"] = semantic_acc
                print(f"[OK] Semantic accuracy: {semantic_acc:.2%}")
            else:
                print("[WARN] No ground truth available, skipping semantic accuracy")

            result["success"] = True

        except Exception as e:
            result["error"] = str(e)
            print(f"[FAIL] Evaluation failed: {e}")

        finally:
            # Calculate execution time
            result["execution_time"] = time.time() - start_time
            print(f"\nExecution time: {result['execution_time']:.2f}s")

            # Save metrics for this test
            metrics_file = test_output_dir / "metrics.json"
            with open(metrics_file, 'w') as f:
                json.dump({
                    "id": result["id"],
                    "difficulty": result["difficulty"],
                    "feasible": result["feasible"],
                    "semantic_accuracy": result["semantic_accuracy"],
                    "execution_time": result["execution_time"],
                    "error": result["error"]
                }, f, indent=2)

            print(f"[OK] Metrics saved to: {metrics_file}")

        return result

    def _calculate_semantic_accuracy(self, generated_gir: Dict[str, Any], gt_gir: Dict[str, Any]) -> float:
        """Calculate semantic accuracy between generated and ground truth GIR"""
        try:
            if self.domain == "spice":
                return self._calculate_spice_accuracy(generated_gir, gt_gir)
            else:
                return self._calculate_sumo_accuracy(generated_gir, gt_gir)
        except Exception as e:
            print(f"Warning: Error calculating semantic accuracy: {e}")
            return 0.0

    def _calculate_spice_accuracy_original(self, generated: Dict[str, Any], gt: Dict[str, Any]) -> float:
        """Calculate accuracy for SPICE domain"""
        gen_entities = generated.get("explicit_entity_tensor", [])
        gt_entities = gt.get("explicit_entity_tensor", [])

        if not gen_entities or not gt_entities:
            return 0.0

        # Count components by type
        gen_counts = {}
        gt_counts = {}

        for comp in gen_entities:
            comp_type = comp.get("type", "")
            gen_counts[comp_type] = gen_counts.get(comp_type, 0) + 1

        for comp in gt_entities:
            comp_type = comp.get("type", "")
            gt_counts[comp_type] = gt_counts.get(comp_type, 0) + 1

        # Calculate accuracy based on component type matches
        all_types = set(list(gen_counts.keys()) + list(gt_counts.keys()))
        total_diff = 0

        for comp_type in all_types:
            gen_count = gen_counts.get(comp_type, 0)
            gt_count = gt_counts.get(comp_type, 0)
            total_diff += abs(gen_count - gt_count)

        max_components = max(len(gen_entities), len(gt_entities))
        if max_components == 0:
            return 0.0

        accuracy = 1.0 - (total_diff / (2 * max_components))
        return max(0.0, accuracy)

    def _calculate_spice_accuracy(self, gen_gir: Dict[str, Any], gt_gir: Dict[str, Any]) -> float:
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

    def _calculate_sumo_accuracy(self, generated: Dict[str, Any], gt: Dict[str, Any]) -> float:
        """Calculate accuracy for SUMO domain"""
        # For SUMO, compare node count and edge count
        gen_nodes = generated.get("node_coordinates", [])
        gt_nodes = gt.get("node_coordinates", [])

        gen_matrix = generated.get("adjacency_matrix", [])
        gt_matrix = gt.get("adjacency_matrix", [])

        # Count edges
        gen_edges = sum(1 for row in gen_matrix for cell in row if cell is not None)
        gt_edges = sum(1 for row in gt_matrix for cell in row if cell is not None)

        # Calculate accuracy
        node_accuracy = 1.0 - abs(len(gen_nodes) - len(gt_nodes)) / max(len(gt_nodes), 1)
        edge_accuracy = 1.0 - abs(gen_edges - gt_edges) / max(gt_edges, 1)

        return (node_accuracy + edge_accuracy) / 2

    def run_evaluation(self, data_dir: str = "data/spice", use_audit: bool = True, flag_has_image: bool = False) -> Dict[str, Any]:
        """
        Run complete evaluation on all test cases

        Args:
            data_dir: Base data directory (e.g., "data/spice")
            use_audit: Whether to use generator-auditor negotiation

        Returns:
            Summary results
        """
        data_path = Path(data_dir)
        if not data_path.exists():
            raise FileNotFoundError(f"Data directory not found: {data_dir}")

        # Get all test directories
        test_dirs = sorted([
            d for d in data_path.iterdir()
            if d.is_dir() and d.name.startswith("test") and (d / "input.json").exists()
        ], key=lambda x: int(x.name.replace("test", "")))

        print(f"\n{'='*60}")
        print(f"STARTING EVALUATION: {self.domain.upper()} DOMAIN")
        print(f"{'='*60}")
        print(f"Total cases: {len(test_dirs)}")
        print(f"Data directory: {data_dir}")
        print(f"Output directory: {self.output_base}")
        print(f"Using auditor: {use_audit}")
        print(f"{'='*60}")

        # Evaluate each case
        results = []
        for test_dir in test_dirs:
            try:
                if test_dirs.index(test_dir) >= 17:
                # test_dir = Path('data/spice/test11')
                    result = self.evaluate_single_case(str(test_dir), use_audit=use_audit, has_image=flag_has_image)
                    results.append(result)
            except Exception as e:
                print(f"\n[FAIL] Failed to evaluate {test_dir.name}: {e}")
                continue

        # Generate summary
        summary = self._generate_summary(results)

        # Save summary
        self._save_summary(summary)

        # Print summary
        self._print_summary(summary)

        return summary

    def _generate_summary(self, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate evaluation summary"""
        total = len(results)
        if total == 0:
            return {"error": "No results to summarize"}

        # Calculate metrics by difficulty
        summary = {
            "total_cases": total,
            "domain": self.domain,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "overall": {
                "feasibility_rate": 0.0,
                "avg_semantic_accuracy": 0.0,
                "avg_execution_time": 0.0,
                "success_rate": 0.0
            },
            "by_difficulty": {},
            "failed_cases": []
        }

        # Group by difficulty
        difficulties = ["Easy", "Medium", "Hard", "Extended"]
        for diff in difficulties:
            diff_results = [r for r in results if r.get("difficulty") == diff]
            if not diff_results:
                continue

            feasible = sum(1 for r in diff_results if r.get("feasible"))
            semantic_accs = [r.get("semantic_accuracy", 0) for r in diff_results if r.get("semantic_accuracy", 0) > 0]
            exec_times = [r.get("execution_time", 0) for r in diff_results]
            successes = sum(1 for r in diff_results if r.get("success"))

            summary["by_difficulty"][diff] = {
                "count": len(diff_results),
                "feasibility_rate": feasible / len(diff_results),
                "avg_semantic_accuracy": sum(semantic_accs) / max(len(semantic_accs), 1),
                "avg_execution_time": sum(exec_times) / len(exec_times),
                "success_rate": successes / len(diff_results)
            }

        # Calculate overall metrics
        all_feasible = sum(1 for r in results if r.get("feasible"))
        all_semantic_accs = [r.get("semantic_accuracy", 0) for r in results if r.get("semantic_accuracy", 0) > 0]
        all_exec_times = [r.get("execution_time", 0) for r in results]
        all_successes = sum(1 for r in results if r.get("success"))

        summary["overall"]["feasibility_rate"] = all_feasible / total
        summary["overall"]["avg_semantic_accuracy"] = sum(all_semantic_accs) / max(len(all_semantic_accs), 1)
        summary["overall"]["avg_execution_time"] = sum(all_exec_times) / len(all_exec_times)
        summary["overall"]["success_rate"] = all_successes / total

        # Collect failed cases
        summary["failed_cases"] = [
            {"id": r["id"], "error": r.get("error", "Unknown error")}
            for r in results if not r.get("success")
        ]

        return summary

    def _save_summary(self, summary: Dict[str, Any]):
        """Save evaluation summary"""
        summary_file = self.output_base / "summary.json"

        with open(summary_file, 'w') as f:
            json.dump(summary, f, indent=2)

        print(f"\n[OK] Summary saved to: {summary_file}")

    def _print_summary(self, summary: Dict[str, Any]):
        """Print evaluation summary"""
        print(f"\n{'='*60}")
        print(f"EVALUATION SUMMARY: {self.domain.upper()} DOMAIN")
        print(f"{'='*60}")

        overall = summary["overall"]
        print(f"\n📊 Overall Metrics:")
        print(f"  Feasibility Rate (FR): {overall['feasibility_rate']:.2%}")
        print(f"  Semantic Accuracy (SA): {overall['avg_semantic_accuracy']:.2%}")
        print(f"  Success Rate: {overall['success_rate']:.2%}")
        print(f"  Avg Execution Time: {overall['avg_execution_time']:.2f}s")

        print(f"\n📈 By Difficulty:")
        for diff, metrics in summary["by_difficulty"].items():
            print(f"\n  {diff}:")
            print(f"    Cases: {metrics['count']}")
            print(f"    FR: {metrics['feasibility_rate']:.2%}")
            print(f"    SA: {metrics['avg_semantic_accuracy']:.2%}")
            print(f"    Success: {metrics['success_rate']:.2%}")
            print(f"    Avg Time: {metrics['avg_execution_time']:.2f}s")

        if summary["failed_cases"]:
            print(f"\n❌ Failed Cases ({len(summary['failed_cases'])}):")
            for case in summary["failed_cases"][:5]:  # Show first 5
                print(f"   Case {case['id']}: {case['error'][:60]}...")

        print(f"\n{'='*60}")


def generate_summary_from_offline_results(data_dir: str = "outputs/spice", flag_has_image: bool = False) -> Dict[
    str, Any]:
    """
    从离线结果生成汇总报告

    Args:
        data_dir: 离线结果目录
        flag_has_image: 是否使用图片输入模式

    Returns:
        汇总报告
    """
    data_path = Path(data_dir)
    if not data_path.exists():
        raise FileNotFoundError(f"结果目录不存在: {data_dir}")

    print(f"\n{'=' * 60}")
    print(f"离线结果汇总: {data_path}")
    print(f"{'=' * 60}")

    # 收集所有测试结果
    results = []
    test_dirs = []

    # 查找所有测试目录
    for item in data_path.iterdir():
        if item.is_dir() and item.name.startswith("test"):
            test_dirs.append(item)

    # 按数字排序
    test_dirs.sort(key=lambda x: int(x.name.replace("test", "")))

    print(f"找到 {len(test_dirs)} 个测试目录")

    for test_dir in test_dirs:
        try:
            test_id = test_dir.name.replace("test", "")

            # 根据flag_has_image确定读取路径
            if flag_has_image:
                metrics_path = test_dir / "image" / "metrics.json"
            else:
                metrics_path = test_dir / "metrics.json"

            if not metrics_path.exists():
                print(f"  [警告] 未找到结果文件: {metrics_path}")
                continue

            with open(metrics_path, 'r') as f:
                metrics = json.load(f)

            # 构造结果结构
            result = {
                "id": test_id,
                "difficulty": metrics.get("difficulty", "Unknown"),
                "feasible": metrics.get("feasible", False),
                "semantic_accuracy": metrics.get("semantic_accuracy", 0.0),
                "execution_time": metrics.get("execution_time", 0.0),
                "success": metrics.get("feasible", False) and metrics.get("error") is None,
                "error": metrics.get("error")
            }

            results.append(result)
            print(f"  [OK] 已加载测试 {test_id}")

        except Exception as e:
            print(f"  [失败] 加载 {test_dir.name} 时出错: {e}")

    if not results:
        print("  [错误] 未找到任何有效结果")
        return {"error": "No valid results found"}

    # 生成汇总
    summary = generate_summary(results, domain=data_path.parent.name)

    # 保存汇总
    if flag_has_image:
        summary_file = data_path.parent / "TopoGen_summary_image.json"
    else:
        summary_file = data_path.parent / "TopoGen_summary_text.json"

    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)

    print(f"\n[OK] 汇总已保存到: {summary_file}")

    # 打印汇总
    print_summary(summary)

    return summary


def generate_summary(results: List[Dict[str, Any]], domain: str = "spice") -> Dict[str, Any]:
    """从结果列表生成汇总报告（独立函数）"""
    total = len(results)
    if total == 0:
        return {"error": "No results to summarize"}

    summary = {
        "total_cases": total,
        "domain": domain,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "offline_summary",
        "overall": {
            "feasibility_rate": 0.0,
            "avg_semantic_accuracy": 0.0,
            "avg_execution_time": 0.0,
            "success_rate": 0.0
        },
        "by_difficulty": {},
        "failed_cases": []
    }

    # 按难度分组
    difficulties = ["Easy", "Medium", "Hard", "Extended"]
    for diff in difficulties:
        diff_results = [r for r in results if r.get("difficulty") == diff]
        if not diff_results:
            continue

        feasible = sum(1 for r in diff_results if r.get("feasible"))
        semantic_accs = [r.get("semantic_accuracy", 0) for r in diff_results if r.get("semantic_accuracy", 0) > 0]
        exec_times = [r.get("execution_time", 0) for r in diff_results]
        successes = sum(1 for r in diff_results if r.get("success"))

        summary["by_difficulty"][diff] = {
            "count": len(diff_results),
            "feasibility_rate": feasible / len(diff_results),
            "avg_semantic_accuracy": sum(semantic_accs) / max(len(semantic_accs), 1),
            "avg_execution_time": sum(exec_times) / len(exec_times),
            "success_rate": successes / len(diff_results)
        }

    # 计算总体指标
    all_feasible = sum(1 for r in results if r.get("feasible"))
    all_semantic_accs = [r.get("semantic_accuracy", 0) for r in results if r.get("semantic_accuracy", 0) > 0]
    all_exec_times = [r.get("execution_time", 0) for r in results]
    all_successes = sum(1 for r in results if r.get("success"))

    summary["overall"]["feasibility_rate"] = all_feasible / total
    summary["overall"]["avg_semantic_accuracy"] = sum(all_semantic_accs) / max(len(all_semantic_accs), 1)
    summary["overall"]["avg_execution_time"] = sum(all_exec_times) / len(all_exec_times)
    summary["overall"]["success_rate"] = all_successes / total

    # 收集失败案例
    summary["failed_cases"] = [
        {"id": r["id"], "error": r.get("error", "Unknown error")}
        for r in results if not r.get("success")
    ]

    return summary


def print_summary(summary: Dict[str, Any]):
    """打印汇总报告（独立函数）"""
    print(f"\n{'=' * 60}")
    print(f"离线结果汇总报告: {summary.get('domain', '未知领域').upper()} 域")
    print(f"时间: {summary.get('timestamp', '未知时间')}")
    print(f"模式: {summary.get('mode', '离线汇总')}")
    print(f"{'=' * 60}")

    overall = summary.get("overall", {})
    if not overall:
        print("  [错误] 无有效汇总数据")
        return

    print(f"\n📊 总体指标:")
    print(f"  总计测试用例: {summary.get('total_cases', 0)}")
    print(f"  可行性比率 (FR): {overall.get('feasibility_rate', 0):.2%}")
    print(f"  语义准确率 (SA): {overall.get('avg_semantic_accuracy', 0):.2%}")
    print(f"  成功率: {overall.get('success_rate', 0):.2%}")
    print(f"  平均执行时间: {overall.get('avg_execution_time', 0):.2f}s")

    by_difficulty = summary.get("by_difficulty", {})
    if by_difficulty:
        print(f"\n📈 按难度细分:")
        for diff, metrics in by_difficulty.items():
            print(f"\n  {diff} 难度:")
            print(f"    案例数: {metrics.get('count', 0)}")
            print(f"    可行性比率: {metrics.get('feasibility_rate', 0):.2%}")
            print(f"    语义准确率: {metrics.get('avg_semantic_accuracy', 0):.2%}")
            print(f"    成功率: {metrics.get('success_rate', 0):.2%}")
            print(f"    平均执行时间: {metrics.get('avg_execution_time', 0):.2f}s")

    failed_cases = summary.get("failed_cases", [])
    if failed_cases:
        print(f"\n❌ 失败案例 ({len(failed_cases)}):")
        for case in failed_cases[:5]:  # 显示前5个
            print(f"   案例 {case.get('id', '未知')}: {case.get('error', '未知错误')[:60]}...")

    print(f"\n{'=' * 60}")


def main(flag_has_image=False):
    """Main entry point"""
    parser = argparse.ArgumentParser(description='TopoGen Cross-Domain Evaluation')
    parser.add_argument('--mode', type=str, default='run', choices=['run', 'summary'],
                        help='运行模式: run-运行实验, summary-离线结果汇总')
    parser.add_argument('--domain', type=str, default='spice', choices=['spice'],
                        help='Domain to evaluate')
    parser.add_argument('--data-dir', type=str, default='data/spice',
                        help='Data directory (e.g., data/spice)')
    parser.add_argument('--api-key', type=str,
                        help='LLM API key (optional, loads from .env if not provided)')
    parser.add_argument('--auditor-key', type=str,
                        help='Auditor API key (optional, loads from .env if not provided)')
    parser.add_argument('--output', type=str, default='outputs',
                        help='Output base directory')
    parser.add_argument('--no-audit', action='store_true',
                        help='Disable generator-auditor negotiation')
    parser.add_argument('--config', type=str,
                        help='Path to .env config file (optional)')

    args = parser.parse_args()

    # 如果是离线汇总模式
    if args.mode == 'summary':
        print(f"\n{'=' * 60}")
        print("离线结果汇总模式")
        print(f"{'=' * 60}")

        summary_result = generate_summary_from_offline_results(
            data_dir=Path(args.output) / args.domain,
            flag_has_image=flag_has_image
        )

        if "error" in summary_result:
            print(f"\n❌ 汇总失败: {summary_result['error']}")
            sys.exit(1)

        print("\n[OK] 离线结果汇总完成！")
        return

    # Load configuration
    if args.config:
        config = get_config(env_file=args.config)
    else:
        config = get_config()

    # Validate configuration
    if not config.validate() and not args.api_key:
        print("\n❌ Configuration validation failed!")
        print("Please set LLM_API_KEY in your .env file or provide --api-key")
        print("\nExample .env file:")
        print("  LLM_PROVIDER=gemini")
        print("  LLM_API_KEY=your_key_here")
        sys.exit(1)

    # Check data directory
    data_dir = Path(args.data_dir)
    if not data_dir.exists():
        print(f"Error: Data directory not found: {data_dir}")
        print("\nTo organize dataset, run:")
        print("  python organize_spice_dataset.py --dataset spice_dataset_final.json")
        sys.exit(1)

    # Use provided API keys or fall back to config
    api_key = args.api_key or config.api_key
    auditor_key = args.auditor_key or config.auditor_key

    # Create evaluator
    evaluator = CrossDomainEvaluator(
        domain=args.domain,
        api_key=api_key,
        auditor_key=auditor_key,
        output_base=args.output
    )

    # Run evaluation
    summary = evaluator.run_evaluation(
        data_dir=args.data_dir,
        use_audit=not args.no_audit,
        flag_has_image=flag_has_image
    )

    print("\n[OK] Evaluation complete!")
    print(f"[OK] Results saved to: {evaluator.output_base}")


if __name__ == "__main__":
    flag_has_image = False
    main(flag_has_image)
