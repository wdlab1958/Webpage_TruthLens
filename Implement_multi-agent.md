# TruthLens Multi-Agent System 구현 문서

## 1. Architecture Overview

### 1.1 시스템 개요

TruthLens는 딥페이크 탐지를 위한 멀티에이전트 시스템으로, 3개의 AI Agent Framework를 계층적으로 통합하여 탐지 정확도를 극대화한다. 각 framework는 탐지 파이프라인 내에서 고유한 역할을 수행하며, 단일 framework로는 달성할 수 없는 탐지 능력을 제공한다.

**통합 Framework 구성:**

| Framework | 역할 | 파이프라인 위치 | 탐지 기여도 |
|-----------|------|----------------|------------|
| **LangGraph** | 파이프라인 오케스트레이션 | 전체 워크플로우 | 탐지 흐름 제어, 상태 관리, 조건부 라우팅 |
| **CrewAI** | 다중 전문가 합의 판정 | verdict 노드 | 4명의 specialist agent가 증거 기반 합의 도출 |
| **AutoGen** | 적대적 토론 (Adversarial Debate) | autogen_debate 노드 | 애매한 케이스에서 검증-반증 토론으로 판정 보정 |
| **Ollama** | 로컬 LLM/VLM 서빙 | 전체 시스템 | 모든 AI 추론의 연산 기반 |

### 1.2 전체 아키텍처 다이어그램

```
+------------------------------------------------------------------+
|                    TruthLens Detection System                     |
|                                                                   |
|  +------------------------------------------------------------+  |
|  |              LangGraph StateGraph (Orchestrator)            |  |
|  |                                                              |  |
|  |  [START] --> [preprocess] --+--> [visual] --> [audio] --> [biological]
|  |                             |        |           |              |  |
|  |                             |        v           v              |  |
|  |                             +--> [visual] ----> [fusion] <------+  |
|  |                             |                      |              |  |
|  |                             +--> [audio] --------->+              |  |
|  |                                                    |              |  |
|  |                                                    v              |  |
|  |  +---------------------------------------------+                 |  |
|  |  |         AutoGen Adversarial Debate           |                 |  |
|  |  |  (fusion score 0.35-0.65일 때 활성화)        |                 |  |
|  |  |                                               |                 |  |
|  |  |  Prosecutor --debate--> Defense_Attorney      |                 |  |
|  |  |       |                      |                |                 |  |
|  |  |       +------transcript------+                |                 |  |
|  |  |                 |                             |                 |  |
|  |  |                 v                             |                 |  |
|  |  |              Judge --> verdict/confidence      |                 |  |
|  |  +---------------------------------------------+                 |  |
|  |                                    |                              |  |
|  |                                    v                              |  |
|  |                                 [xai]                             |  |
|  |                                    |                              |  |
|  |                                    v                              |  |
|  |  +---------------------------------------------+                 |  |
|  |  |         CrewAI Multi-Expert Verdict          |                 |  |
|  |  |  (Process.sequential)                        |                 |  |
|  |  |                                               |                 |  |
|  |  |  Visual Forensics Expert                      |                 |  |
|  |  |       --> Audio Forensics Expert              |                 |  |
|  |  |            --> Biometric Analyst              |                 |  |
|  |  |                 --> Chief Analyst (final)     |                 |  |
|  |  +---------------------------------------------+                 |  |
|  |                                    |                              |  |
|  |                                    v                              |  |
|  |  [c2pa] --> [synthid] --> [forensic] --> [tracking_report] --> [END]|
|  +------------------------------------------------------------+  |
|                                                                   |
|  +------------------------------------------------------------+  |
|  |              Ollama Local LLM/VLM Server                    |  |
|  |                                                              |  |
|  |  llama3.2:3b      - 추론/분석/토론 (CrewAI, AutoGen)        |  |
|  |  qwen2.5:7b       - 한국어 보고서 생성                      |  |
|  |  llama3.2-vision  - 프레임 시각적 분석 (VLM)                |  |
|  |  nomic-embed-text - 텍스트 임베딩                            |  |
|  +------------------------------------------------------------+  |
+------------------------------------------------------------------+
```

### 1.3 탐지 모듈 매핑

TruthLens는 7개의 핵심 탐지 모듈을 운용하며, 각 모듈은 멀티에이전트 framework와 직접적으로 연결된다.

| 탐지 모듈 | 구현 파일 | 사용 기술 | Framework 연결 |
|-----------|----------|----------|---------------|
| Visual Forensics | `vlm_analyzer.py` | VLM (llama3.2-vision) + OpenCV | LangGraph `visual` 노드 |
| Audio Analysis | `main.py` (audio_analysis_node) | Librosa MFCC/스펙트럼 분석 | LangGraph `audio` 노드 |
| Biological Signal | `biological_signal_detector.py` | MediaPipe + rPPG (CHROM) + scipy | LangGraph `biological` 노드 |
| SynthID Watermark | `synthid_detector.py` | 워터마크 탐지 알고리즘 | LangGraph `synthid_detection` 노드 |
| OCR/Document | `ocr_analyzer.py` | PaddleOCR | 크로스 모달 검증 입력 |
| Text Forensics | `text_forensics.py` | AI 생성 텍스트 탐지 | 텍스트 분석 |
| Cross-Modal Verification | `cross_modal_verifier.py` | Whisper + 유사도 분석 | 모달 간 일관성 검증 |

---

## 2. Framework 상세 설명

### 2.1 LangGraph - 파이프라인 오케스트레이션

#### 역할

LangGraph의 `StateGraph`는 TruthLens 탐지 파이프라인의 중추 신경계 역할을 한다. 미디어 입력부터 최종 판정, 출처 추적 리포트 생성까지의 전체 워크플로우를 제어하며, 미디어 타입에 따른 동적 라우팅과 상태 전파를 관리한다.

