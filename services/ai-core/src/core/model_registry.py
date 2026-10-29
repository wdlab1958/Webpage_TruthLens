"""
model_registry.py - Model Name Registry & Mapping

Ollama GGUF 모델명 ↔ HuggingFace 모델 ID 매핑
하이브리드 운영 시 엔진별 올바른 모델명 해석을 위한 레지스트리
"""

from typing import Dict, Optional
from loguru import logger


# Ollama model name → HuggingFace model ID mapping
MODEL_MAP: Dict[str, str] = {
    # LLM models
    "llama3.2:3b": "meta-llama/Llama-3.2-3B-Instruct",
    # M-04: "llama3.2:8b" removed — Meta ships Llama 3.2 in 1B/3B (text) and 11B/90B (vision) only.
    "llama3.3:70b": "meta-llama/Llama-3.3-70B-Instruct",
    "qwen2.5:7b": "Qwen/Qwen2.5-7B-Instruct",
    "qwen2.5:14b": "Qwen/Qwen2.5-14B-Instruct",
    "qwen2.5:32b": "Qwen/Qwen2.5-32B-Instruct",
    "deepseek-r1:8b": "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
    "deepseek-r1:14b": "deepseek-ai/DeepSeek-R1-Distill-Qwen-14B",
    "deepseek-r1:32b": "deepseek-ai/DeepSeek-R1-Distill-Qwen-32B",
    "mistral:7b": "mistralai/Mistral-7B-Instruct-v0.3",

    # VLM models
    "minicpm-v:8b": "openbmb/MiniCPM-V-2_6",           # Default VLM
    "llama3.2-vision:latest": "meta-llama/Llama-3.2-11B-Vision-Instruct",
    "llama3.2-vision:11b": "meta-llama/Llama-3.2-11B-Vision-Instruct",
    "llava:7b": "llava-hf/llava-1.5-7b-hf",
    "llava:13b": "llava-hf/llava-1.5-13b-hf",

    # Embedding models
    "nomic-embed-text": "nomic-ai/nomic-embed-text-v1.5",
}

# Reverse mapping: HuggingFace → Ollama
_REVERSE_MAP: Dict[str, str] = {v: k for k, v in MODEL_MAP.items()}


def resolve_model_name(model_name: str, engine: str = "ollama") -> str:
    """
    Resolve model name for the target inference engine.

    Args:
        model_name: Input model name (could be Ollama or HuggingFace format)
        engine: Target engine ("ollama" or "vllm")

    Returns:
        Resolved model name for the target engine
    """
    if engine == "vllm":
        # If it's an Ollama-style name, convert to HuggingFace
        if model_name in MODEL_MAP:
            resolved = MODEL_MAP[model_name]
            logger.debug(f"Model resolved: {model_name} → {resolved} (vLLM)")
            return resolved
        # Strip "ollama/" prefix if present (CrewAI format)
        if model_name.startswith("ollama/"):
            base = model_name[7:]  # Remove "ollama/" prefix
            if base in MODEL_MAP:
                resolved = MODEL_MAP[base]
                logger.debug(f"Model resolved: {model_name} → {resolved} (vLLM)")
                return resolved
        # Already a HuggingFace name or unknown — return as-is
        return model_name

    elif engine == "ollama":
        # If it's a HuggingFace name, convert to Ollama
        if model_name in _REVERSE_MAP:
            resolved = _REVERSE_MAP[model_name]
            logger.debug(f"Model resolved: {model_name} → {resolved} (Ollama)")
            return resolved
        return model_name

    return model_name


def get_vllm_model_id(ollama_name: str) -> Optional[str]:
    """Get HuggingFace model ID from Ollama model name."""
    return MODEL_MAP.get(ollama_name)


def get_ollama_name(hf_model_id: str) -> Optional[str]:
    """Get Ollama model name from HuggingFace model ID."""
    return _REVERSE_MAP.get(hf_model_id)


def list_supported_models() -> Dict[str, str]:
    """Return all supported model mappings."""
    return dict(MODEL_MAP)
