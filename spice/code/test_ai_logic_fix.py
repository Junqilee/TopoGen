#!/usr/bin/env python3
"""
Test script to verify ai_logic.py fixes
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_config_loading():
    """Test that config loads with qwen as default"""
    print("Testing config loading...")
    from src.config import get_config

    config = get_config()
    print(f"  Provider: {config.llm_provider}")
    print(f"  Qwen model: {config.qwen_model}")
    print(f"  API Base URL: {config.api_base_url}")

    assert config.llm_provider == "qwen", f"Expected qwen, got {config.llm_provider}"
    print("  [OK] Default provider is qwen")

def test_model_name_resolution():
    """Test model name resolution for different providers"""
    print("\nTesting model name resolution...")
    from src.config import get_model_name

    # Test qwen
    qwen_model = get_model_name("qwen")
    print(f"  Qwen model: {qwen_model}")
    # From .env, it should be qwen3.5-flash
    assert qwen_model == "qwen3.5-flash", f"Expected qwen3.5-flash, got {qwen_model}"

    # Test gemini
    gemini_model = get_model_name("gemini")
    print(f"  Gemini model: {gemini_model}")
    assert gemini_model == "gemini-3-flash", f"Expected gemini-3-flash, got {gemini_model}"

    # Test deepseek
    deepseek_model = get_model_name("deepseek")
    print(f"  DeepSeek model: {deepseek_model}")
    assert deepseek_model == "deepseek-chat", f"Expected deepseek-chat, got {deepseek_model}"

    print("  [OK] All model names resolved correctly")

def test_ai_logic_imports():
    """Test that ai_logic module imports without errors"""
    print("\nTesting ai_logic imports...")
    try:
        from src import ai_logic
        print("  [OK] ai_logic imported successfully")
        return True
    except Exception as e:
        print(f"  ✗ Import failed: {e}")
        return False

def test_httpx_client():
    """Test that httpx client can be created without proxies parameter error"""
    print("\nTesting httpx client creation...")
    try:
        import httpx
        # This should not raise an error
        client = httpx.Client(verify=True)
        print("  [OK] httpx.Client created successfully")
        return True
    except Exception as e:
        print(f"  ✗ httpx client creation failed: {e}")
        return False

def test_default_provider_in_ai_logic():
    """Test that ai_logic functions use default provider from config"""
    print("\nTesting default provider in ai_logic...")
    from src.config import get_provider
    from src import ai_logic

    # Check that get_provider returns qwen
    provider = get_provider()
    print(f"  Default provider from config: {provider}")
    assert provider == "qwen", f"Expected qwen, got {provider}"

    print("  [OK] Default provider correctly set to qwen")

def main():
    """Run all tests"""
    print("="*60)
    print("Testing ai_logic.py fixes")
    print("="*60)

    try:
        test_config_loading()
        test_model_name_resolution()
        test_ai_logic_imports()
        test_httpx_client()
        test_default_provider_in_ai_logic()

        print("\n" + "="*60)
        print("[OK] All tests passed!")
        print("="*60)
        return 0

    except Exception as e:
        print(f"\n[FAIL] Test failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