#### 핵심 구현

**파일 위치:** `/home/ubuntu-02/ai_project/TruthLens/src/main.py`

**상태 정의 (DetectionState):**

```python
class DetectionState(TypedDict):
    # 입력
    media_path: str
    media_type: Literal["video", "audio", "image"]
    download_metadata: Optional[Dict[str, Any]]

    # 전처리 결과
    frames: List[Any]
    audio_data: Dict[str, Any]
    face_regions: List[Any]
    metadata: Dict[str, Any]
    fps: float

    # 에이전트 분석 결과
    visual_result: Dict[str, Any]
    audio_result: Dict[str, Any]
    biological_result: Dict[str, Any]
    av_sync_result: Dict[str, Any]

    # 출처 추적 결과
    c2pa_result: Dict[str, Any]
    synthid_result: Dict[str, Any]
    forensic_result: Dict[str, Any]

    # 멀티에이전트 프레임워크 결과
    debate_result: Optional[Dict[str, Any]]     # AutoGen
    crewai_verdict: Optional[Dict[str, Any]]    # CrewAI

    # 융합 및 최종 결과
    fusion_scores: Dict[str, float]
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float
    evidence: List[Dict[str, Any]]
    explanation: str
    tracking_report: str

    # 메타
    errors: Annotated[List[str], operator.add]
    audit_log: Annotated[List[Dict], operator.add]
```

#### 노드-탐지 작업 매핑

| LangGraph 노드 | 함수 | 탐지 작업 | 출력 |
|----------------|------|----------|------|
| `preprocess` | `preprocess_node()` | 미디어 로딩, 프레임 추출, 오디오 분리 (Librosa) | frames, audio_data, fps |
| `visual` | `visual_analysis_node()` | VLM 기반 시각 분석 + OpenCV fallback (Laplacian, 얼굴 검출, 엣지 밀도) | fake_probability, is_suspicious |
| `audio` | `audio_analysis_node()` | MFCC 표준편차, ZCR 표준편차, Spectral Centroid 분석 | fake_probability, is_suspicious |
| `biological` | `biological_analysis_node()` | rPPG 심박 추출 (CHROM), 눈 깜빡임 분석 (MediaPipe EAR) | physiological_validity, fake_probability |
| `fusion` | `fusion_node()` | 가중 융합 (visual:0.35, audio:0.25, biological:0.40) | fusion_scores["final"] |
| `autogen_debate` | `autogen_debate_node()` | AutoGen 적대적 토론 (애매한 케이스) | debate_result |
| `xai` | `xai_node()` | XAI 설명 생성 | explanation |
| `verdict` | `verdict_node()` | CrewAI 다중 전문가 합의 판정 | verdict, confidence, evidence |
| `c2pa_analysis` | `c2pa_analysis_node()` | C2PA 콘텐츠 출처 인증 분석 | c2pa_result |
| `synthid_detection` | `synthid_detection_node()` | SynthID AI 생성 워터마크 탐지 | synthid_result |
| `forensic_tracking` | `forensic_tracking_node()` | 디지털 포렌식 메타데이터 추적 | forensic_result |
| `tracking_report` | `tracking_report_node()` | 유포자 추적 종합 리포트 생성 | tracking_report |

#### 조건부 라우팅 로직

LangGraph의 `add_conditional_edges()`를 활용하여 미디어 타입에 따라 분석 경로를 동적으로 결정한다.

```
미디어 타입별 분석 경로:

video:  preprocess -> visual -> audio -> biological -> fusion -> ...
audio:  preprocess -> audio -> fusion -> ...
image:  preprocess -> visual -> fusion -> ...
```

라우팅 함수:
- `route_by_media_type()`: preprocess 후 미디어 타입에 따라 첫 분석 노드 결정
- `route_after_visual()`: video이면 audio로, image이면 바로 fusion으로
- `route_after_audio()`: video이면 biological로, audio-only이면 바로 fusion으로

#### 구성 설정

```python
# StateGraph 빌드 및 컴파일
workflow = StateGraph(DetectionState)
# 노드 12개 등록, 엣지 및 조건부 엣지 정의
# checkpointer=None (numpy 배열 serialization 이슈로 비활성화)
return workflow.compile(checkpointer=None)
```

**LangGraph가 탐지에 기여하는 방식:**
- **상태 전파**: 각 탐지 모듈의 결과가 `DetectionState`를 통해 다음 모듈로 전달되어, 후속 모듈이 선행 결과를 참조 가능
- **에러 격리**: 개별 노드 실패 시 `errors` 리스트에 누적되고 파이프라인은 계속 진행 (graceful degradation)
- **감사 추적**: `audit_log`가 `Annotated[List[Dict], operator.add]`로 정의되어 모든 노드의 실행 기록이 자동 축적
- **동적 라우팅**: 불필요한 분석을 건너뛰어 처리 시간 단축 (이미지에 대해 audio/biological 분석 생략)

---

### 2.2 CrewAI - 다중 전문가 합의 판정 시스템

#### 역할

CrewAI는 LangGraph 파이프라인의 `verdict` 노드에서 호출되며, 4명의 전문가 에이전트가 순차적으로(Process.sequential) 탐지 증거를 검토하고 합의된 최종 판정을 도출한다. 단일 모델의 판정보다 다중 전문가 관점의 합의가 더 높은 신뢰성을 제공한다.

#### 핵심 구현

**파일 위치:** `/home/ubuntu-02/ai_project/TruthLens/src/crewai_verdict.py`
**설정 파일:** `/home/ubuntu-02/ai_project/TruthLens/config/agents_config.yaml`

#### Agent 구성 및 탐지 작업 매핑

