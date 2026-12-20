"""
SPICE Skill 1: Circuit Compilation
Compiles GIR (Graph Intermediate Representation) to SPICE netlist
"""

import os
from pathlib import Path
from typing import Dict, Any, List, Tuple

# Skill metadata
SKILL_NAME = "circuit-compilation"
SKILL_QUERY = "circuit_compilation"
SKILL_DESCRIPTION = "Compile GIR to SPICE netlist (.cir file)"
SKILL_OUTPUTS = ["circuit_file"]


def run(gir: Dict[str, Any], output_file: str = "circuit.cir", analysis_type: str = ".op") -> str:
    """
    Compile GIR to SPICE netlist

    Args:
        gir: Graph Intermediate Representation with:
            - explicit_entity_tensor: List of components
            - logical_dependency_tensor: Component connections
        output_file: Output .cir file path
        analysis_type: SPICE analysis type (.op, .tran, .ac)

    Returns:
        Path to generated circuit file
    """
    try:
        # Initialize netlist
        netlist = [f"* TopoGen Generated Circuit - {output_file}", ".include models.sp"]
        components = []
        has_diode = False
        has_opamp = False

        # Extract GIR data
        tier1 = gir.get("explicit_entity_tensor", [])
        tier2 = gir.get("logical_dependency_tensor", {})

        # Build netlist from GIR
        for entity in tier1:
            comp_id = entity.get("id", "")
            comp_type = entity.get("type", "")
            value = str(entity.get("value", ""))
            nodes = tier2.get(comp_id, [])

            if not comp_id or not comp_type or len(nodes) < 2:
                print(f"Warning: Invalid component {comp_id}, skipping")
                continue

            # Add component based on type
            if comp_type == "Resistor":
                if not value:
                    value = "1k"
                components.append(f"R{comp_id} {nodes[0]} {nodes[1]} {value}")

            elif comp_type == "Voltage":
                # Handle both regular voltage sources and VCVS (for op-amps)
                if comp_id.startswith("E_") or len(nodes) == 4:
                    # Voltage-Controlled Voltage Source (VCVS)
                    # Format: E<name> <+out> <-out> <+in> <-in> <gain>
                    if len(nodes) >= 4:
                        gain = value if value else "1e6"
                        components.append(f"{comp_id} {nodes[0]} {nodes[1]} {nodes[2]} {nodes[3]} {gain}")
                else:
                    # Regular voltage source
                    voltage = value if "V" in value.upper() else f"{value}V"
                    components.append(f"V{comp_id} {nodes[0]} {nodes[1]} DC {voltage}")

            elif comp_type == "Capacitor":
                if not value:
                    value = "1uF"
                components.append(f"C{comp_id} {nodes[0]} {nodes[1]} {value}")

            elif comp_type == "Inductor":
                if not value:
                    value = "1mH"
                components.append(f"L{comp_id} {nodes[0]} {nodes[1]} {value}")

            elif comp_type == "Diode":
                has_diode = True
                model = value if value else "D"
                components.append(f"D{comp_id} {nodes[0]} {nodes[1]} {model}")

            elif comp_type == "Current":
                current = value if "A" in value else f"{value}A"
                components.append(f"I{comp_id} {nodes[0]} {nodes[1]} {current}")

            elif comp_type == "OpAmp":
                has_opamp = True
                # For OpAmp, expect 5 nodes: in+, in-, out, vcc, vee
                if len(nodes) >= 5:
                    # Create VCVS representation
                    gain = "1e6"
                    components.append(f"E_opamp_{comp_id} {nodes[2]} 0 {nodes[0]} {nodes[1]} {gain}")
                    # Add power supply connections (simplified)
                    components.append(f"R_opamp_out_{comp_id} {nodes[2]} 0 1e9")
                else:
                    print(f"Warning: OpAmp {comp_id} needs 5 nodes, got {len(nodes)}")

            else:
                print(f"Warning: Unknown component type {comp_type} for {comp_id}")

        # Build complete netlist
        full_netlist = netlist.copy()

        # Add model definitions
        if has_diode:
            full_netlist.append(".model D D(Is=1e-14)")

        # Add components
        full_netlist.extend(components)

        # Add analysis command
        full_netlist.append(analysis_type)

        # Add end marker
        full_netlist.append(".end")

        # Write to file
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w") as f:
            f.write("\n".join(full_netlist))

        print(f"[OK] Compiled circuit to {output_path}")
        return str(output_path)

    except Exception as e:
        print(f"Error compiling circuit: {e}")
        raise


if __name__ == "__main__":
    # Test with simple voltage divider
    test_gir = {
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

    try:
        output = run(test_gir, output_file="test_circuit.cir")
        print(f"Test successful: {output}")
    except Exception as e:
        print(f"Test failed: {e}")
