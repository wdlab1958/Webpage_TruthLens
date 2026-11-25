> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens Multi-Agentic AI Framework 분석 및 개선 제안서

> **작성일:** 2026-03-19
> **기준 버전:** TruthLens v3.0.0 (Rev 3.0)
> **참조 자료:** `Multi_Agentic_AI_Frameworks_2026.xlsx` (35개 프레임워크 종합 리스트)

---

## 1. 현재 TruthLens 구현 현황

### 1.1 적용된 Multi-Agent AI Framework

| # | Framework | 카테고리 | 역할 | 코드 위치 | 상태 |
|---|-----------|----------|------|-----------|------|
| 1 | **LangGraph** (LangChain) | A: Production Core | 핵심 오케스트레이션 (30개 노드 StateGraph) | `agents/langgraph_orchestrator.py` | ✅ 완전 가동 |
| 2 | **CrewAI** | A: Production Core | 다중 전문가 합의 심의 (12 에이전트) | `agents/crewai_verdict.py` | ✅ 완전 가동 |
| 3 | **AutoGen (AG2)** | A: Production Core | 적대적 토론 (검사/변호/판사 + GroupChat) | `agents/autogen_debate.py` | ✅ 완전 가동 |
| 4 | **LangChain** | A: Production Core | 인프라 (메시지 타입, Ollama 연동) | requirements.txt 의존성 | ✅ 기반 의존성 |

### 1.2 현재 아키텍처 개요

```
입력 미디어 (이미지/비디오/오디오)
    │
    ▼
┌─────────────────────────────────────────────────┐
│         LangGraph StateGraph Orchestrator        │
│              (30개 탐지 노드)                      │
│                                                   │
│  preprocess → parallel_analysis (4개 동시)         │
│      → few_shot → fusion → ocr_text              │
│      → cross_modal → xai → verdict               │
│      → c2pa → synthid → forensic_tracking        │
│                                                   │
│  [조건부 분기]                                     │
│  ├─ fusion_score 0.35~0.65 → AutoGen 토론        │
│  └─ 모호한 결과 → CrewAI 합의 심의                  │
└─────────────────────────────────────────────────┘
         │                          │
         ▼                          ▼
┌─────────────────┐    ┌─────────────────────────┐
│  AutoGen Debate  │    │     CrewAI Verdict       │
│  (3+6 에이전트)   │    │     (12 전문가)           │
│                   │    │                           │
│  • Prosecutor    │    │  • Visual Forensics      │
│  • Defense       │    │  • Audio Forensics       │
│  • Judge         │    │  • Biometric Analyst     │
│  + GroupChat 6   │    │  • Diffusion Model Det.  │
│    (도메인별)     │    │  • Frequency Domain      │
└─────────────────┘    │  • Lip-Sync Forensics    │
                        │  • Voice Clone Det.      │
                        │  • Adversarial Defense   │
                        │  • Legal Evidence        │
                        │  • Chief Analyst (종합)   │
                        └─────────────────────────┘
```

### 1.3 현재 강점

- **Graceful Degradation**: 프레임워크 미설치 시 자동 폴백 (단일 장애점 없음)
- **Hybrid Inference Engine**: Ollama(개발) / vLLM(운영) 런타임 전환
- **Checkpoint/Resume**: LangGraph MemorySaver로 중단/재개 가능
- **Human-in-the-Loop**: 저신뢰도(<40%) 결과에 인간 검토 분기
- **YAML 설정**: 100+ 파라미터 에이전트 커스터마이징

### 1.4 현재 미적용 프레임워크 (35개 중 31개)

엑셀 기준 **A: Production Core** 10개 중 **4개만 적용**, 나머지 6개 미적용:

| Framework | 미적용 상태 | 잠재적 가치 |
|-----------|------------|------------|
| Semantic Kernel | ❌ 미적용 | Azure 엔터프라이즈 통합 |
| Microsoft Agent Framework (MAF) | ❌ 미적용 | MCP/A2A 프로토콜 |
| OpenAI Agents SDK | ❌ 미적용 | Handoff 패턴, Guardrails |
| Google ADK | ❌ 미적용 | A2A 프로토콜, 멀티모달 네이티브 |
| Anthropic Agent SDK | ❌ 미적용 | MCP 원조, Tool-use-first |
| AWS Strands Agents SDK | ❌ 미적용 | OpenTelemetry Observability |

