"""
inference_client.py - Unified Inference Abstraction Layer

하이브리드 추론 엔진 추상화: Ollama (개발) ↔ vLLM (프로덕션)
환경변수 INFERENCE_ENGINE 으로 전환, Factory 패턴 적용

주요 기능:
- BaseLLMProvider ABC: 통합 인터페이스
- OllamaProvider: 기존 Ollama 백엔드 (langchain_ollama, ollama SDK, REST API)
- VLLMProvider: vLLM OpenAI-compatible API (CUDA 최적화, PagedAttention)
- get_inference_provider(): Factory 함수
- get_chat_model(): LangChain ChatModel 반환 (LangGraph/CrewAI 호환)
"""

import os
import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from loguru import logger

from core.model_registry import resolve_model_name, MODEL_MAP

# ─── WDLAB-LLMOps tracking ─────────────────────────────────────────
try:
    import wdlab_llmops as wdlab

    wdlab_track = wdlab.track
except ImportError:
    wdlab = None

    def _noop_track(fn=None, **kw):
        return fn if fn else lambda f: f

    wdlab_track = _noop_track


# ─── 환경변수 기반 엔진 선택 ────────────────────────────────────────
INFERENCE_ENGINE = os.getenv("INFERENCE_ENGINE", "ollama").lower()
VLLM_BASE_URL = os.getenv("VLLM_BASE_URL", "http://localhost:8000")
OLLAMA_BASE_URL = os.getenv("OLLAMA_HOST", "http://localhost:11434")


class BaseLLMProvider(ABC):
    """추론 엔진 추상 베이스 클래스"""

    @abstractmethod
    def get_chat_model(self, model_name: str, temperature: float = 0.1,
                       max_tokens: int = 2048, **kwargs) -> Any:
        """LangChain-compatible ChatModel 반환"""
        ...

    @abstractmethod
    async def chat(self, model: str, messages: List[Dict[str, str]],
                   temperature: float = 0.1, max_tokens: int = 2048,
                   **kwargs) -> Dict[str, Any]:
        """직접 채팅 API 호출 (korean_reporter, xai_explainer용)"""
        ...

    @abstractmethod
    async def embeddings(self, model: str, text: str) -> List[float]:
        """텍스트 임베딩 생성 (RAG용)"""
        ...

    @abstractmethod
    async def check_health(self) -> Dict[str, Any]:
        """서버 상태 확인"""
        ...

    @abstractmethod
    async def list_models(self) -> List[Dict[str, Any]]:
        """사용 가능한 모델 목록"""
        ...

    @abstractmethod
    def get_openai_compatible_config(self, model_name: str) -> Dict[str, Any]:
        """AutoGen용 OpenAI-compatible config 반환"""
        ...

    @abstractmethod
    def get_crewai_model_string(self, model_name: str) -> str:
        """CrewAI LLM() 용 모델 문자열 반환"""
        ...

    @property
    @abstractmethod
    def engine_name(self) -> str:
        """엔진 이름 반환"""
        ...

    @property
    @abstractmethod
    def base_url(self) -> str:
        """베이스 URL 반환"""
        ...


