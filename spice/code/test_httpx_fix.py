#!/usr/bin/env python3
"""
Test to verify httpx Client creation fix in call_llm_engine
"""

import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_call_llm_engine_httpx():
    """Test that call_llm_engine can create httpx client without proxies error"""
    print("Testing call_llm_engine with mocked API...")

    from src.ai_logic import call_llm_engine

    # Mock the OpenAI client and response
    with patch('src.ai_logic.OpenAI') as mock_openai_class:
        # Create mock client
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        # Create mock response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Test response"
        mock_client.chat.completions.create.return_value = mock_response

        try:
            # This should NOT raise TypeError about proxies parameter
            result, history = call_llm_engine(
                model_brand="qwen",
                api_key="test_key",
                prompt="Test prompt"
            )

            print(f"  Result: {result}")
            print("  [OK] call_llm_engine executed without httpx error")

            # Verify OpenAI client was created
            assert mock_openai_class.called, "OpenAI client should be created"
            print("  [OK] OpenAI client created successfully")

            # Verify the call was made with correct parameters
            call_args = mock_openai_class.call_args
            assert call_args[1]['api_key'] == "test_key", "API key should be passed"
            assert 'http_client' in call_args[1], "http_client should be provided"
            print("  [OK] http_client parameter passed correctly")

            return True

        except TypeError as e:
            if "proxies" in str(e):
                print(f"  [FAIL] httpx proxies error still occurs: {e}")
                return False
            else:
                raise
        except Exception as e:
            print(f"  [FAIL] Unexpected error: {e}")
            import traceback
            traceback.print_exc()
            return False

def test_httpx_client_direct():
    """Test direct httpx Client creation"""
    print("\nTesting direct httpx Client creation...")

    try:
        import httpx

        # This should work without error
        client = httpx.Client(verify=True)
        print("  [OK] httpx.Client(verify=True) created successfully")

        # This should fail (old way)
        try:
            client_old = httpx.Client(proxies={}, verify=True)
            print("  [FAIL] httpx.Client with proxies should not work!")
            return False
        except TypeError as e:
            if "proxies" in str(e):
                print("  [OK] httpx.Client with proxies correctly raises error")
                return True
            else:
                raise

    except Exception as e:
        print(f"  [FAIL] Error: {e}")
        return False

def main():
    print("="*60)
    print("Testing httpx fix")
    print("="*60)

    success = True

    success &= test_httpx_client_direct()
    success &= test_call_llm_engine_httpx()

    print("\n" + "="*60)
    if success:
        print("[OK] All httpx tests passed!")
    else:
        print("[FAIL] Some httpx tests failed!")
    print("="*60)

    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