---

## 2. 추가 구현 권장 프레임워크 (우선순위별)

### 2.1 [P0 — 즉시 도입] DSPy: 자동 프롬프트 최적화 엔진

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★★☆, 23K Stars) |
| **개발사** | Stanford NLP |
| **핵심 기능** | LLM 추론 파이프라인 자동 최적화, Eval 기반 프롬프트 자동 튜닝 |

**TruthLens 적용 시나리오:**

TruthLens는 현재 CrewAI 12개 에이전트와 AutoGen 9개 에이전트의 시스템 프롬프트를 **수동으로** `agents_config.yaml`에 정의하고 있다. DSPy를 도입하면:

```python
# 현재: 수동 프롬프트 (agents_config.yaml)
visual_forensics_expert:
  role: "Visual Forensics Expert"
  goal: "Analyze visual artifacts in media..."  # 사람이 작성

# 개선: DSPy 자동 최적화
class VisualForensicsSignature(dspy.Signature):
    """Analyze visual forensic evidence for deepfake detection."""
    detection_results = dspy.InputField(desc="Raw detector outputs")
    verdict = dspy.OutputField(desc="REAL/FAKE with evidence")

optimized_module = dspy.BootstrapFewShot(
    metric=detection_accuracy_metric,
    max_bootstrapped_demos=8
).compile(VisualForensicsModule(), trainset=labeled_dataset)
```

**기대 효과:**
- CrewAI/AutoGen 에이전트 프롬프트 **자동 최적화** → 탐지 정확도 10-15% 향상 예상
- Eval 데이터셋 기반 **자동 A/B 테스트** → 최적 프롬프트 버전 선택
- 모델 변경(llama3.2 → qwen2.5) 시 프롬프트 **자동 재최적화**
- Fusion weight 자동 튜닝 (현재 수동: visual=0.313, audio=0.237, biological=0.45)

**구현 난이도:** ★★☆☆☆ (기존 파이프라인 변경 최소, 추가 모듈로 도입)
**예상 코드량:** ~500줄
**적용 파일:** `services/ai-core/src/agents/dspy_optimizer.py` (신규)

---

### 2.2 [P0 — 즉시 도입] LlamaIndex: RAG 기반 위협 인텔리전스

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★★★, 40K+ Stars) |
| **개발사** | LlamaIndex (Meta 지원) |
| **핵심 기능** | 시맨틱 인덱싱, 지속 메모리, 구조화/비구조화 데이터 RAG |

**TruthLens 적용 시나리오:**

현재 TruthLens의 `ThreatIntelPage.tsx`와 `FingerprintDBPage.tsx`가 대시보드에 존재하지만, **백엔드 지식 기반이 정적**이다. LlamaIndex를 도입하면:

```python
# 1) 딥페이크 기법 지식 베이스 RAG
from llama_index.core import VectorStoreIndex, Document

# 최신 딥페이크 기법 논문/보고서를 벡터 인덱싱
threat_index = VectorStoreIndex.from_documents([
    Document(text="LivePortrait: Portrait Animation with ONNX..."),
    Document(text="DiffusionFake: Zero-shot Diffusion Detection..."),
    Document(text="SeDID: Semantic Distillation Guided Diffusion..."),
])

# 2) CrewAI 에이전트에 RAG 컨텍스트 제공
query_engine = threat_index.as_query_engine()
rag_context = query_engine.query(
    f"What are known artifacts of {detected_tool_name} deepfake generation?"
)

# 3) 탐지 결과 → 지식 기반 교차 검증
crewai_verdict.deliberate(state, rag_context=rag_context)
```

**기대 효과:**
- 최신 딥페이크 도구(52종) 특성 DB를 **시맨틱 검색**으로 즉시 참조
- CrewAI 전문가 에이전트에 **도메인 지식 증강** → 판정 근거 강화
- Content Fingerprint DB와 연동 → 기존 사례 유사도 기반 판정
- `forensic_report` 생성 시 관련 선행 연구/사례 자동 인용

**구현 난이도:** ★★★☆☆ (기존 CrewAI와 연동 필요)
**예상 코드량:** ~800줄
**적용 파일:** `services/ai-core/src/agents/threat_knowledge_rag.py` (신규)

---

