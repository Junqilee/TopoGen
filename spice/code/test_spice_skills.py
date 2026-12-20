#!/usr/bin/env python3
"""
Test script to verify SPICE skills are included in baseline prompts
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_spice_skills_in_prompts():
    """Test that prompts include all SPICE skills from enhanced_skill_library"""
    print("Testing SPICE skills in baseline prompts...")

    from run_cot_baseline_spice import build_cot_spice_prompt
    from run_e2e_baseline_spice import build_e2e_spice_prompt
    from run_react_baseline_spice import build_react_spice_prompt
    from src.domain_config import DOMAIN_REGISTRY

    domain_config = DOMAIN_REGISTRY.get_domain("spice")

    # Test CoT prompt
    cot_prompt = build_cot_spice_prompt("Test circuit", has_image=False, domain_config=domain_config)
    print(f"  CoT prompt length: {len(cot_prompt)} chars")

    # Test E2E prompt
    e2e_prompt = build_e2e_spice_prompt("Test circuit", has_image=False, domain_config=domain_config)
    print(f"  E2E prompt length: {len(e2e_prompt)} chars")

    # Test ReAct prompt
    react_prompt = build_react_spice_prompt("Test circuit", has_image=False, domain_config=domain_config)
    print(f"  ReAct prompt length: {len(react_prompt)} chars")

    # Check for complete SPICE skills in all prompts
    required_skills = [
        "Resistors",
        "Capacitors",
        "Voltage Sources",
        "Diodes",
        "Operational Amplifiers",
        "Op-Amps",
        "VCVS",
        ".model D D(Is=1e-14)",
        ".op",
        "Node 0",
        "Metric prefixes"
    ]

    all_prompts = [cot_prompt, e2e_prompt, react_prompt]
    prompt_names = ["CoT", "E2E", "ReAct"]

    for prompt, name in zip(all_prompts, prompt_names):
        print(f"\n  Checking {name} prompt for required skills...")
        for skill in required_skills:
            if skill.lower() in prompt.lower():
                print(f"    [OK] {skill}")
            else:
                print(f"    [MISSING] {skill}")
                return False

    # Verify prompts are longer than before (include more details)
    min_length = 3000  # Should be much longer with complete skills
    for prompt, name in zip(all_prompts, prompt_names):
        if len(prompt) < min_length:
            print(f"    [FAIL] {name} prompt too short: {len(prompt)} < {min_length}")
            return False
        else:
            print(f"    [OK] {name} prompt length: {len(prompt)} >= {min_length}")

    return True

def test_spice_prompts_module():
    """Test that spice_prompts module is accessible"""
    print("\nTesting spice_prompts module...")

    try:
        from src.skill_library.spice import spice_prompts

        skills = spice_prompts.get_spice_skills_section()
        examples = spice_prompts.get_spice_examples_section()

        print(f"  [OK] spice_prompts module imported")
        print(f"  [OK] SPICE skills section: {len(skills)} chars")
        print(f"  [OK] Examples section: {len(examples)} chars")

        # Check skills include all components
        assert "Resistors" in skills, "Missing Resistors"
        assert "Capacitors" in skills, "Missing Capacitors"
        assert "Voltage Sources" in skills, "Missing Voltage Sources"
        assert "Diodes" in skills, "Missing Diodes"
        assert "Operational Amplifiers" in skills, "Missing Op-Amps"
        assert "VCVS" in skills, "Missing VCVS"

        print(f"  [OK] All SPICE components present in skills section")
        return True

    except Exception as e:
        print(f"  [FAIL] Error: {e}")
        return False

def test_call_google_ai_vision_usage():
    """Test that baselines use call_google_ai_vision"""
    print("\nTesting call_google_ai_vision usage...")

    # Read the baseline files and check they use call_google_ai_vision
    baseline_files = [
        "run_cot_baseline_spice.py",
        "run_e2e_baseline_spice.py",
        "run_react_baseline_spice.py"
    ]

    for filename in baseline_files:
        filepath = Path(filename)
        content = filepath.read_text()

        # Check for call_google_ai_vision import and usage
        if "from src.ai_logic import call_google_ai_vision" not in content:
            print(f"  [FAIL] {filename} doesn't import call_google_ai_vision")
            return False

        if "call_google_ai_vision(" not in content:
            print(f"  [FAIL] {filename} doesn't use call_google_ai_vision")
            return False

        # Check it doesn't use call_llm_engine directly (exclude comments and LocalImageAdapter)
        lines = content.split('\n')
        has_llm_call = False
        for line in lines:
            stripped = line.strip()
            # Skip comments and LocalImageAdapter docstring
            if stripped.startswith('#') or stripped.startswith('"""') or 'LocalImageAdapter' in stripped:
                continue
            if 'call_llm_engine(' in stripped and 'call_google_ai_vision(' not in stripped:
                has_llm_call = True
                break

        if has_llm_call:
            print(f"  [FAIL] {filename} still uses call_llm_engine")
            return False

        print(f"  [OK] {filename} uses call_google_ai_vision correctly")

    return True

def test_domain_config_passed():
    """Test that domain_config is passed to prompt builders"""
    print("\nTesting domain_config parameter...")

    from run_cot_baseline_spice import build_cot_spice_prompt
    from run_e2e_baseline_spice import build_e2e_spice_prompt
    from run_react_baseline_spice import build_react_spice_prompt
    from src.domain_config import DOMAIN_REGISTRY

    domain_config = DOMAIN_REGISTRY.get_domain("spice")

    # Test that prompts accept domain_config parameter
    try:
        cot_prompt = build_cot_spice_prompt("Test", False, domain_config)
        print(f"  [OK] CoT accepts domain_config")
    except TypeError as e:
        print(f"  [FAIL] CoT doesn't accept domain_config: {e}")
        return False

    try:
        e2e_prompt = build_e2e_spice_prompt("Test", False, domain_config)
        print(f"  [OK] E2E accepts domain_config")
    except TypeError as e:
        print(f"  [FAIL] E2E doesn't accept domain_config: {e}")
        return False

    try:
        react_prompt = build_react_spice_prompt("Test", False, domain_config)
        print(f"  [OK] ReAct accepts domain_config")
    except TypeError as e:
        print(f"  [FAIL] ReAct doesn't accept domain_config: {e}")
        return False

    return True

def main():
    """Run all tests"""
    print("="*60)
    print("Testing SPICE Skills Integration")
    print("="*60)

    success = True

    success &= test_spice_prompts_module()
    success &= test_spice_skills_in_prompts()
    success &= test_call_google_ai_vision_usage()
    success &= test_domain_config_passed()

    print("\n" + "="*60)
    if success:
        print("[OK] All SPICE skills tests passed!")
        print("\nAll three baselines now:")
        print("  [OK] Include complete SPICE skills from enhanced_skill_library.py")
        print("  [OK] Use call_google_ai_vision (consistent with TopoGen)")
        print("  [OK] Pass domain_config to prompt builders")
        print("  [OK] Support Resistors, Capacitors, Voltage Sources, Diodes, Op-Amps")
    else:
        print("[FAIL] Some tests failed!")
    print("="*60)

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
