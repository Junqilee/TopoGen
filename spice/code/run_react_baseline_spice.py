"""
ReAct Baseline for SPICE Domain
Batch evaluation script with structured output
Supports both text-only and image inputs
"""
import re
import json
import time
import argparse
from pathlib import Path
from typing import Dict, Any, List, Optional
import sys
import shutil
import subprocess
from dataclasses import asdict, dataclass

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.ai_logic import call_google_ai_vision, build_multimodal_prompt
from src.domain_config import DOMAIN_REGISTRY
from src.config import get_config


class LocalImageAdapter:
    """Adapts a local image path to the interface expected by call_llm_engine()."""
    def __init__(self, image_path: str) -> None:
        self._bytes = Path(image_path).read_bytes()

    def getvalue(self) -> bytes:
        return self._bytes


@dataclass
class BaselineRunResult:
    method: str
    input_mode: str  # "text" or "image"
    raw_response: str
    extracted_code: str
    code_parse_success: bool
    executed_success: bool
    feasibility: bool
    semantic_accuracy: float
    generated_script_path: Optional[str] = None
    trace_file: Optional[str] = None
    saved_input_image_path: Optional[str] = None
    stdout: str = ""
    stderr: str = ""
    execution_time: float = 0.0
    gir_data: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_react_spice_prompt(user_text: Optional[str] = None, has_image: bool = False, domain_config=None) -> str:
    """Build ReAct prompt for SPICE circuit generation (internal reasoning) with complete skills"""
    from src.skill_library.spice.spice_prompts import get_spice_skills_section, get_spice_examples_section

    intro = (
        "You are an electronics engineer specializing in circuit design. "
        "You MUST use a structured Reasoning-Acting (ReAct) process to analyze the circuit and generate the final code. "
        "Your output MUST be in two distinct parts: 1) Internal Reasoning, 2) Final Answer."
    )
    if has_image:
        intro += " Use both the circuit diagram image and the text specification to infer the network."

    # Get complete SPICE skills from the enhanced library
    spice_skills = get_spice_skills_section()
    spice_examples = get_spice_examples_section()

    reference = (
        "## Reference Pattern for SPICE Netlist Generation:\n\n"
        "### Complete SPICE Skills (from EnhancedSpiceSkillLibrary):\n\n"
        f"{spice_skills}\n\n"
        # "### Example Implementations:\n\n"
        # f"{spice_examples}\n\n"
        "### Python Script Template:\n"
        "```python\n"
        "# Define all components with their types, values, and connections\n"
        "components = [\n"
        '    {"id": "V1", "type": "Voltage", "value": "10V", "connections": ["1", "0"]},\n'
        '    {"id": "R1", "type": "Resistor", "value": "2k", "connections": ["1", "2"]},\n'
        '    {"id": "R2", "type": "Resistor", "value": "3k", "connections": ["2", "0"]},\n'
        '    # Include diodes, capacitors, op-amps as needed\n'
        "]\n\n"
        "# Generate SPICE netlist with proper syntax\n"
        "netlist = []\n"
        "netlist.append(\"* Generated circuit\")\n"
        "if any(comp['type'] == 'Diode' for comp in components):\n"
        "    netlist.append(\".model D D(Is=1e-14)\")\n"
        "netlist.append(\"\")\n\n"
        "for comp in components:\n"
        "    if comp[\"type\"] == \"Voltage\":\n"
        "        netlist.append(f\"{comp['id']} {comp['connections'][0]} {comp['connections'][1]} DC {comp['value']}\")\n"
        "    elif comp[\"type\"] == \"Resistor\":\n"
        "        netlist.append(f\"{comp['id']} {comp['connections'][0]} {comp['connections'][1]} {comp['value']}\")\n"
        "    elif comp[\"type\"] == \"Capacitor\":\n"
        "        netlist.append(f\"{comp['id']} {comp['connections'][0]} {comp['connections'][1]} {comp['value']}\")\n"
        "    elif comp[\"type\"] == \"Diode\":\n"
        "        netlist.append(f\"{comp['id']} {comp['connections'][0]} {comp['connections'][1]} D\")\n"
        "    elif comp[\"type\"] == \"OpAmp\" or comp['id'].startswith('E'):\n"
        "        netlist.append(f\"{comp['id']} {comp['connections'][0]} {comp['connections'][1]} {comp['connections'][2]} {comp['connections'][3]} {comp['value']}\")\n"
        "netlist.append(\"\")\n"
        "netlist.append(\".op\")\n"
        "netlist.append(\".end\")\n\n"
        "# Write to file\n"
        "with open(\"circuit.cir\", \"w\") as f:\n"
        "    f.write(\"\\n\".join(netlist))\n"
        "```\n"
    )

    instructions = (
        "## MANDATORY OUTPUT FORMAT (Two Parts):\n\n"
        "### PART 1: STRUCTURED REASONING (ReAct Process)\n"
        "You MUST articulate your reasoning process using the following exact tags:\n"
        "1.  **<Thought>**\n"
        "    - Analyze the user's specification. List all components (type, ID, value), nodes, and connections you identify.\n"
        "    - Identify the ground node (must be '0'). Check for dangling nodes.\n"
        "    - Plan the sequence of component definitions in the Python list.\n"
        "\n"
        "2.  **<Draft_Components>**\n"
        "    - Based on your Thought, draft the complete 'components' list in Python dictionary format.\n"
        "    - This is an internal check. Format: [{'id':..., 'type':..., 'value':..., 'connections':[...]}, ...]\n"
        "\n"
        "3.  **<Verification>**\n"
        "    - Verify the Draft_Components against SPICE rules:\n"
        "        a) Is node '0' (ground) present and correctly connected?\n"
        "        b) Does every non-zero node have at least two connections? (No dangling nodes)\n"
        "        c) Are component prefixes (R, C, V, D, E) and value units (k, u, etc.) correct?\n"
        "        d) If diodes are present, is a .model statement needed?\n"
        "    - If errors are found, go back to <Thought> to revise.\n"
        "\n"
        "4.  **<Netlist_Plan>**\n"
        "    - Plan the exact SPICE netlist lines that will be generated from the verified components.\n"
        "    - Write them as a list of strings, e.g., ['V1 1 0 DC 10', 'R1 1 2 2k', ... , '.op', '.end']\n"
        "\n"
        "### PART 2: FINAL ANSWER\n"
        "After completing the Structured Reasoning, output the final, executable Python script.\n"
        "- **Start the Final Answer with: '```python' on its own line.**\n"
        "- **End the Final Answer with: '```' on its own line.**\n"
        "- The script must be based on the verified components and netlist plan from Part 1.\n"
        "- The script must generate a file named 'circuit.cir'.\n"
        "- Do not include any explanations, only the code.\n"
        "\n"
        "## SPICE Syntax Rules (Recap):\n"
        "- Ground node: Always '0'.\n"
        "- Prefixes: R (resistor), C (capacitor), V (voltage), D (diode), E (VCVS/Op-amp).\n"
        "- Diodes: Include '.model D D(Is=1e-14)' in the netlist.\n"
        "- Analysis: Include '.op' by default.\n"
        "\n"
        "## Component Support: Must handle Resistors, Capacitors, Voltage Sources, Diodes, Op-Amps (as VCVS).\n"
    )

    if user_text:
        instructions += f'\n\n## User Specification:\n"{user_text}"\n'

    return f"{intro}\n\n{reference}\n\n{instructions}"