class OllamaProvider(BaseLLMProvider):
    """Ollama 추론 엔진 프로바이더 (개발/로컬 환경)"""

    def __init__(self, base_url: str = None):
        self._base_url = base_url or OLLAMA_BASE_URL
        logger.info(f"OllamaProvider initialized: {self._base_url}")

    @property
    def engine_name(self) -> str:
        return "ollama"

    @property
    def base_url(self) -> str:
        return self._base_url

    def get_chat_model(self, model_name: str, temperature: float = 0.1,
                       max_tokens: int = 2048, **kwargs) -> Any:
        """ChatOllama 인스턴스 반환 (LangGraph 호환)"""
        from langchain_ollama import ChatOllama

        resolved = resolve_model_name(model_name, "ollama")
        # Phase 1-3 (H-01): deterministic decoding — temperature 0 + fixed seed by default.
        # Phase 1-5 (H-02): optional JSON-schema constrained output via Ollama `format`.
        import os as _os
        det = _os.getenv("TRUTHLENS_DETERMINISTIC_LLM", "1") not in ("0", "false", "False")
        params = dict(
            model=resolved,
            temperature=0.0 if det else temperature,
            num_ctx=kwargs.get("num_ctx", 4096),
            base_url=self._base_url,
            timeout=kwargs.get("timeout", 300),
        )
        if det:
            params["seed"] = int(kwargs.get("seed", _os.getenv("TRUTHLENS_LLM_SEED", "42")))
        if kwargs.get("format") is not None:
            params["format"] = kwargs["format"]
        return ChatOllama(**params)

    @wdlab_track
    async def chat(self, model: str, messages: List[Dict[str, str]],
                   temperature: float = 0.1, max_tokens: int = 2048,
                   **kwargs) -> Dict[str, Any]:
        """Ollama REST API 직접 호출"""
        import httpx

        resolved = resolve_model_name(model, "ollama")
        async with httpx.AsyncClient(timeout=300) as client:
            resp = await client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": resolved,
                    "messages": messages,
                    "options": {
                        "temperature": 0.0 if __import__("os").getenv("TRUTHLENS_DETERMINISTIC_LLM", "1") not in ("0", "false", "False") else temperature,
                        "seed": int(__import__("os").getenv("TRUTHLENS_LLM_SEED", "42")),
                        "num_predict": max_tokens,
                    },
                    "stream": False,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return {
                "message": {
                    "role": "assistant",
                    "content": data.get("message", {}).get("content", ""),
                },
                "model": resolved,
                "engine": "ollama",
            }

    async def embeddings(self, model: str, text: str) -> List[float]:
        """Ollama 임베딩 API"""
        import httpx

        resolved = resolve_model_name(model, "ollama")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self._base_url}/api/embeddings",
                json={"model": resolved, "prompt": text},
            )
            resp.raise_for_status()
            return resp.json()["embedding"]

    async def check_health(self) -> Dict[str, Any]:
        """Ollama 서버 상태 확인"""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self._base_url}/api/version")
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "connected": True,
                        "engine": "ollama",
                        "version": data.get("version", "unknown"),
                        "base_url": self._base_url,
                    }
                return {"connected": False, "engine": "ollama", "error": f"HTTP {resp.status_code}"}
        except Exception as e:
            return {"connected": False, "engine": "ollama", "error": str(e), "base_url": self._base_url}

    async def list_models(self) -> List[Dict[str, Any]]:
        """설치된 Ollama 모델 목록"""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                models = resp.json().get("models", [])
                return [
                    {
                        "name": m.get("name", ""),
                        "size": m.get("size", 0),
                        "modified": m.get("modified_at", "")[:19],
                        "family": m.get("details", {}).get("family", ""),
                        "parameter_size": m.get("details", {}).get("parameter_size", ""),
                        "quantization": m.get("details", {}).get("quantization_level", ""),
                    }
                    for m in models
                ]
        except Exception as e:
            logger.warning(f"Failed to list Ollama models: {e}")
            return []

    def get_openai_compatible_config(self, model_name: str) -> Dict[str, Any]:
        """AutoGen용 OpenAI-compatible config"""
        resolved = resolve_model_name(model_name, "ollama")
        return {
            "config_list": [{
                "model": resolved,
                "base_url": f"{self._base_url}/v1",
                "api_key": "ollama",
                "price": [0, 0],
            }],
            "temperature": 0.7,
        }

    def get_crewai_model_string(self, model_name: str) -> str:
        """CrewAI용 모델 문자열 (ollama/ prefix 필요)"""
        resolved = resolve_model_name(model_name, "ollama")
        if not resolved.startswith("ollama/"):
            return f"ollama/{resolved}"
        return resolved


