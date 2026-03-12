# TruthLens Agentic AI Framework 통합 전략서

> **작성일**: 2026-02-19
> **대상 시스템**: TruthLens Deepfake Detection Platform v1.0
> **목적**: 차세대 AI Agent Framework 8종의 TruthLens 통합 가능성 분석 및 방법론 제시

---

## 목차

1. [현행 TruthLens 아키텍처 요약](#1-현행-truthlens-아키텍처-요약)
2. [Framework 1: Google ADK (Agent Development Kit)](#2-google-adk-agent-development-kit)
3. [Framework 2: OpenAI Agents SDK](#3-openai-agents-sdk)
4. [Framework 3: Claude Agent SDK](#4-claude-agent-sdk)
5. [Framework 4: DSPy](#5-dspy)
6. [Framework 5: MetaGPT](#6-metagpt)
7. [Framework 6: CAMEL-AI / OWL](#7-camel-ai--owl)
8. [Framework 7: LlamaIndex Workflows](#8-llamaindex-workflows)
9. [Framework 8: Microsoft Agent Framework (Semantic Kernel / AutoGen Studio)](#9-microsoft-agent-framework-semantic-kernel--autogen-studio)
10. [종합 평가 테이블](#10-종합-평가-테이블)
11. [권장 통합 로드맵](#11-권장-통합-로드맵)

---

## 1. 현행 TruthLens 아키텍처 요약

TruthLens는 다음과 같은 multi-agent 기반 deepfake detection pipeline을 운영 중이다.

### Core Pipeline

| 계층 | 기술 | 역할 |
|------|------|------|
| **Orchestration** | LangGraph `StateGraph` | 전체 detection workflow를 `preprocess -> visual -> audio -> biological -> fusion -> autogen_debate -> xai -> verdict -> tracking` 순서로 orchestrate |
| **Multi-Expert Verdict** | CrewAI (4 agents) | Visual Forensics Expert, Audio Forensics Expert, Biometric Analyst, Chief Analyst가 deliberation을 통해 최종 verdict 합의 |
| **Adversarial Debate** | AutoGen (3 agents) | Prosecutor / Defense Attorney / Judge 구조로 ambiguous case (fake_probability 0.35-0.65)에서 adversarial debate 수행 |
| **LLM/VLM Serving** | Ollama (local) | `llama3.2:3b`, `qwen2.5:7b`, `llama3.2-vision` 등 local model serving |

### Detection Agents (7종)

1. **Visual Forensics Agent** -- VLM(llava-next) 기반 face anomaly, texture artifact, compression artifact 분석
2. **Audio Forensics Agent** -- MFCC, spectral centroid, ZCR 기반 TTS/voice cloning 탐지
3. **Biological Signal Agent** -- rPPG 심박 추출(CHROM), 눈 깜빡임 EAR 분석, 생리학적 정상 범위 검증
4. **SynthID Detector** -- DCT/FFT/LSB/statistical/noise pattern 5종 워터마크 탐지
5. **OCR Agent** -- 텍스트 포렌식
6. **Text Forensics Agent** -- 텍스트 조작 탐지
7. **Cross-Modal Verification** -- A/V sync (lip-sync correlation, speaker consistency via Resemblyzer)

### ADAG Red Team Modules (4종)

1. **BiologicalSignalInjector** -- 가짜 rPPG/blink 패턴 주입으로 생체신호 탐지 우회 테스트
2. **GANFingerprintDisruptor** -- FFT masking, camera ISP simulation, JPEG naturalization으로 GAN fingerprint 교란
3. (추가 2개 모듈 -- adversarial perturbation 및 cross-modal attack)

### 기술 스택

- **Backend**: FastAPI + asyncio task queue (priority-based, max 4 workers)
- **Frontend**: Gradio UI
- **State Management**: `DetectionState` TypedDict with LangGraph StateGraph
- **Audit**: JSONL 기반 audit logging + AI 기본법 compliance report
- **Serialization**: numpy -> Python native type 재귀 변환 유틸리티

---

## 2. Google ADK (Agent Development Kit)

### 개요

Google ADK는 Google이 2025년에 공개한 agent development framework로, Gemini 모델 계열에 최적화된 multi-agent orchestration 환경을 제공한다. Agent 간 tool sharing, sub-agent delegation, session management, 그리고 Vertex AI와의 native integration이 핵심 특징이다. `AgentEngine` 클래스를 통해 agent를 정의하고, `ToolSet`으로 외부 API 및 function call을 관리하며, `Runner`를 통해 multi-turn conversation과 agent 간 handoff를 처리한다. Agent hierarchy를 tree 구조로 구성할 수 있어 복잡한 workflow를 declarative하게 표현할 수 있다.

### TruthLens 통합 방법론

TruthLens의 현행 LangGraph `StateGraph`를 ADK의 multi-agent tree 구조로 재구성하는 방식으로 통합할 수 있다. 구체적으로:

- **Root Agent**: `TruthLensCoordinator`를 root agent로 설정하여 전체 detection flow를 관장
- **Sub-Agent Delegation**: 현재 7개 detection agent(visual, audio, biological, SynthID, OCR, text forensics, cross-modal)를 각각 ADK sub-agent로 등록하고, root agent가 media type에 따라 적절한 sub-agent에 delegation
- **Tool Integration**: BiologicalSignalDetector, AVSyncAnalyzer, SynthIDDetector 등을 ADK `Tool`로 래핑하여 agent가 직접 호출
- **Session State**: LangGraph의 `DetectionState` TypedDict를 ADK session state로 마이그레이션하여 agent 간 상태 공유

```python
# 통합 예시: ADK Sub-Agent로 Visual Forensics 등록
from google.adk import Agent, Tool

visual_forensics_tool = Tool(
    name="vlm_frame_analysis",
    func=vlm_analyzer.analyze_frame_sequence,
    description="VLM 기반 프레임 시퀀스 분석"
)

visual_agent = Agent(
    name="VisualForensicsExpert",
    model="gemini-2.0-flash",  # 또는 Ollama proxy
    tools=[visual_forensics_tool],
    sub_agents=[...]
)
```

### 장점

- Google Cloud / Vertex AI 생태계와의 seamless integration으로 production deployment 용이
- Agent hierarchy 기반 구조적 workflow 관리로 TruthLens의 복잡한 detection pipeline을 명확하게 표현 가능
- Built-in session management가 LangGraph의 checkpointer 역할을 대체하며 numpy serialization 문제 회피 가능
- Tool sharing 메커니즘으로 detection agent 간 도구 재사용 효율 향상

### 단점

- Gemini 모델 중심 설계로 TruthLens의 Ollama 기반 local LLM/VLM serving과 직접적으로 호환되지 않음 -- custom model adapter 구현 필요
- Google Cloud 종속성이 강해 on-premise 또는 air-gapped 환경 배포에 제약
- ADK의 agent 간 통신 패턴이 TruthLens의 `StateGraph` 기반 데이터 흐름과 근본적으로 다른 패러다임이므로 마이그레이션 비용이 높음
- CrewAI/AutoGen과의 공존이 어렵고 전면 교체에 가까운 작업량 필요

### Detection 역량 향상 효과

Gemini의 multimodal 능력을 활용한 visual forensics 품질 향상은 기대할 수 있으나, 핵심 detection 알고리즘(rPPG CHROM, EAR, FFT watermark)은 전통적 신호처리 기법으로 agent framework 교체로는 향상되지 않는다. **Orchestration 개선 효과는 있으나 핵심 탐지력 향상은 제한적**이다.

---

## 3. OpenAI Agents SDK

### 개요

OpenAI Agents SDK는 OpenAI가 제공하는 lightweight agent framework로, `Agent`, `Handoff`, `Guardrails`, `Tracing`의 4가지 핵심 primitive를 중심으로 설계되어 있다. Agent 간 handoff를 통해 task를 위임하고, input/output guardrails로 safety boundary를 설정하며, built-in tracing으로 agent execution의 전 과정을 추적할 수 있다. Runner를 통한 agent loop 관리, tool call의 자동 parsing, 그리고 streaming 지원이 특징이다. Python-first 설계로 기존 codebase에 점진적으로 도입하기 용이하다.

### TruthLens 통합 방법론

TruthLens의 현행 CrewAI verdict system과 AutoGen debate system을 OpenAI Agents SDK의 handoff 메커니즘으로 통합하는 것이 가장 자연스러운 접근이다:

- **Agent Handoff Chain**: `VisualForensicsAgent -> AudioForensicsAgent -> BiometricAgent -> ChiefAnalyst` 순서로 handoff chain 구성, 각 agent가 분석 결과를 enriched context와 함께 다음 agent에 전달
- **Guardrails 적용**: Output guardrail로 verdict format 검증 (`REAL|FAKE|UNCERTAIN` + confidence 0.0-1.0), input guardrail로 악의적 media injection 방지
- **Adversarial Debate 대체**: Prosecutor/Defense/Judge 3-agent debate를 handoff 기반으로 재구현하되, guardrails로 각 agent의 역할 일탈 방지
- **Tracing Integration**: `audit_logger` 시스템과 OpenAI tracing을 연동하여 AI 기본법 compliance 추적 강화

```python
from openai_agents import Agent, Handoff, OutputGuardrail

prosecutor = Agent(
    name="Prosecutor",
    instructions="딥페이크 FAKE 주장 전담...",
    handoff_to=[Handoff(target=defense_agent)]
)

verdict_guardrail = OutputGuardrail(
    validator=lambda output: "VERDICT:" in output and "CONFIDENCE:" in output
)

judge = Agent(
    name="Judge",
    instructions="최종 판결...",
    output_guardrails=[verdict_guardrail]
)
```

### 장점

- Guardrails 시스템이 TruthLens의 verdict 안정성을 크게 향상 -- 현재 LLM 출력 파싱 실패 시 fallback에 의존하는 문제 해결
- Tracing 기능이 AI 기본법 audit logging과 자연스럽게 연동되어 compliance 강화
- Handoff 패턴이 TruthLens의 sequential agent pipeline과 잘 매핑됨
- Lightweight 설계로 기존 LangGraph pipeline을 유지하면서 부분적 도입 가능

### 단점

- OpenAI API 종속성으로 local Ollama 기반 serving과 직접 호환 불가 -- OpenAI-compatible API proxy 필요
- CrewAI의 multi-expert deliberation 패턴(동시 토론)과 달리 handoff는 sequential 전달이므로 합의 도출 메커니즘이 약함
- VLM 기반 visual analysis에서 OpenAI 모델 사용 시 API 비용이 크게 증가하며, latency도 local inference 대비 불리
- 현재 TruthLens가 사용하는 CrewAI/AutoGen의 rich agent personality (backstory, goal) 수준의 agent customization이 제한적

### Detection 역량 향상 효과

Guardrails를 통한 verdict format 안정성 향상과 tracing을 통한 audit 강화는 유의미하다. 그러나 핵심 detection 알고리즘 자체의 정확도 향상에는 기여하지 않으며, **운영 안정성과 compliance 측면의 개선**이 주 효과이다.

---

## 4. Claude Agent SDK

### 개요

Claude Agent SDK (Anthropic)는 Claude 모델의 tool use, extended thinking (chain-of-thought reasoning), 그리고 computer use 기능을 활용한 agent 구축 framework이다. 핵심 차별점은 `extended thinking`으로, agent가 응답 전에 내부적으로 깊은 추론 과정을 거쳐 복잡한 문제에 대해 보다 정확한 판단을 내릴 수 있다는 점이다. Tool definition은 JSON Schema 기반으로 선언하며, multi-turn conversation에서 tool call과 사용자 응답을 자연스럽게 교차할 수 있다. `computer_use` 기능을 통해 GUI 기반 도구 조작도 가능하다.

### TruthLens 통합 방법론

Claude의 extended thinking을 TruthLens의 verdict decision-making에 활용하는 것이 가장 높은 ROI를 기대할 수 있는 통합 방향이다:

- **Chief Analyst 강화**: CrewAI의 `chief_analyst` role을 Claude extended thinking으로 대체 -- 다중 detection 결과(visual, audio, biological, SynthID, C2PA)를 종합할 때 내부 reasoning chain을 통해 보다 정교한 verdict 도출
- **Tool Use Integration**: 현행 detection agent들의 분석 함수를 Claude tool로 등록하여 모델이 필요에 따라 추가 분석 요청 가능

```python
# Claude Agent SDK tool 정의 예시
tools = [
    {
        "name": "analyze_biological_signals",
        "description": "rPPG 심박 및 눈 깜빡임 분석 실행",
        "input_schema": {
            "type": "object",
            "properties": {
                "video_path": {"type": "string"},
                "fps": {"type": "number"}
            },
            "required": ["video_path"]
        }
    },
    {
        "name": "detect_synthid_watermark",
        "description": "SynthID 워터마크 탐지",
        "input_schema": {
            "type": "object",
            "properties": {"file_path": {"type": "string"}},
            "required": ["file_path"]
        }
    }
]
```

- **XAI 설명 고도화**: 현행 template 기반 XAI explanation을 Claude의 structured reasoning으로 대체하여 자연어 기반 설명 품질 대폭 향상
- **Adversarial Reasoning**: AutoGen debate의 Judge 역할에 extended thinking을 적용하여 Prosecutor/Defense 양측 논거의 논리적 타당성을 깊이 있게 평가

### 장점

- Extended thinking이 ambiguous case에서의 verdict 정확도를 크게 향상할 수 있음 -- 현행 threshold 기반 fallback의 한계 극복
- Claude의 높은 instruction-following 능력으로 verdict format 준수율이 높아 parsing 실패 감소
- Tool use가 JSON Schema 기반으로 type-safe하여 기존 detection 함수와의 integration이 견고함
- 한국어 XAI 설명 생성 품질이 현행 Ollama 로컬 모델 대비 크게 우수

### 단점

- Anthropic API 종속으로 local/offline 운영 불가 -- TruthLens의 on-premise 배포 모델과 충돌
- API call당 비용이 발생하며, extended thinking 사용 시 token 소비가 크게 증가
- TruthLens의 실시간 분석 요구사항과 API latency 간 트레이드오프 존재
- Multi-agent orchestration 자체의 기능은 LangGraph/CrewAI 대비 제한적 -- 개별 agent 품질은 높으나 agent 간 협업 프레임워크는 별도 구축 필요

### Detection 역량 향상 효과

Extended thinking을 활용한 verdict decision의 정확도 향상이 가장 큰 기대 효과이다. 특히 ambiguous case(fusion score 0.35-0.65 구간)에서 현행 AutoGen debate + CrewAI fallback 조합보다 **단일 Claude extended thinking이 더 정확한 판정을 내릴 가능성이 높다**. XAI 설명 품질 향상도 실질적이다.

---

## 5. DSPy

### 개요

DSPy (Declarative Self-improving Python)는 Stanford NLP 연구실에서 개발한 framework로, LLM prompt를 수동으로 작성하는 대신 programmatic하게 최적화하는 패러다임을 제시한다. `Signature`로 input/output 스키마를 선언하고, `Module`로 LLM 호출 로직을 구성하며, `Teleprompter`(현재 `Optimizer`로 개칭)를 통해 few-shot example과 instruction을 자동 최적화한다. 핵심 아이디어는 "prompt engineering을 machine learning 문제로 전환"하는 것이다. `BootstrapFewShot`, `MIPRO`, `SignatureOptimizer` 등의 optimizer가 labeled example을 기반으로 최적 prompt를 탐색한다.

### TruthLens 통합 방법론

DSPy는 TruthLens의 LLM-dependent 컴포넌트들의 prompt를 체계적으로 최적화하는 데 가장 큰 가치를 제공한다:

- **VLM Prompt 최적화**: `VLMAnalyzer.analyze_frame()`의 deepfake detection prompt를 DSPy `Signature`로 정의하고, labeled deepfake/real 이미지 데이터셋을 사용해 자동 최적화

```python
import dspy

class DeepfakeFrameAnalysis(dspy.Signature):
    """Analyze a video frame for deepfake artifacts."""
    frame_description: str = dspy.InputField(desc="Base64 encoded frame image")
    face_anomalies_score: int = dspy.OutputField(desc="0-10 scale")
    texture_artifacts_score: int = dspy.OutputField(desc="0-10 scale")
    fake_probability: float = dspy.OutputField(desc="0.0-1.0")
    summary: str = dspy.OutputField(desc="Brief analysis summary")

class OptimizedVLMAnalyzer(dspy.Module):
    def __init__(self):
        self.analyzer = dspy.ChainOfThought(DeepfakeFrameAnalysis)

    def forward(self, frame_description):
        return self.analyzer(frame_description=frame_description)
```

- **Verdict Prompt 최적화**: CrewAI agent들의 `system_message`(현재 `agents_config.yaml`에 하드코딩)를 DSPy optimizer로 자동 tuning
- **Audio Analysis Heuristic 개선**: 현행 rule-based TTS 탐지 로직(`mfcc_std < 5.0 or zcr_std < 0.02`)을 DSPy로 학습 가능한 LLM 기반 판정으로 전환
- **ADAG Metric Integration**: ADAG red team test 결과를 DSPy evaluation metric으로 활용하여 adversarial robustness를 최적화 목표에 포함

### 장점

- 현행 수동 작성 prompt들의 성능을 data-driven으로 최적화 -- VLM prompt의 `fake_probability` 정확도 개선 잠재력이 매우 높음
- Ollama와 호환 가능한 LM provider 구조로 local serving 환경에서 바로 사용 가능
- 기존 코드 구조를 유지하면서 점진적으로 도입 가능 -- prompt 부분만 DSPy module로 교체
- 재현 가능한 prompt 최적화로 TruthLens 버전 간 성능 일관성 보장

### 단점

- 최적화를 위해 labeled deepfake/real 데이터셋이 필수적이며, 고품질 데이터 확보가 선행되어야 함
- VLM prompt 최적화 시 optimizer 실행에 수백~수천 회의 LLM 호출이 필요하여 최적화 비용이 높음
- Agent orchestration 기능이 전혀 없으므로 LangGraph/CrewAI/AutoGen을 대체할 수 없음 -- 보완적 역할만 수행
- Ollama local 모델의 제한된 instruction-following 능력으로 DSPy의 최적화 효과가 cloud LLM 대비 축소될 수 있음

### Detection 역량 향상 효과

**8개 framework 중 핵심 detection 정확도를 가장 직접적으로 향상시킬 수 있는 framework이다.** VLM prompt 최적화를 통한 visual forensics 정확도 향상, verdict prompt tuning을 통한 판정 일관성 개선이 기대된다. 특히 ADAG red team 결과를 피드백 루프로 활용하면 adversarial robustness까지 최적화할 수 있다.

---

## 6. MetaGPT

### 개요

MetaGPT는 multi-agent collaboration framework로, 소프트웨어 개발 프로세스의 SOP (Standard Operating Procedure)를 AI agent에 적용한 것이 핵심 아이디어이다. 각 agent에 명확한 `role`(Product Manager, Architect, Engineer, QA 등)을 부여하고, 역할 간 artifact 전달 규약을 정의하여 structured output을 주고받는다. `Environment` 개념으로 agent 간 공유 상태를 관리하고, `Action` 클래스로 agent의 행동을 캡슐화한다. 핵심은 "human-like SOP workflow를 agent 팀에 적용"하는 것이며, 각 agent가 다른 agent의 output을 검토(review)하는 메커니즘을 내장하고 있다.

### TruthLens 통합 방법론

MetaGPT의 SOP 기반 multi-role 구조를 TruthLens의 detection pipeline에 적용:

- **Role 정의**: 현행 CrewAI의 4개 agent role을 MetaGPT `Role` 클래스로 재구현하되, SOP workflow에 맞는 artifact 전달 체계를 정의
  - `ForensicAnalyst` (Visual + Audio 분석 수행) -> `BiometricSpecialist` (생체신호 검증) -> `EvidenceReviewer` (증거 검토 및 반론) -> `ChiefJudge` (최종 판정)
- **Action 기반 분석**: 각 detection 모듈을 MetaGPT `Action`으로 캡슐화

```python
from metagpt.roles import Role
from metagpt.actions import Action

class AnalyzeBiologicalSignals(Action):
    name: str = "AnalyzeBiologicalSignals"

    async def run(self, video_path: str, fps: float):
        detector = BiologicalSignalDetector()
        frames = load_frames(video_path)
        blink = detector.analyze_eye_blinks(frames, fps)
        rppg = detector.extract_rppg_signal(frames, fps)
        return {"blink": blink, "rppg": rppg}

class BiometricSpecialist(Role):
    name: str = "BiometricSpecialist"
    profile: str = "Biometric Signal Analyst"
    actions: list = [AnalyzeBiologicalSignals]
```

- **SOP Workflow**: 분석 -> 교차 검증 -> 반론 -> 합의의 4단계 SOP를 정의하여 현행 `fusion -> autogen_debate -> verdict` 구간을 대체
- **Environment 공유 상태**: `DetectionState`를 MetaGPT `Environment`의 shared memory로 매핑

### 장점

- SOP 기반 구조적 workflow가 TruthLens의 forensic analysis 프로세스와 개념적으로 잘 부합 -- "분석 -> 검토 -> 반론 -> 판정"의 자연스러운 흐름
- Role 간 artifact review 메커니즘이 현행 CrewAI의 단순 deliberation보다 체계적인 교차 검증 제공
- Action 캡슐화로 detection 모듈의 재사용성과 테스트 용이성 향상
- Human-readable SOP 정의로 detection pipeline의 투명성과 감사 가능성(auditability) 강화

### 단점

- MetaGPT는 소프트웨어 개발 workflow에 특화되어 있어 forensic analysis domain에 직접 적용하면 불필요한 추상화(PRD, Design Doc 등)가 발생
- 무거운 framework 구조로 TruthLens의 lightweight FastAPI + async task queue 아키텍처와 overhead 측면에서 미스매치
- LangGraph의 conditional routing(media type별 분기)을 MetaGPT에서 자연스럽게 표현하기 어려움
- 현재 활발한 개발 중이나 production 안정성이 CrewAI/AutoGen 대비 검증 부족

### Detection 역량 향상 효과

교차 검증 메커니즘을 통한 false positive/negative 감소 가능성은 있으나, 핵심 detection 알고리즘 자체의 개선은 없다. **프로세스 품질 향상을 통한 간접적 탐지력 개선** 수준이며, framework 교체 비용 대비 효과가 제한적이다.

---

## 7. CAMEL-AI / OWL

### 개요

CAMEL-AI (Communicative Agents for "Mind" Exploration of Large Language Models)는 agent 간 autonomous cooperation을 핵심으로 하는 framework이다. OWL (Optimized Workforce Learning)은 CAMEL-AI의 확장으로, multi-agent 자율 협업을 위한 최적화된 워크포스 구성을 지원한다. 핵심 메커니즘은 `RolePlaying` 세션으로, 두 agent(user agent, assistant agent)가 task를 자율적으로 분해하고 순차적으로 해결하는 것이다. `Society` 모듈은 다수의 agent를 그룹화하여 collaborative task completion을 orchestrate한다. Agent 간 communication은 structured message passing으로 이루어지며, task decomposition과 assignment이 자동화되어 있다.

### TruthLens 통합 방법론

CAMEL-AI/OWL의 autonomous cooperation을 TruthLens의 adversarial testing 및 detection pipeline 개선에 활용:

- **ADAG Red Team 자동화**: 현행 ADAG 모듈들(BiologicalSignalInjector, GANFingerprintDisruptor)을 CAMEL-AI agent로 래핑하여 자율적 adversarial attack -> detection -> feedback loop 구축

```python
from camel.agents import RolePlaying
from camel.messages import BaseMessage

# Red Team Agent가 자율적으로 attack 전략 수립 및 실행
red_team_session = RolePlaying(
    assistant_role_name="RedTeam_Attacker",
    assistant_agent_kwargs={"model_type": "ollama/llama3.2:3b"},
    user_role_name="Detection_Evaluator",
    task_prompt="TruthLens의 biological signal detector를 우회하는 최적의 rPPG injection 파라미터를 찾아라"
)
```

- **Cross-Modal Attack Discovery**: OWL의 multi-agent society를 구성하여 visual + audio + biological 채널을 동시에 공격하는 cross-modal adversarial strategy를 자율적으로 탐색
- **Detection Agent 협업 강화**: 현행 순차적 pipeline(visual -> audio -> biological)을 CAMEL-AI의 parallel cooperative 패턴으로 전환하여 agent 간 intermediate result 공유를 통한 adaptive analysis 구현
- **Continuous Improvement Loop**: 탐지 실패 케이스를 자동 수집하여 CAMEL-AI agent가 자율적으로 원인 분석 및 개선안 도출

### 장점

- Autonomous cooperation이 ADAG red team testing의 자동화에 매우 적합 -- 수동 파라미터 조정 없이 agent가 최적 attack vector 탐색
- Agent 간 자율적 task decomposition이 새로운 deepfake 유형 대응에서의 적응성(adaptability) 향상
- RolePlaying 패턴이 현행 AutoGen의 Prosecutor/Defense debate와 유사하여 자연스러운 전환 가능
- Open-source이며 다양한 LLM backend 지원으로 Ollama와 호환 가능

### 단점

- Agent의 자율성이 높아 예측 불가능한 행동이 발생할 수 있으며, forensic analysis의 reproducibility와 상충
- 자율적 task decomposition의 overhead로 단순한 detection pipeline에서는 오히려 latency 증가
- TruthLens의 deterministic pipeline(preprocess -> visual -> audio -> biological -> fusion -> verdict)과 CAMEL-AI의 emergent behavior 패턴 간 근본적 패러다임 차이
- Community 규모가 작고 enterprise production 사례가 제한적이며 장기 유지보수 리스크 존재

### Detection 역량 향상 효과

ADAG red team testing 자동화를 통한 **adversarial robustness의 체계적 향상**이 가장 큰 기대 효과이다. Agent가 자율적으로 새로운 attack vector를 발견하고 이에 대한 방어를 강화하는 continuous improvement loop는 TruthLens의 장기적 탐지력 향상에 기여한다. 다만 core detection pipeline에 직접 적용하는 것은 안정성 리스크가 있다.

---

## 8. LlamaIndex Workflows

### 개요

LlamaIndex Workflows는 event-driven architecture 기반의 agent orchestration framework로, `Step`과 `Event`를 핵심 primitive로 사용한다. 각 step은 특정 event를 consume하고 새로운 event를 emit하는 방식으로 workflow를 구성한다. RAG (Retrieval-Augmented Generation) pipeline과의 native integration이 최대 강점이며, document indexing, vector search, query engine을 workflow step으로 자연스럽게 포함할 수 있다. `Context` 객체를 통한 step 간 상태 공유, concurrent step execution, 그리고 streaming event 처리를 지원한다.

### TruthLens 통합 방법론

LlamaIndex Workflows의 event-driven 구조와 RAG 기능을 TruthLens에 통합:

- **Knowledge Base 구축**: 딥페이크 탐지 관련 학술 논문, 기법 데이터베이스, 과거 분석 사례를 LlamaIndex로 인덱싱하여 detection agent들이 참조할 수 있는 forensic knowledge base 구축

```python
from llama_index.core.workflow import Workflow, StartEvent, StopEvent, step, Event, Context

class DetectionResultEvent(Event):
    visual_score: float
    audio_score: float
    biological_score: float

class ForensicKnowledgeQuery(Event):
    query: str
    evidence_context: dict

class TruthLensWorkflow(Workflow):
    @step
    async def analyze_visual(self, ctx: Context, ev: StartEvent) -> DetectionResultEvent:
        vlm_analyzer = VLMAnalyzer()
        result = await vlm_analyzer.analyze_frame_sequence(ev.frames)
        # RAG로 유사 사례 검색
        similar_cases = self.query_engine.query(
            f"deepfake with fake_probability {result['fake_probability']:.2f}"
        )
        await ctx.set("visual_result", result)
        await ctx.set("similar_cases", similar_cases)
        return DetectionResultEvent(visual_score=result["fake_probability"], ...)

    @step
    async def verdict_with_rag(self, ctx: Context, ev: DetectionResultEvent) -> StopEvent:
        similar_cases = await ctx.get("similar_cases")
        # 유사 사례 기반 verdict refinement
        ...
```

- **Event-Driven Detection Pipeline**: LangGraph의 `StateGraph`를 LlamaIndex의 event-driven workflow로 재구현하여 더 유연한 agent 간 통신 패턴 지원
- **Case-Based Reasoning**: 과거 탐지 사례를 vector DB에 저장하고, 새로운 미디어 분석 시 유사 사례를 검색하여 verdict 정확도 향상
- **Real-time Streaming**: event-driven 구조를 활용하여 Gradio UI에 detection 진행 상황을 실시간 streaming

### 장점

- RAG 기반 forensic knowledge base가 detection agent의 판단 근거를 풍부하게 하여 XAI 설명 품질 향상
- Event-driven 구조가 TruthLens의 async task queue와 자연스럽게 통합 가능
- Case-based reasoning으로 경험적 학습 효과 -- 과거 분석 사례가 축적될수록 verdict 정확도 향상
- LlamaIndex의 다양한 data connector로 새로운 forensic 데이터 소스 추가가 용이

### 단점

- RAG의 effectiveness는 forensic knowledge base의 품질과 규모에 크게 의존하며 초기 구축 비용이 높음
- Event-driven 패턴이 TruthLens의 현행 linear pipeline(`StateGraph`)보다 디버깅과 reasoning trace 추적이 복잡
- Vector DB 의존성 추가로 인프라 복잡도 증가 (현행 TruthLens는 DB 없이 운영)
- Multi-agent deliberation (CrewAI, AutoGen)의 직접적 대체 수단이 없어 별도 통합 필요

### Detection 역량 향상 효과

Case-based reasoning을 통한 **verdict 정확도의 점진적 향상**이 핵심 기대 효과이다. 과거 분석 사례에서 유사 패턴을 검색하여 판정에 참조하는 것은 특히 edge case 처리에서 유효하다. Forensic knowledge base를 통한 XAI 설명의 학술적 근거 보강도 가치 있다. 다만 핵심 signal processing 기반 탐지(rPPG, FFT)에는 영향이 없다.

---

## 9. Microsoft Agent Framework (Semantic Kernel / AutoGen Studio)

### 개요

Microsoft Agent Framework은 Semantic Kernel과 AutoGen(현재 AG2로 evolution)을 핵심으로 하는 enterprise-grade agent platform이다. Semantic Kernel은 plugin 기반 architecture로 LLM function을 orchestrate하며, `Planner`를 통해 자동 plan 생성 및 실행을 지원한다. AutoGen Studio는 visual agent workflow designer로, no-code/low-code 환경에서 multi-agent 시스템을 구축할 수 있다. Azure AI와의 deep integration, enterprise governance (role-based access, audit trail, compliance), 그리고 .NET/Python dual-stack 지원이 특징이다. 특히 AutoGen의 `GroupChat` 패턴은 TruthLens가 이미 활용 중인 adversarial debate의 원형이다.

### TruthLens 통합 방법론

TruthLens는 이미 AutoGen을 adversarial debate에 사용 중이므로, 이를 확장하여 Semantic Kernel + AutoGen Studio의 enterprise 기능을 추가 도입하는 것이 자연스러운 진화 경로이다:

- **AutoGen 업그레이드**: 현행 AutoGen 3-agent debate(Prosecutor/Defense/Judge)를 AG2의 최신 `GroupChat` 패턴으로 업그레이드하여 보다 sophisticated한 debate flow 구현

```python
# 현행 agents_config.yaml 기반 AutoGen 설정을 Semantic Kernel plugin으로 래핑
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion

kernel = Kernel()
kernel.add_service(OllamaChatCompletion(
    ai_model_id="llama3.2:3b",
    host="http://localhost:11434"
))

# Detection 함수를 Semantic Kernel plugin으로 등록
@kernel.function(name="analyze_biological_signals")
async def bio_analysis(video_path: str):
    detector = BiologicalSignalDetector()
    frames = load_frames(video_path)
    return detector.analyze_eye_blinks(frames)
```

- **Enterprise Governance 추가**: Semantic Kernel의 filter/middleware 시스템으로 AI 기본법 compliance check를 pipeline 레벨에서 강제
- **Planner 활용**: 미지의 media type이나 새로운 deepfake 기법 대응 시 Semantic Kernel Planner가 자동으로 적절한 detection strategy 수립
- **AutoGen Studio 대시보드**: detection pipeline의 agent flow를 visual하게 모니터링하고, non-developer stakeholder도 workflow를 이해하고 조정할 수 있는 GUI 환경 제공

### 장점

- 이미 AutoGen을 사용 중이므로 migration cost가 8개 framework 중 가장 낮음
- Enterprise governance 기능이 AI 기본법 compliance 요구사항과 직접적으로 매핑
- Semantic Kernel의 Ollama connector로 local LLM serving 호환 -- 기존 인프라 유지
- AutoGen Studio의 visual workflow designer로 detection pipeline 관리 접근성 향상
- Azure AI와의 통합 경로가 있어 추후 cloud scale-out 시 유리

### 단점

- Semantic Kernel + AutoGen의 조합이 무거워 현행 lightweight FastAPI + LangGraph 대비 resource overhead 증가
- Semantic Kernel의 Planner가 detection domain에서 reliable한 plan을 생성하려면 상당한 domain-specific 커스터마이징 필요
- AutoGen Studio의 visual designer는 개발 편의성은 높으나, 복잡한 conditional routing(media type별 분기)의 표현력이 LangGraph 대비 부족할 수 있음
- Microsoft ecosystem 의존도가 높아지며, 특정 기능은 Azure 종속적

### Detection 역량 향상 효과

AutoGen debate의 고도화와 Semantic Kernel planner를 통한 **adaptive detection strategy**가 주 효과이다. 특히 새로운 deepfake 기법이 등장했을 때 planner가 기존 detection agent들을 재조합하여 대응 전략을 자동 수립하는 능력은 유망하다. Enterprise governance를 통한 **audit 및 compliance 강화**도 실질적 가치가 있다.

---

## 10. 종합 평가 테이블

### 10.1 Detection 역량 향상 평가

| Framework | Core Detection 정확도 향상 | Verdict 판정 개선 | Adversarial Robustness | XAI 설명 품질 | 종합 탐지력 등급 |
|-----------|:---:|:---:|:---:|:---:|:---:|
| **Google ADK** | LOW | MEDIUM | LOW | MEDIUM | C+ |
| **OpenAI Agents SDK** | LOW | MEDIUM | LOW | MEDIUM | C+ |
| **Claude Agent SDK** | LOW | **HIGH** | LOW | **HIGH** | B+ |
| **DSPy** | **HIGH** | **HIGH** | **HIGH** | MEDIUM | **A** |
| **MetaGPT** | LOW | MEDIUM | LOW | LOW | C |
| **CAMEL-AI/OWL** | MEDIUM | LOW | **HIGH** | LOW | B- |
| **LlamaIndex Workflows** | MEDIUM | MEDIUM | LOW | **HIGH** | B |
| **MS Agent Framework** | LOW | MEDIUM | MEDIUM | MEDIUM | B- |

### 10.2 통합 실현 가능성 평가

| Framework | Ollama 호환 | 기존 코드 호환 | Migration 비용 | Production 안정성 | 실현 가능성 등급 |
|-----------|:---:|:---:|:---:|:---:|:---:|
| **Google ADK** | LOW | LOW | HIGH | MEDIUM | D+ |
| **OpenAI Agents SDK** | LOW | MEDIUM | MEDIUM | HIGH | C+ |
| **Claude Agent SDK** | LOW | MEDIUM | MEDIUM | HIGH | C+ |
| **DSPy** | **HIGH** | **HIGH** | **LOW** | HIGH | **A** |
| **MetaGPT** | MEDIUM | LOW | HIGH | LOW | D+ |
| **CAMEL-AI/OWL** | MEDIUM | MEDIUM | MEDIUM | LOW | C |
| **LlamaIndex Workflows** | **HIGH** | MEDIUM | MEDIUM | HIGH | B+ |
| **MS Agent Framework** | **HIGH** | **HIGH** | **LOW** | **HIGH** | **A** |

### 10.3 TruthLens Core Detection 강화 여부 최종 판정

| Framework | Core Detection 강화 | 판정 근거 |
|-----------|:---:|------|
| **Google ADK** | **NO** | Orchestration 개선만 가능, detection 알고리즘에 직접적 기여 없음 |
| **OpenAI Agents SDK** | **NO** | Guardrails/Tracing은 운영 안정성 개선이지 탐지력 향상이 아님 |
| **Claude Agent SDK** | **YES (부분적)** | Extended thinking으로 ambiguous case verdict 정확도 향상 가능, 단 API 종속 |
| **DSPy** | **YES (핵심)** | VLM prompt 최적화로 detection 정확도 직접 향상, ADAG 피드백 루프와 시너지 |
| **MetaGPT** | **NO** | SOP 프로세스 개선은 가능하나 핵심 탐지 알고리즘과 무관 |
| **CAMEL-AI/OWL** | **YES (간접적)** | Red team 자동화로 adversarial robustness 향상, 장기적 탐지력 강화 |
| **LlamaIndex Workflows** | **YES (점진적)** | Case-based reasoning으로 경험 축적 기반 verdict 정확도 점진 향상 |
| **MS Agent Framework** | **YES (부분적)** | Adaptive detection strategy 자동 수립 + 현행 AutoGen debate 고도화 |

---

## 11. 권장 통합 로드맵

TruthLens의 현행 아키텍처와의 호환성, detection 역량 향상 효과, 구현 비용을 종합 고려한 단계적 통합 로드맵을 제시한다.

### Phase 1: 즉시 도입 (1-2개월)

| 우선순위 | Framework | 적용 영역 | 기대 효과 |
|:---:|-----------|-----------|-----------|
| 1 | **DSPy** | VLM prompt 최적화, verdict prompt tuning | Detection 정확도 직접 향상 |
| 2 | **MS Agent Framework (AutoGen 업그레이드)** | 현행 AutoGen debate 고도화 | Adversarial debate 품질 향상, governance 강화 |

### Phase 2: 중기 도입 (3-6개월)

| 우선순위 | Framework | 적용 영역 | 기대 효과 |
|:---:|-----------|-----------|-----------|
| 3 | **LlamaIndex Workflows** | Forensic knowledge base + case-based reasoning | 경험 축적 기반 verdict 개선 |
| 4 | **CAMEL-AI/OWL** | ADAG red team testing 자동화 | Adversarial robustness 체계적 강화 |

### Phase 3: 선택적 도입 (6개월 이후)

| 우선순위 | Framework | 적용 영역 | 조건 |
|:---:|-----------|-----------|------|
| 5 | **Claude Agent SDK** | XAI 설명 생성 + Chief Analyst verdict | Cloud API 사용이 허용되는 deployment 환경 |
| 6 | **OpenAI Agents SDK** | Guardrails 기반 output validation | OpenAI API 사용이 허용되는 경우 |

### 도입 비추천

| Framework | 사유 |
|-----------|------|
| **Google ADK** | Gemini 종속, Ollama 비호환, 전면 재구축 필요 |
| **MetaGPT** | SW 개발 도메인 특화, forensic 적용 시 overhead 과다, production 미검증 |

---

> **결론**: TruthLens의 핵심 탐지력 향상을 위해서는 **DSPy를 통한 prompt 최적화**가 가장 높은 ROI를 제공하며, 기존 인프라 호환성을 유지하면서 **MS Agent Framework(AutoGen 업그레이드)**로 adversarial debate를 고도화하는 것이 현실적으로 가장 효과적인 전략이다. LlamaIndex Workflows의 RAG 기반 case-based reasoning과 CAMEL-AI/OWL의 red team 자동화는 중기적으로 TruthLens의 지속적 성장을 뒷받침할 보완재로 도입을 권장한다.


아래 4개의 URL은 모두 Deep Fake 영상이며, 이전에 테스트 시 Deepfake 영상임을 탐지하였는데, 현재는 모두 판독 불가(UNCERTAIN)로만 판정하고 있습니다.
CRUD를 구현한 후 이러한 현상이 나오고 있으며, 현재 LLM 모듈을 변경한 것 이외에는 없습니다.
판독과정의 워크플로우가 잘못된 것인지, LLM에 학습된 dataset이 없어서 그러한 것인지 분석을 해 주시오.
https://www.youtube.com/watch?v=x-emzK0sDkA
https://www.youtube.com/shorts/7-4QEinx930
https://www.youtube.com/watch?v=7akzhpx0EIU
https://www.youtube.com/watch?v=t6dcyyrBn0Y
https://www.youtube.com/shorts/XXb21y7vAVM
https://www.youtube.com/watch?v=H4Xmy3-XK-U

https://www.youtube.com/watch?v=JrhbioZ37zM

https://www.youtube.com/shorts/bawFou35mOQ

대시보드의 모든 메뉴와 연동하는 워크스페이스의 모든 세션에 대해서 정밀하게 분석 후 사용자 가이드를 문어체를 사용해서 작성하시오.
출력 파일 ; TruthLens_Users_Guide.md
Agent Settings, AutoGen Debate System, LLM / Ollama Settings, ADAG Red Team 에 대해서는 설정되는 파라메타 값이 의미하는 바도 정확히 명시해 주시오.
모든 구현이 완료되면 README.md 파일도 업데이트 시켜 주시오. Update; March 6,2026 / Editor; Brian Lee

아래 내용을 참고하여 TruthLens 소개용 웹 페이지를 구현해 주시오.
Project Folder; ~/ai_project/TruthLens/
- 참고 문서; ~/ai_project/TruthLens/TruthLens_Users_Guide.md,  ~/ai_project/TruthLens/README.md
- Frontend Side Bar Menu & Workspace
Reference Design & Style;  ~/ai_project/webpage_truthlens/



첨부 문서를 docx 포맷으로 변환시켜 주시오.
대 제목; font 16 size, bold, dark blue
중 제목; font 14 size, bold, dark blue
소 제목; font 12 size, bold, dark blue
표 ; 깔끔하게 정리하시오.

분석의 미어어 분석 워크스페이스에 분석할려는 URL을 입력하면 아래에 모달창을 만들어서 영상 이미지를 미리 보기 할 수 있도록 구현해 주시오. 화면 사이즈는 맨 위의 '파일을 드래그하거나 클릭하여 업로드' 창의 넓이와 동일하게 하시오.


/home/ubuntu-02/Downloads 의 모든 *.txt 파일을 검색 후 /home2/txt/ 폴더로 copy 하시오
동일한 파일의 경우 최종 수정일 기준으로 카피하시오

/home/ubuntu-02/Downloads 의 모든 *.md 파일을 검색 후 /home2/md/ 폴더로 copy 하시오     
동일한 파일의 경우 최종 수정일 기준으로 카피하시오 

/home/ubuntu-02/Downloads 의 모든 *.odp 파일을 검색 후 /home2/odp/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오

/home/ubuntu-02/Downloads 의 모든 *.ods 파일을 검색 후 /home2/ods/ 폴더로 copy 하시오
동일한 파일의 경우 최종 수정일 기준으로 카피하시오 

/home/ubuntu-02/Documents 의 모든 *.ods 파일을 검색 후 /home2/ods/ 폴더로 copy 하시오
동일한 파일의 경우 최종 수정일 기준으로 카피하시오 

/home/ubuntu-02/Downloads 의 모든 *.odt 파일을 검색 후 /home2/odt/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오  

/home/ubuntu-02/Downloads 의 모든 *.pdf 파일을 검색 후 /home2/pdf/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오

/home/ubuntu-02/Documents 의 모든 *.pptx 파일을 검색 후 /home2/pptx/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오

/home/ubuntu-02/Downloads 의 모든 *.pptx 파일을 검색 후 /home2/pptx/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오

/home/ubuntu-02/Downloads 의 모든 *.txt 파일을 검색 후 /home2/txt/ 폴더로 copy 하시오   
동일한 파일의 경우 최종 수정일 기준으로 카피하시오















