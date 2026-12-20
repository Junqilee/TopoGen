#!/usr/bin/env python3
"""
Test script for all three baselines (CoT, E2E, ReAct)
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_imports():
    """Test that all baseline modules can be imported"""
    print("Testing baseline imports...")

    try:
        # Test CoT
        from run_cot_baseline_spice import CoTEvaluator
        print("  [OK] CoT baseline imported")

        # Test E2E
        from run_e2e_baseline_spice import E2EEvaluator
        print("  [OK] E2E baseline imported")

        # Test ReAct
        from run_react_baseline_spice import ReActEvaluator
        print("  [OK] ReAct baseline imported")

        return True
    except Exception as e:
        print(f"  [FAIL] Import failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_prompt_building():
    """Test that prompts are built correctly"""
    print("\nTesting prompt building...")

    from run_cot_baseline_spice import build_cot_spice_prompt
    from run_e2e_baseline_spice import build_e2e_spice_prompt
    from run_react_baseline_spice import build_react_spice_prompt

    # Test CoT prompt
    cot_prompt = build_cot_spice_prompt("Create a voltage divider", has_image=False)
    assert "step by step" in cot_prompt.lower(), "CoT prompt should mention 'step by step'"
    assert "circuit" in cot_prompt.lower(), "Prompt should mention circuit"
    print("  [OK] CoT prompt built correctly")

    # Test E2E prompt
    e2e_prompt = build_e2e_spice_prompt("Create a voltage divider", has_image=False)
    assert "directly" in e2e_prompt.lower(), "E2E prompt should mention 'directly'"
    assert "circuit" in e2e_prompt.lower(), "Prompt should mention circuit"
    print("  [OK] E2E prompt built correctly")

    # Test ReAct prompt
    react_prompt = build_react_spice_prompt("Create a voltage divider", has_image=False)
    assert "react" in react_prompt.lower() or "internal" in react_prompt.lower(), "ReAct prompt should mention react/internal process"
    assert "circuit" in react_prompt.lower(), "Prompt should mention circuit"
    print("  [OK] ReAct prompt built correctly")

    # Test with image
    cot_img_prompt = build_cot_spice_prompt("Create a voltage divider", has_image=True)
    assert "image" in cot_img_prompt.lower() or "diagram" in cot_img_prompt.lower(), "Image prompt should mention image/diagram"
    print("  [OK] Image prompts built correctly")

    return True

def test_evaluator_initialization():
    """Test that evaluators can be initialized"""
    print("\nTesting evaluator initialization...")

    from run_cot_baseline_spice import CoTEvaluator
    from run_e2e_baseline_spice import E2EEvaluator
    from run_react_baseline_spice import ReActEvaluator
    from src.domain_config import DOMAIN_REGISTRY
    from src.config import get_config

    config = get_config()

    try:
        # Initialize CoT
        cot_evaluator = CoTEvaluator("spice", config.api_key or "test_key")
        assert cot_evaluator.domain == "spice"
        assert cot_evaluator.output_base.name == "CoT"
        print("  [OK] CoT evaluator initialized")

        # Initialize E2E
        e2e_evaluator = E2EEvaluator("spice", config.api_key or "test_key")
        assert e2e_evaluator.domain == "spice"
        assert e2e_evaluator.output_base.name == "E2E"
        print("  [OK] E2E evaluator initialized")

        # Initialize ReAct
        react_evaluator = ReActEvaluator("spice", config.api_key or "test_key")
        assert react_evaluator.domain == "spice"
        assert react_evaluator.output_base.name == "ReAct"
        print("  [OK] ReAct evaluator initialized")

        return True
    except Exception as e:
        print(f"  [FAIL] Initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_single_case_evaluation():
    """Test evaluating a single case"""
    print("\nTesting single case evaluation...")

    from run_cot_baseline_spice import CoTEvaluator
    from src.domain_config import DOMAIN_REGISTRY
    from src.config import get_config

    config = get_config()

    try:
        evaluator = CoTEvaluator("spice", config.api_key or "test_key")

        # Test loading case
        case = evaluator.load_case_from_directory("data/spice/test1")
        assert "id" in case
        assert "prompt" in case
        print(f"  [OK] Case loaded: test{case['id']}")

        # Check if image loaded
        if case.get("image_file"):
            print(f"  [OK] Image found: {case['image_file']}")
        else:
            print(f"  [WARN] No image found")

        return True
    except Exception as e:
        print(f"  [FAIL] Single case evaluation failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_directory_structure():
    """Test that output directories are created correctly"""
    print("\nTesting directory structure...")

    from run_cot_baseline_spice import CoTEvaluator
    from src.config import get_config

    config = get_config()

    try:
        evaluator = CoTEvaluator("spice", config.api_key or "test_key")

        # Check base directories
        assert evaluator.output_base.exists(), f"Output base should exist: {evaluator.output_base}"
        print(f"  [OK] Output base exists: {evaluator.output_base}")

        # Expected structure: outputs/spice/CoT/
        assert evaluator.output_base.name == "CoT"
        assert evaluator.output_base.parent.name == "spice"
        assert evaluator.output_base.parent.parent.name == "outputs"
        print("  [OK] Directory structure correct")

        return True
    except Exception as e:
        print(f"  [FAIL] Directory structure test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_code_extraction():
    """Test code extraction function"""
    print("\nTesting code extraction...")

    from run_cot_baseline_spice import extract_python_code

    # Test with code block
    code_with_markers = "```python\nx = 1\ny = 2\n```"
    extracted = extract_python_code(code_with_markers)
    assert "x = 1" in extracted
    assert "y = 2" in extracted
    assert "```" not in extracted
    print("  [OK] Code extraction with markers")

    # Test without markers
    code_without_markers = "x = 1\ny = 2"
    extracted = extract_python_code(code_without_markers)
    assert extracted == code_without_markers
    print("  [OK] Code extraction without markers")

    # Test empty
    extracted = extract_python_code("")
    assert extracted == ""
    print("  [OK] Code extraction with empty string")

    return True

def main():
    """Run all tests"""
    print("="*60)
    print("Testing All Three Baselines")
    print("="*60)

    success = True

    success &= test_imports()
    success &= test_prompt_building()
    success &= test_evaluator_initialization()
    success &= test_directory_structure()
    success &= test_code_extraction()
    success &= test_single_case_evaluation()

    print("\n" + "="*60)
    if success:
        print("[OK] All baseline tests passed!")
        print("\nYou can now run the baselines:")
        print("  python run_cot_baseline_spice.py")
        print("  python run_e2e_baseline_spice.py")
        print("  python run_react_baseline_spice.py")
    else:
        print("[FAIL] Some tests failed!")
    print("="*60)

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