| Agent | Role | 분석 초점 | 검토 대상 |
|-------|------|----------|----------|
| **Visual Forensics Expert** | 시각 포렌식 전문가 | 픽셀 아티팩트, GAN fingerprint, 압축 이상, 얼굴 조작 흔적 | visual_result (fake_probability, laplacian, face_detection_rate) |
| **Audio Forensics Expert** | 음성 포렌식 전문가 | 음성 클로닝, TTS 아티팩트, A/V 동기화 | audio_result (mfcc_std, zcr_std, spectral_centroid) |
| **Biometric Analyst** | 생체 신호 분석가 | rPPG 심박 유효성, 눈 깜빡임 패턴, 생리학적 일관성 | biological_result (heart_rate, HRV, SNR, blink anomalies) |
| **Chief Analyst** | 수석 분석관 | 전체 증거 종합, 상충 해소, 최종 판정 | 3명 전문가 출력 + fusion_scores + XAI explanation |

#### 증거 요약 구성 (Evidence Summary)

`_build_evidence_summary()` 함수가 DetectionState에서 다음 정보를 추출하여 각 Agent에게 전달:

```
=== Fusion Scores ===
  visual: 0.720
  audio: 0.450
  biological: 0.850
  final: 0.695

=== Visual Analysis ===
  Fake probability: 0.720
  Method: vlm
  Suspicious: True
  Laplacian: 45.2
  Face detection rate: 0.800

=== Audio Analysis ===
  Fake probability: 0.450
  MFCC std: 6.3
  Suspicious: False

=== Biological Signal Analysis ===
  Fake probability: 0.850
  Heart rate: 0.0 BPM
  HRV: 0.0
  SNR: -3.45 dB
  Valid: False
  Physiological validity confidence: 0.150

=== XAI Explanation ===
[HIGH] 심박 신호 품질이 낮음 (SNR: -3.45dB)
[MEDIUM] 영상 품질 또는 얼굴 검출에서 이상 징후 발견
```

#### Task 실행 흐름

```
Evidence Summary
      |
      v
[Visual Forensics Expert]  -- "시각적 관점에서 REAL인가 FAKE인가?"
      | (assessment)
      v
[Audio Forensics Expert]   -- "음성 관점에서 REAL인가 FAKE인가?"
      | (assessment)
      v
[Biometric Analyst]        -- "생체 신호 관점에서 REAL인가 FAKE인가?"
      | (assessment)
      v
[Chief Analyst]            -- "3명의 평가를 종합하여 최종 판정"
      | (VERDICT: REAL/FAKE/UNCERTAIN, CONFIDENCE: 0.0-1.0)
      v
_parse_verdict_output()    -- 정형화된 결과 파싱
```

#### 판정 출력 파싱

Chief Analyst의 출력에서 다음을 추출:
- `VERDICT:` 뒤의 REAL/FAKE/UNCERTAIN
- `CONFIDENCE:` 뒤의 0.0-1.0 수치
- 파싱 실패 시 fusion_scores에서 confidence 역산: `abs(final_prob - 0.5) * 2`

#### Fallback 메커니즘

CrewAI 사용 불가 시 (import 실패, LLM 연결 실패, 실행 중 오류) 자동으로 threshold 기반 fallback 판정 실행:

```python
def _fallback_verdict(self, state):
    final_prob = fusion_scores.get("final", 0.5)
    if final_prob >= 0.65:
        verdict = "FAKE"
    elif final_prob <= 0.35:
        verdict = "REAL"
    else:
        verdict = "UNCERTAIN"
```

#### 구성 설정

```yaml
# config/agents_config.yaml
crewai:
  enabled: true
  model_name: "ollama/llama3.2:3b"
  verbose: false
  max_iter: 3
```

**CrewAI가 탐지에 기여하는 방식:**
- **전문가 합의**: 단일 threshold 판정 대비 다중 관점에서의 증거 검토로 오판률 감소
- **증거 기반 추론**: 각 전문가가 자신의 도메인 증거를 독립적으로 평가한 후 Chief Analyst가 종합
- **상충 해소**: 모달리티 간 결과가 상충할 때 (예: visual은 FAKE, audio는 REAL) Chief Analyst가 가중치와 맥락을 고려하여 최종 결정
- **감사 가능성**: 각 전문가의 reasoning이 기록되어 AI 기본법 제15조의 설명 요구권 이행에 활용

---

### 2.3 AutoGen - 적대적 토론 시스템

#### 역할

AutoGen은 LangGraph 파이프라인의 `autogen_debate` 노드에서 호출되며, fusion score가 애매한 범위(0.35-0.65)에 있을 때만 활성화된다. Prosecutor(검찰)와 Defense Attorney(변호인)가 토론을 벌이고, Judge(판사)가 최종 판결을 내리는 적대적 토론 구조로, 경계 케이스에서의 판정 신뢰도를 향상시킨다.

#### 핵심 구현

**파일 위치:** `/home/ubuntu-02/ai_project/TruthLens/src/autogen_debate.py`
**설정 파일:** `/home/ubuntu-02/ai_project/TruthLens/config/agents_config.yaml`

#### Agent 구성 및 탐지 작업 매핑

| Agent | Name | 입장 | 역할 | max_consecutive_auto_reply |
|-------|------|------|------|---------------------------|
| **Prosecutor** | Prosecutor | FAKE 주장 | 탐지 증거에서 조작 근거를 찾아 제시. 시각적 아티팩트, 음성 이상, 생체 신호 불일치 강조 | max_rounds (3) |
| **Defense Attorney** | Defense_Attorney | REAL 주장 | 검찰 증거의 반론 제시. 정상 편차, 탐지 방법의 한계, 대안적 설명 제시 | max_rounds (3) |
| **Judge** | Judge | 중립 판정 | 양측 주장 청취 후 최종 판정. VERDICT:[REAL/FAKE/UNCERTAIN] CONFIDENCE:[0.0-1.0] 형식 출력 | 1 |