### 2.3 [P1 — 단기 도입] OpenAI Agents SDK: Handoff 패턴 + Guardrails

| 항목 | 내용 |
|------|------|
| **분류** | A: Production Core (★★★★☆, 11K Stars) |
| **개발사** | OpenAI |
| **핵심 기능** | Agent Handoff (제어 전환), Guardrails (I/O 검증), Tracing |

**TruthLens 적용 시나리오:**

현재 LangGraph의 노드 간 전환은 **정적 그래프 정의**에 의존한다. OpenAI Agents SDK의 Handoff 패턴을 도입하면 **동적 에이전트 위임**이 가능해진다:

```python
from agents import Agent, Runner, handoff, GuardrailFunctionOutput

# 동적 Handoff: 입력 특성에 따라 전문 에이전트로 위임
triage_agent = Agent(
    name="TruthLens Triage",
    handoffs=[
        handoff(audio_specialist, tool_name="route_to_audio",
                tool_description="Route to audio forensics when audio manipulation detected"),
        handoff(visual_specialist, tool_name="route_to_visual",
                tool_description="Route to visual forensics for image/video analysis"),
        handoff(multimodal_specialist, tool_name="route_to_multimodal",
                tool_description="Route when multiple modalities show anomalies"),
    ]
)

# Guardrails: 출력 검증 (hallucination 방지)
@output_guardrail
async def verify_evidence_citations(ctx, agent, output):
    """모든 판정에 구체적 증거 인용이 포함되었는지 검증"""
    if "evidence" not in output.lower():
        return GuardrailFunctionOutput(
            output_info={"reason": "판정에 증거 인용 누락"},
            tripwire_triggered=True
        )
```

**기대 효과:**
- **AdaptiveRouter** 기능을 Handoff 패턴으로 재구현 → 더 유연한 라우팅
- 에이전트 출력 **Guardrails** → Hallucination 방지, 증거 인용 강제
- **E2E Tracing** → 분석 파이프라인 전체 추적 (디버깅 + 감사)
- 100+ LLM Provider-Agnostic → 기존 Ollama/vLLM 인프라와 호환

**구현 난이도:** ★★★☆☆
**예상 코드량:** ~600줄
**적용 파일:** `services/ai-core/src/agents/handoff_router.py` (신규)

---

### 2.4 [P1 — 단기 도입] PydanticAI: Type-Safe 에이전트 I/O

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★★☆, 8K Stars) |
| **개발사** | Pydantic Team (Samuel Colvin) |
| **핵심 기능** | Pydantic 기반 구조화 I/O, Logfire 모니터링, Zero Magic |

**TruthLens 적용 시나리오:**

현재 LangGraph의 `DetectionState`는 `TypedDict`로 정의되어 있어 **런타임 타입 검증이 없다**. 또한 CrewAI/AutoGen 에이전트의 출력이 **비구조화 텍스트**로 반환되어 파싱 실패가 빈발한다:

```python
# 현재 문제: AutoGen Judge 출력 파싱
# 기대: "VERDICT:FAKE CONFIDENCE:0.85"
# 실제: "Based on my analysis... I believe VERDICT is FAKE with CONFIDENCE of about 0.85"
# → regex 파싱 실패 빈발

# 개선: PydanticAI 구조화 출력
from pydantic_ai import Agent as PydanticAgent
from pydantic import BaseModel

class ForensicVerdict(BaseModel):
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str]
    manipulation_type: str | None
    severity: Literal["low", "medium", "high", "critical"]

judge_agent = PydanticAgent(
    model="ollama:llama3.2:3b",
    result_type=ForensicVerdict,  # 구조화 출력 강제
    system_prompt="You are a forensic judge. Return structured verdict."
)

result = await judge_agent.run(debate_transcript)
# result.data → ForensicVerdict (타입 보장, 파싱 실패 없음)
```

**기대 효과:**
- AutoGen 판사 출력 **파싱 실패율 0%** (현재 추정 15-20% regex 실패)
- CrewAI 전문가 출력 **스키마 검증** → 누락 필드 방지
- LangGraph State에 **Pydantic 모델** 적용 → 런타임 타입 안전성
- **Logfire 통합** → 에이전트 성능 실시간 모니터링

**구현 난이도:** ★★☆☆☆ (기존 에이전트 래핑 방식)
**예상 코드량:** ~400줄
**적용 파일:** `services/ai-core/src/agents/structured_output.py` (신규)

