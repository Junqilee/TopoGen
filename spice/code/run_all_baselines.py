#!/usr/bin/env python3
"""
Run all three baselines sequentially
Usage: python run_all_baselines.py
"""

import subprocess
import sys
from pathlib import Path

def run_baseline(script_name):
    """Run a baseline script"""
    print(f"\n{'='*60}")
    print(f"Running {script_name}")
    print(f"{'='*60}")

    result = subprocess.run(
        [sys.executable, script_name],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        print(f"[FAIL] {script_name} failed with error:")
        print(result.stderr)
        return False
    else:
        print(result.stdout)
        print(f"[OK] {script_name} completed successfully")
        return True

def main():
    """Run all three baselines"""
    print("="*60)
    print("Running All Three Baselines")
    print("="*60)

    baselines = [
        "run_cot_baseline_spice.py",
        "run_e2e_baseline_spice.py",
        "run_react_baseline_spice.py"
    ]

    success = True
    for baseline in baselines:
        if not run_baseline(baseline):
            success = False
            # Continue with other baselines even if one fails

    print("\n" + "="*60)
    if success:
        print("[OK] All baselines completed!")
        print("\nResults are in:")
        print("  outputs/spice/CoT/")
        print("  outputs/spice/E2E/")
        print("  outputs/spice/ReAct/")
    else:
        print("[WARN] Some baselines failed!")
    print("="*60)

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
