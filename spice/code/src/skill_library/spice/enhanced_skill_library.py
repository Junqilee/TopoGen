"""
SPICE Enhanced Skill Library
Complete SPICE circuit compilation and simulation execution
Based on EnhancedSpiceSkillLibrary from data_generator.py
"""

import os
import subprocess
import json
import tempfile
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional


class EnhancedSpiceSkillLibrary:
    """
    Enhanced SPICE Skill Library for circuit compilation and simulation
    Supports resistors, capacitors, voltage sources, diodes, and op-amps (VCVS)
    """

    def __init__(self, sim_name="Circuit_Simulation", ngspice_path=None):
        """
        Initialize SPICE skill library

        Args:
            sim_name: Simulation name for netlist header
            ngspice_path: Path to ngspice executable (auto-detect if None)
        """
        self.netlist = [f"* {sim_name}"]
        self.components = []
        self.analysis = ".op"  # Default DC operating point analysis
        self.ngspice_path = ngspice_path or self._find_ngspice()
        self.has_diode = False
        self.has_opamp = False
        self.opamp_counter = 0

    def _find_ngspice(self) -> str:
        """Auto-detect ngspice installation"""
        import platform

        # Common installation paths
        if platform.system() == "Windows":
            possible_paths = [
                r"C:\Program Files\ngspice\bin\ngspice.exe",
                r"C:\ngspice\Spice64\bin\ngspice.exe",
                r"D:\ngspice\Spice64\bin\ngspice.exe",
                "ngspice.exe",
            ]
        else:
            possible_paths = [
                "/usr/bin/ngspice",
                "/usr/local/bin/ngspice",
                "/opt/local/bin/ngspice",
                "ngspice",
            ]

        # Check if ngspice is in PATH
        try:
            subprocess.run(["ngspice", "--version"], capture_output=True, check=True)
            return "ngspice"
        except:
            pass

        # Check common paths
        for path in possible_paths:
            if Path(path).exists():
                return path

        raise FileNotFoundError(
            "ngspice not found. Please install ngspice or specify ngspice_path.\n"
            "Download from: http://ngspice.sourceforge.net/"
        )

    # --- Basic Component Skills ---

    def add_resistor(self, name: str, node1: str, node2: str, value: str):
        """Add resistor to circuit"""
        if not value:
            value = "1k"
        self.components.append(f"R{name} {node1} {node2} {value}")

    def add_voltage_source(self, name: str, node_pos: str, node_neg: str, value: str):
        """Add voltage source to circuit"""
        if not name.startswith("V"):
            name = f"V{name}"
        if "V" not in str(value).upper():
            value = f"{value}V"
        self.components.append(f"{name} {node_pos} {node_neg} DC {value}")

    def add_capacitor(self, name: str, node1: str, node2: str, value: str):
        """Add capacitor to circuit"""
        if not name.startswith("C"):
            name = f"C{name}"
        self.components.append(f"{name} {node1} {node2} {value}")

    def add_diode(self, name: str, node_anode: str, node_cathode: str, model: str = "D"):
        """Add diode to circuit"""
        self.has_diode = True
        if not name.startswith("D"):
            name = f"D{name}"
        self.components.append(f"{name} {node_anode} {node_cathode} {model}")

    # --- Advanced Skills: Operational Amplifier ---

    def add_opamp(self, name: str, in_plus: str, in_minus: str, out: str, vcc: str, vee: str, model: str = "opamp"):
        """Add op-amp using VCVS (Voltage-Controlled Voltage Source)"""
        self.has_opamp = True
        self.opamp_counter += 1
        opamp_id = f"X{name}_{self.opamp_counter}"

        # VCVS implementation: E<name> <+out> <-out> <+in> <-in> <gain>
        self.components.append(f"E{opamp_id} {out} 0 {in_plus} {in_minus} 1e6")
        self.components.append(f"R{opamp_id}_out {out} 0 1e9")

        return opamp_id

    # --- Analysis Setup ---

    def set_dc_analysis(self):
        """Set DC operating point analysis"""
        self.analysis = ".op"

    def set_transient_analysis(self, tstop: float, tstep: float = None):
        """Set transient analysis"""
        if tstep:
            self.analysis = f".tran {tstep} {tstop}"
        else:
            self.analysis = f".tran {tstop / 1000} {tstop}"

    def set_ac_analysis(self, freq_start: float, freq_stop: float, points_per_decade: int = 10):
        """Set AC analysis"""
        self.analysis = f".ac dec {points_per_decade} {freq_start} {freq_stop}"

    # --- Compilation and Execution ---

    def compile_from_gir(self, gir_json: Dict[str, Any]):
        """Compile circuit from GIR (Graph Intermediate Representation)"""
        tier1 = gir_json.get("explicit_entity_tensor", [])
        tier2 = gir_json.get("logical_dependency_tensor", {})

        for entity in tier1:
            comp_id = entity.get("id", "")
            comp_type = entity.get("type", "")
            val = str(entity.get("value", ""))
            nodes = tier2.get(comp_id, [])

            if not comp_id or not comp_type or len(nodes) < 2:
                print(f"Warning: Invalid component {comp_id}, skipping")
                continue

            if comp_type == "Resistor":
                self.add_resistor(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Voltage":
                if comp_id.startswith("E_") or len(nodes) == 4:
                    # VCVS for op-amp
                    gain = val if val else "1e6"
                    self.components.append(f"{comp_id} {nodes[0]} {nodes[1]} {nodes[2]} {nodes[3]} {gain}")
                else:
                    self.add_voltage_source(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Capacitor":
                self.add_capacitor(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Diode":
                self.add_diode(comp_id, nodes[0], nodes[1], val if val else "D")
            elif comp_type == "OpAmp":
                if len(nodes) >= 5:
                    self.add_opamp(comp_id, nodes[0], nodes[1], nodes[2], nodes[3], nodes[4])
            else:
                print(f"Warning: Unknown component type {comp_type} for {comp_id}")

    def execute(self, output_file: str = None) -> Tuple[bool, str]:
        """
        Execute SPICE simulation

        Args:
            output_file: Output circuit file path

        Returns:
            Tuple of (success: bool, output: str)
        """
        if output_file is None:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False) as f:
                output_file = f.name

        # Build complete netlist
        full_netlist = self.netlist.copy()

        # Add model definitions
        if self.has_diode:
            full_netlist.append(".model D D(Is=1e-14)")

        # Add components
        full_netlist.extend(self.components)

        # Add analysis and end
        full_netlist.append(self.analysis)
        full_netlist.append(".end")

        # Write to file
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w") as f:
            f.write("\n".join(full_netlist))

        print(f"\nGenerated netlist ({output_path}):")
        print("-" * 40)
        print("\n".join(full_netlist))
        print("-" * 40)

        try:
            # Run ngspice
            result = subprocess.run(
                [self.ngspice_path, '-b', str(output_path)],
                capture_output=True,
                text=True,
                timeout=30
            )

            # Save log
            log_file = output_path.with_suffix('.log')
            with open(log_file, 'w') as f:
                f.write("STDOUT:\n")
                f.write(result.stdout)
                f.write("\n\nSTDERR:\n")
                f.write(result.stderr)

            # Check for errors
            output = result.stdout + result.stderr
            error_indicators = [
                "fatal error",
                "aborted",
                "error:",
                "syntax error",
                "unknown parameter",
                "could not find",
                "node is floating"
            ]

            output_lower = output.lower()
            has_error = any(indicator in output_lower for indicator in error_indicators)

            if result.returncode != 0 or has_error:
                return False, output

            return True, output

        except subprocess.TimeoutExpired:
            return False, "Simulation timeout (30 seconds)"
        except Exception as e:
            return False, f"Execution error: {str(e)}"

    def get_netlist(self) -> List[str]:
        """Get current netlist as list of strings"""
        full_netlist = self.netlist.copy()

        if self.has_diode:
            full_netlist.append(".model D D(Is=1e-14)")

        full_netlist.extend(self.components)
        full_netlist.append(self.analysis)
        full_netlist.append(".end")

        return full_netlist

    def save_netlist(self, filepath: str):
        """Save netlist to file"""
        netlist = self.get_netlist()
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, 'w') as f:
            f.write("\n".join(netlist))

        print(f"Netlist saved to {filepath}")


# Integration function for TopoGen skill registry
def run(gir: Dict[str, Any], output_file: str, analysis_type: str = ".op", ngspice_path: str = None) -> str:
    """
    TopoGen skill interface for circuit compilation and execution

    Args:
        gir: Graph Intermediate Representation
        output_file: Output circuit file path
        analysis_type: SPICE analysis type
        ngspice_path: Path to ngspice executable

    Returns:
        Path to generated circuit file
    """
    lib = EnhancedSpiceSkillLibrary(
        sim_name=f"TopoGen_{Path(output_file).stem}",
        ngspice_path=ngspice_path
    )

    # Compile from GIR
    lib.compile_from_gir(gir)

    # Set analysis type
    if analysis_type == ".op":
        lib.set_dc_analysis()
    elif analysis_type.startswith(".tran"):
        lib.set_transient_analysis(tstop=1e-3)
    elif analysis_type.startswith(".ac"):
        lib.set_ac_analysis(1, 1e6)

    # Execute
    success, output = lib.execute(output_file)

    if not success:
        raise RuntimeError(f"SPICE simulation failed: {output}")

    return output_file


# Skill metadata for TopoGen
SKILL_NAME = "enhanced-circuit-compilation"
SKILL_QUERY = "enhanced_circuit_compilation"
SKILL_DESCRIPTION = "Enhanced circuit compilation with full SPICE simulation support"
SKILL_OUTPUTS = ["circuit_file", "log_file"]


if __name__ == "__main__":
    # Test with simple circuit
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
        output = run(test_gir, "test_enhanced.cir")
        print(f"\n[OK] Test successful: {output}")
    except Exception as e:
        print(f"\n[FAIL] Test failed: {e}")
