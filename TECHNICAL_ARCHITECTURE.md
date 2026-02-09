# TruthLens 딥페이크 탐지 시스템 기술 아키텍처

## 1. 기술 스택 요약

### 1.1 Agentic AI 프레임워크

| 프레임워크 | 버전 | 용도 | 선택 이유 |
|-----------|------|------|----------|
| **LangGraph** | 0.2.x | 메인 워크플로우 오케스트레이션 | 상태 기반 복잡한 워크플로우, 조건부 라우팅, 체크포인트 |
| **CrewAI** | 0.80.x | 역할 기반 전문가 팀 협업 | 자연스러운 역할 정의, 태스크 위임, 도구 통합 |
| **AutoGen** | 0.4.x | 대화형 분석 및 코드 실행 | 다중 에이전트 대화, 실시간 코드 생성/실행 |

### 1.2 Local LLM/VLM 스택 (Ollama)

```yaml
# 추론용 LLM
primary_llm: "llama3.3:70b-instruct-q4_K_M"  # 메인 분석/보고서
korean_llm: "qwen2.5:72b-instruct-q4_K_M"     # 한국어 특화
fast_llm: "llama3.2:3b-instruct-q8_0"         # 실시간 피드백

# Vision Language Model
primary_vlm: "llava-next:34b-q4_K_M"          # 시각적 분석
high_precision_vlm: "qwen2-vl:72b-instruct"   # 고정밀 아티팩트 탐지
fast_vlm: "llava:13b-v1.6-q4_K_M"             # 대량 스크리닝

# 임베딩
embedding: "nomic-embed-text"                  # 텍스트 유사도/RAG
```

### 1.3 탐지 알고리즘 스택

| 카테고리 | 라이브러리 | 용도 |
|----------|-----------|------|
| **컴퓨터 비전** | OpenCV, MediaPipe, InsightFace, dlib | 얼굴 검출, 랜드마크, 특징 추출 |
| **딥러닝** | PyTorch, Transformers, timm | 탐지 모델, 사전학습 백본 |
| **오디오** | librosa, speechbrain, Resemblyzer | 음성 분석, 화자 임베딩 |
| **생체신호** | HeartPy, neurokit2, scipy | rPPG 심박, 생리신호 처리 |

---

## 2. 시스템 아키텍처