---

### 2.5 [P1 — 단기 도입] Google ADK: A2A 프로토콜 + 멀티모달 네이티브

| 항목 | 내용 |
|------|------|
| **분류** | A: Production Core (★★★★☆, 15K Stars) |
| **개발사** | Google / DeepMind |
| **핵심 기능** | 계층적 에이전트 트리, A2A 프로토콜, 멀티모달 네이티브 |

**TruthLens 적용 시나리오:**

TruthLens의 가장 큰 아키텍처 제약은 **단일 서버 내 에이전트 실행**이다. Google ADK의 A2A(Agent-to-Agent) 프로토콜을 도입하면 **분산 에이전트 아키텍처**가 가능해진다:

```python
from google.adk import Agent, AgentTree
from google.adk.a2a import A2AServer, A2AClient

# TruthLens 에이전트 트리 구성
root_agent = Agent(
    name="TruthLens Orchestrator",
    sub_agents=[
        Agent(name="Visual Analysis Cluster",
              sub_agents=[face_detector, gan_fingerprint, frequency_analyzer]),
        Agent(name="Audio Analysis Cluster",
              sub_agents=[voice_clone_detector, lip_sync_analyzer]),
        Agent(name="Verdict Deliberation",
              sub_agents=[crewai_panel, autogen_debate]),
    ]
)

# A2A 프로토콜로 외부 에이전트와 협업
a2a_server = A2AServer(agent=root_agent, port=8001)

# 외부 팩트체크 에이전트와 연동
external_factcheck = A2AClient("factcheck-agent.example.com:8001")
cross_reference = await external_factcheck.send_task(
    "Verify claims in this media against known database"
)
```

**기대 효과:**
- **분산 배포**: Visual/Audio 분석 클러스터를 개별 GPU 서버에 배치 가능
- **A2A 프로토콜**: 외부 팩트체크/미디어 검증 에이전트와 **표준 프로토콜로 연동**
- **계층적 에이전트 트리**: 현재 평면적 LangGraph 노드를 계층적 구조로 재편
- **멀티모달 네이티브**: 이미지/오디오/비디오를 별도 전처리 없이 에이전트 입력으로 전달

**구현 난이도:** ★★★★☆ (아키텍처 변경 수반)
**예상 코드량:** ~1,200줄
**적용 파일:** `services/ai-core/src/agents/a2a_orchestrator.py` (신규)

---

### 2.6 [P2 — 중기 도입] Letta (MemGPT): 장기 메모리 시스템

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★☆☆, 12K Stars) |
| **개발사** | Letta Team (UC Berkeley 출신) |
| **핵심 기능** | Stateful LLM 장기 메모리, White-box 모델 불가지론 |

**TruthLens 적용 시나리오:**

현재 TruthLens의 에이전트는 **무상태(Stateless)**로, 분석 간 학습이 전이되지 않는다. Letta를 도입하면:

```python
from letta import create_client

client = create_client()

# 장기 메모리를 가진 탐지 에이전트
threat_memory_agent = client.create_agent(
    name="TruthLens Threat Memory",
    memory_blocks=[
        {"label": "known_tools", "value": "52종 딥페이크 생성 도구 특성 DB"},
        {"label": "past_detections", "value": "이전 분석 결과 패턴 축적"},
        {"label": "evasion_patterns", "value": "ADAG 테스트에서 발견된 우회 패턴"},
    ]
)

# 분석 수행 → 메모리 자동 업데이트
response = client.send_message(
    agent_id=threat_memory_agent.id,
    message="Analyze this detection result and update threat patterns: ..."
)
# 다음 분석 시 이전 패턴을 자동으로 참조
```

**기대 효과:**
- **누적 학습**: 분석할수록 탐지 정확도 향상 (적응형 임계값)
- **패턴 기억**: "이 유형의 딥페이크는 지난 10건 중 8건이 FAKE였다"
- **ADAG 피드백 통합**: 공격 패턴 → 장기 메모리 → 방어 강화 루프
- **사용자별 맞춤**: 특정 조직/사용자의 미디어 유형별 학습

**구현 난이도:** ★★★☆☆
**예상 코드량:** ~600줄
**적용 파일:** `services/ai-core/src/agents/persistent_memory.py` (신규)

---

