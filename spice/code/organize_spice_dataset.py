"""
SPICE Dataset Organization Script
Organizes test cases into structured folders:
data/spice/test1/input.json
data/spice/test2/input.json
...
"""

import json
import shutil
from pathlib import Path
from typing import Dict, Any, List


def organize_dataset(dataset_path: str, output_base: str = "data"):
    """
    Organize dataset into structured folders

    Args:
        dataset_path: Path to dataset JSON file
        output_base: Base output directory (default: "data")
    """
    # Load dataset
    dataset_path = Path(dataset_path)
    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    with open(dataset_path, 'r') as f:
        dataset = json.load(f)

    print(f"Organizing {len(dataset)} test cases...")
    print("=" * 60)

    # Create base directory
    output_base = Path(output_base)
    spice_dir = output_base / "spice"
    spice_dir.mkdir(parents=True, exist_ok=True)

    organized_cases = []

    for case in dataset:
        case_id = case.get("id")
        difficulty = case.get("difficulty", "Unknown")

        # Create test directory: data/spice/test1, data/spice/test2, etc.
        test_dir = spice_dir / f"test{case_id}"
        test_dir.mkdir(exist_ok=True)

        # Save input.json
        input_file = test_dir / "input.json"
        with open(input_file, 'w') as f:
            json.dump(case, f, indent=2)

        organized_cases.append({
            "id": case_id,
            "difficulty": difficulty,
            "directory": str(test_dir),
            "input_file": str(input_file)
        })

        print(f"✓ Case {case_id:2d} ({difficulty:8s}): {test_dir}")

    print("=" * 60)
    print(f"✓ Organized {len(organized_cases)} test cases in {spice_dir}")

    # Save organization index
    index_file = spice_dir / "index.json"
    with open(index_file, 'w') as f:
        json.dump({
            "total_cases": len(organized_cases),
            "cases": organized_cases
        }, f, indent=2)

    print(f"✓ Index saved to: {index_file}")

    return spice_dir


def load_organized_case(test_dir: str) -> Dict[str, Any]:
    """
    Load a single organized test case

    Args:
        test_dir: Test case directory (e.g., "data/spice/test1")

    Returns:
        Test case dictionary
    """
    test_dir = Path(test_dir)
    input_file = test_dir / "input.json"

    if not input_file.exists():
        raise FileNotFoundError(f"Input file not found: {input_file}")

    with open(input_file, 'r') as f:
        case = json.load(f)

    return case


def get_all_test_directories(base_dir: str = "data/spice") -> List[str]:
    """
    Get all test directories

    Args:
        base_dir: Base directory (default: "data/spice")

    Returns:
        List of test directory paths
    """
    base_path = Path(base_dir)
    if not base_path.exists():
        return []

    test_dirs = sorted([
        str(d) for d in base_path.iterdir()
        if d.is_dir() and d.name.startswith("test") and (d / "input.json").exists()
    ], key=lambda x: int(Path(x).name.replace("test", "")))

    return test_dirs


def verify_organization(base_dir: str = "data/spice") -> bool:
    """
    Verify dataset organization

    Args:
        base_dir: Base directory (default: "data/spice")

    Returns:
        True if valid
    """
    base_path = Path(base_dir)
    if not base_path.exists():
        print(f"✗ Directory not found: {base_path}")
        return False

    test_dirs = get_all_test_directories(base_dir)
    print(f"Found {len(test_dirs)} test directories")

    valid = 0
    invalid = []

    for test_dir in test_dirs:
        input_file = Path(test_dir) / "input.json"
        if input_file.exists():
            try:
                with open(input_file, 'r') as f:
                    case = json.load(f)
                    if "id" in case and "prompt" in case and "gt_gir" in case:
                        valid += 1
                    else:
                        invalid.append(f"{test_dir} (invalid format)")
            except:
                invalid.append(f"{test_dir} (invalid JSON)")
        else:
            invalid.append(f"{test_dir} (missing input.json)")

    print(f"✓ Valid cases: {valid}")
    if invalid:
        print(f"✗ Invalid cases: {len(invalid)}")
        for inv in invalid[:5]:  # Show first 5
            print(f"  - {inv}")

    return len(invalid) == 0


def main():
    """Main entry point"""
    import argparse

    parser = argparse.ArgumentParser(description='Organize SPICE dataset into structured folders')
    parser.add_argument('--dataset', type=str, default='spice_dataset_final.json',
                        help='Path to dataset JSON file')
    parser.add_argument('--output', type=str, default='data',
                        help='Output base directory')
    parser.add_argument('--verify', action='store_true',
                        help='Verify existing organization')

    args = parser.parse_args()

    if args.verify:
        print("Verifying dataset organization...")
        verify_organization(args.output + "/spice")
    else:
        try:
            organize_dataset(args.dataset, args.output)
        except Exception as e:
            print(f"Error: {e}")
            exit(1)


if __name__ == "__main__":
    main()