```
┌─────────────────────────────────────────────────── ────┐
│                                               TruthLens DeepFake Detection                                   │
├────────────────────────────────────────────────────── ─┤
│                                                                                                               │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐           │
│  │            Video         │    │            Audio         │    │             Image        │  입력     │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘           │
│                │                                │                                │                         │
│                └────────────────┼────────────────┘                         │
│                                                  ▼                                                           │
│  ┌───────────────────────────────────────────────────┐   │
│  │                                     전처리 파이프라인                                                 │   │
│  │                         • 프레임 추출 • 얼굴 ROI • 오디오 분리 • 메타데이터                              │   │
│  └─────────────────────────┬─────────────────────────┘   │
│                                                      │                                                       │
│  ┌─────────────────────────▼─────────────────────────┐   │
│  │                                    LangGraph 오케스트레이터                                           │   │
│  │  ┌──────────────────────────────────────────────┐    │   │
│  │  │                                Supervisor Agent (LLM)                                      │    │   │
│  │  └───────────────────────┬──────────────────────┘    │   │
│  │                                                  │                                                  │   │
│  │      ┌─── ─┬─────┬─────┼─────┬─────┐                                   │   │
│  │      ▼         ▼          ▼          ▼          ▼          ▼                                   │   │
│  │ ┌───┐  ┌───┐  ┌───┐  ┌───┐  ┌───┐  ┌───┐                               │   │
│  │ │    V │  │    A │  │  Bio │  │    T │  │   M  │  │   XAI│  탐지 에이전트                 │   │
│  │ │    i │  │    u │  │   S  │  │    e │  │   e  │  │      │                               │   │
│  │ │    s │  │    d │  │   i  │  │    m │  │   t  │  │      │                               │   │
│  │ │    u │  │    i │  │   g  │  │    p │  │   a  │  │      │                               │   │
│  │ │    a │  │    o │  │   n  │  │    o │  │      │  │      │                               │   │
│  │ │    l │  │      │  │   a  │  │    r │  │      │  │      │                               │   │
│  │ │      │  │      │  │   l  │  │    a │  │      │  │      │                               │   │
│  │ └─┬─┘  └─┬─┘  └─┬─┘  └─┬─┘  └─┬─┘  └─┬─┘                               │   │
│  │     │          │          │          │          │          │                                   │   │
│  └─ ─┼─────┼─────┼─────┼─────┼─────┼──────── ─────────┘   │
│         │          │          │          │          │          │                                           │
│         └─────┴─────┴─────┼─────┴─────┘                                              │
│                                             ▼                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                  Cross-Modal Fusion                                                                 │   │
│  │    가중 평균 + 일관성 검증 + 이상치 탐지                                                                │   │
│  └─────────────────────────┬───────────────────────────────────┘   │
│                                                      ▼                                                            │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                     최종 출력                                                                            │   │
│  │  • 판정(REAL/FAKE/UNCERTAIN) • 신뢰도 • 증거체인 • 보고서                                                   │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. 핵심 탐지 알고리즘

### 3.1 생체 신호 기반 탐지 (아날로그 영역)

#### 눈 깜빡임 분석 (Eye Blink Detection)
```python
# 생리학적 정상 범위
NORMAL_BLINK_RATE = (15, 20)      # 분당 횟수
NORMAL_BLINK_INTERVAL = (2, 10)   # 초 단위 간격
NORMAL_BLINK_DURATION = (100, 400) # ms 단위 지속시간

# 탐지 원리
# 1. MediaPipe Face Mesh로 눈 랜드마크 추출
# 2. EAR(Eye Aspect Ratio) 계산
# 3. 임계값 이하 구간 → 깜빡임 이벤트
# 4. 통계 분석으로 이상 징후 탐지
```

#### rPPG 심박 추출 (Remote Photoplethysmography)
```python
# 원리: 혈류에 의한 피부색 미세 변화 감지
# 주파수 대역: 0.7-3.0 Hz (42-180 BPM)

# 알고리즘 흐름
# 1. 이마 영역 ROI 추출 (가장 신뢰도 높음)
# 2. RGB 채널 시계열 추출
# 3. CHROM 알고리즘으로 펄스 신호 분리
# 4. 밴드패스 필터 + FFT
# 5. SNR 계산 (진짜: -1.97dB, 딥페이크: -3.35dB)
```

### 3.2 시각적 포렌식

| 기법 | 탐지 대상 | 알고리즘 |
|------|----------|---------|
| 얼굴 조작 | Face Swap, Face2Face | EfficientNet-B4, Xception 앙상블 |
| 주파수 분석 | GAN fingerprint | 2D FFT + 방사 평균 스펙트럼 |
| 압축 아티팩트 | 이중 압축 | DCT 계수 히스토그램 분석 |
| 시간적 일관성 | 프레임 글리치 | 연속 프레임 차이 + 급격한 변화 탐지 |

### 3.3 오디오 포렌식

| 기법 | 탐지 대상 | 특징 |
|------|----------|------|
| 음성 복제 탐지 | TTS, 음성 합성 | 멜 스펙트로그램 + CNN |
| A/V 동기화 | 립싱크 불일치 | 입술 움직임-오디오 에너지 상관관계 |
| 화자 일관성 | 화자 변경 | Resemblyzer 임베딩 유사도 |

---

## 4. LangGraph 워크플로우 구현

```python
from langgraph.graph import StateGraph, END, START
from typing import TypedDict, Literal, List

