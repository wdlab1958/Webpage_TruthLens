# TruthLens Platform — vLLM Migration Implementation Report

## Ollama → vLLM 전환 구현 보고서

---

<div align="center">

| 항목 | 내용 |
|------|------|
| **문서명** | TruthLens Ollama → vLLM 전환 구현 보고서 |
| **버전** | v1.0 |
| **작성일** | 2026년 3월 16일 |
| **작성자** | Brian Lee — WDLAB@2023-2026 WDLAB@2023-2026 Working Group |
| **참조 문서** | `ollama_vs_vllm_비교분석.docx` (WDLAB@2023-2026 AI Working Group, 2026.03.16) |
| **적용 대상** | TruthLens DeepFake Detection Platform v2.11.0 |

</div>

---

## 목차

1. [전환 배경 및 목적](#1-전환-배경-및-목적)
2. [현행 Ollama 통합 분석 (As-Is)](#2-현행-ollama-통합-분석-as-is)
3. [vLLM 아키텍처 및 이점 분석](#3-vllm-아키텍처-및-이점-분석)
4. [전환 영향도 분석 (Impact Assessment)](#4-전환-영향도-분석)
5. [Phase 1 — 추상화 레이어 설계 및 구축](#5-phase-1--추상화-레이어-설계-및-구축)
6. [Phase 2 — vLLM 서버 구축 및 모델 마이그레이션](#6-phase-2--vllm-서버-구축-및-모델-마이그레이션)
7. [Phase 3 — 백엔드 코어 전환](#7-phase-3--백엔드-코어-전환)
8. [Phase 4 — 에이전트 프레임워크 전환](#8-phase-4--에이전트-프레임워크-전환)
9. [Phase 5 — 프론트엔드 및 API 전환](#9-phase-5--프론트엔드-및-api-전환)
10. [Phase 6 — 인프라 및 Docker 전환](#10-phase-6--인프라-및-docker-전환)
11. [Phase 7 — 통합 테스트 및 벤치마크](#11-phase-7--통합-테스트-및-벤치마크)
12. [Phase 8 — 프로덕션 배포 및 안정화](#12-phase-8--프로덕션-배포-및-안정화)
13. [하이브리드 운영 전략 (Ollama + vLLM)](#13-하이브리드-운영-전략)
14. [리스크 관리 및 롤백 계획](#14-리스크-관리-및-롤백-계획)
15. [일정 및 마일스톤](#15-일정-및-마일스톤)
16. [부록](#16-부록)

---

## 1. 전환 배경 및 목적

### 1.1 전환 동기

`ollama_vs_vllm_비교분석.docx` 보고서의 분석 결과에 따르면, TruthLens 플랫폼의 **상용 런칭(Commercial Launching)** 단계에서 프로덕션급 추론 성능이 필수적이다. 현행 Ollama 기반 아키텍처는 개발 및 PoC 단계에서 우수하나, 다음과 같은 프로덕션 한계를 보인다:

| 제한 사항 | Ollama (현행) | vLLM (목표) |
|----------|-------------|-----------|
| 토큰 생성 속도 | 50~200 tok/s | 500~2,000+ tok/s |
| 동시 사용자 | 1~5명 | 수백~수천 명 |
| GPU 활용률 | 60~80% | 90~98% |
| 첫 토큰 지연 (TTFT) | 500ms~2s | 50~200ms |
| 메모리 효율 | 기본 수준 | PagedAttention 최적화 |
| 배칭 전략 | 요청별 개별 처리 | Continuous Batching |
| 멀티 GPU | 제한적 | Tensor Parallel 완전 지원 |
| LoRA 어댑터 | 미지원 | 실시간 서빙 지원 |
| 모니터링 | 기본 로깅 | Prometheus, OpenTelemetry |

### 1.2 전환 목적

1. **처리량 10배 향상**: 동시 분석 요청 5건 → 50건+ 처리
2. **응답 지연 75% 감소**: TTFT 500ms → 125ms, 전체 분석 시간 60초 → 30초
3. **GPU 메모리 효율 극대화**: PagedAttention으로 동일 GPU에서 3~4배 더 많은 동시 요청
4. **LoRA 파인튜닝 모델 서빙**: 도메인 특화 딥페이크 탐지 모델 실시간 교체
5. **엔터프라이즈 모니터링**: Prometheus/Grafana 기반 추론 성능 실시간 관측
6. **수평 확장(Scale-Out)**: Tensor Parallelism으로 멀티 GPU 완전 활용

### 1.3 전환 원칙

| 원칙 | 설명 |
|------|------|
| **무중단 전환** | 서비스 중단 없이 단계적 마이그레이션 |
| **하위 호환성** | Ollama 개발 환경 유지 (하이브리드 운영) |
| **OpenAI 호환** | 두 엔진 모두 OpenAI API 호환 → 추상화 레이어로 통합 |
| **롤백 가능** | 각 Phase 완료 후 즉시 Ollama 복귀 가능 |
| **테스트 우선** | 기존 67/67 테스트 100% PASS 유지 필수 |

---

## 2. 현행 Ollama 통합 분석 (As-Is)

### 2.1 Ollama 통합 전체 지도

TruthLens v2.11.0에서 Ollama와 연동되는 **17개 통합 지점**을 식별하였다.

```
┌─────────────────────────────────────────────────────────────────┐
│                  TruthLens ↔ Ollama 통합 지도                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  [React Dashboard]                                              │
│     └── LLMSettingsPage.tsx ─── REST ──→ FastAPI Server         │
│                                              │                   │
│  [FastAPI Server (server.py)]                │                   │
│     ├── /ai/ollama/config (GET/PUT)         │                   │
│     ├── /ai/ollama/status (GET)             │                   │
│     ├── /ai/ollama/models (GET)     ────────┤                   │
│     ├── /ai/ollama/pull (POST)              │                   │
│     └── /ai/ollama/models/{name} (DELETE)   │                   │
│                                              │                   │
│  [Core Engine]                               │                   │
│     ├── OllamaModelManager ────── ChatOllama ──→ :11434         │
│     ├── DistributedOllamaManager ──────────────→ :11434 ×N     │
│     └── RAGCaseSearch ──── REST /api/embeddings ─→ :11434      │
│                                              │                   │
│  [Detection Modules]                         │                   │
│     ├── VLMAnalyzer ──── ChatOllama (vision) ──→ :11434        │
│     └── XAI Explainer ── ChatOllama (text) ───→ :11434         │
│                                              │                   │
│  [Agent Frameworks]                          │                   │
│     ├── LangGraph ──── ChatOllama ────────────→ :11434         │
│     ├── CrewAI ──── LLM(ollama/model) ────────→ :11434         │
│     └── AutoGen ──── OpenAI /v1 ──────────────→ :11434/v1     │
│                                              │                   │
│  [Reporters]                                 │                   │
│     └── KoreanReporter ── ollama.AsyncClient ──→ :11434        │
│                                              │                   │
│  [Infrastructure]                            │                   │
│     ├── docker-compose.yml → ollama service                     │
│     ├── .env → OLLAMA_HOST=http://ollama:11434                  │
│     ├── ollama_models.yaml → 모델/서버 설정                      │
│     └── agents_config.yaml → 에이전트 모델 설정                   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 통합 패턴 분류

TruthLens에서 Ollama를 사용하는 4가지 통합 패턴:

#### 패턴 A: LangChain ChatOllama (가장 다수)

```python
from langchain_ollama import ChatOllama

model = ChatOllama(
    model="llama3.2:3b",
    base_url="http://localhost:11434",
    temperature=0.1,
    num_ctx=8192,
    timeout=300
)
response = model.invoke(prompt)
```

**사용처:** OllamaModelManager, LangGraph, VLMAnalyzer, XAI Explainer

#### 패턴 B: OpenAI 호환 엔드포인트

```python
# AutoGen 설정
config_list = [{
    "model": "llama3.2:3b",
    "base_url": "http://localhost:11434/v1",  # OpenAI /v1
    "api_key": "ollama",
}]
```

**사용처:** AutoGen Debate System

#### 패턴 C: Ollama 네이티브 REST API

```python
# 모델 관리 및 임베딩
requests.get("http://localhost:11434/api/tags")        # 모델 목록
requests.get("http://localhost:11434/api/version")     # 헬스체크
requests.post("http://localhost:11434/api/pull", ...)  # 모델 다운로드
requests.post("http://localhost:11434/api/embeddings", ...)  # 임베딩
requests.delete("http://localhost:11434/api/delete", ...)    # 모델 삭제
```

**사용처:** FastAPI 서버 관리 엔드포인트, RAGCaseSearch

#### 패턴 D: Ollama Python SDK

```python
from ollama import AsyncClient

client = AsyncClient()
response = await client.generate(
    model="qwen2.5:7b",
    prompt=prompt,
    stream=False
)
```

**사용처:** KoreanReporter (한국어 보고서 생성)

### 2.3 파일별 변경 영향도 매트릭스

| 파일 | 패턴 | 변경 규모 | 난이도 | 우선순위 |
|------|------|----------|--------|---------|
| `core/ollama_client.py` | A | **대** (468줄, 핵심 관리자) | 높음 | P0 |
| `agents/langgraph_orchestrator.py` | A | 중 (import 변경) | 중간 | P1 |
| `agents/crewai_verdict.py` | B | 중 (LLM 초기화) | 중간 | P1 |
| `agents/autogen_debate.py` | B | 소 (base_url 변경만) | 낮음 | P2 |
| `detectors/visual/vlm_analyzer.py` | A | 중 (VLM 호출) | 높음 | P0 |
| `reporters/korean_reporter.py` | D | 중 (SDK 전환) | 중간 | P2 |
| `reporters/xai_explainer.py` | A | 소 (매니저 사용) | 낮음 | P2 |
| `core/rag_case_search.py` | C | 중 (임베딩 API) | 중간 | P1 |
| `api/server.py` | C | **대** (6개 엔드포인트) | 높음 | P1 |
| `api/ui_gradio.py` | A,C | 중 (설정 UI) | 중간 | P2 |
| `dashboard/LLMSettingsPage.tsx` | — | 중 (UI 텍스트/API) | 중간 | P3 |
| `config/ollama_models.yaml` | — | 소 (설정 변경) | 낮음 | P1 |
| `config/agents_config.yaml` | — | 소 (모델명 변경) | 낮음 | P1 |
| `infra/docker-compose.yml` | — | 중 (서비스 교체) | 중간 | P1 |
| `infra/.env.example` | — | 소 (환경변수) | 낮음 | P1 |
| `requirements.txt` | — | 소 (패키지 교체) | 낮음 | P0 |

### 2.4 사용 모델 인벤토리

| 모델 | 용도 | Ollama 형식 | vLLM 대응 (HuggingFace) | 비고 |
|------|------|------------|----------------------|------|
| `llama3.2:3b` | XAI 설명, 토론 | GGUF | `meta-llama/Llama-3.2-3B-Instruct` | 핵심 LLM |
| `deepseek-r1:8b` | CrewAI 추론 | GGUF | `deepseek-ai/DeepSeek-R1-Distill-Llama-8B` | 추론 특화 |
| `llama3.2-vision:latest` | 시각 분석 (VLM) | GGUF | `meta-llama/Llama-3.2-11B-Vision-Instruct` | ⚠ VLM 지원 확인 필요 |
| `qwen2.5:7b` | 한국어 보고서 | GGUF | `Qwen/Qwen2.5-7B-Instruct` | 한국어 특화 |
| `nomic-embed-text` | RAG 임베딩 | GGUF | `nomic-ai/nomic-embed-text-v1.5` | 임베딩 전용 |

---

## 3. vLLM 아키텍처 및 이점 분석

### 3.1 vLLM 핵심 기술

```
┌──────────────────────────────────────────────────────────────┐
│                       vLLM Architecture                       │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────────────────────────────────────────────┐     │
│  │              API Layer (OpenAI Compatible)            │     │
│  │  /v1/chat/completions  /v1/completions  /v1/embeddings│     │
│  └──────────────────────┬──────────────────────────────┘     │
│                          │                                    │
│  ┌──────────────────────┴──────────────────────────────┐     │
│  │           Scheduler (Priority-based)                  │     │
│  │     Continuous Batching — GPU 유휴 시간 최소화         │     │
│  └──────────────────────┬──────────────────────────────┘     │
│                          │                                    │
│  ┌──────────────────────┴──────────────────────────────┐     │
│  │              PagedAttention Engine                     │     │
│  │                                                       │     │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐   │     │
│  │  │ Block 0 │ │ Block 1 │ │ Block 2 │ │ Block N │   │     │
│  │  │ KV Cache│ │ KV Cache│ │ KV Cache│ │ KV Cache│   │     │
│  │  └─────────┘ └─────────┘ └─────────┘ └─────────┘   │     │
│  │                                                       │     │
│  │  OS 가상 메모리 개념 → KV Cache 동적 할당/해제         │     │
│  │  → 메모리 낭비 최대 80% 감소                           │     │
│  │  → 동일 GPU에서 동시 요청 3~4배 증가                   │     │
│  └──────────────────────────────────────────────────────┘     │
│                          │                                    │
│  ┌──────────────────────┴──────────────────────────────┐     │
│  │              Execution Engine                         │     │
│  │  ┌──────────┐  ┌──────────────┐  ┌───────────────┐  │     │
│  │  │FlashAttn │  │Tensor Parallel│  │Pipeline Parallel│  │     │
│  │  │  v2      │  │(Multi-GPU)    │  │(Multi-Node)    │  │     │
│  │  └──────────┘  └──────────────┘  └───────────────┘  │     │
│  └──────────────────────────────────────────────────────┘     │
│                                                               │
│  ┌──────────────────────────────────────────────────────┐     │
│  │  Model Backend: HuggingFace Hub (GPTQ/AWQ/FP8/BF16)  │     │
│  │  Monitoring: Prometheus + OpenTelemetry                │     │
│  │  LoRA: Runtime Adapter Switching                      │     │
│  └──────────────────────────────────────────────────────┘     │
│                                                               │
└──────────────────────────────────────────────────────────────┘
```

### 3.2 TruthLens에서의 기대 효과

| 지표 | Ollama (현행) | vLLM (목표) | 개선율 |
|------|-------------|-----------|-------|
| **분석 1건 처리 시간** | 60~120초 | 25~50초 | **58% 단축** |
| **XAI 설명 생성** | 2~5초 | 0.5~1.5초 | **70% 단축** |
| **AutoGen 토론** | ~19초 | ~6초 | **68% 단축** |
| **CrewAI 합의** | ~25초 | ~8초 | **68% 단축** |
| **동시 분석 수** | 4~5건 | 20~50건 | **10배 증가** |
| **GPU 메모리 효율** | 60~80% | 90~98% | **25% 개선** |
| **일일 처리량** | ~500건 | ~5,000건 | **10배 증가** |

---

## 4. 전환 영향도 분석

### 4.1 전환 범위 요약

```
변경 파일 총 16개:

[P0 — 핵심 변경] (즉시)
  ├── core/ollama_client.py          → inference_client.py (신규)
  ├── detectors/visual/vlm_analyzer.py
  └── requirements.txt

[P1 — 주요 변경] (Phase 2~3)
  ├── agents/langgraph_orchestrator.py
  ├── agents/crewai_verdict.py
  ├── core/rag_case_search.py
  ├── api/server.py (6개 엔드포인트)
  ├── config/ollama_models.yaml      → inference_models.yaml
  ├── config/agents_config.yaml
  ├── infra/docker-compose.yml
  └── infra/.env.example

[P2 — 부수 변경] (Phase 4~5)
  ├── agents/autogen_debate.py
  ├── reporters/korean_reporter.py
  ├── reporters/xai_explainer.py
  └── api/ui_gradio.py

[P3 — 프론트엔드] (Phase 5)
  └── dashboard/src/pages/LLMSettingsPage.tsx
```

### 4.2 호환성 매핑

두 엔진 모두 OpenAI 호환 API를 제공하므로, 핵심 전환은 **엔드포인트 URL과 모델명** 변경이다.

| Ollama 엔드포인트 | vLLM 엔드포인트 | 호환성 |
|-----------------|--------------|--------|
| `POST /api/generate` | `POST /v1/completions` | ⚠ 포맷 변환 필요 |
| `POST /api/chat` | `POST /v1/chat/completions` | ✅ OpenAI 호환 |
| `POST /api/embeddings` | `POST /v1/embeddings` | ✅ OpenAI 호환 |
| `GET /api/tags` | `GET /v1/models` | ⚠ 응답 구조 다름 |
| `GET /api/version` | `GET /health` | ⚠ 응답 구조 다름 |
| `POST /api/pull` | ❌ 없음 (HuggingFace 직접) | ❌ 별도 구현 |
| `DELETE /api/delete` | ❌ 없음 | ❌ 별도 구현 |

### 4.3 전환 불가 항목 및 대안

| 항목 | Ollama 기능 | vLLM 대안 | 조치 |
|------|-----------|----------|------|
| 모델 Pull | `ollama pull model` | `huggingface-cli download` | 스크립트 작성 |
| 모델 Delete | `ollama rm model` | 디스크 직접 삭제 | API 래퍼 작성 |
| GGUF 형식 모델 | GGUF 네이티브 | HF 형식 필요 (GPTQ/AWQ/BF16) | 모델 재다운로드 |
| Apple Silicon | Metal 가속 | ❌ 미지원 | 개발 환경은 Ollama 유지 |
| CPU 전용 실행 | 지원 | ❌ NVIDIA GPU 필수 | GPU 서버 확보 필요 |

---

## 5. Phase 1 — 추상화 레이어 설계 및 구축

### 5.1 목표

Ollama와 vLLM을 **환경 변수 하나로 전환**할 수 있는 추상화 레이어를 설계한다. 이를 통해 개발 환경에서는 Ollama, 프로덕션에서는 vLLM을 원활히 사용할 수 있다.

### 5.2 설계: InferenceClient 추상화

```python
# services/ai-core/src/core/inference_client.py (신규 생성)

"""
통합 추론 클라이언트 — Ollama / vLLM 엔진 추상화 레이어

환경 변수 INFERENCE_ENGINE 으로 백엔드 선택:
  - "ollama"  → ChatOllama (langchain_ollama)
  - "vllm"    → ChatOpenAI (langchain_openai, vLLM OpenAI 호환)
"""

import os
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List

# === 추상 인터페이스 ===

class BaseLLMProvider(ABC):
    """LLM/VLM 추론 엔진 추상 인터페이스"""

    @abstractmethod
    def get_chat_model(self, model: str, **kwargs) -> Any:
        """LangChain ChatModel 인스턴스 반환"""
        ...

    @abstractmethod
    def get_embedding_model(self, model: str) -> Any:
        """임베딩 모델 반환"""
        ...

    @abstractmethod
    async def generate(self, model: str, prompt: str, **kwargs) -> str:
        """직접 텍스트 생성 (SDK 대체)"""
        ...

    @abstractmethod
    async def check_health(self) -> Dict[str, Any]:
        """서버 상태 확인"""
        ...

    @abstractmethod
    async def list_models(self) -> List[Dict]:
        """사용 가능한 모델 목록"""
        ...


# === Ollama Provider ===

class OllamaProvider(BaseLLMProvider):
    """Ollama 백엔드 (개발/오프라인 환경)"""

    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url

    def get_chat_model(self, model: str, **kwargs):
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=model,
            base_url=self.base_url,
            temperature=kwargs.get("temperature", 0.1),
            num_ctx=kwargs.get("num_ctx", 8192),
            timeout=kwargs.get("timeout", 300),
        )

    def get_embedding_model(self, model: str):
        from langchain_ollama import OllamaEmbeddings
        return OllamaEmbeddings(
            model=model,
            base_url=self.base_url,
        )

    async def generate(self, model, prompt, **kwargs):
        from ollama import AsyncClient
        client = AsyncClient(host=self.base_url)
        resp = await client.generate(model=model, prompt=prompt)
        return resp["response"]

    async def check_health(self):
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{self.base_url}/api/version", timeout=5)
            return {"status": "ok", "engine": "ollama", "data": r.json()}

    async def list_models(self):
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{self.base_url}/api/tags", timeout=10)
            return r.json().get("models", [])


# === vLLM Provider ===

class VLLMProvider(BaseLLMProvider):
    """vLLM 백엔드 (프로덕션/고성능 환경)"""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.api_base = f"{base_url}/v1"

    def get_chat_model(self, model: str, **kwargs):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=model,
            openai_api_base=self.api_base,
            openai_api_key="EMPTY",  # vLLM은 API 키 불필요
            temperature=kwargs.get("temperature", 0.1),
            max_tokens=kwargs.get("max_tokens", 4096),
            timeout=kwargs.get("timeout", 300),
        )

    def get_embedding_model(self, model: str):
        from langchain_openai import OpenAIEmbeddings
        return OpenAIEmbeddings(
            model=model,
            openai_api_base=self.api_base,
            openai_api_key="EMPTY",
        )

    async def generate(self, model, prompt, **kwargs):
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.api_base}/completions",
                json={"model": model, "prompt": prompt,
                      "max_tokens": kwargs.get("max_tokens", 2048),
                      "temperature": kwargs.get("temperature", 0.1)},
                timeout=300,
            )
            return r.json()["choices"][0]["text"]

    async def check_health(self):
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{self.base_url}/health", timeout=5)
            return {"status": "ok", "engine": "vllm", "data": r.json()}

    async def list_models(self):
        import httpx
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{self.api_base}/models", timeout=10)
            return r.json().get("data", [])


# === Factory ===

_provider: Optional[BaseLLMProvider] = None

def get_inference_provider() -> BaseLLMProvider:
    """환경 변수 기반 추론 엔진 팩토리"""
    global _provider
    if _provider is None:
        engine = os.getenv("INFERENCE_ENGINE", "ollama").lower()
        base_url = os.getenv("INFERENCE_BASE_URL")

        if engine == "vllm":
            _provider = VLLMProvider(
                base_url=base_url or "http://localhost:8000"
            )
        else:
            _provider = OllamaProvider(
                base_url=base_url or "http://localhost:11434"
            )
    return _provider
```

### 5.3 모델명 매핑 테이블

```python
# services/ai-core/src/core/model_registry.py (신규 생성)

MODEL_MAP = {
    # Ollama 모델명 → vLLM (HuggingFace) 모델명
    "llama3.2:3b":              "meta-llama/Llama-3.2-3B-Instruct",
    "llama3.2-vision:latest":   "meta-llama/Llama-3.2-11B-Vision-Instruct",
    "deepseek-r1:8b":          "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
    "qwen2.5:7b":              "Qwen/Qwen2.5-7B-Instruct",
    "nomic-embed-text":        "nomic-ai/nomic-embed-text-v1.5",
}

def resolve_model_name(ollama_name: str, engine: str = "ollama") -> str:
    """엔진에 따라 적절한 모델명 반환"""
    if engine == "vllm":
        return MODEL_MAP.get(ollama_name, ollama_name)
    return ollama_name
```

### 5.4 완료 기준

- [ ] `inference_client.py` 생성 및 단위 테스트 작성
- [ ] `model_registry.py` 생성 및 모델 매핑 검증
- [ ] `INFERENCE_ENGINE=ollama` 시 기존 동작 100% 동일 확인
- [ ] `INFERENCE_ENGINE=vllm` 시 ChatOpenAI 인스턴스 정상 생성 확인
- [ ] 기존 67/67 테스트 PASS 유지

### 5.5 예상 소요: 3일

---

## 6. Phase 2 — vLLM 서버 구축 및 모델 마이그레이션

### 6.1 목표

vLLM 서버를 설치하고, TruthLens에서 사용하는 5개 모델을 HuggingFace 형식으로 준비한다.

### 6.2 하드웨어 요구사항

| 구성 | 최소 사양 | 권장 사양 |
|------|----------|----------|
| **GPU** | NVIDIA RTX 4090 (24GB) | NVIDIA A100 (80GB) |
| **VRAM** | 24GB (단일 모델) | 80GB (동시 3모델) |
| **RAM** | 32GB | 64GB |
| **Storage** | 200GB SSD | 500GB NVMe |
| **CUDA** | 12.1+ | 12.4+ |
| **Driver** | 535+ | 550+ |

### 6.3 vLLM 설치

```bash
# 방법 1: pip 설치 (권장)
pip install vllm

# 방법 2: Docker 설치 (프로덕션)
docker pull vllm/vllm-openai:latest
```

### 6.4 모델 다운로드 (HuggingFace)

```bash
# HuggingFace CLI 설치
pip install huggingface_hub[cli]
huggingface-cli login  # 토큰 입력 (Llama 접근 시 필요)

# 모델 다운로드
huggingface-cli download meta-llama/Llama-3.2-3B-Instruct
huggingface-cli download deepseek-ai/DeepSeek-R1-Distill-Llama-8B
huggingface-cli download Qwen/Qwen2.5-7B-Instruct
huggingface-cli download nomic-ai/nomic-embed-text-v1.5

# VLM 모델 (Vision — vLLM 0.6.0+ 지원 확인 필요)
huggingface-cli download meta-llama/Llama-3.2-11B-Vision-Instruct
```

### 6.5 vLLM 서버 기동 방법

#### 단일 모델 서빙

```bash
# 텍스트 LLM 서빙
vllm serve meta-llama/Llama-3.2-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.90 \
  --enable-auto-tool-choice

# VLM (Vision) 서빙
vllm serve meta-llama/Llama-3.2-11B-Vision-Instruct \
  --host 0.0.0.0 \
  --port 8001 \
  --max-model-len 4096 \
  --trust-remote-code \
  --limit-mm-per-prompt image=1
```

#### 멀티 GPU 서빙

```bash
# 대형 모델 (Tensor Parallel)
vllm serve deepseek-ai/DeepSeek-R1-Distill-Llama-8B \
  --host 0.0.0.0 \
  --port 8000 \
  --tensor-parallel-size 2 \
  --gpu-memory-utilization 0.92
```

#### LoRA 어댑터 서빙

```bash
# 파인튜닝 모델 서빙
vllm serve meta-llama/Llama-3.2-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --enable-lora \
  --lora-modules deepfake-detector=/path/to/lora/adapter
```

### 6.6 멀티 모델 서빙 전략

TruthLens는 5개 모델을 사용하므로, 멀티 모델 서빙이 필요하다.

```
전략 1: 단일 vLLM 인스턴스 + 모델 전환 (소규모)
  → vllm serve --served-model-name 으로 alias 설정
  → ⚠ 한 번에 하나의 모델만 로드

전략 2: 다중 vLLM 인스턴스 (권장)
  → 포트별 전용 모델 서빙
  → 리소스 격리, 독립적 스케일링

  Port 8000: Llama-3.2-3B-Instruct      (LLM 텍스트)
  Port 8001: Llama-3.2-11B-Vision       (VLM 비전)
  Port 8002: Qwen2.5-7B-Instruct       (한국어)
  Port 8003: nomic-embed-text-v1.5      (임베딩)

전략 3: vLLM + LiteLLM Proxy (대규모)
  → LiteLLM이 프록시로 라우팅
  → 단일 엔드포인트에서 모든 모델 접근
  → 로드밸런싱, 폴백, 모니터링 통합
```

### 6.7 권장 아키텍처 (전략 2)

```
┌──────────────────────────────────────────────────┐
│            TruthLens AI Core                      │
│                                                   │
│  InferenceClient (추상화 레이어)                   │
│     │                                             │
│     ├── LLM 요청 ──→ vLLM :8000 (Llama-3.2-3B)  │
│     ├── VLM 요청 ──→ vLLM :8001 (Llama-Vision)  │
│     ├── 한국어 ────→ vLLM :8002 (Qwen2.5-7B)    │
│     └── 임베딩 ────→ vLLM :8003 (nomic-embed)   │
│                                                   │
└──────────────────────────────────────────────────┘
```

### 6.8 완료 기준

- [ ] vLLM 서버 설치 및 기동 확인
- [ ] 5개 모델 HuggingFace 형식 다운로드 완료
- [ ] 각 모델 vLLM OpenAI API로 추론 성공 (`curl` 테스트)
- [ ] VLM (Vision) 모델 이미지 입력 테스트 성공
- [ ] 임베딩 모델 벡터 생성 테스트 성공

### 6.9 예상 소요: 5일

---

## 7. Phase 3 — 백엔드 코어 전환

### 7.1 목표

`OllamaModelManager`를 `InferenceModelManager`로 리팩터링하여 vLLM을 기본 백엔드로 사용한다.

### 7.2 변경 대상 파일

#### 7.2.1 `core/ollama_client.py` → `core/inference_client.py` 통합

```
변경 사항:
├── OllamaModelManager 클래스
│   ├── get_primary_llm()     → provider.get_chat_model(resolve_model("llama3.2:3b"))
│   ├── get_korean_llm()      → provider.get_chat_model(resolve_model("qwen2.5:7b"))
│   ├── get_vlm()             → provider.get_chat_model(resolve_model("llama3.2-vision"))
│   ├── check_model_availability() → provider.list_models()
│   ├── list_installed_models()    → provider.list_models()
│   └── check_server_status()     → provider.check_health()
│
├── DistributedOllamaManager 클래스
│   └── vLLM의 경우 Tensor Parallel로 대체 → 단순화
│
└── get_ollama_manager() 함수
    └── get_inference_manager()로 rename + 하위호환 alias 유지
```

#### 7.2.2 `core/rag_case_search.py`

```python
# Before (Ollama REST)
requests.post(f"{self.ollama_host}/api/embeddings",
              json={"model": "nomic-embed-text", "prompt": text})

# After (InferenceClient)
provider = get_inference_provider()
embedding_model = provider.get_embedding_model("nomic-embed-text")
vector = embedding_model.embed_query(text)
```

#### 7.2.3 `detectors/visual/vlm_analyzer.py`

```python
# Before
from core.ollama_client import get_ollama_manager
model = self.ollama_manager.get_vlm(model_type)

# After
from core.inference_client import get_inference_provider
from core.model_registry import resolve_model_name
provider = get_inference_provider()
model = provider.get_chat_model(
    resolve_model_name("llama3.2-vision:latest"),
    temperature=0.1
)
```

#### 7.2.4 `reporters/korean_reporter.py`

```python
# Before (Ollama SDK)
from ollama import AsyncClient
client = AsyncClient()
response = await client.generate(model="qwen2.5:7b", prompt=prompt)

# After (InferenceClient)
from core.inference_client import get_inference_provider
provider = get_inference_provider()
response = await provider.generate(
    model=resolve_model_name("qwen2.5:7b"),
    prompt=prompt
)
```

### 7.3 설정 파일 변경

#### `config/ollama_models.yaml` → `config/inference_models.yaml`

```yaml
# 추론 엔진 설정
inference:
  engine: "vllm"              # "ollama" 또는 "vllm"
  host: "http://localhost:8000"
  timeout: 300
  retry_count: 3

# 모델 설정 (엔진 공통)
llm:
  primary:
    ollama_name: "llama3.2:3b"
    vllm_name: "meta-llama/Llama-3.2-3B-Instruct"
    temperature: 0.1
    context_length: 8192
  korean:
    ollama_name: "qwen2.5:7b"
    vllm_name: "Qwen/Qwen2.5-7B-Instruct"
    temperature: 0.2
    context_length: 8192

vlm:
  primary:
    ollama_name: "llama3.2-vision:latest"
    vllm_name: "meta-llama/Llama-3.2-11B-Vision-Instruct"
    temperature: 0.1

embedding:
  text:
    ollama_name: "nomic-embed-text"
    vllm_name: "nomic-ai/nomic-embed-text-v1.5"

# vLLM 전용 설정
vllm:
  gpu_memory_utilization: 0.90
  max_model_len: 8192
  tensor_parallel_size: 1
  enable_lora: false
  quantization: null          # "awq", "gptq", "fp8" 또는 null

  # 멀티 모델 포트 매핑
  model_ports:
    llm: 8000
    vlm: 8001
    korean: 8002
    embedding: 8003

# Ollama 전용 설정 (개발 환경)
ollama:
  host: "http://localhost:11434"
  servers:
    - host: "http://localhost:11434"
      name: "local"
      priority: 1
```

### 7.4 완료 기준

- [ ] `OllamaModelManager`의 모든 public 메서드가 `InferenceClient`로 대체
- [ ] `get_ollama_manager()` → `get_inference_manager()` 마이그레이션 (alias 유지)
- [ ] RAG 임베딩 생성 vLLM 경유 정상 동작
- [ ] VLM 이미지 분석 vLLM 경유 정상 동작
- [ ] 한국어 보고서 생성 vLLM 경유 정상 동작
- [ ] `INFERENCE_ENGINE=ollama`로 전환 시 기존 동작 100% 유지
- [ ] 67/67 테스트 PASS

### 7.5 예상 소요: 7일

---

## 8. Phase 4 — 에이전트 프레임워크 전환

### 8.1 목표

LangGraph, CrewAI, AutoGen 3대 에이전트 프레임워크의 LLM 백엔드를 vLLM으로 전환한다.

### 8.2 LangGraph 전환

LangGraph는 `ChatOllama` 인스턴스를 `OllamaModelManager`로부터 받으므로, Phase 3에서 `InferenceClient`로 전환하면 **자동으로 전환** 된다.

```python
# langgraph_orchestrator.py — 변경 최소화
# Before
from core.ollama_client import get_ollama_manager
manager = get_ollama_manager()
llm = manager.get_primary_llm()

# After
from core.inference_client import get_inference_manager
manager = get_inference_manager()
llm = manager.get_primary_llm()  # 내부에서 vLLM ChatOpenAI 반환
```

→ **변경 범위:** import 경로만 변경, 로직 변경 없음

### 8.3 CrewAI 전환

```python
# crewai_verdict.py
# Before
from crewai import LLM
self._llm = LLM(
    model="ollama/llama3.2:3b",
    base_url="http://localhost:11434",
)

# After (vLLM — OpenAI 호환)
from crewai import LLM
engine = os.getenv("INFERENCE_ENGINE", "ollama")
if engine == "vllm":
    self._llm = LLM(
        model="openai/meta-llama/Llama-3.2-3B-Instruct",
        base_url="http://localhost:8000/v1",
        api_key="EMPTY",
    )
else:
    self._llm = LLM(
        model="ollama/llama3.2:3b",
        base_url="http://localhost:11434",
    )
```

→ **변경 범위:** LLM 초기화 분기 추가

### 8.4 AutoGen 전환

AutoGen은 이미 OpenAI 호환 엔드포인트(`/v1`)를 사용하므로, **URL과 모델명만 변경**하면 된다.

```python
# autogen_debate.py
# Before
config_list = [{
    "model": "llama3.2:3b",
    "base_url": "http://localhost:11434/v1",
    "api_key": "ollama",
}]

# After
engine = os.getenv("INFERENCE_ENGINE", "ollama")
if engine == "vllm":
    config_list = [{
        "model": "meta-llama/Llama-3.2-3B-Instruct",
        "base_url": "http://localhost:8000/v1",
        "api_key": "EMPTY",
    }]
else:
    config_list = [{
        "model": "llama3.2:3b",
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
    }]
```

→ **변경 범위:** config_list 분기, 가장 전환 용이

### 8.5 `agents_config.yaml` 변경

```yaml
# Before
crewai:
  model_name: ollama/deepseek-r1:8b
autogen:
  model_name: deepseek-r1:8b

# After
crewai:
  ollama_model: ollama/deepseek-r1:8b
  vllm_model: openai/deepseek-ai/DeepSeek-R1-Distill-Llama-8B
autogen:
  ollama_model: deepseek-r1:8b
  vllm_model: deepseek-ai/DeepSeek-R1-Distill-Llama-8B
```

### 8.6 완료 기준

- [ ] LangGraph 파이프라인 vLLM 경유 full-pipeline 실행 성공
- [ ] CrewAI 6-Agent 합의 판정 vLLM 경유 동작 확인
- [ ] AutoGen 1v1/GroupChat 토론 vLLM 경유 동작 확인
- [ ] 에이전트 응답 품질 비교 (Ollama vs vLLM 동일 모델)
- [ ] 에이전트 처리 시간 벤치마크 기록

### 8.7 예상 소요: 5일

---

## 9. Phase 5 — 프론트엔드 및 API 전환

### 9.1 목표

FastAPI 서버의 LLM 관리 엔드포인트와 React 대시보드를 vLLM에 맞게 업데이트한다.

### 9.2 FastAPI 엔드포인트 변경

| 기존 엔드포인트 | 변경 후 | 내부 동작 변경 |
|--------------|--------|-------------|
| `GET /ai/ollama/config` | `GET /ai/inference/config` | 엔진 종류 + 설정 반환 |
| `PUT /ai/ollama/config` | `PUT /ai/inference/config` | 엔진별 분기 저장 |
| `GET /ai/ollama/status` | `GET /ai/inference/status` | vLLM: `/health`, Ollama: `/api/version` |
| `GET /ai/ollama/models` | `GET /ai/inference/models` | vLLM: `/v1/models`, Ollama: `/api/tags` |
| `POST /ai/ollama/pull` | `POST /ai/inference/pull` | vLLM: HF CLI, Ollama: `/api/pull` |
| `DELETE /ai/ollama/models/{name}` | `DELETE /ai/inference/models/{name}` | vLLM: 디스크 삭제, Ollama: `/api/delete` |

**하위 호환:** 기존 `/ai/ollama/*` 경로를 `/ai/inference/*`로 redirect 처리

### 9.3 React 대시보드 변경

`LLMSettingsPage.tsx` 업데이트:

```
변경 사항:
├── 페이지 제목: "LLM / Ollama" → "LLM Inference Engine"
├── 엔진 선택 드롭다운 추가: [Ollama | vLLM]
├── 연결 URL 입력 필드: 엔진에 따라 기본값 변경
│   ├── Ollama: http://localhost:11434
│   └── vLLM: http://localhost:8000
├── 모델 관리:
│   ├── Ollama: ollama pull / ollama rm (기존)
│   └── vLLM: HuggingFace 다운로드 가이드 표시
├── vLLM 전용 설정 패널 추가:
│   ├── GPU Memory Utilization (슬라이더 0.5~0.99)
│   ├── Tensor Parallel Size (1/2/4/8)
│   ├── Quantization (none/awq/gptq/fp8)
│   └── LoRA Enable (토글)
├── 사이드바 메뉴: "LLM / Ollama" → "LLM Engine"
└── API 경로: /ollama/* → /inference/*
```

### 9.4 i18n 업데이트

4개 국어 번역 파일에 vLLM 관련 키 추가:

```json
{
  "llm": {
    "title": "LLM 추론 엔진",
    "engine": "추론 엔진",
    "engineOllama": "Ollama (개발/오프라인)",
    "engineVllm": "vLLM (프로덕션/고성능)",
    "gpuMemory": "GPU 메모리 활용률",
    "tensorParallel": "텐서 병렬 크기",
    "quantization": "양자화 방식",
    "loraEnabled": "LoRA 어댑터 활성화"
  }
}
```

### 9.5 완료 기준

- [ ] `/ai/inference/*` 엔드포인트 6개 정상 동작
- [ ] `/ai/ollama/*` 하위호환 redirect 동작
- [ ] React 대시보드 엔진 선택/전환 UI 동작
- [ ] vLLM 전용 설정 패널 동작
- [ ] 4개 국어 i18n 업데이트 완료

### 9.6 예상 소요: 5일

---

## 10. Phase 6 — 인프라 및 Docker 전환

### 10.1 목표

Docker Compose 구성에 vLLM 서비스를 추가하고, 환경 변수 기반으로 엔진을 선택할 수 있게 한다.

### 10.2 Docker Compose 변경

```yaml
# infra/docker-compose.yml

# === vLLM 서비스 (프로덕션) ===
vllm-llm:
  image: vllm/vllm-openai:latest
  container_name: truthlens-vllm-llm
  command: >
    --model meta-llama/Llama-3.2-3B-Instruct
    --host 0.0.0.0
    --port 8000
    --max-model-len 8192
    --gpu-memory-utilization 0.90
  volumes:
    - huggingface_cache:/root/.cache/huggingface
  ports:
    - "8000:8000"
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
    interval: 30s
    timeout: 10s
    retries: 3
  networks:
    - truthlens-network
  profiles:
    - vllm     # docker compose --profile vllm up

vllm-vlm:
  image: vllm/vllm-openai:latest
  container_name: truthlens-vllm-vlm
  command: >
    --model meta-llama/Llama-3.2-11B-Vision-Instruct
    --host 0.0.0.0
    --port 8001
    --max-model-len 4096
    --gpu-memory-utilization 0.90
    --trust-remote-code
    --limit-mm-per-prompt image=1
  volumes:
    - huggingface_cache:/root/.cache/huggingface
  ports:
    - "8001:8001"
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
  networks:
    - truthlens-network
  profiles:
    - vllm

vllm-korean:
  image: vllm/vllm-openai:latest
  container_name: truthlens-vllm-korean
  command: >
    --model Qwen/Qwen2.5-7B-Instruct
    --host 0.0.0.0
    --port 8002
    --max-model-len 8192
    --gpu-memory-utilization 0.90
  volumes:
    - huggingface_cache:/root/.cache/huggingface
  ports:
    - "8002:8002"
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
  networks:
    - truthlens-network
  profiles:
    - vllm

vllm-embedding:
  image: vllm/vllm-openai:latest
  container_name: truthlens-vllm-embedding
  command: >
    --model nomic-ai/nomic-embed-text-v1.5
    --host 0.0.0.0
    --port 8003
    --task embedding
  volumes:
    - huggingface_cache:/root/.cache/huggingface
  ports:
    - "8003:8003"
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
  networks:
    - truthlens-network
  profiles:
    - vllm

# === Ollama 서비스 (개발/오프라인) ===
ollama:
  image: ollama/ollama:latest
  container_name: truthlens-ollama
  volumes:
    - ollama_data:/root/.ollama
  ports:
    - "11434:11434"
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: all
            capabilities: [gpu]
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:11434/api/tags"]
  networks:
    - truthlens-network
  profiles:
    - ollama   # docker compose --profile ollama up

# === 볼륨 ===
volumes:
  ollama_data:
  huggingface_cache:
```

### 10.3 실행 방법

```bash
# 개발 환경 (Ollama)
docker compose --profile ollama up -d

# 프로덕션 환경 (vLLM)
docker compose --profile vllm up -d

# 하이브리드 (Ollama + vLLM)
docker compose --profile ollama --profile vllm up -d
```

### 10.4 환경 변수

```bash
# .env (프로덕션)
INFERENCE_ENGINE=vllm
INFERENCE_BASE_URL=http://vllm-llm:8000
VLLM_VLM_URL=http://vllm-vlm:8001
VLLM_KOREAN_URL=http://vllm-korean:8002
VLLM_EMBEDDING_URL=http://vllm-embedding:8003

# .env (개발)
INFERENCE_ENGINE=ollama
INFERENCE_BASE_URL=http://ollama:11434
```

### 10.5 Kubernetes Helm 차트 변경

```yaml
# infra/helm/truthlens/values.yaml
inference:
  engine: "vllm"                  # "ollama" or "vllm"
  vllm:
    image: vllm/vllm-openai:latest
    replicas: 1
    resources:
      limits:
        nvidia.com/gpu: 1
        memory: 32Gi
      requests:
        nvidia.com/gpu: 1
        memory: 16Gi
    models:
      llm:
        name: meta-llama/Llama-3.2-3B-Instruct
        port: 8000
      vlm:
        name: meta-llama/Llama-3.2-11B-Vision-Instruct
        port: 8001
```

### 10.6 Prometheus 모니터링 추가

vLLM은 내장 Prometheus 메트릭스를 제공한다:

```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'vllm-llm'
    static_configs:
      - targets: ['vllm-llm:8000']
    metrics_path: '/metrics'

  - job_name: 'vllm-vlm'
    static_configs:
      - targets: ['vllm-vlm:8001']
    metrics_path: '/metrics'
```

**주요 메트릭:**
- `vllm:num_requests_running` — 현재 처리 중 요청 수
- `vllm:num_requests_waiting` — 대기 중 요청 수
- `vllm:gpu_cache_usage_perc` — GPU KV Cache 사용률
- `vllm:avg_generation_throughput_toks_per_s` — 평균 토큰 생성 속도
- `vllm:e2e_request_latency_seconds` — 요청 전체 지연 시간

### 10.7 완료 기준

- [ ] `docker compose --profile vllm up` 성공
- [ ] 4개 vLLM 서비스 모두 헬스체크 통과
- [ ] AI Core에서 vLLM 경유 추론 성공
- [ ] Prometheus 메트릭 수집 확인
- [ ] `docker compose --profile ollama up` 기존 동작 유지

### 10.8 예상 소요: 5일

---

## 11. Phase 7 — 통합 테스트 및 벤치마크

### 11.1 목표

전체 시스템 통합 테스트를 수행하고, Ollama 대비 vLLM 성능 벤치마크를 측정한다.

### 11.2 테스트 계획

#### 11.2.1 회귀 테스트 (Regression)

```
기존 67개 테스트 전체 실행:
  INFERENCE_ENGINE=vllm pytest tests/ -v

검증 항목:
  ✅ 67/67 테스트 PASS (기존 테스트 100% 통과)
  ✅ API 응답 구조 동일 (verdict, confidence, evidence 등)
  ✅ 에이전트 판정 품질 동일 (동일 입력 → 동일 판정 경향)
```

#### 11.2.2 vLLM 전용 테스트 (신규)

| # | 테스트 | 설명 | 기대 결과 |
|---|--------|------|----------|
| 1 | `test_vllm_health` | vLLM 서버 헬스체크 | 200 OK |
| 2 | `test_vllm_chat_completion` | OpenAI 호환 채팅 | 정상 응답 |
| 3 | `test_vllm_vision` | VLM 이미지 분석 | JSON 결과 |
| 4 | `test_vllm_embedding` | 임베딩 벡터 생성 | 768차원 벡터 |
| 5 | `test_vllm_streaming` | 스트리밍 응답 | SSE 스트림 |
| 6 | `test_engine_switch` | 엔진 전환 | Ollama↔vLLM 전환 성공 |
| 7 | `test_model_registry` | 모델명 매핑 | 올바른 HF 모델명 반환 |
| 8 | `test_inference_config_api` | 설정 API | GET/PUT 정상 동작 |
| 9 | `test_concurrent_requests` | 동시 요청 10건 | 전부 성공 |
| 10 | `test_lora_serving` | LoRA 어댑터 서빙 | 어댑터 모델 응답 |

#### 11.2.3 성능 벤치마크

```bash
# 벤치마크 스크립트
python3 benchmarks/inference_benchmark.py \
  --engines ollama,vllm \
  --models llama3.2:3b \
  --concurrent 1,5,10,20,50 \
  --prompt-length 100,500,1000 \
  --output benchmarks/results.json
```

**측정 지표:**

| 지표 | 측정 방법 | 목표 |
|------|----------|------|
| TTFT (Time to First Token) | 첫 토큰 수신 시간 | vLLM < Ollama × 0.3 |
| TPS (Tokens per Second) | 초당 토큰 생성 수 | vLLM > Ollama × 5 |
| Throughput (requests/min) | 분당 처리 요청 수 | vLLM > Ollama × 10 |
| P50/P95/P99 Latency | 백분위 지연 시간 | P99 < 5초 |
| GPU Utilization | nvidia-smi 평균 | > 90% |
| GPU Memory | VRAM 사용량 | PagedAttention 효과 확인 |

**벤치마크 시나리오:**

| 시나리오 | 설명 | 동시 요청 | 입력 토큰 |
|---------|------|----------|----------|
| S1: 단일 분석 | 비디오 1건 분석 | 1 | 500 |
| S2: 표준 부하 | 일반 운영 | 5 | 500 |
| S3: 고부하 | 피크 시간 | 20 | 500 |
| S4: 스트레스 | 한계 테스트 | 50 | 1000 |
| S5: 장시간 | 24시간 안정성 | 10 | 500 |

### 11.3 품질 비교 테스트

동일한 딥페이크 샘플 20건에 대해 Ollama와 vLLM 결과를 비교:

| 비교 항목 | 허용 범위 | 측정 방법 |
|----------|----------|----------|
| 판정 일치율 (REAL/FAKE/UNCERTAIN) | ≥ 95% | 20건 교차 검증 |
| 신뢰도 편차 | ≤ ±5% | 평균 신뢰도 차이 |
| XAI 설명 품질 | 주관 평가 ≥ 4/5 | 전문가 3인 블라인드 평가 |
| CrewAI 합의 일치 | ≥ 90% | 판정 동일 비율 |
| AutoGen 토론 품질 | 주관 평가 ≥ 4/5 | 논리성/깊이 평가 |

### 11.4 완료 기준

- [ ] 기존 67/67 테스트 + 신규 10개 테스트 = **77/77 PASS**
- [ ] 벤치마크 결과: vLLM TPS ≥ Ollama × 5
- [ ] 벤치마크 결과: vLLM 동시 처리 ≥ 20건
- [ ] 품질 비교: 판정 일치율 ≥ 95%
- [ ] 24시간 안정성 테스트 통과 (메모리 누수 없음)

### 11.5 예상 소요: 5일

---

## 12. Phase 8 — 프로덕션 배포 및 안정화

### 12.1 목표

vLLM 기반 TruthLens를 프로덕션 환경에 배포하고, 2주간 안정화 모니터링을 수행한다.

### 12.2 배포 전략: Blue-Green Deployment

```
┌──────────────────────────────────────────────────┐
│          Blue-Green Deployment 전략               │
├──────────────────────────────────────────────────┤
│                                                   │
│  [Blue 환경 — 현행 Ollama]                        │
│    AI Core → Ollama :11434                       │
│    현재 프로덕션 트래픽 100%                        │
│                                                   │
│  [Green 환경 — 신규 vLLM]                         │
│    AI Core → vLLM :8000~8003                     │
│    테스트 트래픽만 → 검증 완료 후 전환               │
│                                                   │
│  [전환 순서]                                       │
│  Day 1~3:  Green 10% 트래픽 (Canary)              │
│  Day 4~7:  Green 50% 트래픽                       │
│  Day 8~10: Green 90% 트래픽                       │
│  Day 11~14: Green 100% (완전 전환)                 │
│  Day 15+: Blue (Ollama) 대기 → 1개월 후 해제       │
│                                                   │
└──────────────────────────────────────────────────┘
```

### 12.3 모니터링 대시보드

**Grafana 대시보드 구성:**

| 패널 | 메트릭 | 알림 조건 |
|------|--------|----------|
| 요청 처리량 | `vllm:num_requests_running` | > 50 (경고) |
| 대기 큐 길이 | `vllm:num_requests_waiting` | > 20 (경고) |
| GPU 캐시 사용률 | `vllm:gpu_cache_usage_perc` | > 95% (위험) |
| 토큰 생성 속도 | `vllm:avg_generation_throughput` | < 100 tok/s (경고) |
| 요청 지연 | `vllm:e2e_request_latency_seconds` | P99 > 10s (위험) |
| GPU 온도 | `nvidia_smi_temperature` | > 85°C (위험) |
| GPU 메모리 | `nvidia_smi_memory_used` | > 95% (위험) |
| 에러율 | `vllm:num_requests_failed` / total | > 1% (위험) |

### 12.4 롤백 절차

```
[롤백 트리거 조건]
  ① 에러율 > 5% (5분간)
  ② P99 지연 > 30초
  ③ GPU OOM (Out of Memory) 발생
  ④ 판정 정확도 급격 하락

[롤백 실행 — 소요 시간: 3분]
  1. Nginx upstream을 Ollama로 즉시 전환
  2. AI Core 환경변수 INFERENCE_ENGINE=ollama 변경
  3. AI Core 서비스 재시작
  4. 모니터링 확인
  5. 원인 분석 후 재시도 계획 수립
```

### 12.5 완료 기준

- [ ] 프로덕션 배포 완료
- [ ] 2주간 안정화 모니터링 (SLA 99.5% 달성)
- [ ] Grafana 대시보드 구축 완료
- [ ] 롤백 절차 실전 테스트 완료
- [ ] 운영 매뉴얼 작성 완료

### 12.6 예상 소요: 14일 (2주)

---

## 13. 하이브리드 운영 전략

### 13.1 권장 운영 모델

`ollama_vs_vllm_비교분석.docx`의 권고사항에 따라, TruthLens는 **하이브리드 전략**을 채택한다.

```
┌──────────────────────────────────────────────────────────────┐
│          TruthLens 하이브리드 추론 운영 전략                    │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  [개발 단계]                                                  │
│    INFERENCE_ENGINE=ollama                                    │
│    → 비용 제로, 즉시 시작, CPU 가능                            │
│    → macOS/Apple Silicon 개발자 지원                           │
│                                                               │
│  [스테이징 단계]                                               │
│    INFERENCE_ENGINE=ollama + vllm 병행                        │
│    → API 호환성 검증, 응답 품질 비교                            │
│    → CI/CD에서 양쪽 모두 테스트                                │
│                                                               │
│  [프로덕션 단계]                                               │
│    INFERENCE_ENGINE=vllm                                      │
│    → 최대 처리량, PagedAttention, Continuous Batching          │
│    → Prometheus/Grafana 모니터링                              │
│    → LoRA 파인튜닝 모델 서빙                                  │
│                                                               │
│  [오프라인/엣지]                                               │
│    INFERENCE_ENGINE=ollama                                    │
│    → 완전 오프라인 환경 (군사, 수사 현장)                       │
│    → GPU 없는 환경 (CPU 추론)                                 │
│    → 데이터 주권 보장 (외부 전송 불가 환경)                     │
│                                                               │
│  [전환 방법]                                                   │
│    환경 변수 1개 변경 → 서비스 재시작 → 완료                    │
│    INFERENCE_ENGINE=ollama|vllm                               │
│    INFERENCE_BASE_URL=http://...                              │
│                                                               │
└──────────────────────────────────────────────────────────────┘
```

### 13.2 환경별 권장 구성

| 환경 | 추론 엔진 | GPU | 모델 형식 | 비고 |
|------|----------|-----|----------|------|
| 로컬 개발 (Mac) | Ollama | Apple M시리즈 (Metal) | GGUF | 즉시 시작 |
| 로컬 개발 (Linux) | Ollama | RTX 3060+ (선택) | GGUF | CPU 가능 |
| CI/CD 테스트 | Ollama | CPU | GGUF | 경량 모델 |
| 스테이징 | Ollama + vLLM | RTX 4090 | GGUF + HF | 병행 검증 |
| 프로덕션 (SaaS) | vLLM | A100/H100 | HF (BF16) | 최대 성능 |
| 프로덕션 (On-Prem) | vLLM | RTX 4090/A6000 | HF (GPTQ/AWQ) | 양자화 |
| 오프라인 배포 | Ollama | CPU/소형 GPU | GGUF | 완전 격리 |

---

## 14. 리스크 관리 및 롤백 계획

### 14.1 리스크 매트릭스

| # | 리스크 | 확률 | 영향 | 대응 |
|---|--------|------|------|------|
| R1 | VLM (Vision) 모델 vLLM 호환 문제 | 중간 | 높음 | vLLM VLM 지원 버전 확인, 미지원 시 VLM만 Ollama 유지 |
| R2 | GGUF → HF 모델 전환 시 품질 차이 | 낮음 | 중간 | 동일 모델 기반이므로 품질 차이 미미, 벤치마크로 확인 |
| R3 | GPU 메모리 부족 (멀티 모델) | 중간 | 높음 | AWQ/GPTQ 양자화, 모델 수 축소, GPU 추가 |
| R4 | vLLM 버전 업그레이드 호환성 | 낮음 | 중간 | Docker 이미지 버전 고정, 테스트 후 업그레이드 |
| R5 | Continuous Batching 과부하 | 낮음 | 중간 | `max_num_seqs` 제한, 큐 길이 모니터링 |
| R6 | Apple Silicon 개발자 환경 단절 | 높음 | 낮음 | 하이브리드 전략으로 Ollama 개발환경 유지 |
| R7 | 에이전트(CrewAI/AutoGen) 응답 형식 차이 | 중간 | 중간 | OpenAI 호환이므로 위험 낮음, 통합 테스트로 검증 |

### 14.2 Phase별 롤백 포인트

| Phase | 롤백 방법 | 소요 시간 | 데이터 손실 |
|-------|----------|----------|-----------|
| Phase 1 | 추상화 레이어 제거, 기존 import 복원 | 30분 | 없음 |
| Phase 2 | vLLM 서비스 중지, Ollama 유지 | 5분 | 없음 |
| Phase 3 | `INFERENCE_ENGINE=ollama` 환경변수 변경 | 3분 | 없음 |
| Phase 4 | 에이전트 설정 복원 (git checkout) | 5분 | 없음 |
| Phase 5 | API 경로 /ollama/* 직접 호출 (하위호환) | 1분 | 없음 |
| Phase 6 | `docker compose --profile ollama up` | 5분 | 없음 |
| Phase 7~8 | Nginx upstream 전환 + 환경변수 변경 | 3분 | 없음 |

→ **모든 Phase에서 즉시 롤백 가능, 데이터 손실 없음**

---

## 15. 일정 및 마일스톤

### 15.1 전체 일정 (총 49일, 약 10주)

```
Week 1     Week 2     Week 3     Week 4     Week 5
│          │          │          │          │
▼          ▼          ▼          ▼          ▼
┌──────────────────────────────────────────────────────┐
│ Phase 1: 추상화 레이어 (3일)                          │
│ ████                                                 │
├──────────────────────────────────────────────────────┤
│ Phase 2: vLLM 서버 구축 (5일)                        │
│      ██████████                                      │
├──────────────────────────────────────────────────────┤
│ Phase 3: 백엔드 코어 전환 (7일)                       │
│               ██████████████                          │
├──────────────────────────────────────────────────────┤
│ Phase 4: 에이전트 프레임워크 (5일)                     │
│                             ██████████               │
└──────────────────────────────────────────────────────┘

Week 6     Week 7     Week 8     Week 9     Week 10
│          │          │          │          │
▼          ▼          ▼          ▼          ▼
┌──────────────────────────────────────────────────────┐
│ Phase 5: 프론트엔드/API (5일)                        │
│ ██████████                                           │
├──────────────────────────────────────────────────────┤
│ Phase 6: 인프라/Docker (5일)                         │
│           ██████████                                 │
├──────────────────────────────────────────────────────┤
│ Phase 7: 통합 테스트 (5일)                           │
│                     ██████████                        │
├──────────────────────────────────────────────────────┤
│ Phase 8: 프로덕션 배포 + 안정화 (14일)                │
│                              ████████████████████████│
└──────────────────────────────────────────────────────┘
```

### 15.2 마일스톤 요약

| 마일스톤 | Phase | 완료 일 | 핵심 산출물 |
|---------|-------|--------|-----------|
| **M1: 추상화 완료** | 1 | D+3 | `inference_client.py`, `model_registry.py` |
| **M2: vLLM 서버 가동** | 2 | D+8 | 4개 vLLM 인스턴스 정상 기동 |
| **M3: 코어 전환 완료** | 3 | D+15 | 모든 LLM/VLM 호출 vLLM 경유 |
| **M4: 에이전트 전환 완료** | 4 | D+20 | LangGraph/CrewAI/AutoGen vLLM 동작 |
| **M5: UI/API 전환 완료** | 5 | D+25 | 대시보드 엔진 선택 UI, API 전환 |
| **M6: 인프라 전환 완료** | 6 | D+30 | Docker Compose vLLM profile |
| **M7: 테스트 완료** | 7 | D+35 | 77/77 PASS, 벤치마크 보고서 |
| **M8: 프로덕션 안정화** | 8 | D+49 | SLA 99.5% 달성, 2주 안정 운영 |

### 15.3 인력 배치

| Phase | 필요 인력 | 역할 |
|-------|----------|------|
| 1~3 | 백엔드 2명 | 추상화 설계, 코어 리팩터링 |
| 4 | 백엔드 1명 + AI 1명 | 에이전트 전환, 품질 검증 |
| 5 | 프론트엔드 1명 + 백엔드 1명 | UI/API 전환 |
| 6 | DevOps 1명 | Docker, 모니터링, 인프라 |
| 7 | 전체 팀 (4명) | 통합 테스트, 벤치마크 |
| 8 | DevOps 1명 + 백엔드 1명 | 배포, 모니터링, 안정화 |

---

## 16. 부록

### 부록 A: vLLM 주요 명령어 레퍼런스

| 작업 | 명령어 |
|------|--------|
| 서버 시작 | `vllm serve <model> --port 8000` |
| 멀티 GPU | `vllm serve <model> --tensor-parallel-size 4` |
| 양자화 | `vllm serve <model> --quantization awq` |
| LoRA | `vllm serve <model> --enable-lora --lora-modules name=path` |
| 메모리 제한 | `vllm serve <model> --gpu-memory-utilization 0.90` |
| 컨텍스트 길이 | `vllm serve <model> --max-model-len 8192` |
| Docker | `docker run --gpus all vllm/vllm-openai --model <model>` |
| 헬스체크 | `curl http://localhost:8000/health` |
| 모델 목록 | `curl http://localhost:8000/v1/models` |
| 채팅 요청 | `curl http://localhost:8000/v1/chat/completions -d '{...}'` |

### 부록 B: API 엔드포인트 매핑 상세

| 기능 | Ollama API | vLLM API (OpenAI 호환) |
|------|-----------|----------------------|
| 채팅 | `POST /api/chat` | `POST /v1/chat/completions` |
| 텍스트 생성 | `POST /api/generate` | `POST /v1/completions` |
| 임베딩 | `POST /api/embeddings` | `POST /v1/embeddings` |
| 모델 목록 | `GET /api/tags` | `GET /v1/models` |
| 모델 정보 | `POST /api/show` | `GET /v1/models/{model}` |
| 헬스체크 | `GET /api/version` | `GET /health` |
| 모델 다운로드 | `POST /api/pull` | ❌ (HuggingFace CLI) |
| 모델 삭제 | `DELETE /api/delete` | ❌ (디스크 직접) |
| 스트리밍 | `stream: true` | `stream: true` (SSE) |

### 부록 C: 환경 변수 전체 목록

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `INFERENCE_ENGINE` | `ollama` | 추론 엔진 선택 (`ollama` / `vllm`) |
| `INFERENCE_BASE_URL` | 엔진에 따라 | 메인 추론 서버 URL |
| `VLLM_VLM_URL` | `http://localhost:8001` | VLM 전용 서버 URL |
| `VLLM_KOREAN_URL` | `http://localhost:8002` | 한국어 LLM 서버 URL |
| `VLLM_EMBEDDING_URL` | `http://localhost:8003` | 임베딩 서버 URL |
| `VLLM_GPU_MEMORY` | `0.90` | GPU 메모리 활용률 |
| `VLLM_TENSOR_PARALLEL` | `1` | 텐서 병렬 크기 |
| `VLLM_MAX_MODEL_LEN` | `8192` | 최대 컨텍스트 길이 |
| `VLLM_QUANTIZATION` | `null` | 양자화 방식 (awq/gptq/fp8) |
| `VLLM_ENABLE_LORA` | `false` | LoRA 어댑터 활성화 |
| `HF_TOKEN` | — | HuggingFace 인증 토큰 (Llama 다운로드 시 필요) |

### 부록 D: 참조 문서

| 문서 | 설명 |
|------|------|
| `ollama_vs_vllm_비교분석.docx` | Ollama vs vLLM 기술 비교 보고서 (WDLAB@2023-2026) |
| [vLLM 공식 문서](https://docs.vllm.ai/) | 설치, 설정, API 레퍼런스 |
| [vLLM GitHub](https://github.com/vllm-project/vllm) | 소스코드, 이슈 트래커 |
| [LangChain OpenAI](https://python.langchain.com/docs/integrations/chat/openai/) | ChatOpenAI 통합 가이드 |
| [CrewAI LLM 설정](https://docs.crewai.com/concepts/llms) | CrewAI 외부 LLM 연동 |
| [AutoGen LLM Config](https://microsoft.github.io/autogen/docs/topics/llm_configuration/) | AutoGen LLM 설정 |

---

<div align="center">

**— End of Report —**

**TruthLens DeepFake Detection Platform**
**Ollama → vLLM Migration Implementation Report**

**Prepared by:** Brian Lee — WDLAB@2023-2026 WDLAB@2023-2026 Working Group
**Date:** March 16, 2026
**Version:** v1.0
**Classification:** INTERNAL

---

*환경 변수 하나로 전환 가능한 추상화 설계 — 개발은 Ollama, 프로덕션은 vLLM*

</div>
