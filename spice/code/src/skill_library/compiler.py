from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union
import importlib
import sys
from pathlib import Path

SkillHandler = Callable[..., Any]


@dataclass(frozen=True)
class SkillSpec:
    name: str
    query: str
    description: str
    handler: SkillHandler
    outputs: List[str] = field(default_factory=list)


class SkillRegistry:
    """Dynamic skill registry supporting cross-domain generalization"""

    def __init__(self) -> None:
        self._skills: Dict[str, SkillSpec] = {}

    def register(self, spec: SkillSpec) -> None:
        self._skills[spec.query] = spec

    def retrieve(self, query: str) -> SkillSpec:
        if query not in self._skills:
            raise KeyError(f"No skill registered for query: {query}")
        return self._skills[query]

    def list_skills(self) -> List[str]:
        """List all registered skill queries"""
        return list(self._skills.keys())


def build_default_skill_registry() -> SkillRegistry:
    """
    Build default skill registry for SUMO domain (backward compatibility)
    """
    try:
        from src.skill_library.topological_synthesis.script import run as skill_synthesis
        from src.skill_library.demand_mapping.script import run as skill_demand
        from src.skill_library.simulation_orchestration.script import run as skill_execute_sim
        from src.skill_library.temporal_logic_serialization.script import run as skill_serialize_tls

        registry = SkillRegistry()
        registry.register(
            SkillSpec(
                name="topological-synthesis",
                query="graph_compilation",
                description="Compile validated GIR tensors into a deterministic SUMO road network.",
                handler=skill_synthesis,
                outputs=["net_file"],
            )
        )
        registry.register(
            SkillSpec(
                name="demand-mapping",
                query="demand_mapping",
                description="Map OD flow requirements into executable route and detector artifacts.",
                handler=skill_demand,
                outputs=["rou_file", "det_file"],
            )
        )
        registry.register(
            SkillSpec(
                name="temporal-logic-serialization",
                query="temporal_logic",
                description="Serialize structured TLS programs into SUMO additional files.",
                handler=skill_serialize_tls,
                outputs=["tls_add_file"],
            )
        )
        registry.register(
            SkillSpec(
                name="simulation-orchestration",
                query="simulation_orchestration",
                description="Launch SUMO using the compiled artifacts.",
                handler=skill_execute_sim,
                outputs=[],
            )
        )
        return registry
    except ImportError as e:
        print(f"Warning: Could not load default SUMO skills: {e}")
        return SkillRegistry()


def build_domain_skill_registry(domain_name: str, skill_module_paths: List[str]) -> SkillRegistry:
    """
    Dynamically build skill registry for a specific domain

    Args:
        domain_name: Domain identifier (e.g., 'spice', 'sumo')
        skill_module_paths: List of module paths to load skills from

    Returns:
        Configured SkillRegistry instance
    """
    registry = SkillRegistry()

    for module_path in skill_module_paths:
        try:
            # Convert module path to file path
            # e.g., "src.skill_library.spice.circuit_compilation" -> "src/skill_library/spice/circuit_compilation.py"
            module_file = module_path.replace('.', '/') + '.py'
            module_full_path = Path(module_file)

            # Check if file exists
            if not module_full_path.exists():
                # Try with 'script.py' suffix (for backward compatibility)
                alt_path = Path(module_path.replace('.', '/') + '/script.py')
                if alt_path.exists():
                    module_full_path = alt_path
                    module_path = module_path + '.script'
                else:
                    print(f"Warning: Skill module not found: {module_path}")
                    continue

            # Dynamic import
            spec = importlib.util.spec_from_file_location(module_path, module_full_path)
            if spec is None or spec.loader is None:
                print(f"Warning: Could not load spec for {module_path}")
                continue

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Get the run function from the module
            if not hasattr(module, 'run'):
                print(f"Warning: Module {module_path} does not have 'run' function")
                continue

            skill_handler = getattr(module, 'run')

            # Extract skill metadata from module if available
            skill_name = getattr(module, 'SKILL_NAME', module_path.split('.')[-1])
            skill_query = getattr(module, 'SKILL_QUERY', skill_name.replace('-', '_'))
            skill_description = getattr(module, 'SKILL_DESCRIPTION', f"Skill for {domain_name} domain")
            skill_outputs = getattr(module, 'SKILL_OUTPUTS', [])

            # Register the skill
            registry.register(
                SkillSpec(
                    name=skill_name,
                    query=skill_query,
                    description=skill_description,
                    handler=skill_handler,
                    outputs=skill_outputs,
                )
            )

            print(f"[OK] Loaded skill: {skill_name} ({module_path})")

        except Exception as e:
            print(f"Error loading skill {module_path}: {e}")
            continue

    return registry