class DetectionState(TypedDict):
    media_path: str
    media_type: Literal["video", "audio", "image"]
    
    # 에이전트 결과
    visual_result: dict
    audio_result: dict
    biological_result: dict
    
    # 최종 출력
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"]
    confidence: float
    evidence: List[dict]
    explanation: str

def build_workflow():
    workflow = StateGraph(DetectionState)
    
    # 노드 정의
    workflow.add_node("preprocess", preprocess_node)
    workflow.add_node("visual_agent", visual_analysis)
    workflow.add_node("audio_agent", audio_analysis)
    workflow.add_node("bio_agent", biological_analysis)
    workflow.add_node("fusion", cross_modal_fusion)
    workflow.add_node("xai", generate_explanation)
    workflow.add_node("verdict", make_verdict)
    
    # 엣지 정의
    workflow.add_edge(START, "preprocess")
    workflow.add_conditional_edges(
        "preprocess",
        route_by_media_type,
        {
            "video": ["visual_agent", "audio_agent", "bio_agent"],
            "audio": ["audio_agent"],
            "image": ["visual_agent"]
        }
    )
    
    # 병렬 처리 후 융합
    workflow.add_edge("visual_agent", "fusion")
    workflow.add_edge("audio_agent", "fusion")
    workflow.add_edge("bio_agent", "fusion")
    workflow.add_edge("fusion", "xai")
    workflow.add_edge("xai", "verdict")
    workflow.add_edge("verdict", END)
    
    return workflow.compile()
```

---

## 5. CrewAI 전문가 팀 구성

```python
from crewai import Agent, Task, Crew

# 전문가 에이전트 정의
visual_expert = Agent(
    role="시각 포렌식 전문가",
    goal="영상에서 딥페이크 조작 흔적 분석",
    backstory="15년 경력의 디지털 포렌식 전문가",
    tools=[FaceAnalysisTool(), FrequencyAnalysisTool()],
    llm=ollama_llm
)

biometric_expert = Agent(
    role="생체 신호 분석 전문가",
    goal="생리학적 신호로 딥페이크 판단",
    backstory="의공학 박사, rPPG/눈 깜빡임 전문",
    tools=[BiometricAnalysisTool()],
    llm=ollama_llm
)

audio_expert = Agent(
    role="오디오 포렌식 전문가",
    goal="음성 복제 및 조작 탐지",
    backstory="음성 인식/생체인식 연구자",
    tools=[AudioForensicsTool()],
    llm=ollama_llm
)