def extract_python_code(raw_text: Optional[str]) -> str:
    """
    Robustly extract Python code from LLM response.
    Ignores <thinking> blocks and conversational text.
    """
    if not raw_text:
        return ""

    # 尝试匹配 ```python ... ``` 之间的内容 (使用 re.DOTALL 使得 . 可以匹配换行符)
    match = re.search(r'```python\s*(.*?)\s*```', raw_text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()

    # 降级匹配: 如果模型只写了 ``` ... ``` 而没有标明 python
    match_fallback = re.search(r'```\s*(.*?)\s*```', raw_text, re.DOTALL)
    if match_fallback:
        return match_fallback.group(1).strip()

    # 如果以上都没有匹配到，说明模型没用 markdown 格式，直接原样返回
    return raw_text.strip()


def normalize_spice_value(val_str: str) -> str:
    """
    Normalize SPICE values by omitting units (V, A, ohms)
    but keeping scale factors (k, m, u, n, p, meg, etc.).
    Example: '12V' -> '12', '12k' -> '12k', '12' -> '12'
    """
    if not val_str:
        return ""
    val = str(val_str).lower().strip().replace(" ", "")

    # SPICE scale factor pattern (meg must come before m)
    scale_pattern = r'(meg|[tgmkunpf])'

    import re
    pattern = rf'^([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?){scale_pattern}?.*$'
    match = re.match(pattern, val)
    if match:
        number = match.group(1)
        scale = match.group(2) or ""
        return f"{number}{scale}"
    return val


def extract_gir_from_circuit(circuit_file_path: str) -> Dict[str, Any]:
    """
    Extract GIR structure from a SPICE .cir file.
    GIR includes explicit_entity_tensor and logical_dependency_tensor.
    """
    entities = []
    dependencies = {}

    type_map = {
        'R': 'Resistor',
        'V': 'Voltage',
        'C': 'Capacitor',
        'L': 'Inductor',
        'D': 'Diode',
        'I': 'Current',
        'X': 'OpAmp',
        'E': 'Voltage'
    }

    try:
        path = Path(circuit_file_path)
        if not path.exists():
            return {"explicit_entity_tensor": [], "logical_dependency_tensor": {}}

        lines = path.read_text().splitlines()
        for line in lines:
            line = line.strip()
            if not line or line.startswith('*') or line.startswith('.'):
                continue

            parts = line.split()
            if len(parts) < 3:
                continue

            raw_id = parts[0]
            prefix = raw_id[0].upper()
            comp_type = type_map.get(prefix, "Unknown")

            # Basic parsing: ID NODE1 NODE2 ... VALUE
            nodes = parts[1:-1]
            value = parts[-1]

            entities.append({
                "id": raw_id,
                "type": comp_type,
                "value": value
            })
            dependencies[raw_id] = nodes

        return {
            "explicit_entity_tensor": entities,
            "logical_dependency_tensor": dependencies
        }
    except Exception as e:
        print(f"[WARN] Error extracting GIR from circuit: {e}")
        return {"explicit_entity_tensor": [], "logical_dependency_tensor": {}}


def calculate_semantic_accuracy(gen_gir: Dict[str, Any], gt_gir: Dict[str, Any]) -> float:
    """
    Calculate semantic accuracy between generated and ground truth GIR.
    Compares both entities and logical dependencies.
    """
    try:
        gen_entities = {e["id"]: e for e in gen_gir.get("explicit_entity_tensor", [])}
        gt_entities = {e["id"]: e for e in gt_gir.get("explicit_entity_tensor", [])}

        gen_deps = gen_gir.get("logical_dependency_tensor", {})
        gt_deps = gt_gir.get("logical_dependency_tensor", {})

        if not gt_entities:
            return 1.0 if not gen_entities else 0.0

        # Entity Matching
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
                gen_nodes = [i for i in gen_nodes if i != 'DC']
                gt_nodes = gt_deps.get(gt_id, [])
                gen_nodes = ["0" if n.lower() in ["gnd", "ground"] else n for n in gen_nodes]
                gt_nodes = ["0" if n.lower() in ["gnd", "ground"] else n for n in gt_nodes]
                conn_match = (set(gen_nodes) == set(gt_nodes))

                # Component weighting: 40% type, 30% value, 30% connection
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
        print(f"[WARN] Error calculating semantic accuracy: {e}")
        return 0.0


class ReActEvaluator:
    """ReAct Baseline Evaluator for SPICE domain"""

    def __init__(self, domain: str, api_key: str, auditor_key: str = None):
        self.domain = domain
        self.api_key = api_key
        self.auditor_key = auditor_key or api_key

        # Get domain configuration
        self.domain_config = DOMAIN_REGISTRY.get_domain(domain)
        if not self.domain_config:
            raise ValueError(f"Unknown domain: {domain}")

        # Set up output directories
        self.output_base = Path("outputs") / domain / "ReAct"
        self.output_base.mkdir(parents=True, exist_ok=True)

        print(f"[OK] Initialized ReAct evaluator for domain: {domain}")

    def load_case_from_directory(self, test_dir: str) -> Dict[str, Any]:
        """Load test case from directory"""
        test_dir = Path(test_dir)
        input_file = test_dir / "input.json"

        if not input_file.exists():
            raise FileNotFoundError(f"Input file not found: {input_file}")

        with open(input_file, 'r') as f:
            case = json.load(f)

        # Check for image file
        possible_image_names = ["picture.jpg", "circuit.jpg", "circuit_diagram.jpg"]
        for img_name in possible_image_names:
            img_path = test_dir / img_name
            if img_path.exists():
                case["image_file"] = str(img_path)
                print(f"  [INFO] Found image: {img_name}")
                break

        return case

    def evaluate_single_case(self, test_dir: str, input_mode: str = "text") -> BaselineRunResult:
        """Evaluate a single test case"""
        case = self.load_case_from_directory(test_dir)
        case_id = case.get("id", "unknown")
        difficulty = case.get("difficulty", "Unknown")
        gt_gir = case.get("gt_gir", {})

        # Create output directory
        test_output_dir = self.output_base / f"test{case_id}" / input_mode
        test_output_dir.mkdir(parents=True, exist_ok=True)

        start_time = time.time()

        result = BaselineRunResult(
            method="ReAct",
            input_mode=input_mode,
            raw_response="",
            extracted_code="",
            code_parse_success=False,
            executed_success=False,
            feasibility=False,
            semantic_accuracy=0.0,
            execution_time=0.0
        )

        try:
            # Prepare input
            prompt_text = case.get("prompt", "")
            image_file = None

            if input_mode == "image":
                image_path = case.get("image_file")
                if image_path and Path(image_path).exists():
                    image_file = LocalImageAdapter(image_path)
                    print(f"  [INFO] Using image input: {image_path}")
                else:
                    print(f"  [WARN] Image not found for image mode: {image_path}")
                    result.error = "Image not found"
                    return result

            # Build ReAct prompt
            prompt = build_react_spice_prompt(
                user_text=prompt_text,
                has_image=(input_mode == "image"),
                domain_config=self.domain_config
            )

            # Call LLM using call_google_ai_vision (consistent with TopoGen)
            print(f"  [INFO] Generating response with ReAct...")
            raw_response, _ = call_google_ai_vision(
                api_key=self.api_key,
                text_prompt=prompt,
                image_file=image_file,
                domain_config=self.domain_config
            )

            if not raw_response:
                raise Exception("Failed to get LLM response")

            result.raw_response = raw_response

            # Extract Python code
            extracted_code = extract_python_code(raw_response)
            result.extracted_code = extracted_code
            result.code_parse_success = bool(extracted_code.strip())

            if not result.code_parse_success:
                raise Exception("Failed to extract valid Python code")

            # Save generated script
            script_path = test_output_dir / "generated_script.py"
            script_path.write_text(extracted_code, encoding="utf-8")
            result.generated_script_path = str(script_path)

            # Execute the generated script
            print(f"  [INFO] Executing generated script...")
            exec_result = subprocess.run(
                ["python", str(script_path)],
                cwd=str(Path.cwd()),
                capture_output=True,
                text=True
            )

            result.stdout = exec_result.stdout
            result.stderr = exec_result.stderr
            result.executed_success = exec_result.returncode == 0

            # Check if circuit file was generated
            circuit_file = Path("circuit.cir")
            circuit_file_generated = False
            dest_circuit = None

            if circuit_file.exists():
                circuit_file_generated = True
                # Move circuit file to output directory
                dest_circuit = test_output_dir / "result.cir"
                shutil.move(str(circuit_file), str(dest_circuit))

                # Run SPICE simulation
                try:
                    from src.config import get_ngspice_path
                    ngspice_path = get_ngspice_path() or "D:\\ngspice\\Spice64\\bin\\ngspice.exe"

                    sim_result = subprocess.run(
                        [ngspice_path, '-b', str(dest_circuit)],
                        cwd=str(Path.cwd()),
                        capture_output=True,
                        text=True
                    )

                    result.feasibility = sim_result.returncode == 0

                    # Save log
                    log_file = test_output_dir / "result.log"
                    log_file.write_text(sim_result.stdout + sim_result.stderr, encoding="utf-8")

                except Exception as e:
                    print(f"  [WARN] Simulation failed: {e}")
                    result.feasibility = False

            else:
                print(f"  [WARN] No circuit file generated")
                result.feasibility = False

            # Calculate semantic accuracy
            if (result.feasibility or result.executed_success) and gt_gir:
                try:
                    # For baseline, we extract GIR from the generated circuit
                    if circuit_file_generated:
                        gen_gir = extract_gir_from_circuit(str(dest_circuit))
                        result.gir_data = gen_gir

                        result.semantic_accuracy = calculate_semantic_accuracy(
                            gen_gir,
                            gt_gir
                        )
                    else:
                        result.semantic_accuracy = 0.0
                except Exception as e:
                    print(f"  [WARN] Could not calculate semantic accuracy: {e}")
                    result.semantic_accuracy = 0.0

            # Save trace
            trace_file = test_output_dir / "trace.json"
            trace_data = {
                "method": "ReAct",
                "input_mode": input_mode,
                "case_id": case_id,
                "prompt": prompt,
                "raw_response": raw_response,
                "extracted_code": extracted_code,
                "executed_success": result.executed_success,
                "feasibility": result.feasibility,
                "semantic_accuracy": result.semantic_accuracy,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "execution_time": time.time() - start_time
            }
            trace_file.write_text(json.dumps(trace_data, indent=2), encoding="utf-8")
            result.trace_file = str(trace_file)

            # Save GIR
            if result.gir_data:
                gir_file = test_output_dir / "GIR.json"
                gir_file.write_text(json.dumps(result.gir_data, indent=2), encoding="utf-8")

            result.execution_time = time.time() - start_time

            print(f"  [OK] Completed in {result.execution_time:.2f}s")
            print(f"    Feasibility: {result.feasibility}")
            print(f"    Semantic Accuracy: {result.semantic_accuracy:.2%}")

        except Exception as e:
            print(f"  [FAIL] Evaluation failed: {e}")
            import traceback
            traceback.print_exc()
            result.error = str(e)

        return result

    def run_evaluation(self, data_dir: str = "data/spice") -> Dict[str, Any]:
        """Run complete evaluation on all test cases"""
        data_path = Path(data_dir)
        if not data_path.exists():
            raise FileNotFoundError(f"Data directory not found: {data_dir}")

        # Get all test directories
        test_dirs = sorted([
            d for d in data_path.iterdir()
            if d.is_dir() and d.name.startswith("test") and (d / "input.json").exists()
        ], key=lambda x: int(x.name.replace("test", "")))

        print(f"\n{'='*60}")
        print(f"REACT BASELINE EVALUATION: {self.domain.upper()} DOMAIN")
        print(f"{'='*60}")
        print(f"Total cases: {len(test_dirs)}")
        print(f"Data directory: {data_dir}")
        print(f"Output directory: {self.output_base}")
        print(f"{'='*60}")

        # Evaluate each case in both modes
        text_results = []
        image_results = []

        for i, test_dir in enumerate(test_dirs, 1):
            if i <= 25:
                continue
            print(f"\n[{i}/{len(test_dirs)}] Processing {test_dir.name}...")

            # Text mode
            print(f"  [Mode: text]")
            try:
                text_result = self.evaluate_single_case(str(test_dir), input_mode="text")
                text_results.append(text_result.to_dict())
            except Exception as e:
                print(f"  [FAIL] Text mode failed: {e}")

            # Image mode (if image exists)
            case = self.load_case_from_directory(str(test_dir))
            if case.get("image_file"):
                print(f"  [Mode: image]")
                try:
                    image_result = self.evaluate_single_case(str(test_dir), input_mode="image")
                    image_results.append(image_result.to_dict())
                except Exception as e:
                    print(f"  [FAIL] Image mode failed: {e}")
            else:
                print(f"  [SKIP] No image available")

        # Generate summary
        summary = self._generate_summary(text_results, image_results)

        # Save summary
        summary_file = self.output_base / "summary.json"
        summary_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        print(f"\n{'='*60}")
        print(f"[OK] ReAct evaluation complete!")
        print(f"[OK] Results saved to: {self.output_base}")
        print(f"{'='*60}")

        return summary

    def _generate_summary(self, text_results: List[Dict], image_results: List[Dict]) -> Dict[str, Any]:
        """Generate evaluation summary"""
        summary = {
            "domain": self.domain,
            "method": "ReAct",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_cases": len(text_results),
            "text_mode": self._calculate_metrics(text_results),
            "image_mode": self._calculate_metrics(image_results) if image_results else None
        }
        return summary

    def _calculate_metrics(self, results: List[Dict]) -> Dict[str, Any]:
        """Calculate metrics for a set of results"""
        if not results:
            return {"count": 0, "feasibility_rate": 0.0, "avg_semantic_accuracy": 0.0, "avg_execution_time": 0.0}

        total = len(results)
        feasible = sum(1 for r in results if r.get("feasibility", False))
        semantic_accuracies = [r.get("semantic_accuracy", 0.0) for r in results]
        execution_times = [r.get("execution_time", 0.0) for r in results]

        return {
            "count": total,
            "feasibility_rate": feasible / total,
            "avg_semantic_accuracy": sum(semantic_accuracies) / len(semantic_accuracies),
            "avg_execution_time": sum(execution_times) / len(execution_times)
        }


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='ReAct Baseline Evaluation for SPICE')
    parser.add_argument('--domain', type=str, default='spice', choices=['spice'],
                        help='Domain to evaluate')
    parser.add_argument('--data-dir', type=str, default='data/spice',
                        help='Data directory')
    parser.add_argument('--api-key', type=str,
                        help='LLM API key (optional, loads from .env if not provided)')
    parser.add_argument('--auditor-key', type=str,
                        help='Auditor API key (optional, loads from .env if not provided)')

    args = parser.parse_args()

    # Load configuration
    config = get_config()

    # Validate configuration
    if not config.validate():
        print("\n[ERROR] Configuration validation failed!")
        print("Please set LLM_API_KEY in your .env file or provide --api-key")
        sys.exit(1)

    # Use provided API keys or fall back to config
    api_key = args.api_key or config.api_key
    auditor_key = args.auditor_key or config.auditor_key

    # Create evaluator
    evaluator = ReActEvaluator(
        domain=args.domain,
        api_key=api_key,
        auditor_key=auditor_key
    )

    # Run evaluation
    summary = evaluator.run_evaluation(data_dir=args.data_dir)

    print(f"\n[OK] ReAct evaluation complete!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
