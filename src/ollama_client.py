"""
ollama_client.py - Ollama Model Manager

Manages LLM and VLM models for the TruthLens DeepFake Detection System.
"""

from pathlib import Path
from typing import Dict, Any, Optional
import yaml
from loguru import logger
from langchain_ollama import ChatOllama


class OllamaModelManager:
    """Ollama 모델 관리자 - LLM 및 VLM 모델 관리"""

    def __init__(self, config_path: str = "config/ollama_models.yaml"):
        """
        Initialize Ollama Model Manager

        Args:
            config_path: Path to the Ollama models configuration file
        """
        config_p = Path(config_path)
        if not config_p.is_absolute() and not config_p.exists():
            # Try relative to project root (parent of src/)
            project_root = Path(__file__).resolve().parent.parent
            alt_path = project_root / config_path
            if alt_path.exists():
                config_p = alt_path
        self.config_path = config_p
        self.config = self._load_config()
        self.models_cache: Dict[str, ChatOllama] = {}

        logger.info(f"Ollama Model Manager initialized with config: {config_path}")

    def _load_config(self) -> Dict[str, Any]:
        """Load Ollama models configuration from YAML"""
        if not self.config_path.exists():
            logger.warning(f"Config file not found: {self.config_path}, using defaults")
            return self._get_default_config()

        with open(self.config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        logger.info(f"Loaded Ollama config: {list(config.keys())}")
        return config

    def _get_default_config(self) -> Dict[str, Any]:
        """Get default configuration if config file doesn't exist"""
        return {
            'llm': {
                'primary': {
                    'model': 'llama3.2:3b',
                    'context_length': 8192,
                    'temperature': 0.1
                },
                'korean': {
                    'model': 'qwen2.5:7b',
                    'context_length': 8192,
                    'temperature': 0.1
                },
                'fast': {
                    'model': 'llama3.2:3b',
                    'context_length': 4096,
                    'temperature': 0.1
                }
            },
            'vlm': {
                'primary': {
                    'model': 'llama3.2-vision:latest',
                    'context_length': 4096
                },
                'high_precision': {
                    'model': 'llama3.2-vision:latest',
                    'context_length': 8192
                },
                'fast': {
                    'model': 'llama3.2-vision:latest',
                    'context_length': 2048
                }
            },
            'ollama': {
                'host': 'http://localhost:11434',
                'timeout': 300,
                'retry_count': 3
            }
        }

    def get_korean_llm(self) -> ChatOllama:
        """
        Get Korean language LLM (Qwen2.5)

        Returns:
            ChatOllama instance for Korean text generation
        """
        cache_key = 'korean_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('korean', {})
        ollama_config = self.config.get('ollama', {})

        model = ChatOllama(
            model=llm_config.get('model', 'qwen2.5:7b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 8192),
            base_url=ollama_config.get('host', 'http://localhost:11434'),
            timeout=ollama_config.get('timeout', 300)
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Korean LLM: {llm_config.get('model')}")
        return model

    def get_primary_llm(self) -> ChatOllama:
        """
        Get primary LLM (Llama 3.3)

        Returns:
            ChatOllama instance for general text generation
        """
        cache_key = 'primary_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('primary', {})
        ollama_config = self.config.get('ollama', {})

        model = ChatOllama(
            model=llm_config.get('model', 'llama3.2:3b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 8192),
            base_url=ollama_config.get('host', 'http://localhost:11434'),
            timeout=ollama_config.get('timeout', 300)
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Primary LLM: {llm_config.get('model')}")
        return model

    def get_fast_llm(self) -> ChatOllama:
        """
        Get fast LLM for quick inference (Llama 3.2 3B)

        Returns:
            ChatOllama instance for fast text generation
        """
        cache_key = 'fast_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('fast', {})
        ollama_config = self.config.get('ollama', {})

        model = ChatOllama(
            model=llm_config.get('model', 'llama3.2:3b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 4096),
            base_url=ollama_config.get('host', 'http://localhost:11434'),
            timeout=ollama_config.get('timeout', 300)
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Fast LLM: {llm_config.get('model')}")
        return model

    def get_vlm(self, model_type: str = "primary") -> ChatOllama:
        """
        Get Vision-Language Model (VLM)

        Args:
            model_type: Type of VLM to use ('primary', 'high_precision', 'fast')

        Returns:
            ChatOllama instance for vision-language tasks
        """
        cache_key = f'vlm_{model_type}'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        vlm_config = self.config.get('vlm', {}).get(model_type, {})
        ollama_config = self.config.get('ollama', {})

        model = ChatOllama(
            model=vlm_config.get('model', 'llama3.2-vision:latest'),
            temperature=vlm_config.get('temperature', 0.1),
            num_ctx=vlm_config.get('context_length', 4096),
            base_url=ollama_config.get('host', 'http://localhost:11434'),
            timeout=ollama_config.get('timeout', 300)
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created VLM ({model_type}): {vlm_config.get('model')}")
        return model

    def check_model_availability(self, model_name: str) -> bool:
        """
        Check if a specific Ollama model is available

        Args:
            model_name: Name of the model to check

        Returns:
            True if model is available, False otherwise
        """
        try:
            import requests
            ollama_config = self.config.get('ollama', {})
            host = ollama_config.get('host', 'http://localhost:11434')

            response = requests.get(f"{host}/api/tags")
            if response.status_code == 200:
                models = response.json().get('models', [])
                available_models = [m.get('name', '') for m in models]
                return model_name in available_models
            return False
        except Exception as e:
            logger.warning(f"Failed to check model availability: {e}")
            return False

    def get_model_info(self) -> Dict[str, Any]:
        """
        Get information about configured models

        Returns:
            Dictionary containing model configuration information
        """
        return {
            'llm': {
                'korean': self.config.get('llm', {}).get('korean', {}).get('model'),
                'primary': self.config.get('llm', {}).get('primary', {}).get('model'),
                'fast': self.config.get('llm', {}).get('fast', {}).get('model')
            },
            'vlm': {
                'primary': self.config.get('vlm', {}).get('primary', {}).get('model'),
                'high_precision': self.config.get('vlm', {}).get('high_precision', {}).get('model'),
                'fast': self.config.get('vlm', {}).get('fast', {}).get('model')
            },
            'ollama_host': self.config.get('ollama', {}).get('host')
        }

    def check_server_status(self) -> Dict[str, Any]:
        """
        Check Ollama server connection status.

        Returns:
            Dict with 'connected', 'version', 'error' fields
        """
        try:
            import requests
            host = self.config.get('ollama', {}).get('host', 'http://localhost:11434')
            response = requests.get(f"{host}/api/version", timeout=5)
            if response.status_code == 200:
                data = response.json()
                return {
                    "connected": True,
                    "version": data.get("version", "unknown"),
                    "host": host
                }
            return {"connected": False, "error": f"HTTP {response.status_code}", "host": host}
        except Exception as e:
            return {"connected": False, "error": str(e), "host": self.config.get('ollama', {}).get('host', 'http://localhost:11434')}

    def list_installed_models(self) -> list:
        """
        List all installed Ollama models.

        Returns:
            List of dicts with model name, size, modified date
        """
        try:
            import requests
            host = self.config.get('ollama', {}).get('host', 'http://localhost:11434')
            response = requests.get(f"{host}/api/tags", timeout=10)
            if response.status_code == 200:
                models = response.json().get('models', [])
                return [
                    {
                        "name": m.get("name", ""),
                        "size": f"{m.get('size', 0) / (1024**3):.1f} GB",
                        "modified": m.get("modified_at", "")[:19],
                        "family": m.get("details", {}).get("family", ""),
                        "parameter_size": m.get("details", {}).get("parameter_size", ""),
                        "quantization": m.get("details", {}).get("quantization_level", ""),
                    }
                    for m in models
                ]
            return []
        except Exception as e:
            logger.warning(f"Failed to list models: {e}")
            return []

    def save_config(self, new_config: Dict[str, Any]) -> bool:
        """
        Save updated configuration to YAML file.

        Args:
            new_config: Configuration dictionary to save

        Returns:
            True if saved successfully
        """
        try:
            self.config.update(new_config)
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(self.config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            logger.info(f"Config saved to {self.config_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
            return False

    def reload_models(self) -> None:
        """Clear model cache and reload configuration from disk."""
        self.models_cache.clear()
        self.config = self._load_config()
        logger.info("Ollama model configuration reloaded")

    def apply_profile(self, profile_name: str) -> bool:
        """Apply a predefined model profile (lightweight/balanced/high_accuracy).

        Args:
            profile_name: Profile name from model_profiles config

        Returns:
            True if profile was applied successfully
        """
        profiles = self.config.get("model_profiles", {})
        profile = profiles.get(profile_name)
        if not profile:
            logger.warning(f"Model profile not found: {profile_name}")
            return False

        # Update LLM models
        if "llm_primary" in profile:
            self.config.setdefault("llm", {}).setdefault("primary", {})["model"] = profile["llm_primary"]
        if "llm_korean" in profile:
            self.config.setdefault("llm", {}).setdefault("korean", {})["model"] = profile["llm_korean"]

        # Update VLM models
        if "vlm" in profile:
            self.config.setdefault("vlm", {}).setdefault("primary", {})["model"] = profile["vlm"]

        # Save and reload
        self.save_config(self.config)
        self.reload_models()

        logger.info(f"Applied model profile: {profile_name} ({profile.get('description', '')})")
        return True

    def get_available_profiles(self) -> Dict[str, Any]:
        """Get all available model profiles.

        Returns:
            Dictionary of profile names to their configurations
        """
        return self.config.get("model_profiles", {})


class DistributedOllamaManager:
    """Manages multiple Ollama servers for distributed analysis.

    Supports round-robin and least-loaded load balancing strategies
    across multiple GPU servers.
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize distributed Ollama manager.

        Args:
            config: Full ollama_models.yaml config dict
        """
        ollama_config = config.get("ollama", {})
        self.servers = ollama_config.get("servers", [])
        self.strategy = ollama_config.get("load_balancing", "round_robin")
        self._round_robin_idx = 0

        if not self.servers:
            # Fallback to single server
            host = ollama_config.get("host", "http://localhost:11434")
            self.servers = [{"host": host, "role": "primary", "models": []}]

        logger.info(f"DistributedOllamaManager initialized: "
                    f"{len(self.servers)} servers, strategy={self.strategy}")

    def get_server_for_model(self, model_name: str) -> str:
        """Find the best server hosting the requested model.

        Args:
            model_name: Name of the model to find a server for

        Returns:
            Server host URL
        """
        candidates = [s for s in self.servers
                      if model_name in s.get("models", [])]

        if not candidates:
            # No server explicitly lists this model, use primary
            primary = [s for s in self.servers if s.get("role") == "primary"]
            if primary:
                return primary[0]["host"]
            return self.servers[0]["host"] if self.servers else "http://localhost:11434"

        if self.strategy == "round_robin":
            server = candidates[self._round_robin_idx % len(candidates)]
            self._round_robin_idx += 1
            return server["host"]

        # Default: first candidate
        return candidates[0]["host"]

    def check_all_servers(self) -> list:
        """Check status of all configured servers.

        Returns:
            List of server status dicts
        """
        import requests
        statuses = []
        for server in self.servers:
            host = server.get("host", "")
            try:
                resp = requests.get(f"{host}/api/version", timeout=5)
                statuses.append({
                    "host": host,
                    "role": server.get("role", "unknown"),
                    "connected": resp.status_code == 200,
                    "version": resp.json().get("version", "unknown") if resp.status_code == 200 else None,
                })
            except Exception as e:
                statuses.append({
                    "host": host,
                    "role": server.get("role", "unknown"),
                    "connected": False,
                    "error": str(e),
                })
        return statuses


# Global singleton instance
_ollama_manager: Optional[OllamaModelManager] = None


def get_ollama_manager(config_path: str = "config/ollama_models.yaml") -> OllamaModelManager:
    """
    Get or create global Ollama Model Manager instance

    Args:
        config_path: Path to the Ollama models configuration file

    Returns:
        OllamaModelManager singleton instance
    """
    global _ollama_manager
    if _ollama_manager is None:
        _ollama_manager = OllamaModelManager(config_path)
    return _ollama_manager


def reset_ollama_manager() -> None:
    """Reset the global Ollama Model Manager singleton, forcing re-initialization."""
    global _ollama_manager
    _ollama_manager = None
    logger.info("Ollama manager singleton reset")