### 2.7 [P2 — 중기 도입] smolagents (Hugging Face): 실시간 경량 에이전트

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★☆☆, 15K Stars) |
| **개발사** | Hugging Face |
| **핵심 기능** | 초경량 에이전트, 최소 코드, 코드 기반 에이전트 패턴 |

**TruthLens 적용 시나리오:**

`RealtimeMonitorPage.tsx`와 `realtime_pipeline.py`가 존재하지만, 실시간 파이프라인에서 LangGraph 전체 30노드를 실행하는 것은 **과도한 오버헤드**이다. smolagents를 도입하면:

```python
from smolagents import CodeAgent, tool

@tool
def quick_face_check(image_path: str) -> dict:
    """Run lightweight face artifact detection in <200ms"""
    return fast_detector.analyze(image_path)

@tool
def quick_audio_check(audio_path: str) -> dict:
    """Run lightweight voice clone detection in <300ms"""
    return fast_audio_detector.analyze(audio_path)

# 실시간 스트림용 초경량 에이전트
realtime_agent = CodeAgent(
    tools=[quick_face_check, quick_audio_check],
    model=local_ollama_model,
    max_steps=3,  # 최소 추론 단계
)

# < 500ms 실시간 판정
result = realtime_agent.run(
    "Check this video frame for deepfake artifacts"
)
```

**기대 효과:**
- **실시간 스트림 분석**: <500ms 응답 (현재 REALTIME 모드 목표)
- **Hugging Face 생태계**: Transformers 모델 직접 연동 (ONNX 최적화)
- **최소 오버헤드**: LangGraph 그래프 컴파일 없이 즉시 실행
- **엣지 디바이스**: 경량화로 모바일/IoT 탐지 가능성

**구현 난이도:** ★★☆☆☆
**예상 코드량:** ~400줄
**적용 파일:** `services/ai-core/src/agents/realtime_lightweight.py` (신규)

---

### 2.8 [P2 — 중기 도입] AWS Strands Agents SDK: 통합 Observability

| 항목 | 내용 |
|------|------|
| **분류** | A: Production Core (★★★☆☆, 5K Stars) |
| **개발사** | Amazon Web Services |
| **핵심 기능** | OpenTelemetry Observability, 모델 불가지론, 프로덕션 우선 |

**TruthLens 적용 시나리오:**

현재 TruthLens의 관찰성은 `audit_logger`와 `loguru` 로깅에 한정되어 있다. AWS Strands의 OpenTelemetry 통합을 도입하면:

```python
from strands import Agent
from strands.telemetry import OTelManager

# OpenTelemetry 자동 계측
otel = OTelManager(
    service_name="truthlens-detection",
    exporter="otlp",  # Jaeger, Grafana Tempo 등
    endpoint="http://localhost:4317"
)

# 기존 에이전트에 Observability 래핑
@otel.trace_agent
async def detect_with_tracing(media_path: str):
    with otel.span("langgraph_orchestration"):
        result = await detector.detect(media_path)

    with otel.span("crewai_deliberation"):
        verdict = await crewai.deliberate(result)

    # 자동 메트릭: 지연시간, 토큰 사용량, 에러율
    otel.record_metric("detection_confidence", verdict.confidence)
    otel.record_metric("total_tokens", result.token_usage)
```

**기대 효과:**
- **분산 트레이싱**: LangGraph → CrewAI → AutoGen 전체 흐름 시각화
- **성능 병목 식별**: 어느 노드가 느린지 Grafana 대시보드로 즉시 확인
- **토큰 비용 추적**: 에이전트별 LLM 토큰 사용량 실시간 모니터링
- **알림 설정**: 탐지 지연시간 임계값 초과 시 자동 알림

**구현 난이도:** ★★☆☆☆ (래핑 방식, 기존 코드 변경 최소)
**예상 코드량:** ~500줄
**적용 파일:** `services/ai-core/src/core/observability.py` (신규)

---

### 2.9 [P3 — 장기 도입] CAMEL-AI: 고급 역할극 토론 강화

| 항목 | 내용 |
|------|------|
| **분류** | B: Specialized (★★★☆☆, 18K Stars) |
| **개발사** | CAMEL-AI.org (KAUST 연구팀) |
| **핵심 기능** | 멀티에이전트 역할극, 에이전트 스케일링 법칙, 구조화된 대화 |