#### 토론 활성화 조건

```python
def should_debate(self, fusion_scores):
    if self.always_debate:
        return True
    final_prob = fusion_scores.get("final", 0.5)
    return self.threshold_low <= final_prob <= self.threshold_high
    # 기본값: 0.35 <= final_prob <= 0.65
```

이 범위는 단순 threshold로는 REAL/FAKE 판정이 어려운 "회색 지대"에 해당하며, 적대적 토론을 통해 추가적인 추론 레이어를 더한다.

#### 토론 흐름

```
[fusion_node 결과: final_prob = 0.52 (애매)]
      |
      v
should_debate() == True
      |
      v
Case Summary 생성 (모든 탐지 결과 포함)
      |
      v
Prosecutor.initiate_chat(Defense_Attorney)
      |  "이 미디어는 FAKE입니다. 증거: ..."
      |
      v
[3 라운드 토론]
  Prosecutor: "VLM이 얼굴 아티팩트를 감지했고..."
  Defense:    "Laplacian variance가 정상 범위이고..."
  Prosecutor: "하지만 rPPG 신호가 유효하지 않으며..."
  Defense:    "SNR이 낮은 것은 조명 조건 때문일 수..."
      |
      v
토론 transcript 수집
      |
      v
Judge.generate_reply(debate_transcript)
      |
      v
"VERDICT:[FAKE] CONFIDENCE:[0.72]
 양측의 주장을 검토한 결과, 생체 신호의 부재가
 결정적 증거로 판단됩니다."
      |
      v
_parse_judge_verdict() --> {verdict: "FAKE", confidence: 0.72}
```

#### CrewAI verdict와의 통합

AutoGen 토론 결과는 `verdict_node()`에서 CrewAI 결과와 조합된다:

```python
# verdict_node 내부 로직
debate_result = state.get("debate_result", {})
if (not debate_result.get("debate_skipped", True)
        and method == "threshold_fallback"):
    # CrewAI가 fallback을 사용했지만 AutoGen 토론이 수행된 경우
    if debate_verdict and debate_confidence > confidence:
        verdict = debate_verdict       # AutoGen 결과 채택
        confidence = debate_confidence
```

즉, CrewAI 판정이 실패하여 fallback으로 떨어진 경우, AutoGen 토론 결과가 더 높은 confidence를 가지면 AutoGen의 판정이 우선한다.

#### 구성 설정

```yaml
# config/agents_config.yaml
autogen:
  enabled: true
  model_name: "llama3.2:3b"
  max_rounds: 3
  debate_threshold_low: 0.35
  debate_threshold_high: 0.65
  always_debate: false
```

#### LLM 연결 설정

AutoGen은 Ollama의 OpenAI-compatible endpoint를 사용:

```python
self._llm_config = {
    "config_list": [{
        "model": "llama3.2:3b",
        "base_url": "http://localhost:11434/v1",
        "api_key": "ollama",
        "price": [0, 0],
    }],
    "temperature": 0.7,  # 토론의 다양성을 위해 높은 temperature
}
```

**AutoGen이 탐지에 기여하는 방식:**
- **경계 케이스 해소**: fusion score 0.35-0.65 범위에서 단순 threshold 판정 대비 정밀도 향상
- **반증 검증**: Defense Attorney가 탐지 결과에 대한 대안적 설명을 제시하여, 과잉 탐지(false positive) 방지
- **보정된 confidence**: 토론을 거친 Judge의 confidence는 단순 수치 기반 confidence보다 맥락적으로 보정됨
- **감사 기록**: 전체 토론 transcript가 `debate_result`에 저장되어 판정 근거 추적 가능

---

### 2.4 Ollama - 로컬 LLM/VLM 서빙 인프라

#### 역할

Ollama는 모든 LLM/VLM 추론을 로컬에서 서빙하는 인프라 계층으로, CrewAI, AutoGen, VLM Analyzer, XAI Explainer 등 TruthLens의 모든 AI 추론이 Ollama를 통해 실행된다. 외부 API 의존 없이 완전한 로컬 실행을 보장한다.

#### 핵심 구현

**파일 위치:** `/home/ubuntu-02/ai_project/TruthLens/src/ollama_client.py`
**설정 파일:** `/home/ubuntu-02/ai_project/TruthLens/config/ollama_models.yaml`

#### 모델 구성 및 탐지 작업 매핑

| 모델 | 용도 | 호출자 | Context Length | Temperature |
|------|------|--------|---------------|-------------|
| **llama3.2:3b** (primary) | 증거 체인 분석, XAI 설명 생성, 최종 보고서 | CrewAI Agent (4명), AutoGen Agent (3명), XAI Explainer | 8192 | 0.1 |
| **qwen2.5:7b** (korean) | 한국어 보고서 생성, AI 기본법 준수 문서 | KoreanReporter, XAIExplainer (ko) | 8192 | 0.1 |
| **llama3.2-vision** (vlm) | 프레임별 딥페이크 시각 분석 | VLMAnalyzer (primary/high_precision/fast) | 4096 | 0.1 |
| **nomic-embed-text** | 텍스트 임베딩, RAG 검색 | (향후 확장) | - | - |

#### OllamaModelManager 인터페이스

```python
class OllamaModelManager:
    def get_primary_llm(self) -> ChatOllama      # llama3.2:3b
    def get_korean_llm(self) -> ChatOllama        # qwen2.5:7b
    def get_fast_llm(self) -> ChatOllama           # llama3.2:3b (short context)
    def get_vlm(self, model_type) -> ChatOllama    # llama3.2-vision
    def check_model_availability(self, name) -> bool
    def check_server_status(self) -> Dict
    def list_installed_models(self) -> list
```

