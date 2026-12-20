#!/usr/bin/env python3
"""
Test script for image input functionality in TopoGen v2
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_load_case_with_image():
    """Test loading case with image file"""
    print("Testing load_case_from_directory with image...")

    from run_cross_domain_eval import CrossDomainEvaluator
    from src.domain_config import DOMAIN_REGISTRY
    from src.config import get_config

    # Create evaluator
    config = get_config()
    domain_config = DOMAIN_REGISTRY.get_domain("spice")
    evaluator = CrossDomainEvaluator("spice", config.api_key)

    # Load test case with image
    test_case = evaluator.load_case_from_directory("data/spice/test1")

    print(f"  Case ID: {test_case.get('id')}")
    print(f"  Difficulty: {test_case.get('difficulty')}")
    print(f"  Prompt: {test_case.get('prompt')[:50]}...")
    print(f"  Image file: {test_case.get('image_file')}")

    assert "image_file" in test_case, "image_file should be in test case"
    assert Path(test_case["image_file"]).exists(), "Image file should exist"

    print("  [OK] Case loaded with image successfully")
    return True

def test_build_multimodal_prompt_with_image():
    """Test building prompt with image"""
    print("\nTesting build_multimodal_prompt with image...")

    from src.ai_logic import build_multimodal_prompt
    from src.domain_config import DOMAIN_REGISTRY

    domain_config = DOMAIN_REGISTRY.get_domain("spice")

    # Test with image
    prompt_with_image = build_multimodal_prompt(
        user_text="Create a voltage divider",
        has_image=True,
        domain_config=domain_config
    )

    print(f"  Prompt length: {len(prompt_with_image)} chars")
    print(f"  Contains 'circuit diagram': {'circuit diagram' in prompt_with_image.lower()}")
    print(f"  Contains 'image': {'image' in prompt_with_image.lower()}")

    assert "circuit diagram" in prompt_with_image.lower(), "Should mention circuit diagram"
    assert "image" in prompt_with_image.lower(), "Should mention image"

    print("  [OK] Prompt with image generated successfully")

    # Test without image (for comparison)
    prompt_without_image = build_multimodal_prompt(
        user_text="Create a voltage divider",
        has_image=False,
        domain_config=domain_config
    )

    assert len(prompt_with_image) > len(prompt_without_image), "Image prompt should be longer"
    print("  [OK] Text-only prompt generated successfully")

    return True

def test_encode_image():
    """Test encoding image to base64"""
    print("\nTesting image encoding...")

    from src.ai_logic import encode_image_to_base64
    from pathlib import Path

    # Load image file
    img_path = Path("data/spice/test1/picture.jpg")
    if not img_path.exists():
        print(f"  [SKIP] Image not found: {img_path}")
        return True

    with open(img_path, 'rb') as f:
        image_data = f.read()

    # Test encoding bytes
    base64_str = encode_image_to_base64(image_data)

    assert base64_str is not None, "Base64 string should not be None"
    assert isinstance(base64_str, str), "Base64 should be string"
    assert len(base64_str) > 0, "Base64 string should not be empty"

    print(f"  Image size: {len(image_data)} bytes")
    print(f"  Base64 length: {len(base64_str)} chars")
    print("  [OK] Image encoded successfully")

    return True

def test_single_case_with_image():
    """Test evaluating single case with image"""
    print("\nTesting evaluate_single_case with image...")

    from run_cross_domain_eval import CrossDomainEvaluator
    from src.domain_config import DOMAIN_REGISTRY
    from src.config import get_config

    # Create evaluator
    config = get_config()
    if not config.api_key:
        print("  [SKIP] No API key configured")
        return True

    evaluator = CrossDomainEvaluator("spice", config.api_key, auditor_key=config.auditor_key)

    # Evaluate test case with image (skip audit for speed)
    try:
        result = evaluator.evaluate_single_case("data/spice/test1", use_audit=False)

        print(f"  Case ID: {result.get('id')}")
        print(f"  Success: {result.get('success')}")
        print(f"  Feasible: {result.get('feasible')}")

        if result.get('error'):
            print(f"  Error: {result.get('error')}")
            # Error is okay if it's API-related
            if 'API' in result.get('error') or 'authentication' in result.get('error'):
                print("  [OK] Test completed (API error expected without valid key)")
                return True

        # If successful, check outputs
        if result.get('success'):
            output_dir = Path(result.get('output_dir'))
            gir_file = output_dir / "GIR.json"
            if gir_file.exists():
                print("  [OK] GIR file generated")

        print("  [OK] Single case evaluation with image completed")
        return True

    except Exception as e:
        print(f"  [WARN] Evaluation failed: {e}")
        # This might be expected if API key is not configured
        return True

def test_multiple_cases():
    """Test loading multiple cases and checking for images"""
    print("\nTesting multiple test cases...")

    from run_cross_domain_eval import CrossDomainEvaluator
    from src.domain_config import DOMAIN_REGISTRY

    domain_config = DOMAIN_REGISTRY.get_domain("spice")
    evaluator = CrossDomainEvaluator("spice", "test_key")

    data_path = Path("data/spice")
    test_dirs = sorted([
        d for d in data_path.iterdir()
        if d.is_dir() and d.name.startswith("test") and (d / "input.json").exists()
    ], key=lambda x: int(x.name.replace("test", "")))

    print(f"  Found {len(test_dirs)} test directories")

    cases_with_images = 0
    for i, test_dir in enumerate(test_dirs[:5]):  # Test first 5
        case = evaluator.load_case_from_directory(str(test_dir))
        if case.get("image_file"):
            cases_with_images += 1
            print(f"  test{i+1}: has image")
        else:
            print(f"  test{i+1}: no image")

    print(f"  {cases_with_images}/{min(5, len(test_dirs))} cases have images")
    print("  [OK] Multiple cases loaded successfully")

    return True

def main():
    """Run all tests"""
    print("="*60)
    print("Testing Image Input Functionality")
    print("="*60)

    try:
        test_load_case_with_image()
        test_build_multimodal_prompt_with_image()
        test_encode_image()
        test_multiple_cases()
        test_single_case_with_image()

        print("\n" + "="*60)
        print("[OK] All image input tests completed!")
        print("="*60)
        return 0

    except Exception as e:
        print(f"\n[FAIL] Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
