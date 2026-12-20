"""
TopoGen Configuration Manager
Handles loading configuration from .env file and environment variables
"""

import os
from pathlib import Path
from typing import Optional, Dict, Any
from dotenv import load_dotenv


class Config:
    """Centralized configuration management for TopoGen"""

    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize configuration

        Args:
            env_file: Path to .env file (optional, defaults to .env in project root)
        """
        # Load .env file
        if env_file is None:
            env_file = Path(__file__).parent.parent / ".env"

        if Path(env_file).exists():
            load_dotenv(env_file)
            print(f"[OK] Loaded configuration from {env_file}")
        else:
            print(f"[WARN] No .env file found at {env_file}, using environment variables only")

        # Core configuration
        self.llm_provider = os.getenv("LLM_PROVIDER", "qwen").lower()
        self.api_key = os.getenv("LLM_API_KEY")
        self.auditor_key = os.getenv("AUDITOR_API_KEY") or self.api_key
        self.api_base_url = os.getenv("API_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")

        # Model configuration
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3-flash")
        self.qwen_model = os.getenv("QWEN_MODEL", "qwen-vl-plus")
        self.deepseek_model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

        # Generation settings
        self.temperature = float(os.getenv("TEMPERATURE", "0.1"))
        self.default_domain = os.getenv("DEFAULT_DOMAIN", "spice")

        # SPICE configuration
        self.ngspice_path = os.getenv("NGSPICE_PATH")
        self.spice_analysis = os.getenv("SPICE_ANALYSIS", ".op")

        # SUMO configuration
        self.sumo_home = os.getenv("SUMO_HOME")

        # Paths
        self.output_dir = Path(os.getenv("OUTPUT_DIR", "./outputs"))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Debug mode
        self.debug = os.getenv("DEBUG", "false").lower() == "true"

    def get_model_name(self, provider: Optional[str] = None) -> str:
        """
        Get model name for specified provider

        Args:
            provider: LLM provider (gemini, qwen, deepseek)

        Returns:
            Model name string
        """
        if provider is None:
            provider = self.llm_provider

        provider = provider.lower()

        if provider == "gemini":
            return self.gemini_model
        elif provider == "qwen":
            return self.qwen_model
        elif provider == "deepseek":
            return self.deepseek_model
        else:
            # Default to gemini if unknown provider
            return self.gemini_model

    def validate(self) -> bool:
        """
        Validate configuration

        Returns:
            True if valid, False otherwise
        """
        if not self.api_key:
            print("[ERROR] LLM_API_KEY not configured")
            return False

        if self.llm_provider not in ["gemini", "qwen", "deepseek"]:
            print(f"[ERROR] Unknown LLM provider '{self.llm_provider}'")
            return False

        return True

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary"""
        return {
            "llm_provider": self.llm_provider,
            "api_key": self.api_key[:8] + "..." if self.api_key else None,  # Mask key
            "auditor_key": self.auditor_key[:8] + "..." if self.auditor_key else None,
            "api_base_url": self.api_base_url,
            "model": self.get_model_name(),
            "temperature": self.temperature,
            "default_domain": self.default_domain,
            "ngspice_path": self.ngspice_path,
            "output_dir": str(self.output_dir),
            "debug": self.debug,
        }

    def print_config(self):
        """Print current configuration (with masked API keys)"""
        print("=" * 60)
        print("TopoGen Configuration")
        print("=" * 60)

        config_dict = self.to_dict()
        for key, value in config_dict.items():
            print(f"{key:20s}: {value}")

        print("=" * 60)


# Global configuration instance
_config_instance = None


def get_config(env_file: Optional[str] = None) -> Config:
    """
    Get global configuration instance (singleton pattern)

    Args:
        env_file: Path to .env file (optional)

    Returns:
        Config instance
    """
    global _config_instance

    if _config_instance is None:
        _config_instance = Config(env_file=env_file)

    return _config_instance


def reload_config(env_file: Optional[str] = None) -> Config:
    """
    Reload configuration from .env file

    Args:
        env_file: Path to .env file (optional)

    Returns:
        New Config instance
    """
    global _config_instance

    _config_instance = Config(env_file=env_file)
    return _config_instance


# Convenience functions for direct access
def get_api_key() -> Optional[str]:
    """Get API key from configuration"""
    return get_config().api_key


def get_auditor_key() -> Optional[str]:
    """Get auditor API key from configuration"""
    return get_config().auditor_key


def get_provider() -> str:
    """Get LLM provider from configuration"""
    return get_config().llm_provider


def get_model_name(provider: Optional[str] = None) -> str:
    """Get model name for provider from configuration"""
    return get_config().get_model_name(provider)


def get_temperature() -> float:
    """Get temperature from configuration"""
    return get_config().temperature


def get_ngspice_path() -> Optional[str]:
    """Get ngspice path from configuration"""
    return get_config().ngspice_path


if __name__ == "__main__":
    # Test configuration loading
    config = get_config()
    config.print_config()

    # Validate configuration
    if config.validate():
        print("\n[OK] Configuration is valid")
    else:
        print("\n[ERROR] Configuration validation failed")
        exit(1)
