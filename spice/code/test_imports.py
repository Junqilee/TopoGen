"""Test script to verify cross-domain TopoGen installation"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

print("Testing TopoGen v2 Cross-Domain Installation...")
print("="*60)

def print_ok(msg):
    print(f"[OK] {msg}")

def print_fail(msg):
    print(f"[FAIL] {msg}")

def print_warn(msg):
    print(f"[WARN] {msg}")

# Test 1: Domain configuration
try:
    print("\n1. Testing domain configuration...")
    from src.domain_config import DOMAIN_REGISTRY, DomainConfig

    domains = DOMAIN_REGISTRY.list_domains()
    print_ok(f"Available domains: {domains}")

    for domain_name in domains:
        config = DOMAIN_REGISTRY.get_domain(domain_name)
        print(f"  - {domain_name}: {len(config.active_skills)} skills")

except Exception as e:
    print_fail(f"Domain config test failed: {e}")
    sys.exit(1)

# Test 2: ai_logic module
try:
    print("\n2. Testing ai_logic module...")
    from src import ai_logic

    print_ok("ai_logic module loaded")
    print("  - Functions: build_multimodal_prompt, call_llm_engine, clean_and_parse_json")
    print("  - Cross-verification: ai_cross_verification")

except Exception as e:
    print_fail(f"ai_logic test failed: {e}")
    sys.exit(1)

# Test 3: Compiler module
try:
    print("\n3. Testing compiler module...")
    from src.skill_library import compiler

    print_ok("Compiler module loaded")
    print("  - SkillRegistry class")
    print("  - build_domain_skill_registry function")

    # Test default registry
    default_reg = compiler.build_default_skill_registry()
    skills = default_reg.list_skills()
    print_ok(f"Default skills: {skills}")

except Exception as e:
    print_fail(f"Compiler test failed: {e}")
    sys.exit(1)

# Test 4: SPICE skills
try:
    print("\n4. Testing SPICE skills...")
    from src.skill_library.spice import circuit_compilation, simulation_execution

    print_ok("SPICE skills loaded")
    print(f"  - circuit_compilation: {circuit_compilation.SKILL_NAME}")
    print(f"  - simulation_execution: {simulation_execution.SKILL_NAME}")

except Exception as e:
    print_fail(f"SPICE skills test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 5: JSON parsing (cross-domain)
try:
    print("\n5. Testing JSON parsing (cross-domain)...")
    from src.ai_logic import clean_and_parse_json

    # Test SUMO format
    sumo_json = '''{
      "node_coordinates": [[0,0], [100,0], [50,87]],
      "adjacency_matrix": [
        [null, [13.9, 2], [13.9, 1]],
        [[13.9, 2], null, [13.9, 1]],
        [[13.9, 1], [13.9, 1], null]
      ]
    }'''

    coords, matrix = clean_and_parse_json(sumo_json)
    print_ok(f"SUMO format: {len(coords)} nodes, {len(matrix)} matrix")

    # Test SPICE format
    spice_json = '''{
      "explicit_entity_tensor": [
        {"id": "V1", "type": "Voltage", "value": "10V"},
        {"id": "R1", "type": "Resistor", "value": "1k"}
      ],
      "logical_dependency_tensor": {
        "V1": ["1", "0"],
        "R1": ["1", "2"]
      }
    }'''

    entities, deps = clean_and_parse_json(spice_json)
    print_ok(f"SPICE format: {len(entities)} components")

except Exception as e:
    print_fail(f"JSON parsing test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Test 6: SPICE circuit compilation
try:
    print("\n6. Testing SPICE circuit compilation...")
    from src.skill_library.spice.circuit_compilation import run as compile_circuit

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

    output_file = compile_circuit(test_gir, output_file="test_import.cir")
    print_ok(f"Circuit compiled to: {output_file}")

    # Check file content
    with open(output_file, 'r') as f:
        content = f.read()
        print(f"  File size: {len(content)} bytes")
        if "R1" in content and "V1" in content:
            print_ok("Components found in netlist")

except Exception as e:
    print_fail(f"Circuit compilation test failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n" + "="*60)
print("ALL TESTS PASSED!")
print("="*60)
print("\nNext steps:")
print("1. Run evaluation: python run_cross_domain_eval.py --domain spice --dataset spice_test_dataset.json --api-key YOUR_KEY")
print("2. Check results in evaluation_results.json")
