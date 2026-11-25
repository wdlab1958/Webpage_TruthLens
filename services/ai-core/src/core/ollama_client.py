"""
ollama_client.py - Inference Model Manager (Hybrid Ollama/vLLM)

Manages LLM and VLM models for the TruthLens DeepFake Detection System.
Supports hybrid operation: Ollama (dev) ↔ vLLM (production) via INFERENCE_ENGINE env var.

하이브리드 추론 엔진 지원:
- INFERENCE_ENGINE=ollama → 기존 Ollama 백엔드 (개발/로컬)
- INFERENCE_ENGINE=vllm → vLLM OpenAI-compatible API (CUDA 프로덕션)
"""

import os
from pathlib import Path
from typing import Dict, Any, Optional
import yaml
from loguru import logger

from core.inference_client import get_inference_provider, get_current_engine


class OllamaModelManager:
    """통합 모델 관리자 — LLM/VLM 모델 관리 (Ollama/vLLM 하이브리드)

    기존 인터페이스를 유지하면서 내부적으로 inference_client 추상화 레이어를 사용.
    INFERENCE_ENGINE 환경변수에 따라 자동으로 Ollama 또는 vLLM 백엔드 선택.
    """

    def __init__(self, config_path: str = "config/ollama_models.yaml"):
        config_p = Path(os.getenv("TRUTHLENS_MODELS_CONFIG") or config_path)
        if not config_p.is_absolute() and not config_p.exists():
            # 2026-11-26: resolve independent of the working directory (src/, then the ai-core dir).
            # Started from another directory the manager used to fall back silently to built-in defaults.
            src_dir = Path(__file__).resolve().parent.parent
            for base in (src_dir, src_dir.parent):
                if (base / config_path).exists():
                    config_p = base / config_path
                    break
        self.config_path = config_p
        self.config = self._load_config()
        self.models_cache: Dict[str, Any] = {}
        # F1 (formal/result-cache-model-swap): fencing token bumped on every reload_models();
        # detect() compares it before/after the pipeline so a swap mid-run cannot be cached
        # under the pre-swap model_versions label.
        self.reload_generation: int = 0

        # Initialize inference provider
        self._provider = get_inference_provider()

        engine = get_current_engine()
        logger.info(f"InferenceModelManager initialized: engine={engine}, config={config_path}")

    def _load_config(self) -> Dict[str, Any]:
        """Load models configuration from YAML"""
        if not self.config_path.exists():
            logger.warning(f"Config file not found: {self.config_path}, using defaults")
            return self._get_default_config()

        with open(self.config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        logger.info(f"Loaded model config: {list(config.keys())}")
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
                    'model': 'minicpm-v:8b',
                    'context_length': 4096
                },
                'high_precision': {
                    'model': 'minicpm-v:8b',
                    'context_length': 8192
                },
                'fast': {
                    'model': 'minicpm-v:8b',
                    'context_length': 2048
                }
            },
            'ollama': {
                'host': 'http://localhost:11434',
                'timeout': 300,
                'retry_count': 3
            }
        }

    def _create_chat_model(self, model_name: str, temperature: float = 0.1,
                           num_ctx: int = 4096, timeout: int = 300) -> Any:
        """Create a chat model using the active inference provider."""
        return self._provider.get_chat_model(
            model_name=model_name,
            temperature=temperature,
            num_ctx=num_ctx,
            timeout=timeout,
        )

    def get_korean_llm(self) -> Any:
        """Get Korean language LLM (Qwen2.5)"""
        cache_key = 'korean_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('korean', {})
        model = self._create_chat_model(
            model_name=llm_config.get('model', 'qwen2.5:7b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 8192),
            timeout=self.config.get('ollama', {}).get('timeout', 300),
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Korean LLM: {llm_config.get('model')} [{get_current_engine()}]")
        return model

    def get_primary_llm(self) -> Any:
        """Get primary LLM"""
        cache_key = 'primary_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('primary', {})
        model = self._create_chat_model(
            model_name=llm_config.get('model', 'llama3.2:3b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 8192),
            timeout=self.config.get('ollama', {}).get('timeout', 300),
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Primary LLM: {llm_config.get('model')} [{get_current_engine()}]")
        return model

    def get_fast_llm(self) -> Any:
        """Get fast LLM for quick inference"""
        cache_key = 'fast_llm'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        llm_config = self.config.get('llm', {}).get('fast', {})
        model = self._create_chat_model(
            model_name=llm_config.get('model', 'llama3.2:3b'),
            temperature=llm_config.get('temperature', 0.1),
            num_ctx=llm_config.get('context_length', 4096),
            timeout=self.config.get('ollama', {}).get('timeout', 300),
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created Fast LLM: {llm_config.get('model')} [{get_current_engine()}]")
        return model

    def get_vlm(self, model_type: str = "primary") -> Any:
        """Get Vision-Language Model (VLM)"""
        cache_key = f'vlm_{model_type}'
        if cache_key in self.models_cache:
            return self.models_cache[cache_key]

        vlm_config = self.config.get('vlm', {}).get(model_type, {})
        # Phase 1-5: constrain VLM output to the forensic JSON schema (Ollama `format`)
        try:
            from detectors.visual.vlm_schema import VLM_FRAME_SCHEMA as _vlm_schema
        except Exception:
            _vlm_schema = None
        model = self._provider.get_chat_model(
            vlm_config.get('model', 'gemma3:4b'),
            temperature=vlm_config.get('temperature', 0.0),
            num_ctx=vlm_config.get('context_length', 4096),
            timeout=self.config.get('ollama', {}).get('timeout', 300),
            format=_vlm_schema,
        )

        self.models_cache[cache_key] = model
        logger.info(f"Created VLM ({model_type}): {vlm_config.get('model')} [{get_current_engine()}]")
        return model

    def check_model_availability(self, model_name: str) -> bool:
        """Check if a specific model is available on the active engine"""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Can't run async in running loop; use sync fallback
                return self._check_model_sync(model_name)
            models = loop.run_until_complete(self._provider.list_models())
            return any(m.get("name") == model_name for m in models)
        except Exception as e:
            logger.warning(f"Failed to check model availability: {e}")
            return False

    def _check_model_sync(self, model_name: str) -> bool:
        """Sync fallback for model availability check"""
        try:
            import requests
            host = self.config.get('ollama', {}).get('host', 'http://localhost:11434')
            response = requests.get(f"{host}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get('models', [])
                return any(m.get('name', '') == model_name for m in models)
            return False
        except Exception:
            return False

    def get_model_info(self) -> Dict[str, Any]:
        """Get information about configured models"""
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
            'inference_engine': get_current_engine(),
            'ollama_host': self.config.get('ollama', {}).get('host'),
        }

    def check_server_status(self) -> Dict[str, Any]:
        """Check inference server connection status."""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                return self._check_server_sync()
            return loop.run_until_complete(self._provider.check_health())
        except Exception as e:
            return {"connected": False, "error": str(e), "engine": get_current_engine()}

    def _check_server_sync(self) -> Dict[str, Any]:
        """Sync fallback for server status check"""
        try:
            import requests
            host = self.config.get('ollama', {}).get('host', 'http://localhost:11434')
            response = requests.get(f"{host}/api/version", timeout=5)
            if response.status_code == 200:
                data = response.json()
                return {
                    "connected": True,
                    "version": data.get("version", "unknown"),
                    "host": host,
                    "engine": get_current_engine(),
                }
            return {"connected": False, "error": f"HTTP {response.status_code}", "host": host}
        except Exception as e:
            return {"connected": False, "error": str(e)}

    def list_installed_models(self) -> list:
        """List all installed models on the active engine."""
        try:
            import asyncio
            loop = asyncio.get_event_loop()
            if loop.is_running():
                return self._list_models_sync()
            return loop.run_until_complete(self._provider.list_models())
        except Exception as e:
            logger.warning(f"Failed to list models: {e}")
            return []

    def _list_models_sync(self) -> list:
        """Sync fallback for listing models"""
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
        """Save updated configuration to YAML file."""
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
        self.reload_generation += 1
        # Refresh provider reference
        self._provider = get_inference_provider()
        logger.info(f"Model configuration reloaded [{get_current_engine()}]")

    def apply_profile(self, profile_name: str) -> bool:
        """Apply a predefined model profile (lightweight/balanced/high_accuracy)."""
        profiles = self.config.get("model_profiles", {})
        profile = profiles.get(profile_name)
        if not profile:
            logger.warning(f"Model profile not found: {profile_name}")
            return False

        if "llm_primary" in profile:
            self.config.setdefault("llm", {}).setdefault("primary", {})["model"] = profile["llm_primary"]
        if "llm_korean" in profile:
            self.config.setdefault("llm", {}).setdefault("korean", {})["model"] = profile["llm_korean"]
        if "vlm" in profile:
            self.config.setdefault("vlm", {}).setdefault("primary", {})["model"] = profile["vlm"]

        self.save_config(self.config)
        self.reload_models()

        logger.info(f"Applied model profile: {profile_name} ({profile.get('description', '')})")
        return True

    def get_available_profiles(self) -> Dict[str, Any]:
        """Get all available model profiles."""
        return self.config.get("model_profiles", {})

    @property
    def inference_provider(self):
        """Direct access to the underlying inference provider."""
        return self._provider


class DistributedOllamaManager:
    """Manages multiple Ollama servers for distributed analysis.

    Supports round-robin and least-loaded load balancing strategies
    across multiple GPU servers.
    """

    def __init__(self, config: Dict[str, Any]):
        ollama_config = config.get("ollama", {})
        self.servers = ollama_config.get("servers", [])
        self.strategy = ollama_config.get("load_balancing", "round_robin")
        self._round_robin_idx = 0

        if not self.servers:
            host = ollama_config.get("host", "http://localhost:11434")
            self.servers = [{"host": host, "role": "primary", "models": []}]

        logger.info(f"DistributedOllamaManager initialized: "
                    f"{len(self.servers)} servers, strategy={self.strategy}")

    def get_server_for_model(self, model_name: str) -> str:
        """Find the best server hosting the requested model."""
        candidates = [s for s in self.servers
                      if model_name in s.get("models", [])]

        if not candidates:
            primary = [s for s in self.servers if s.get("role") == "primary"]
            if primary:
                return primary[0]["host"]
            return self.servers[0]["host"] if self.servers else "http://localhost:11434"

        if self.strategy == "round_robin":
            server = candidates[self._round_robin_idx % len(candidates)]
            self._round_robin_idx += 1
            return server["host"]

        return candidates[0]["host"]

    def check_all_servers(self) -> list:
        """Check status of all configured servers."""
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
    Get or create global Inference Model Manager instance.

    Backward-compatible: still named get_ollama_manager() but now supports
    both Ollama and vLLM backends via INFERENCE_ENGINE env var.
    """
    global _ollama_manager
    if _ollama_manager is None:
        _ollama_manager = OllamaModelManager(config_path)
    return _ollama_manager


def reset_ollama_manager() -> None:
    """Reset the global Model Manager singleton, forcing re-initialization."""
    global _ollama_manager
    _ollama_manager = None
    logger.info("Model manager singleton reset")