#### Framework별 Ollama 연결 방식

| Framework | 연결 방식 | 모델 참조 형식 |
|-----------|----------|--------------|
| **CrewAI** | `crewai.LLM(model="ollama/llama3.2:3b", base_url="http://localhost:11434")` | `ollama/` prefix 필요 |
| **AutoGen** | OpenAI-compatible endpoint `http://localhost:11434/v1`, api_key="ollama" | 모델명만 사용 |
| **VLMAnalyzer** | `langchain_ollama.ChatOllama` via OllamaModelManager | config에서 로드 |
| **XAIExplainer** | OllamaModelManager.get_korean_llm() | config에서 로드 |

#### 배포 설정

```yaml
# docker-compose.yml
services:
  ollama:
    image: ollama/ollama:latest
    ports: ["11434:11434"]
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]
```

**Ollama가 탐지에 기여하는 방식:**
- **로컬 추론 보장**: 민감한 미디어 데이터가 외부로 전송되지 않음 (프라이버시 보호)
- **VLM 분석**: llama3.2-vision이 프레임별 얼굴 이상, 조명 불일치, 텍스처 아티팩트, 해부학적 오류, 압축 이상을 0-10 스케일로 평가
- **다국어 지원**: qwen2.5:7b가 한국어 보고서 생성 전담 (AI 기본법 준수)
- **비용 무제한**: 로컬 실행으로 API 비용 없이 무제한 추론 가능

---

## 3. Pipeline Flow 상세

### 3.1 전체 파이프라인 흐름도

```
                              TruthLens Detection Pipeline
                              ===========================

Phase 1: 전처리 (LangGraph)
+-----------+
|  START    |
+-----+-----+
      |
      v
+-----+-----+
| preprocess |  OpenCV VideoCapture / Librosa audio load
+-----+-----+
      |
      | route_by_media_type()
      |
      +------------------+------------------+
      |                  |                  |
      v                  v                  v
   [video]           [audio]            [image]
      |                  |                  |
      v                  |                  |
                         |                  |

Phase 2: 멀티모달 분석 (LangGraph + Ollama)
+-----+-----+           |                  |
|  visual   |  VLM + OpenCV                 |
+-----+-----+           |                  |
      |                  |                  |
      | (video only)     |                  |
      v                  |                  |
+-----+-----+           |                  |
|   audio   |  Librosa   |                  |
+-----+-----+ <---------+                  |
      |                                     |
      | (video only)                        |
      v                                     |
+-----+------+                              |
| biological |  MediaPipe + rPPG            |
+-----+------+                              |
      |                                     |
      +-------------------------------------+
      |
      v

Phase 3: 융합 (LangGraph)
+-----+-----+
|   fusion   |  가중 융합: visual(0.35) + audio(0.25) + biological(0.40)
+-----+-----+
      |
      | fusion_scores["final"] = 가중 평균
      v

Phase 4: 적대적 검증 (AutoGen, 조건부)
+-----+-----------+
| autogen_debate  |  0.35 <= final <= 0.65 일 때만 활성화
|                 |
|  Prosecutor <-> Defense (3 라운드)
|       |
|    Judge --> VERDICT + CONFIDENCE
+-----+-----------+
      |
      v

Phase 5: XAI 설명 (LangGraph + Ollama)
+-----+-----+
|    xai    |  설명 가능한 AI 결과 생성
+-----+-----+
      |
      v

Phase 6: 다중 전문가 판정 (CrewAI)
+-----+-----+
|  verdict  |  CrewAI Crew (Process.sequential)
|           |
|  Visual Expert -> Audio Expert -> Biometric Analyst -> Chief Analyst
|           |
|  VERDICT: REAL/FAKE/UNCERTAIN
|  CONFIDENCE: 0.0-1.0
|  + AutoGen 결과 통합
+-----+-----+
      |
      v

Phase 7: 출처 추적 (LangGraph)
+-----+-----+    +-----+-----+    +-----+-----+    +-----+---------+
|    c2pa   | -> |  synthid   | -> |  forensic  | -> | tracking_rpt |
+-----+-----+    +-----+-----+    +-----+-----+    +-----+---------+
                                                          |
                                                          v
                                                       [END]
```

### 3.2 Framework 간 상호작용 타이밍

```
시간축 -->

LangGraph:  [preprocess]--[visual]--[audio]--[bio]--[fusion]---[xai]-------[verdict]--[c2pa]--[synthid]--[forensic]--[report]--[END]
                                                        |          |           |
AutoGen:                                                |    [debate]          |
                                                        |  (조건부)            |
                                                        |          |           |
CrewAI:                                                 |          |     [deliberation]
                                                        |          |     4 agents sequential
Ollama:     ............[VLM].........[MFCC].............|..[LLM]...[LLM]...[LLM]...............
            llama3.2-vision          librosa             3b debate  3b     3b/qwen
```

### 3.3 데이터 흐름 요약

```
DetectionState 전파 경로:

preprocess: frames[], audio_data{}, fps
     |
     v
visual: visual_result{fake_probability, method, is_suspicious, laplacian, face_rate}
     |
     v
audio: audio_result{fake_probability, mfcc_std, zcr_std, is_suspicious}
     |
     v
biological: biological_result{eye_blink{}, rppg{heart_rate, hrv, snr, is_valid}, fake_probability}
     |
     v
fusion: fusion_scores{visual, audio, biological, final}
     |
     +---> autogen_debate: debate_result{verdict, confidence, transcript} (조건부)
     |
     v
xai: explanation (텍스트)
     |
     v
verdict: verdict(REAL/FAKE/UNCERTAIN), confidence(0.0-1.0), evidence[], crewai_verdict{}
     |
     v
c2pa -> synthid -> forensic -> tracking_report (출처 추적 체인)
```