def decompose_tasks(graph: Dict[str, Any], context: Dict[str, Any], registry: SkillRegistry) -> List[Dict[str, Any]]:
    """
    Deterministically decompose the verified graph into compiler tasks.
    This mirrors Algorithm 1/3 in the paper: decompose -> retrieve -> bind -> call.

    Args:
        graph: GIR graph data
        context: Runtime context
        registry: Skill registry to determine available skills

    Returns:
        List of enabled tasks
    """
    tasks: List[Dict[str, Any]] = []

    # Get available skills from registry
    available_skills = registry.list_skills()

    # Task 1: Graph compilation (always enabled if skill available)
    if "graph_compilation" in available_skills:
        tasks.append({
            "query": "graph_compilation",
            "label": "Pass 1+2: Entity Instantiation & Topology Connection",
            "enabled": True,
        })

    # Task 2: Demand mapping (domain-specific, e.g., traffic for SUMO)
    if "demand_mapping" in available_skills:
        tasks.append({
            "query": "demand_mapping",
            "label": "Demand Mapping",
            "enabled": bool(context.get("traffic_config_list")),
        })

    # Task 3: Temporal logic (domain-specific, e.g., traffic lights for SUMO)
    if "temporal_logic" in available_skills:
        tasks.append({
            "query": "temporal_logic",
            "label": "Temporal Logic Serialization",
            "enabled": bool(context.get("tls_data")),
        })

    # Task 4: Simulation orchestration (if skill available and requested)
    if "simulation_orchestration" in available_skills:
        tasks.append({
            "query": "simulation_orchestration",
            "label": "Simulation Orchestration",
            "enabled": bool(context.get("launch_simulation", True)),
        })

    # Task 5: Circuit compilation (SPICE domain)
    if "circuit_compilation" in available_skills:
        tasks.append({
            "query": "circuit_compilation",
            "label": "Circuit Compilation",
            "enabled": True,
        })

    # Task 6: Simulation execution (SPICE domain)
    if "simulation_execution" in available_skills:
        tasks.append({
            "query": "simulation_execution",
            "label": "Simulation Execution",
            "enabled": bool(context.get("execute_simulation", True)),
        })

    return [task for task in tasks if task["enabled"]]


