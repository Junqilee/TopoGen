"""Test script for configuration management"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

print("Testing TopoGen Configuration Management...")
print("=" * 60)

# Test 1: Import config module
print("\n[1] Testing config module import...")
try:
    from src.config import get_config, get_api_key, get_model_name, get_temperature
    print("[OK] Config module imported successfully")
except Exception as e:
    print(f"[FAIL] Failed to import config: {e}")
    sys.exit(1)

# Test 2: Load configuration
print("\n[2] Testing configuration loading...")
try:
    config = get_config()
    print("[OK] Configuration loaded")
    config.print_config()
except Exception as e:
    print(f"[FAIL] Failed to load config: {e}")
    sys.exit(1)

# Test 3: Validate configuration
print("\n[3] Testing configuration validation...")
try:
    is_valid = config.validate()
    if is_valid:
        print("[OK] Configuration is valid")
    else:
        print("[WARN] Configuration validation failed (expected if .env not configured)")
        print("\nTo fix, create a .env file with:")
        print("  LLM_PROVIDER=gemini")
        print("  LLM_API_KEY=your_api_key_here")
except Exception as e:
    print(f"[FAIL] Validation error: {e}")
    sys.exit(1)

# Test 4: Test convenience functions
print("\n[4] Testing convenience functions...")
try:
    api_key = get_api_key()
    model_name = get_model_name()
    temperature = get_temperature()

    print(f"[OK] API Key: {api_key[:10] + '...' if api_key else 'None'}")
    print(f"[OK] Model: {model_name}")
    print(f"[OK] Temperature: {temperature}")
except Exception as e:
    print(f"[FAIL] Convenience functions error: {e}")
    sys.exit(1)

# Test 5: Test configuration with different providers
print("\n[5] Testing provider-specific model names...")
try:
    gemini_model = get_model_name("gemini")
    qwen_model = get_model_name("qwen")
    deepseek_model = get_model_name("deepseek")

    print(f"[OK] Gemini model: {gemini_model}")
    print(f"[OK] Qwen model: {qwen_model}")
    print(f"[OK] DeepSeek model: {deepseek_model}")
except Exception as e:
    print(f"[FAIL] Provider model error: {e}")
    sys.exit(1)

# Test 6: Test custom .env file
print("\n[6] Testing custom .env file...")
try:
    # Create a test .env file
    test_env = Path(".env.test")
    with open(test_env, "w") as f:
        f.write("""LLM_PROVIDER=qwen
LLM_API_KEY=test_key_12345
TEMPERATURE=0.5
""")

    # Load from custom file
    custom_config = get_config(env_file=str(test_env))

    # Verify values
    assert custom_config.llm_provider == "qwen", f"Expected qwen, got {custom_config.llm_provider}"
    assert custom_config.api_key == "test_key_12345", f"Expected test_key_12345, got {custom_config.api_key}"
    assert custom_config.temperature == 0.5, f"Expected 0.5, got {custom_config.temperature}"

    print("[OK] Custom .env file loaded correctly")
    print(f"  Provider: {custom_config.llm_provider}")
    print(f"  API Key: {custom_config.api_key}")
    print(f"  Temperature: {custom_config.temperature}")

    # Cleanup
    test_env.unlink()

except Exception as e:
    print(f"[FAIL] Custom .env test error: {e}")
    if test_env.exists():
        test_env.unlink()
    sys.exit(1)

print("\n" + "=" * 60)
print("ALL CONFIG TESTS PASSED!")
print("=" * 60)

print("\nConfiguration Usage Examples:")
print("-" * 60)
print("""
1. Basic usage (loads from .env):
   from src.config import get_config
   config = get_config()
   api_key = config.api_key

2. Direct access:
   from src.config import get_api_key
   api_key = get_api_key()

3. Override parameters:
   from src.ai_logic import ai_cross_verification
   result = ai_cross_verification(
       original_prompt=prompt,
       initial_proposal=proposal
       # api_key loaded from .env automatically
   )

4. Custom .env file:
   config = get_config(env_file="/path/to/custom.env")
""")
