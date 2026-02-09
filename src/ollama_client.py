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
        self.config_path = Path(config_path)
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
                    'model': 'llama3.3:70b-instruct-q4_K_M',
                    'context_length': 8192,
                    'temperature': 0.1
                },
                'korean': {
                    'model': 'qwen2.5:72b-instruct-q4_K_M',
                    'context_length': 8192,
                    'temperature': 0.2
                },
                'fast': {
                    'model': 'llama3.2:3b-instruct-q8_0',
                    'context_length': 4096,
                    'temperature': 0.0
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
            model=llm_config.get('model', 'qwen2.5:72b-instruct-q4_K_M'),
            temperature=llm_config.get('temperature', 0.2),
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
            model=llm_config.get('model', 'llama3.3:70b-instruct-q4_K_M'),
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
            model=llm_config.get('model', 'llama3.2:3b-instruct-q8_0'),
            temperature=llm_config.get('temperature', 0.0),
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
