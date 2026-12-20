#!/usr/bin/env python3
"""
Demo script showing image input capability in TopoGen v2
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def demo_image_vs_text():
    """Compare image input vs text-only input"""
    print("="*70)
    print("TOPOGEN V2 - IMAGE INPUT DEMO")
    print("="*70)

    from run_cross_domain_eval import CrossDomainEvaluator
    from src.domain_config import DOMAIN_REGISTRY
    from src.config import get_config
    from src.ai_logic import build_multimodal_prompt

    # Check configuration
    config = get_config()
    if not config.validate():
        print("\n[ERROR] Please configure your API key in .env file")
        print("Example:")
        print("  LLM_PROVIDER=qwen")
        print("  LLM_API_KEY=your_api_key_here")
        return False

    print(f"\nUsing LLM Provider: {config.llm_provider}")
    print(f"Model: {config.get_model_name()}")
    print(f"Temperature: {config.temperature}")

    # Create evaluator
    evaluator = CrossDomainEvaluator("spice", config.api_key, auditor_key=config.auditor_key)

    # Test case with both text and image
    test_dir = "data/spice/test1"
    print(f"\n{'='*70}")
    print(f"Test Case: {Path(test_dir).name}")
    print(f"{'='*70}")

    # Load case
    case = evaluator.load_case_from_directory(test_dir)
    print(f"\nCase ID: {case['id']}")
    print(f"Difficulty: {case['difficulty']}")
    print(f"Image file: {case.get('image_file', 'None')}")

    # Show text prompt
    print(f"\nText Prompt:")
    print(f"  {case['prompt'][:200]}...")

    # Build prompts for comparison
    text_only_prompt = build_multimodal_prompt(
        user_text=case['prompt'],
        has_image=False,
        domain_config=DOMAIN_REGISTRY.get_domain("spice")
    )

    image_prompt = build_multimodal_prompt(
        user_text=case['prompt'],
        has_image=True,
        domain_config=DOMAIN_REGISTRY.get_domain("spice")
    )

    print(f"\nPrompt Comparison:")
    print(f"  Text-only prompt length: {len(text_only_prompt)} chars")
    print(f"  Image prompt length: {len(image_prompt)} chars")
    print(f"  Extra content for image: {len(image_prompt) - len(text_only_prompt)} chars")

    # Show the additional image-specific instructions
    print(f"\nImage-specific instructions added:")
    image_extra = image_prompt[len(text_only_prompt):].strip()
    lines = image_extra.split('\n')
    for i, line in enumerate(lines[:5], 1):
        if line.strip():
            print(f"  {i}. {line.strip()}")

    # Run evaluation with image
    print(f"\n{'='*70}")
    print("Running Evaluation with Image Input...")
    print(f"{'='*70}")

    try:
        result = evaluator.evaluate_single_case(test_dir, use_audit=False)

        print(f"\nResults:")
        print(f"  ✓ Success: {result['success']}")
        print(f"  ✓ Feasible: {result['feasible']}")
        print(f"  ✓ Semantic Accuracy: {result['semantic_accuracy']:.2%}")
        print(f"  ✓ Execution Time: {result['execution_time']:.2f}s")

        if result['success']:
            output_dir = Path(result['output_dir'])

            # Show generated GIR
            gir_file = output_dir / "GIR.json"
            if gir_file.exists():
                import json
                with open(gir_file, 'r') as f:
                    gir_data = json.load(f)

                print(f"\nGenerated GIR (first 3 components):")
                for i, comp in enumerate(gir_data.get('explicit_entity_tensor', [])[:3]):
                    print(f"  {i+1}. {comp['id']} ({comp['type']}) = {comp['value']}")

            # Show compiled circuit
            circuit_file = output_dir / "result.cir"
            if circuit_file.exists():
                print(f"\nCompiled Circuit (netlist):")
                with open(circuit_file, 'r') as f:
                    lines = f.readlines()
                    for line in lines[1:6]:  # Skip header, show first 5 lines
                        print(f"  {line.strip()}")

            print(f"\n{'='*70}")
            print("✓ IMAGE INPUT EVALUATION COMPLETED SUCCESSFULLY!")
            print(f"{'='*70}")
            print(f"\nKey Points:")
            print(f"  • Circuit diagram was analyzed from image")
            print(f"  • Text prompt provided additional context")
            print(f"  • GIR was generated combining both modalities")
            print(f"  • Circuit compiled and simulated successfully")
            print(f"  • Semantic accuracy: {result['semantic_accuracy']:.2%}")

        return True

    except Exception as e:
        print(f"\n[ERROR] Evaluation failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def show_image_prompt_example():
    """Show example of enhanced prompt with image instructions"""
    print(f"\n{'='*70}")
    print("EXAMPLE: Enhanced Prompt for Image Input")
    print(f"{'='*70}")

    from src.ai_logic import build_multimodal_prompt
    from src.domain_config import DOMAIN_REGISTRY

    # Build a sample prompt with image
    prompt = build_multimodal_prompt(
        user_text="Create a voltage divider circuit",
        has_image=True,
        domain_config=DOMAIN_REGISTRY.get_domain("spice")
    )

    # Extract and show the image-specific part
    lines = prompt.split('\n')
    print(f"\nKey sections in image-enabled prompt:")

    in_image_section = False
    image_lines = []

    for line in lines:
        if 'circuit diagram image' in line.lower():
            in_image_section = True
        if in_image_section:
            image_lines.append(line)
            if len(image_lines) > 8:  # Show ~8 lines
                break

    for i, line in enumerate(image_lines, 1):
        print(f"  {line}")

    print(f"\nThis enhanced prompt instructs the LLM to:")
    print(f"  1. Analyze the circuit diagram visually")
    print(f"  2. Identify components and their values")
    print(f"  3. Extract electrical connections")
    print(f"  4. Generate complete circuit structure")

def show_test_cases_with_images():
    """Show all test cases that have images"""
    print(f"\n{'='*70}")
    print("TEST CASES WITH IMAGES")
    print(f"{'='*70}")

    from pathlib import Path

    data_path = Path("data/spice")
    test_dirs = sorted([
        d for d in data_path.iterdir()
        if d.is_dir() and d.name.startswith("test")
    ], key=lambda x: int(x.name.replace("test", "")))

    print(f"\nFound {len(test_dirs)} test cases:")
    print(f"\n{'Test':<8} {'Difficulty':<12} {'Image':<20} {'Has Image'}")
    print(f"{'-'*60}")

    cases_with_images = 0
    for test_dir in test_dirs:
        # Load case
        input_file = test_dir / "input.json"
        if not input_file.exists():
            continue

        import json
        with open(input_file, 'r') as f:
            case = json.load(f)

        # Check for images
        possible_images = ["picture.jpg", "circuit.jpg", "circuit_diagram.jpg"]
        image_file = None
        for img_name in possible_images:
            img_path = test_dir / img_name
            if img_path.exists():
                image_file = img_name
                break

        has_image = "✓" if image_file else "✗"
        if image_file:
            cases_with_images += 1

        print(f"{test_dir.name:<8} {case.get('difficulty', 'Unknown'):<12} {image_file or 'None':<20} {has_image}")

    print(f"\n{cases_with_images}/{len(test_dirs)} test cases have images")

def main():
    """Main demo function"""
    print("\n" + "="*70)
    print("TOPOGEN V2 - MULTIMODAL CIRCUIT ANALYSIS")
    print("Supporting: Text Descriptions + Circuit Diagram Images")
    print("="*70)

    # Show test cases
    show_test_cases_with_images()

    # Show prompt example
    show_image_prompt_example()

    # Run demo
    success = demo_image_vs_text()

    if success:
        print(f"\n{'='*70}")
        print("DEMO COMPLETED SUCCESSFULLY!")
        print(f"{'='*70}")
        print("\nNext Steps:")
        print("  1. Run full evaluation: python run_cross_domain_eval.py --domain spice")
        print("  2. Check results: cat outputs/spice/summary.json")
        print("  3. View detailed results: ls outputs/spice/test*/")
        print(f"\n{'='*70}\n")

    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