lead_analyst = Agent(
    role="총괄 분석관",
    goal="분석 결과 종합 및 최종 판정",
    backstory="국가 사이버보안 기관 10년 경력",
    llm=ollama_llm
)
```

---

## 6. 시스템 요구사항

### 최소 요구사항 (개발/테스트)
- CPU: 8코어 (Intel i7-12세대 이상)
- RAM: 32GB
- GPU: NVIDIA RTX 3080 (10GB VRAM)
- Storage: 500GB SSD

### 권장 요구사항 (프로덕션)
- CPU: 16코어 이상
- RAM: 64GB+
- GPU: NVIDIA RTX 4090 (24GB) 또는 A100
- Storage: 2TB NVMe SSD

### TruthLens 어플라이언스
- CPU: Intel i7-13700 이상
- RAM: 128GB
- GPU: 2x NVIDIA RTX 4090
- Storage: 4TB NVMe RAID

---

## 7. ADAG (Anti-Detection Adversarial Generator) 아키텍처

### 7.1 개요

ADAG는 TruthLens 탐지 시스템의 견고성을 Red Team-Blue Team 피드백 루프로 검증하는 적대적 테스트 프레임워크입니다.

### 7.2 ADAG 모듈 구성

```
┌──────────────────────────────────────────────────┐
│            ADAG Pipeline Manager                   │
│           (src/adag_manager.py)                    │
├─────────┬──────────┬──────────┬──────────────────┤
│         │          │          │                   │
│  ┌──────▼────┐ ┌──▼──────┐ ┌▼──────────┐ ┌─────▼─────┐
│  │Biological │ │GAN      │ │Temporal   │ │Text       │
│  │Signal     │ │Finger-  │ │Consistency│ │Humanizer  │
│  │Injector   │ │print    │ │Manipulator│ │           │
│  │           │ │Disruptor│ │           │ │           │
│  └──────┬────┘ └──┬──────┘ └┬──────────┘ └─────┬─────┘
│         │         │         │                   │
│  Target:    Target:    Target:             Target:
│  rPPG       Visual     Temporal            Document
│  Agent      Forensics  Agent               Agent
│             Agent
├──────────────────────────────────────────────────┤
│         Evaluation Layer                          │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐ │
│  │ SSIM/PSNR  │  │    DER     │  │    QDI     │ │
│  │ Calculator │  │  Matrix    │  │  Index     │ │
│  └────────────┘  └────────────┘  └────────────┘ │
└──────────────────────────────────────────────────┘
```

### 7.3 모듈별 기술 스택

| 모듈 | 핵심 기술 | 라이브러리 | 대상 |
|------|----------|-----------|------|
| BiologicalSignalInjector | CHROM 역변환, HRV 시뮬레이션, EAR 곡선 | MediaPipe, SciPy, NumPy | 비디오 (rPPG + 눈깜빡임) |
| GANFingerprintDisruptor | FFT 마스킹, 카메라 ISP, JPEG 자연화 | SciPy FFT, OpenCV | 이미지/비디오 |
| TemporalConsistencyManipulator | 광학 흐름, 가우시안 필터링, Haar Cascade | OpenCV, SciPy ndimage | 비디오 |
| TextHumanizer | 통계적 노이즈, 키보드 인접 매핑 | NumPy, re | 텍스트 |

### 7.4 DER/QDI 평가 메트릭

```python
# Detection Evasion Rate (DER)
# 교란 전/후 탐지 확률 변화율
DER = (prob_before - prob_after) / prob_before * 100

# Quality Degradation Index (QDI)
# 0-1 범위, 높을수록 품질 보존 양호
QDI = 0.5 * SSIM + 0.5 * min(PSNR / 50, 1.0)

# 종합 평가
overall_QDI = 0.4 * avg_SSIM + 0.3 * min(avg_PSNR/50, 1.0) + 0.3
```

### 7.5 Red Team-Blue Team 피드백 루프

```
1. Red Team (ADAG) → 적대적 샘플 생성
2. Blue Team (TruthLens) → 탐지 시도
3. DER/QDI 평가 → 취약점 식별
4. Blue Team 강화 → 탐지 알고리즘 개선
5. Red Team 재시도 → 반복
```

---

## 8. 개발 로드맵

| Phase | 기간 | 주요 목표 | 상태 |
|-------|------|----------|------|
| **1. 기반 구축** | 1-3개월 | Ollama 통합, 전처리 파이프라인, Visual Agent | ✅ 완료 |
| **2. 핵심 기능** | 3-6개월 | Bio Signal Agent, Audio Agent, 멀티모달 융합 | ✅ 완료 |
| **3. 고급 기능** | 6-9개월 | 실시간 탐지, Cross-dataset 일반화, 한국어 보고서 | ✅ 완료 |
| **4. 프로덕션** | 9-12개월 | API 서빙, Edge 최적화, AI 기본법 준수 감사 | ✅ 완료 |
| **5. ADAG Red Team** | 12-13개월 | 적대적 테스트 프레임워크, 4개 모듈, DER/QDI 평가 | ✅ 완료 |

---

## 9. 참고 자료

1. FaceForensics++ (ICCV 2019)
2. Celeb-DF: Large-scale Challenging Dataset
3. FakeCatcher: Detection using Biological Signals
4. In Ictu Oculi: Eye Blinking Detection
5. LangGraph Documentation
6. CrewAI Documentation
7. Ollama API Reference