class VLLMProvider(BaseLLMProvider):
    """vLLM 추론 엔진 프로바이더 (프로덕션/CUDA 환경)

    vLLM 핵심 기술:
    - PagedAttention: KV Cache 메모리 최적화 (GPU 메모리 낭비 80% 감소)
    - Continuous Batching: 동적 배치로 GPU 활용률 극대화
    - Tensor Parallelism: 다중 GPU 분산 추론
    - CUDA Graph: 커널 런치 오버헤드 제거
    """

    def __init__(self, base_url: str = None):
        self._base_url = base_url or VLLM_BASE_URL
        logger.info(f"VLLMProvider initialized: {self._base_url}")

    @property
    def engine_name(self) -> str:
        return "vllm"

    @property
    def base_url(self) -> str:
        return self._base_url

    def get_chat_model(self, model_name: str, temperature: float = 0.1,
                       max_tokens: int = 2048, **kwargs) -> Any:
        """ChatOpenAI 인스턴스 반환 (vLLM OpenAI-compatible API)"""
        from langchain_openai import ChatOpenAI

        resolved = resolve_model_name(model_name, "vllm")
        return ChatOpenAI(
            model=resolved,
            temperature=temperature,
            max_tokens=max_tokens,
            openai_api_key="EMPTY",
            openai_api_base=f"{self._base_url}/v1",
            timeout=kwargs.get("timeout", 300),
        )

    @wdlab_track
    async def chat(self, model: str, messages: List[Dict[str, str]],
                   temperature: float = 0.1, max_tokens: int = 2048,
                   **kwargs) -> Dict[str, Any]:
        """vLLM OpenAI-compatible chat API 호출"""
        import httpx

        resolved = resolve_model_name(model, "vllm")
        async with httpx.AsyncClient(timeout=300) as client:
            resp = await client.post(
                f"{self._base_url}/v1/chat/completions",
                json={
                    "model": resolved,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                headers={"Authorization": "Bearer EMPTY"},
            )
            resp.raise_for_status()
            data = resp.json()
            choice = data.get("choices", [{}])[0]
            return {
                "message": {
                    "role": "assistant",
                    "content": choice.get("message", {}).get("content", ""),
                },
                "model": resolved,
                "engine": "vllm",
                "usage": data.get("usage", {}),
            }

    async def embeddings(self, model: str, text: str) -> List[float]:
        """vLLM 임베딩 API (OpenAI-compatible)"""
        import httpx

        resolved = resolve_model_name(model, "vllm")
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self._base_url}/v1/embeddings",
                json={"model": resolved, "input": text},
                headers={"Authorization": "Bearer EMPTY"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data["data"][0]["embedding"]

    async def check_health(self) -> Dict[str, Any]:
        """vLLM 서버 상태 확인"""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{self._base_url}/health")
                if resp.status_code == 200:
                    # vLLM /v1/models 로 모델 목록도 확인
                    models_resp = await client.get(
                        f"{self._base_url}/v1/models",
                        headers={"Authorization": "Bearer EMPTY"},
                    )
                    loaded_models = []
                    if models_resp.status_code == 200:
                        loaded_models = [
                            m["id"] for m in models_resp.json().get("data", [])
                        ]
                    return {
                        "connected": True,
                        "engine": "vllm",
                        "base_url": self._base_url,
                        "loaded_models": loaded_models,
                    }
                return {"connected": False, "engine": "vllm", "error": f"HTTP {resp.status_code}"}
        except Exception as e:
            return {"connected": False, "engine": "vllm", "error": str(e), "base_url": self._base_url}

    async def list_models(self) -> List[Dict[str, Any]]:
        """vLLM에 로드된 모델 목록"""
        import httpx

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self._base_url}/v1/models",
                    headers={"Authorization": "Bearer EMPTY"},
                )
                resp.raise_for_status()
                models = resp.json().get("data", [])
                return [
                    {
                        "name": m.get("id", ""),
                        "size": 0,  # vLLM doesn't expose model size
                        "modified": m.get("created", ""),
                        "family": "",
                        "parameter_size": "",
                        "quantization": "fp16",  # vLLM uses full precision by default
                    }
                    for m in models
                ]
        except Exception as e:
            logger.warning(f"Failed to list vLLM models: {e}")
            return []

    def get_openai_compatible_config(self, model_name: str) -> Dict[str, Any]:
        """AutoGen용 OpenAI-compatible config (vLLM은 네이티브 지원)"""
        resolved = resolve_model_name(model_name, "vllm")
        return {
            "config_list": [{
                "model": resolved,
                "base_url": f"{self._base_url}/v1",
                "api_key": "EMPTY",
                "price": [0, 0],
            }],
            "temperature": 0.7,
        }

    def get_crewai_model_string(self, model_name: str) -> str:
        """CrewAI용 모델 문자열 (vLLM은 openai/ prefix)"""
        resolved = resolve_model_name(model_name, "vllm")
        return f"openai/{resolved}"


