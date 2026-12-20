"""
Test script to verify the complete refactored architecture
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

print("=" * 70)
print("Testing TopoGen v2 Refactored Architecture")
print("=" * 70)

# Test 1: Import modules
print("\n[1] Testing imports...")
try:
    from src.config import get_config
    from src.domain_config import DOMAIN_REGISTRY
    from src.ai_logic import build_multimodal_prompt, call_google_ai_vision, ai_cross_verification
    from src.skill_library.spice.enhanced_skill_library import EnhancedSpiceSkillLibrary
    print("✓ All imports successful")
except Exception as e:
    print(f"✗ Import failed: {e}")
    sys.exit(1)

# Test 2: Configuration
print("\n[2] Testing configuration...")
try:
    config = get_config()
    print(f"✓ Config loaded: provider={config.llm_provider}, domain={config.default_domain}")
except Exception as e:
    print(f"✗ Config failed: {e}")
    sys.exit(1)

# Test 3: Domain registry
print("\n[3] Testing domain registry...")
try:
    domains = DOMAIN_REGISTRY.list_domains()
    print(f"✓ Available domains: {domains}")

    spice_config = DOMAIN_REGISTRY.get_domain("spice")
    print(f"✓ SPICE config loaded: {len(spice_config.active_skills)} skills")
except Exception as e:
    print(f"✗ Domain registry failed: {e}")
    sys.exit(1)

# Test 4: Build multimodal prompt
print("\n[4] Testing build_multimodal_prompt...")
try:
    prompt = build_multimodal_prompt(
        "Create a voltage divider with 10V source",
        has_image=False,
        domain_config=spice_config
    )
    print(f"✓ Prompt built successfully ({len(prompt)} chars)")
except Exception as e:
    print(f"✗ Prompt building failed: {e}")
    sys.exit(1)

# Test 5: Enhanced SPICE skill library
print("\n[5] Testing EnhancedSpiceSkillLibrary...")
try:
    lib = EnhancedSpiceSkillLibrary(sim_name="TestCircuit")
    print(f"✓ Library created: {lib.ngspice_path}")

    # Test compilation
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

    lib.compile_from_gir(test_gir)
    lib.set_dc_analysis()
    print("✓ Compilation successful")

    # Get netlist
    netlist = lib.get_netlist()
    print(f"✓ Netlist generated ({len(netlist)} lines)")

except Exception as e:
    print(f"✗ SPICE library failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 6: Directory structure
print("\n[6] Testing directory structure...")
try:
    # Check if data directory exists
    data_dir = Path("data/spice")
    if data_dir.exists():
        test_dirs = sorted([
            d for d in data_dir.iterdir()
            if d.is_dir() and d.name.startswith("test")
        ], key=lambda x: int(x.name.replace("test", "")))

        print(f"✓ Found {len(test_dirs)} test directories")

        if test_dirs:
            # Check first test directory
            first_test = test_dirs[0]
            input_file = first_test / "input.json"
            if input_file.exists():
                print(f"✓ Input file exists: {input_file}")
            else:
                print(f"✗ Input file missing: {input_file}")
    else:
        print("⚠️  Data directory not found (run generate_and_organize_data.py first)")

except Exception as e:
    print(f"✗ Directory check failed: {e}")

# Test 7: Quick end-to-end test (if API key available)
print("\n[7] Testing end-to-end flow (if API key configured)...")
try:
    from src.config import get_api_key
    api_key = get_api_key()

    if api_key and api_key != "your_api_key_here":
        print(f"✓ API key found, can run evaluation")
        print("  Run: python run_cross_domain_eval.py --domain spice")
    else:
        print("⚠️  API key not configured, skipping end-to-end test")
        print("  Configure .env file with LLM_API_KEY to enable")

except Exception as e:
    print(f"✗ API key check failed: {e}")

print("\n" + "=" * 70)
print("Architecture Test Complete!")
print("=" * 70)

print("\nNext Steps:")
print("1. Configure .env file with your LLM_API_KEY")
print("2. Generate and organize dataset:")
print("   python generate_and_organize_data.py")
print("3. Run evaluation:")
print("   python run_cross_domain_eval.py --domain spice")
print("4. Check results in: outputs/spice/")
print("\nDirectory Structure:")
print("""
TopoGen_v2/
├── data/
│   └── spice/
│       ├── test1/
│       │   └── input.json          # Test case input
│       ├── test2/
│       │   └── input.json
│       └── ...
├── outputs/
│   └── spice/
│       ├── summary.json             # Overall metrics
│       ├── test1/
│       │   ├── GIR.json             # Generated GIR
│       │   ├── result.cir           # SPICE circuit
│       │   ├── result.log           # Simulation log
│       │   └── metrics.json         # Test metrics
│       └── test2/
│           └── ...
└── src/
    └── skill_library/
        └── spice/
            └── enhanced_skill_library.py
""")