**TruthLens 적용 시나리오:**

AutoGen의 토론 시스템을 **CAMEL-AI의 구조화된 역할극 프레임워크**로 보완하면 더 깊이 있는 분석이 가능하다:

```python
from camel.agents import RolePlaying
from camel.types import TaskType

# CAMEL-AI 역할극: 딥페이크 제작자 vs 탐지 전문가
role_play = RolePlaying(
    assistant_role="Deepfake Creator (Red Team)",
    user_role="Forensic Detector (Blue Team)",
    task_prompt="Debate whether this media was manipulated. "
                "Creator explains how it could have been made. "
                "Detector explains the artifacts found.",
    task_type=TaskType.DEBATE,
)

# 구조화된 대화 → 양측 관점 모두 기록
for round in range(max_rounds):
    creator_response = role_play.step_assistant()
    detector_response = role_play.step_user()
```

**기대 효과:**
- **Red Team 시뮬레이션**: 가상 딥페이크 제작자 관점에서 우회 가능성 분석
- **에이전트 스케일링**: 전문가 수를 동적으로 증감 (복잡도에 따라)
- **학술 벤치마크**: NeurIPS 2023 발표 프레임워크의 검증된 방법론 적용
- AutoGen 토론을 보완하는 **제2의 토론 채널**

**구현 난이도:** ★★★☆☆
**예상 코드량:** ~500줄
**적용 파일:** `services/ai-core/src/agents/camel_roleplay.py` (신규)

---

### 2.10 [P3 — 장기 도입] Anthropic Agent SDK + MCP 프로토콜

| 항목 | 내용 |
|------|------|
| **분류** | A: Production Core (★★★☆☆, Early Stage) |
| **개발사** | Anthropic |
| **핵심 기능** | MCP(Model Context Protocol) 표준, Tool-use-first, Sub-agent를 도구로 호출 |

**TruthLens 적용 시나리오:**

MCP 프로토콜을 도입하면 TruthLens의 탐지 모듈을 **표준화된 도구(Tool)로 노출**하여 외부 AI 시스템에서 호출할 수 있다:

```python
from anthropic_agent_sdk import MCPServer, Tool

# TruthLens 탐지 기능을 MCP 도구로 노출
mcp_server = MCPServer(name="truthlens-detection-tools")

@mcp_server.tool("analyze_media")
async def analyze_media(media_url: str, analysis_mode: str = "precise"):
    """Run TruthLens deepfake detection on media"""
    result = await detector.detect(media_url)
    return result.to_dict()

@mcp_server.tool("get_forensic_report")
async def get_forensic_report(analysis_id: str, format: str = "pdf"):
    """Generate forensic report for completed analysis"""
    return await report_generator.generate(analysis_id, format)

# 외부 Claude/GPT 에이전트가 MCP로 TruthLens 호출 가능
mcp_server.serve(port=8002)
```

**기대 효과:**
- **MCP 표준 준수**: 업계 AI 도구 연결 표준 (2026년 사실상 표준)
- **외부 AI 연동**: ChatGPT, Claude, Gemini 등이 TruthLens를 도구로 사용 가능
- **에이전트 생태계 참여**: A2A + MCP 이중 프로토콜로 완전한 상호운용성
- **플랫폼 전략**: TruthLens를 독립 서비스에서 **AI 에이전트 생태계의 탐지 허브**로 확장

**구현 난이도:** ★★★☆☆
**예상 코드량:** ~700줄
**적용 파일:** `services/ai-core/src/agents/mcp_server.py` (신규)

---

## 3. 프레임워크 조합 시너지 맵