---

## 4. Framework 선택 기준

### 4.1 포함된 Framework와 선택 근거

#### LangGraph - 포함 (파이프라인 오케스트레이션)

**선택 근거:**
- **상태 기반 워크플로우**: 딥페이크 탐지는 12개 이상의 순차/병렬 단계를 거치며, 각 단계의 결과가 다음 단계에 영향을 준다. LangGraph의 `StateGraph`는 `TypedDict` 기반 상태 정의로 이 복잡한 흐름을 명시적으로 관리한다.
- **조건부 라우팅**: 미디어 타입(video/audio/image)에 따라 분석 경로가 달라지며, `add_conditional_edges()`로 이를 선언적으로 구현할 수 있다.
- **LangChain 생태계 통합**: `langchain_ollama.ChatOllama`를 직접 사용하여 LLM/VLM 호출을 통일된 인터페이스로 관리한다.
- **에러 회복**: 개별 노드 실패 시 전체 파이프라인이 중단되지 않고, `errors` 리스트에 기록하며 계속 진행하는 graceful degradation 패턴을 자연스럽게 지원한다.
- **감사 추적**: `Annotated[List[Dict], operator.add]` 타입의 `audit_log`가 모든 노드 실행 기록을 자동으로 축적하여, AI 기본법 제15조 준수를 위한 감사 로그를 구성한다.

**대안 대비 우위:**
- 순수 Python async 체이닝 대비: 상태 관리, 조건부 라우팅, 체크포인트가 내장
- Apache Airflow 대비: 실시간 분석에 적합한 경량 구조, Python 함수 기반 노드 정의
- Prefect 대비: LLM/VLM 호출에 특화된 LangChain 생태계와의 네이티브 통합

#### CrewAI - 포함 (다중 전문가 합의)

**선택 근거:**
- **전문가 역할 분리**: 딥페이크 탐지에는 시각, 음성, 생체 신호라는 서로 다른 도메인 전문성이 필요하며, CrewAI의 `Agent` 개념이 이를 자연스럽게 모델링한다. 각 Agent에 도메인별 backstory와 goal을 부여하여 해당 분야에 집중한 분석을 유도한다.
- **순차적 합의**: `Process.sequential`로 전문가들이 순서대로 의견을 제시하고, Chief Analyst가 종합하는 구조는 법적 신뢰성이 요구되는 판정에 적합하다.
- **Ollama 네이티브 지원**: `crewai.LLM(model="ollama/...")` 형태로 로컬 Ollama 모델을 직접 지원하여 별도 어댑터 없이 통합 가능하다.
- **Fallback 안전망**: CrewAI 실행 실패 시 threshold 기반 fallback이 자동 작동하여 시스템 가용성을 보장한다.

**대안 대비 우위:**
- 단일 LLM 판정 대비: 4명의 전문가 관점 합의로 단일 모델의 편향 완화
- 단순 앙상블 투표 대비: 각 전문가가 증거 기반 reasoning을 제공하여 설명 가능성 확보
- LangChain Agent 대비: CrewAI의 Crew/Agent/Task 추상화가 다중 전문가 시나리오에 더 적합

#### AutoGen - 포함 (적대적 토론)

**선택 근거:**
- **적대적 검증**: 검찰-변호 구조의 토론은 증거의 양면을 체계적으로 검토한다. 이는 단순 합의 방식에서 놓칠 수 있는 약한 증거나 대안적 해석을 드러내는 데 효과적이다.
- **경계 케이스 전문화**: fusion score 0.35-0.65 범위는 모든 딥페이크 탐지 시스템의 최대 취약 구간이다. AutoGen 토론은 이 구간에서만 활성화되어, 가장 필요한 곳에 추가 연산 자원을 집중한다.
- **ConversableAgent의 유연성**: `initiate_chat()`, `generate_reply()` 등의 대화형 API가 Prosecutor-Defense-Judge 구조를 자연스럽게 구현한다.
- **토론 기록**: `chat_history`를 통해 전체 토론 내용이 자동 기록되어, 판정 근거의 투명성을 보장한다.

**대안 대비 우위:**
- 단일 LLM 재추론 대비: 서로 다른 입장에서의 체계적 검증으로 편향 방지
- CrewAI 단독 사용 대비: 협력적 합의(CrewAI)와 적대적 검증(AutoGen)의 이중 구조가 더 강건
- 규칙 기반 경계 처리 대비: LLM 기반 맥락적 추론으로 복잡한 경계 케이스 대응

#### Ollama - 포함 (로컬 LLM 서빙)

**선택 근거:**
- **프라이버시**: 딥페이크 탐지 대상 미디어에는 개인 정보가 포함될 수 있으며, 외부 API 전송은 법적/윤리적 리스크를 수반한다. Ollama는 완전한 로컬 실행을 보장한다.
- **비용 효율**: 분석 당 다수의 LLM/VLM 호출이 필요하며(VLM 5회 + CrewAI 4회 + AutoGen 7회 이상), 클라우드 API 사용 시 분석 건당 비용이 과다하다.
- **다중 모델 관리**: 텍스트 LLM, VLM, 한국어 LLM, 임베딩 모델 등 4종의 모델을 단일 서버에서 관리할 수 있다.
- **GPU 가속**: NVIDIA GPU를 직접 활용한 추론 가속으로 실시간에 가까운 분석 속도를 달성한다.

### 4.2 제외된 Framework와 제외 근거

#### LlamaIndex - 제외

**제외 근거:**
- LlamaIndex는 RAG(Retrieval-Augmented Generation)에 특화된 framework로, 문서 검색 및 질의응답이 핵심 기능이다.
- TruthLens의 탐지 파이프라인은 입력 미디어를 직접 분석하는 것이지, 기존 문서 코퍼스에서 정보를 검색하는 것이 아니다.
- 딥페이크 탐지에서 RAG가 필요한 시나리오(과거 분석 사례 검색 등)는 현재 핵심 요구사항이 아니다.