# ─── Factory 함수 ────────────────────────────────────────────────────

_provider_instance: Optional[BaseLLMProvider] = None


def get_inference_provider(engine: str = None) -> BaseLLMProvider:
    """
    추론 엔진 프로바이더 싱글톤 팩토리.

    Args:
        engine: "ollama" or "vllm" (None이면 INFERENCE_ENGINE 환경변수 사용)

    Returns:
        BaseLLMProvider 구현체
    """
    global _provider_instance

    # Re-read env var at call time (not import time) for dynamic switching
    target_engine = (engine or os.getenv("INFERENCE_ENGINE", "ollama")).lower()

    # 이미 올바른 엔진의 인스턴스가 있으면 재사용
    if _provider_instance and _provider_instance.engine_name == target_engine:
        return _provider_instance

    if target_engine == "vllm":
        _provider_instance = VLLMProvider()
    else:
        _provider_instance = OllamaProvider()

    logger.info(f"Inference provider initialized: {target_engine}")
    return _provider_instance


def switch_inference_engine(engine: str, base_url: str = None) -> BaseLLMProvider:
    """
    런타임 엔진 전환 (대시보드 UI에서 호출).

    환경변수를 업데이트하고 프로바이더 싱글톤을 교체한다.
    서버 재시작 없이 즉시 전환 가능.

    Args:
        engine: "ollama" or "vllm"
        base_url: 커스텀 베이스 URL (None이면 기본값 사용)

    Returns:
        새로 생성된 BaseLLMProvider 구현체
    """
    global _provider_instance

    target = engine.lower()
    if target not in ("ollama", "vllm"):
        raise ValueError(f"Unsupported engine: {engine}. Use 'ollama' or 'vllm'.")

    # 환경변수 업데이트 (현재 프로세스 + 이후 호출에 반영)
    os.environ["INFERENCE_ENGINE"] = target

    if target == "vllm":
        if base_url:
            os.environ["VLLM_BASE_URL"] = base_url
        _provider_instance = VLLMProvider(base_url=base_url)
    else:
        if base_url:
            os.environ["OLLAMA_HOST"] = base_url
        _provider_instance = OllamaProvider(base_url=base_url)

    logger.info(f"Inference engine switched: {target} (base_url={_provider_instance.base_url})")
    return _provider_instance


def reset_inference_provider() -> None:
    """프로바이더 싱글톤 리셋 (테스트/재초기화용)"""
    global _provider_instance
    _provider_instance = None
    logger.info("Inference provider singleton reset")


def get_current_engine() -> str:
    """현재 활성 추론 엔진명 반환"""
    if _provider_instance:
        return _provider_instance.engine_name
    return os.getenv("INFERENCE_ENGINE", "ollama").lower()