```
                    ┌─────────────────────────────────────────┐
                    │      TruthLens v4.0 아키텍처 (제안)       │
                    └─────────────────────────────────────────┘

  ┌──────────────────────────────────────────────────────────────────┐
  │                    MCP / A2A 프로토콜 게이트웨이                    │
  │               (Anthropic Agent SDK + Google ADK)                  │
  │         외부 AI 에이전트 ↔ TruthLens 상호운용 레이어               │
  └────────────────────────────┬─────────────────────────────────────┘
                               │
  ┌────────────────────────────▼─────────────────────────────────────┐
  │              OpenAI Agents SDK — Guardrails + Handoff             │
  │         입력 검증 / 출력 검증 / 동적 에이전트 라우팅                 │
  └────────────────────────────┬─────────────────────────────────────┘
                               │
  ┌────────────────────────────▼─────────────────────────────────────┐
  │                LangGraph StateGraph Orchestrator                   │
  │                    (기존 30노드 + 확장)                            │
  │                                                                    │
  │   ┌─────────────┐  ┌──────────────┐  ┌─────────────────────┐     │
  │   │ smolagents  │  │  PydanticAI  │  │  AWS Strands OTel   │     │
  │   │ 실시간 경량  │  │ 구조화 출력   │  │   Observability     │     │
  │   │ (<500ms)    │  │ (타입 안전)   │  │  (분산 트레이싱)     │     │
  │   └─────────────┘  └──────────────┘  └─────────────────────┘     │
  │                                                                    │
  │   ┌──────────────────────────────────────────────────────────┐    │
  │   │              DSPy — 자동 프롬프트 최적화 엔진              │    │
  │   │     CrewAI/AutoGen 에이전트 프롬프트 자동 튜닝             │    │
  │   └──────────────────────────────────────────────────────────┘    │
  │                                                                    │
  │   ┌───────────────────┐         ┌────────────────────────┐        │
  │   │  CrewAI 합의 심의  │         │   AutoGen 적대적 토론   │        │
  │   │  (12 전문가)       │   +     │   (9 에이전트)          │        │
  │   │  + CAMEL-AI 역할극 │         │   + CAMEL-AI 보완 토론  │        │
  │   └───────────────────┘         └────────────────────────┘        │
  │                                                                    │
  │   ┌──────────────────────────────────────────────────────────┐    │
  │   │         LlamaIndex — RAG 기반 위협 인텔리전스              │    │
  │   │    52종 딥페이크 도구 지식 DB + 선행 사례 시맨틱 검색       │    │
  │   └──────────────────────────────────────────────────────────┘    │
  │                                                                    │
  │   ┌──────────────────────────────────────────────────────────┐    │
  │   │           Letta (MemGPT) — 장기 메모리 시스템              │    │
  │   │    누적 학습 / 패턴 기억 / 적응형 임계값 / ADAG 피드백     │    │
  │   └──────────────────────────────────────────────────────────┘    │
  └──────────────────────────────────────────────────────────────────┘
```

---

## 4. 구현 우선순위 로드맵

### Phase 1: 즉시 도입 (1-2주) — 탐지 정확도 직접 향상

| 순서 | 프레임워크 | 기대 효과 | 난이도 |
|------|-----------|----------|--------|
| 1-1 | **DSPy** | 에이전트 프롬프트 자동 최적화 → 정확도 +10~15% | ★★☆☆☆ |
| 1-2 | **PydanticAI** | 구조화 출력 → 파싱 실패율 0% | ★★☆☆☆ |

### Phase 2: 단기 도입 (3-4주) — 지식 기반 + 안전성 강화

| 순서 | 프레임워크 | 기대 효과 | 난이도 |
|------|-----------|----------|--------|
| 2-1 | **LlamaIndex** | RAG 위협 인텔리전스 → 판정 근거 강화 | ★★★☆☆ |
| 2-2 | **OpenAI Agents SDK** | Guardrails + Handoff → 안전성 강화 | ★★★☆☆ |
| 2-3 | **Google ADK** | A2A 프로토콜 → 분산 에이전트 아키텍처 | ★★★★☆ |

### Phase 3: 중기 도입 (5-8주) — 운영 최적화 + 실시간

| 순서 | 프레임워크 | 기대 효과 | 난이도 |
|------|-----------|----------|--------|
| 3-1 | **Letta (MemGPT)** | 장기 메모리 → 누적 학습 | ★★★☆☆ |
| 3-2 | **smolagents** | 실시간 경량 분석 (<500ms) | ★★☆☆☆ |
| 3-3 | **AWS Strands** | OpenTelemetry → 통합 Observability | ★★☆☆☆ |

### Phase 4: 장기 도입 (9-12주) — 생태계 확장

| 순서 | 프레임워크 | 기대 효과 | 난이도 |
|------|-----------|----------|--------|
| 4-1 | **CAMEL-AI** | 고급 역할극 토론 → Red Team 강화 | ★★★☆☆ |
| 4-2 | **Anthropic Agent SDK** | MCP 서버 → AI 에이전트 생태계 참여 | ★★★☆☆ |