#### Semantic Kernel - 제외

**제외 근거:**
- Microsoft의 Semantic Kernel은 Enterprise 환경의 AI 오케스트레이션에 적합하지만, TruthLens의 로컬 Ollama 기반 아키텍처와는 생태계 불일치가 있다.
- Azure OpenAI 중심의 설계 철학이 로컬 우선(local-first) 원칙과 충돌한다.
- LangGraph가 이미 오케스트레이션 역할을 충분히 수행하고 있어, 기능 중복이 발생한다.

#### Haystack - 제외

**제외 근거:**
- Haystack은 NLP 파이프라인과 검색에 특화되어 있으며, 멀티모달 미디어(비디오, 오디오, 이미지) 분석에 대한 네이티브 지원이 부족하다.
- TruthLens의 핵심 분석은 CV(Computer Vision), 신호 처리, 생체 신호 분석이며, Haystack의 강점인 텍스트 처리와는 적용 영역이 다르다.

#### DSPy - 제외

**제외 근거:**
- DSPy는 프롬프트 최적화와 LLM 프로그래밍에 특화되어 있으나, TruthLens에서 LLM은 분석 도구 중 하나일 뿐이며 탐지의 핵심은 CV/신호처리 알고리즘이다.
- CrewAI와 AutoGen이 이미 LLM 기반 추론을 효과적으로 구조화하고 있어 추가 프롬프트 최적화 레이어의 한계 효용이 낮다.

#### Swarm (OpenAI) - 제외

**제외 근거:**
- OpenAI Swarm은 OpenAI API에 종속적이며, TruthLens의 로컬 Ollama 기반 아키텍처와 호환되지 않는다.
- 프라이버시 요구사항(딥페이크 탐지 대상 미디어의 외부 전송 금지)에 위배된다.

### 4.3 Framework 선택 기준 요약

TruthLens에 포함된 framework는 다음 기준을 모두 충족한다:

| 기준 | LangGraph | CrewAI | AutoGen | Ollama |
|------|-----------|--------|---------|--------|
| 딥페이크 탐지 능력 직접 향상 | O (워크플로우 최적화) | O (다중 전문가 합의) | O (경계 케이스 보정) | O (VLM 시각 분석) |
| 로컬 실행 가능 | O | O (Ollama 연동) | O (Ollama 연동) | O (네이티브) |
| 기존 구성 요소와 비중복 | O (유일한 오케스트레이터) | O (유일한 합의 시스템) | O (유일한 적대적 검증) | O (유일한 LLM 서버) |
| Graceful degradation | O | O (fallback) | O (조건부 활성화) | O (fallback 분석기) |
| 감사 추적 지원 | O (audit_log) | O (reasoning 기록) | O (transcript 기록) | - |

---

## 5. ADAG Red Team 시스템과의 연동

### 5.1 Red Team-Blue Team 피드백 루프

TruthLens는 ADAG(Anti-Detection Adversarial Generator) 시스템을 Red Team으로 운용하여, 탐지 시스템(Blue Team)의 취약점을 지속적으로 발견하고 개선한다.

**파일 위치:** `/home/ubuntu-02/ai_project/TruthLens/src/adag_manager.py`

#### ADAG 모듈과 탐지 에이전트 대응 관계

| ADAG 모듈 (Red Team) | 공격 목표 | 대응 탐지 에이전트 (Blue Team) |
|----------------------|----------|------------------------------|
| BiologicalSignalInjector | rPPG 심박, 눈 깜빡임 패턴 주입 | biological_analysis_node (MediaPipe + rPPG) |
| GANFingerprintDisruptor | GAN fingerprint 교란 (FFT, Camera ISP, JPEG) | visual_analysis_node (VLM + OpenCV) |
| TemporalManipulator | 시간적 일관성 조작 | A/V sync, temporal consistency 분석 |
| TextHumanizer | AI 생성 텍스트 인간화 | text_forensics, OCR analysis |

#### DER (Detection Evasion Rate) 평가

ADAG Manager는 다양한 강도(intensity: 0.01, 0.02, 0.03, 0.05)에서 적대적 샘플을 생성하고, TruthLens 탐지 시스템으로 분석하여 DER 매트릭스를 생성한다. DER이 높은 모듈에 대해 해당 탐지 에이전트의 강화를 권고한다.

---

## 6. Future Enhancement Roadmap

### Phase 1: 탐지 모듈 확장 (단기, 1-3개월)

| 항목 | 설명 | 관련 Framework |
|------|------|---------------|
| A/V Sync 노드 통합 | `av_sync_analyzer.py`를 LangGraph 파이프라인에 정식 노드로 추가. Lip-sync 분석 결과를 fusion에 반영 | LangGraph |
| OCR + Text Forensics 노드 | `ocr_analyzer.py` + `text_forensics.py`를 LangGraph 노드로 통합. 자막/문서 조작 탐지 | LangGraph |
| Cross-Modal Verification 노드 | `cross_modal_verifier.py`를 파이프라인에 통합. 오디오-텍스트, 비주얼-텍스트 일관성 검증 | LangGraph |
| CrewAI Agent 확장 | OCR/Document Expert, A/V Sync Expert 추가로 6명 전문가 체계 구성 | CrewAI |
| 융합 가중치 동적 조정 | ADAG DER 결과에 따라 fusion 가중치를 자동으로 조정하는 피드백 루프 | LangGraph |

### Phase 2: Framework 고도화 (중기, 3-6개월)

