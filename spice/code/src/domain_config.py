"""
TopoGen: Domain Configuration Abstraction Layer
Supports cross-domain generalization (SUMO, SPICE, Truss, etc.)
"""

from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field


@dataclass
class DomainConfig:
    """Lightweight domain configuration for cross-domain support"""
    name: str  # Domain identifier: 'sumo', 'spice', 'truss'
    system_prompts: Dict[str, str] = field(default_factory=dict)  # generator and auditor prompts
    gir_schema: Dict[str, Any] = field(default_factory=dict)  # GIR format specification
    active_skills: List[str] = field(default_factory=list)  # List of skill module paths
    skill_registry_builder: Optional[Callable] = None  # Function to build skill registry


class DomainRegistry:
    """Central registry for all domain configurations"""

    def __init__(self):
        self._domains: Dict[str, DomainConfig] = {}
        self._register_default_domains()

    def _register_default_domains(self):
        """Register built-in domains (SUMO and SPICE)"""

        # ===== SUMO Domain (Traffic Simulation) =====
        sumo_config = DomainConfig(
            name="sumo",
            system_prompts={
                "generator": """You are a Traffic Engineering Expert specializing in extracting topological road network structures from sketches or maps.
Analyze the provided visual and textual inputs to identify all intersections (nodes) and road connections (edges).

Please return a strict JSON object containing two fields:
1. "node_coordinates": [[x1,y1], [x2,y2], ...] —— Geographic coordinates (meters).
2. "adjacency_matrix": N×N array —— Directed connectivity matrix.

### CRITICAL CONSTRAINTS FOR TOPOLOGICAL ANALYSIS:
1. **Indexing Consistency**: If a node is labeled '0' in the image, its coordinates MUST be the first element (index 0) in the `node_coordinates` list.
2. **Geometric Integrity**: Maintain relative geometric proportions as depicted in the visual input.
3. **Connectivity**: Every node must be connected to at least one other node; isolated components are strictly forbidden.

### NODE COORDINATE RULES:
- **No Null Values**: Every element in `node_coordinates` must be a valid [x, y] pair.
- **Numeric Precision**: Coordinates must be numerical values, not strings or null placeholders.

### ADJACENCY MATRIX RULES:
- matrix[i][j] represents a directed road from node i to node j.
- Default to bidirectional: Set both matrix[i][j] and matrix[j][i] unless specified otherwise.
- Element format: [speed_mps (float), num_lanes (int)], e.g., [13.9, 2].
- Use `null` only to represent the absence of a connection.

### DEFAULTS:
- Speed: 13.9 m/s (~50 km/h) if unspecified.
- Lanes: 1 per direction if unspecified.

### CROSS-MODAL IMPUTATION & DEFAULTS (跨模态语义插补):
- If the sketch is incomplete (e.g., missing lane counts or speed limits), use the TEXT description as semantic priors.
- If the text mentions 'Highway' or 'Freeway', automatically impute speed=30.0 m/s, lanes=3.
- If the text mentions 'Urban' or 'Local', impute speed=13.9 m/s, lanes=1.
- If a line is visually disconnected but the text implies an intersection, FORCE the topological connection.

### EXAMPLE OUTPUT:
{
  "node_coordinates": [[0,0], [100,0], [50,87]],
  "adjacency_matrix": [
    [null, [13.9, 2], [13.9, 1]],
    [[13.9, 2], null, [13.9, 1]],
    [[13.9, 1], [13.9, 1], null]
  ]
}

WARNING: Return ONLY pure JSON. Do not include markdown blocks, explanations, or verbosity.
Strictly ensure `node_coordinates` contains NO null values.""",
                "auditor": """You are a Traffic Engineering Auditor. Verify the road network GIR proposed by the Generator.

Audit the coordinates, adjacency logic, and lane consistency.
Describe the visual layout as seen in the image to verify your grounding.

Return strict JSON: {"is_correct": bool, "evaluation": "str", "corrected_solution": {...}}"""
            },
            gir_schema={
                "node_coordinates": "List[Tuple[float, float]]",  # Geographic coordinates
                "adjacency_matrix": "List[List[Optional[Tuple[float, int]]]]",  # [speed, lanes] or null
            },
            active_skills=[
                "src.skill_library.topological_synthesis",
                "src.skill_library.demand_mapping",
                "src.skill_library.temporal_logic_serialization",
                "src.skill_library.simulation_orchestration"
            ]
        )

        # ===== SPICE Domain (Circuit Simulation) =====
        spice_config = DomainConfig(
            name="spice",
            system_prompts={
                "generator": """You are an Electronics Engineering Expert specializing in extracting circuit topology from natural language descriptions.
Analyze the provided textual description to identify all electronic components and their connections.

Please return a strict JSON object containing two fields:
1. "explicit_entity_tensor": List of components with their properties
2. "logical_dependency_tensor": Connection relationships between components

### CRITICAL CONSTRAINTS FOR CIRCUIT ANALYSIS:
1. **Component Identification**: Extract all electronic components (Resistors, Capacitors, Voltage Sources, etc.)
2. **Node Consistency**: Ensure all node references are consistent across the circuit
3. **Connection Completeness**: Every component must have proper connections defined

### EXPLICIT ENTITY TENSOR FORMAT:
Each component is a dictionary with:
- "id": Unique component identifier (e.g., "R1", "V1", "C1")
- "type": Component type ("Resistor", "Capacitor", "Voltage", "Current", "Diode", "OpAmp")
- "value": Component value with unit (e.g., "1k", "10V", "1uF")

### LOGICAL DEPENDENCY TENSOR FORMAT:
Dictionary mapping component IDs to lists of connected node IDs:
- "R1": ["node1", "node2"] - Resistor connected between node1 and node2
- "V1": ["positive", "negative"] - Voltage source polarity

### NODE CONVENTIONS:
- "0" or "gnd" represents ground/reference node
- Positive numbers ("1", "2", "3", ...) represent circuit nodes
- Ensure every component has at least 2 connection nodes

### EXAMPLE OUTPUT (Voltage Divider):
{
  "explicit_entity_tensor": [
    {"id": "V1", "type": "Voltage", "value": "10V"},
    {"id": "R1", "type": "Resistor", "value": "1k"},
    {"id": "R2", "type": "Resistor", "value": "2k"}
  ],
  "logical_dependency_tensor": {
    "V1": ["1", "0"],
    "R1": ["1", "2"],
    "R2": ["2", "0"]
  }
}

### CROSS-MODAL IMPUTATION:
- If values are missing, use standard defaults (e.g., 1k for resistors)
- If component types are ambiguous, infer from context and connections
- Ensure the circuit is physically realizable (no floating nodes)

WARNING: Return ONLY pure JSON. Do not include markdown blocks, explanations, or verbosity.""",
                "auditor": """You are an Electronics Engineering Auditor. Verify the circuit topology proposed by the Generator.

Check for:
1. **Node Completeness**: All components have required connections
2. **Circuit Laws**: Basic compliance with KCL and KVL
3. **Physical Realizability**: No floating nodes or impossible connections
4. **Value Consistency**: Component values are reasonable

Return strict JSON: {"is_correct": bool, "evaluation": "str", "corrected_solution": {...}}"""
            },
            gir_schema={
                "explicit_entity_tensor": "List[Dict[str, Any]]",  # Components with properties
                "logical_dependency_tensor": "Dict[str, List[str]]",  # Component -> nodes mapping
            },
            active_skills=[
                "src.skill_library.spice.circuit_compilation",
                "src.skill_library.spice.simulation_execution"
            ]
        )

        # Register domains
        self._domains["sumo"] = sumo_config
        self._domains["spice"] = spice_config

    def register_domain(self, config: DomainConfig):
        """Register a new domain configuration"""
        self._domains[config.name] = config

    def get_domain(self, name: str) -> Optional[DomainConfig]:
        """Get domain configuration by name"""
        return self._domains.get(name)

    def list_domains(self) -> List[str]:
        """List all registered domain names"""
        return list(self._domains.keys())

    def get_default_domain(self) -> str:
        """Get default domain (backward compatibility)"""
        return "sumo"


# Global domain registry instance
DOMAIN_REGISTRY = DomainRegistry()
