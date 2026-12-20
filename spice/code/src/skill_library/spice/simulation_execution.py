"""
SPICE Skill 2: Simulation Execution
Executes SPICE simulation using ngspice
"""

import subprocess
import platform
from pathlib import Path
from typing import Tuple

# Skill metadata
SKILL_NAME = "simulation-execution"
SKILL_QUERY = "simulation_execution"
SKILL_DESCRIPTION = "Execute SPICE simulation using ngspice"
SKILL_OUTPUTS = ["simulation_success", "simulation_output"]


def find_ngspice() -> str:
    """
    Auto-detect ngspice installation path

    Returns:
        Path to ngspice executable
    """
    # Common installation paths
    possible_paths = []

    if platform.system() == "Windows":
        possible_paths = [
            r"D:\ngspice\Spice64\bin\ngspice.exe",
        ]
    else:  # Linux/macOS
        possible_paths = [
            "/usr/bin/ngspice",
            "/usr/local/bin/ngspice",
            "/opt/local/bin/ngspice",
            "ngspice",  # In PATH
        ]

    # Check if ngspice is in PATH
    try:
        subprocess.run(["ngspice", "--version"], capture_output=True, check=True)
        return "ngspice"
    except:
        pass

    # Check common installation paths
    for path in possible_paths:
        if Path(path).exists():
            return path

    raise FileNotFoundError(
        "ngspice not found. Please install ngspice or specify ngspice_path in context.\n"
        "Download from: http://ngspice.sourceforge.net/"
    )


def run(circuit_file: str, ngspice_path: str = None, output_file: str = None) -> Tuple[bool, str]:
    """
    Execute SPICE simulation using ngspice

    Args:
        circuit_file: Path to .cir circuit file
        ngspice_path: Path to ngspice executable (auto-detected if not provided)
        output_file: Optional output log file path

    Returns:
        Tuple of (success: bool, output: str)
    """
    try:
        # Auto-detect ngspice if path not provided
        if ngspice_path is None:
            ngspice_path = find_ngspice()

        # Verify circuit file exists
        circuit_path = Path(circuit_file)
        if not circuit_path.exists():
            return False, f"Circuit file not found: {circuit_file}"

        # Set default output file
        if output_file is None:
            output_file = str(circuit_path.with_suffix('.log'))

        print(f"Running ngspice simulation...")
        print(f"  Circuit: {circuit_file}")
        print(f"  Executable: {ngspice_path}")

        # Execute ngspice in batch mode
        result = subprocess.run(
            [ngspice_path, '-b', str(circuit_path)],
            capture_output=True,
            text=True,
            timeout=30  # 30 second timeout
        )

        # Combine stdout and stderr
        output = result.stdout + result.stderr

        # Save output to file
        with open(output_file, 'w') as f:
            f.write(output)

        # Check for errors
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

        # Check return code
        if result.returncode != 0:
            return False, f"ngspice exited with code {result.returncode}\n{output[:500]}"

        if has_error:
            return False, output

        # Success - extract key results
        success_msg = "[OK] Simulation completed successfully"

        # Extract analysis results based on analysis type
        if ".op" in output:
            success_msg += " (DC Operating Point)"
        elif ".tran" in output:
            success_msg += " (Transient Analysis)"
        elif ".ac" in output:
            success_msg += " (AC Analysis)"

        print(success_msg)
        print(f"  Output saved to: {output_file}")

        return True, output

    except subprocess.TimeoutExpired:
        return False, "Simulation timeout (30 seconds)"
    except FileNotFoundError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Execution error: {str(e)}"


def parse_simulation_results(output: str) -> dict:
    """
    Parse SPICE simulation output to extract key results

    Args:
        output: Raw ngspice output

    Returns:
        Dictionary of extracted results
    """
    results = {
        "success": False,
        "node_voltages": {},
        "currents": {},
        "power": {},
        "errors": []
    }

    lines = output.split('\n')

    for line in lines:
        line = line.strip()

        # Look for node voltages (format: v(node) = value)
        if 'v(' in line.lower() and '=' in line:
            try:
                parts = line.split('=')
                if len(parts) >= 2:
                    node = parts[0].strip()
                    value = parts[1].strip()
                    results["node_voltages"][node] = value
            except:
                pass

        # Look for currents (format: i(component) = value)
        elif 'i(' in line.lower() and '=' in line:
            try:
                parts = line.split('=')
                if len(parts) >= 2:
                    comp = parts[0].strip()
                    value = parts[1].strip()
                    results["currents"][comp] = value
            except:
                pass

        # Look for power dissipation
        elif 'power' in line.lower() and '=' in line:
            try:
                parts = line.split('=')
                if len(parts) >= 2:
                    comp = parts[0].strip()
                    value = parts[1].strip()
                    results["power"][comp] = value
            except:
                pass

        # Check for errors
        if 'error' in line.lower():
            results["errors"].append(line)

    # Determine success
    results["success"] = len(results["errors"]) == 0

    return results


if __name__ == "__main__":
    # Test with simple example
    test_circuit = "test_circuit.cir"

    # Create a simple test circuit if it doesn't exist
    if not Path(test_circuit).exists():
        with open(test_circuit, 'w') as f:
            f.write("""* Test Circuit
V1 1 0 DC 10V
R1 1 2 1k
R2 2 0 2k
.op
.end
""")

    try:
        success, output = run(test_circuit)

        if success:
            print("\n[OK] Test simulation successful!")
            results = parse_simulation_results(output)
            print(f"  Node voltages: {results['node_voltages']}")
            print(f"  Currents: {results['currents']}")
        else:
            print(f"\n[FAIL] Test failed: {output}")

    except Exception as e:
        print(f"Test error: {e}")