| 항목 | 설명 | 관련 Framework |
|------|------|---------------|
| LangGraph 병렬 실행 | visual, audio, biological 노드를 `Send()` API로 병렬 실행하여 처리 속도 2-3배 향상 | LangGraph |
| LangGraph 체크포인트 복원 | numpy 배열 serialization 문제 해결 후 MemorySaver 재활성화. 분석 중단 시 재개 지원 | LangGraph |
| CrewAI Hierarchical Process | `Process.hierarchical`로 전환하여 Chief Analyst가 하위 전문가에게 동적으로 추가 분석 요청 | CrewAI |
| AutoGen Group Chat | 현재 Prosecutor-Defense 1:1 토론을 GroupChat으로 확장. 도메인별 전문 Prosecutor/Defense 배치 | AutoGen |
| 토론 활성화 임계값 동적 조정 | 과거 토론 결과의 정확도 분석을 기반으로 `debate_threshold_low/high` 자동 최적화 | AutoGen |
| 모델 업그레이드 | Ollama 모델을 더 큰 파라미터로 교체 (llama3.2:3b -> 8b/70b, qwen2.5:7b -> 14b/32b) | Ollama |
| LangGraph Human-in-the-Loop | `interrupt_before` 또는 `interrupt_after`를 활용하여 판정 전 전문가 검토 단계 추가 | LangGraph |

### Phase 3: 시스템 확장 (장기, 6-12개월)

| 항목 | 설명 | 관련 Framework |
|------|------|---------------|
| 실시간 스트리밍 탐지 | LangGraph의 streaming 기능을 활용한 실시간 영상 스트림 분석 파이프라인 | LangGraph |
| Few-Shot Learning 통합 | `few_shot_learner.py`를 활용한 새로운 유형의 딥페이크 빠른 적응 | LangGraph + Ollama |
| RAG 기반 사례 검색 | 과거 분석 사례 DB를 구축하고 유사 사례 검색을 통해 판정 정확도 향상. nomic-embed-text 활용 | Ollama (embedding) |
| 분산 분석 | 여러 Ollama 서버에 분석 작업 분산. LangGraph 노드별 서버 할당 | LangGraph + Ollama |
| CrewAI Memory | 장기 메모리를 활용한 전문가 에이전트의 학습 축적. 유사 패턴의 이전 판정 참조 | CrewAI |
| ADAG 자동 피드백 루프 | Red Team(ADAG) 결과가 자동으로 Blue Team(Detection) 모듈의 파라미터를 조정하는 closed-loop 시스템 | LangGraph (오케스트레이션) |

### 로드맵 우선순위 기준

1. **탐지 정확도 향상**: 현재 파이프라인에 미통합된 탐지 모듈(A/V Sync, OCR, Cross-Modal) 통합이 최우선
2. **처리 속도**: 병렬 실행 지원으로 사용자 경험 개선
3. **강건성**: 체크포인트, Human-in-the-Loop 등으로 시스템 안정성 향상
4. **확장성**: 실시간 처리, 분산 분석 등으로 대규모 배포 준비

---

## 부록: 설정 파일 참조

### agents_config.yaml 전체 구조

```
config/agents_config.yaml
├── crewai:
│   ├── enabled: true
│   ├── model_name: "ollama/llama3.2:3b"
│   ├── verbose: false
│   ├── max_iter: 3
│   └── agents:
│       ├── visual_forensics_expert: {role, goal, backstory}
│       ├── audio_forensics_expert: {role, goal, backstory}
│       ├── biometric_analyst: {role, goal, backstory}
│       └── chief_analyst: {role, goal, backstory}
└── autogen:
    ├── enabled: true
    ├── model_name: "llama3.2:3b"
    ├── max_rounds: 3
    ├── debate_threshold_low: 0.35
    ├── debate_threshold_high: 0.65
    ├── always_debate: false
    └── agents:
        ├── prosecutor: {name, system_message}
        ├── defense: {name, system_message}
        └── judge: {name, system_message}
```

### ollama_models.yaml 전체 구조

```
config/ollama_models.yaml
├── llm:
│   ├── primary: {model: "llama3.2:3b", context_length: 8192, temperature: 0.1}
│   ├── korean: {model: "qwen2.5:7b", context_length: 8192, temperature: 0.1}
│   └── fast: {model: "llama3.2:3b", context_length: 4096, temperature: 0.1}
├── vlm:
│   ├── primary: {model: "llama3.2-vision:latest", context_length: 4096}
│   ├── high_precision: {model: "llama3.2-vision:latest", context_length: 8192}
│   └── fast: {model: "llama3.2-vision:latest", context_length: 2048}
├── embedding:
│   └── text: {model: "nomic-embed-text", dimensions: 768}
└── ollama:
    ├── host: "http://localhost:11434"
    ├── timeout: 300
    └── retry_count: 3
```

### 핵심 소스 파일 목록

| 파일 경로 | 역할 |
|----------|------|
| `src/main.py` | LangGraph StateGraph 정의, 전체 파이프라인 노드 구현 |
| `src/crewai_verdict.py` | CrewAI 4-agent 합의 판정 시스템 |
| `src/autogen_debate.py` | AutoGen 3-agent 적대적 토론 시스템 |
| `src/ollama_client.py` | Ollama 모델 관리자 (LLM/VLM 싱글턴) |
| `src/vlm_analyzer.py` | VLM 기반 프레임 분석 + OpenCV fallback |
| `src/biological_signal_detector.py` | rPPG + 눈 깜빡임 생체 신호 탐지 |
| `src/xai_explainer.py` | XAI 설명 생성, 증거 체인, 법적 보고서 |
| `src/adag_manager.py` | ADAG Red Team 파이프라인 오케스트레이터 |
| `config/agents_config.yaml` | CrewAI/AutoGen 에이전트 설정 |
| `config/ollama_models.yaml` | Ollama LLM/VLM 모델 설정 |