def bind_arguments(query: str, graph: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Bind arguments for skill execution based on query type

    Supports both SUMO and SPICE domain argument binding
    """
    # SUMO domain: node_coordinates + adjacency_matrix
    if "node_coordinates" in graph and "adjacency_matrix" in graph:
        node_coords = graph["node_coordinates"]
        adj_matrix = graph["adjacency_matrix"]

        if query == "graph_compilation":
            return {
                "node_coords": node_coords,
                "adj_matrix": adj_matrix,
                "output_filename": context.get("net_file", "ai_network.net.xml"),
                "edge_names": context.get("edge_names"),
                "tls_config": context.get("tls_config"),
            }

        if query == "demand_mapping":
            return {
                "net_file": context.get("net_file", "ai_network.net.xml"),
                "traffic_config_list": context.get("traffic_config_list", []),
                "vtype_params": context.get("vtype_params"),
                "generate_detectors": context.get("generate_detectors", True),
            }

        if query == "temporal_logic":
            return {
                "tls_data": context.get("tls_data", {}),
                "filename": context.get("tls_file", "tls.add.xml"),
            }

        if query == "simulation_orchestration":
            return {
                "net_file": context.get("final_net_file", context.get("net_file", "ai_network.net.xml")),
                "route_file": context.get("rou_file"),
                "add_file": context.get("final_add_file"),
                "delay": context.get("delay", 0),
            }

    # SPICE domain: explicit_entity_tensor + logical_dependency_tensor
    if "explicit_entity_tensor" in graph and "logical_dependency_tensor" in graph:
        if query == "circuit_compilation":
            return {
                "gir": {
                    "explicit_entity_tensor": graph["explicit_entity_tensor"],
                    "logical_dependency_tensor": graph["logical_dependency_tensor"]
                },
                "output_file": context.get("circuit_file", "circuit.cir"),
                "analysis_type": context.get("analysis_type", ".op"),
            }

        if query == "simulation_execution":
            return {
                "circuit_file": context.get("circuit_file", "circuit.cir"),
                "ngspice_path": context.get("ngspice_path"),
                "output_file": context.get("simulation_output", "output.log"),
            }

    raise KeyError(f"Unsupported skill query: {query}")


def _merge_tls_into_network(context: Dict[str, Any], writer: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Merge traffic light signals into network (SUMO-specific)"""
    add_tls = context.get("tls_add_file")
    if not add_tls or not context.get("sumo_bin"):
        return context

    import os
    import subprocess

    merged_net_file = context.get("merged_net_file", "ai_network_merged.net.xml")
    netconvert_cmd = [
        os.path.join(context["sumo_bin"], "netconvert"),
        "-s", context.get("net_file", "ai_network.net.xml"),
        "-i", add_tls,
        "-o", merged_net_file,
    ]

    try:
        subprocess.run(netconvert_cmd, check=True, capture_output=True)
        context["final_net_file"] = merged_net_file
        context["tls_add_file"] = None
        if writer:
            writer("Orchestration: merged temporal logic into network artifacts.")
    except Exception as exc:
        if writer:
            writer(f"Orchestration Error during merge: {exc}")

    return context


def _consolidate_additional_files(context: Dict[str, Any]) -> Dict[str, Any]:
    """Consolidate additional files (SUMO-specific)"""
    add_files = []
    if context.get("det_file"):
        add_files.append(context["det_file"])
    if context.get("tls_add_file"):
        add_files.append(context["tls_add_file"])
    context["final_add_file"] = ",".join(add_files) if add_files else None
    return context


def execute_compilation(
    graph: Dict[str, Any],
    context: Dict[str, Any],
    registry: Optional[SkillRegistry] = None,
    writer: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    Deterministic graph-to-API compiler for the Acting Layer.
    Supports both SUMO and SPICE domains.
    """
    # Use default registry if not provided
    if registry is None:
        try:
            registry = build_default_skill_registry()
        except ImportError:
            registry = SkillRegistry()

    runtime_context = dict(context)

    # Determine domain from context or graph structure
    domain = runtime_context.get("domain", "sumo")

    # For SUMO domain, set default net file
    if domain == "sumo":
        runtime_context.setdefault("final_net_file", runtime_context.get("net_file", "ai_network.net.xml"))

    # Execute enabled tasks
    for task in decompose_tasks(graph, runtime_context, registry):
        try:
            spec = registry.retrieve(task["query"])
            if writer:
                writer(f"Retrieve Skill: {spec.name} [{task['label']}]")

            # Domain-specific preprocessing
            if domain == "sumo" and task["query"] == "simulation_orchestration":
                runtime_context = _consolidate_additional_files(runtime_context)

            # Bind arguments
            bound_args = bind_arguments(task["query"], graph, runtime_context)
            if writer:
                writer(f"Bind Arguments: {spec.name}")

            # Execute skill
            result = spec.handler(**bound_args)

            # Update runtime context based on result
            if task["query"] == "graph_compilation":
                runtime_context["net_file"] = bound_args.get("output_filename", "ai_network.net.xml")
                runtime_context["final_net_file"] = bound_args.get("output_filename", "ai_network.net.xml")
                runtime_context["network_compiled"] = bool(result)
                if not result:
                    break

            elif task["query"] == "demand_mapping" and result:
                runtime_context["rou_file"], runtime_context["det_file"] = result

            elif task["query"] == "temporal_logic" and result:
                runtime_context["tls_add_file"] = result
                runtime_context = _merge_tls_into_network(runtime_context, writer=writer)

            elif task["query"] == "circuit_compilation" and result:
                runtime_context["circuit_file"] = result
                runtime_context["circuit_compiled"] = True

            elif task["query"] == "simulation_execution" and result:
                runtime_context["simulation_success"] = result[0]
                runtime_context["simulation_output"] = result[1]

        except Exception as e:
            if writer:
                writer(f"Error executing {task['query']}: {e}")
            # Continue with next task instead of failing completely
            continue

    # Final domain-specific postprocessing
    if domain == "sumo":
        return _consolidate_additional_files(runtime_context)

    return runtime_context


# Backward compatibility: Default registry
DEFAULT_SKILL_REGISTRY = build_default_skill_registry()