---

## 5. 정량적 기대 효과 종합

| 개선 영역 | 현재 수준 | 도입 후 목표 | 핵심 프레임워크 |
|-----------|----------|-------------|---------------|
| **탐지 정확도** | ~85% (추정) | **92-95%** | DSPy + LlamaIndex |
| **에이전트 출력 파싱 성공률** | ~80-85% | **99-100%** | PydanticAI |
| **실시간 분석 지연** | 2-5초 (FAST 모드) | **<500ms** | smolagents |
| **에이전트 프롬프트 최적화** | 수동 (YAML) | **자동 (Eval 기반)** | DSPy |
| **위협 인텔리전스 활용** | 정적 DB | **시맨틱 RAG 검색** | LlamaIndex |
| **외부 AI 연동** | 불가 | **MCP + A2A 표준** | Anthropic SDK + Google ADK |
| **운영 관찰성** | loguru 로깅 | **분산 트레이싱 + 메트릭** | AWS Strands (OTel) |
| **누적 학습** | 없음 (Stateless) | **장기 메모리 기반 적응** | Letta (MemGPT) |
| **안전성 검증** | 없음 | **입출력 Guardrails** | OpenAI Agents SDK |
| **분산 배포** | 단일 서버 | **분산 에이전트 클러스터** | Google ADK (A2A) |

---

## 6. 미채택 프레임워크 및 사유

아래 프레임워크들은 TruthLens의 현재 아키텍처와 도메인 특성상 **도입 효과가 제한적**이라 제외하였다:

| Framework | 제외 사유 |
|-----------|----------|
| **Semantic Kernel** | Azure 종속성 높음. TruthLens는 Ollama/vLLM 기반 On-Premise 우선 |
| **Microsoft Agent Framework** | 2026 Q1 GA 예정으로 아직 불안정. AutoGen+SK 통합이 완료되면 재검토 |
| **Agno (Phidata)** | 기존 LangGraph 오케스트레이터와 역할 중복. 마이그레이션 비용 > 이점 |
| **Haystack** | RAG 기능은 LlamaIndex로 충분. NLP 파이프라인은 TruthLens 범위 밖 |
| **Mastra** | TypeScript 전용. TruthLens 백엔드는 Python 기반 |
| **MetaGPT** | 소프트웨어 개발 시뮬레이션 특화. 딥페이크 탐지 도메인과 무관 |
| **Rasa** | 대화형 AI 특화. TruthLens는 미디어 분석 중심 |
| **n8n / Flowise / Dify / Langflow** | Low-Code 플랫폼. TruthLens는 코드 기반 파이프라인 |
| **AutoGPT / BabyAGI / SuperAGI / AgentGPT** | 실험적 자율 에이전트. 프로덕션 딥페이크 탐지에 부적합 |
| **ChatDev / OpenAgents / AGiXT / XAgent** | 연구/실험 단계. 딥페이크 도메인 적용 사례 부재 |
| **Atomic Agents / FastAgency** | 초기 단계, 커뮤니티 작음. 안정성 보장 불가 |

---

## 7. 결론

TruthLens v3.0.0은 **LangGraph + CrewAI + AutoGen** 3대 프레임워크를 핵심으로 하는 견고한 Multi-Agent 아키텍처를 구현하고 있다. 35개 프레임워크 분석 결과, **10개 추가 프레임워크**를 4단계로 도입하여 다음을 달성할 수 있다:

1. **탐지 정확도 향상** (DSPy 자동 최적화 + LlamaIndex RAG)
2. **안전성 강화** (PydanticAI 구조화 출력 + OpenAI Guardrails)
3. **운영 최적화** (AWS Strands Observability + smolagents 실시간)
4. **생태계 확장** (MCP/A2A 프로토콜로 외부 AI 연동)

이를 통해 TruthLens를 **독립 탐지 서비스**에서 **AI 에이전트 생태계의 딥페이크 탐지 허브**로 발전시킬 수 있다.

---

> **총 추가 구현 예상 코드량:** ~6,200줄
> **총 구현 기간:** 12주 (4 Phase)
> **핵심 키워드:** DSPy 자동 최적화 / LlamaIndex RAG / PydanticAI 타입 안전 / MCP·A2A 상호운용성 / OpenTelemetry Observability / 장기 메모리 / 실시간 경량 에이전트
