# TruthLens Power Architecture

> **Multi-Agentic AI Workflow & 39 Detection Modules 종합 정리**
> 
> Version: v4.2.0 | Date: 2026-04-03

---

## Part 1. Multi-Agentic AI Workflow Framework (15종)

TruthLens는 15개의 독립적인 멀티 에이전트 프레임워크를 계층적으로 조합하여, 단일 모델로는 불가능한 **교차 검증, 적대적 토론, 자동 레드팀, RAG 기반 위협 인텔리전스**를 수행한다.

---

### 1. LangGraph Orchestrator — DAG 기반 파이프라인 오케스트레이션

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/langgraph_orchestrator.py` |
| **프레임워크** | LangGraph StateGraph |
| **역할** | 38개 탐지 노드를 DAG로 연결, 멀티모달 병렬 실행 및 Fusion |
| **주요 기능** | Checkpoint 메모리 영속화, Human-in-the-loop (신뢰도 < 40%), 동적 모달리티 선택 |

---

### 2. Graph-of-Thought (GoT) — 조건부 분기 라우팅

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/graph_of_thought.py` |
| **프레임워크** | Custom DAG (LangGraph 기반) |
| **역할** | 파일 유형별(영상/이미지/오디오/텍스트/URL) 조건부 분기 실행 |
| **6단계 파이프라인** | Phase 1: 공간/주파수 도메인 → Phase 2: Diffusion Model → Phase 3: 시간/생체 도메인 → Phase 4: 오디오 포렌식 → Phase 5: 적대적 방어 → Phase 6: 콘텐츠 핑거프린팅 |

---

### 3. CrewAI Multi-Expert Verdict — 12인 전문가 합의 시스템

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/crewai_verdict.py` |
| **프레임워크** | CrewAI |
| **역할** | 12명의 전문가 에이전트가 순차적으로 증거를 심의하여 최종 판정 도출 |

**12인 전문가 패널:**

| # | 전문가 | 역할 |
|---|--------|------|
| 1 | Visual Forensics Expert | 시각 위변조 분석 |
| 2 | Audio Forensics Expert | 오디오 위변조 분석 |
| 3 | Biometric Analyst | 생체신호 분석 |
| 4 | OCR/Document Forensics Expert | 문서/텍스트 포렌식 |
| 5 | Audio-Visual Sync Expert | 영상-음성 동기화 검증 |
| 6 | Diffusion Model Detection Expert | 확산 모델 생성물 탐지 |
| 7 | Frequency Domain Analysis Expert | 주파수 도메인 분석 |
| 8 | Legal Evidence Expert | 법적 증거 적합성 평가 |
| 9 | Lip-Sync Forensics Expert | 립싱크 포렌식 |
| 10 | Voice Clone Detection Expert | 음성 복제 탐지 |
| 11 | Adversarial Defense Expert | 적대적 공격 방어 |
| 12 | Chief Analyst | 종합 판정 합성 (Verdict Synthesis) |

---

### 4. AutoGen Adversarial Debate — 적대적 토론 시스템

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/autogen_debate.py` |
| **프레임워크** | AutoGen (Microsoft) |
| **역할** | 신뢰도 애매 구간(0.35~0.65)에서 검찰-변호-판사 구조의 적대적 토론 |

**1v1 Debate Mode:**
- Prosecutor (FAKE 주장) vs Defense Attorney (REAL 주장) → Judge (최종 판정)

**Group Chat Mode (6인):**
- Visual Prosecutor + Visual Defense
- Audio Prosecutor + Audio Defense
- Biological Prosecutor + Biological Defense

---

### 5. ADAG Red Team Framework — 5-Layer 적대적 테스트 하니스

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/adag_manager.py`, `adag_harness/` |
| **프레임워크** | Custom 5-Layer Architecture |
| **역할** | 자동화된 레드팀 공격으로 탐지 시스템의 취약점 발견 및 강화 |

```
L0: HarnessRunner         — Single / Composite / Regression 실행 모드
L1: TraceLogger           — JSONL append-only + SHA-256 해시 체인 감사 추적
L2: EvaluatorSuite        — DER / Evasion / Quality / Latency 자동 평가
L3: 4 ADAG Attack Agents  — BSI, GFD, TM, TH (아래 표 참조)
L4: TruthLens SUT         — 탐지 파이프라인 (공격 대상)
```

**4대 공격 에이전트:**

| 코드 | 에이전트 | 공격 유형 |
|------|----------|-----------|
| BSI | BiologicalSignalInjector | rPPG 스푸핑 + 눈 깜빡임 주입 |
| GFD | GANFingerprintDisruptor | FFT/카메라/JPEG 아티팩트 교란 |
| TM | TemporalConsistencyManipulator | 모션 일관성 공격 |
| TH | TextHumanizer | NLP 인간화 + 인코딩 난독화 |

---

### 6. A2A (Agent-to-Agent) Protocol Orchestrator — 계층적 에이전트 트리

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/a2a_orchestrator.py` |
| **프레임워크** | Google ADK 영감 A2A Protocol |
| **역할** | 20개 에이전트를 5개 클러스터로 조직, 표준화된 메시지 프로토콜 |

**5개 클러스터:**

| 클러스터 | 에이전트 수 | 구성원 |
|----------|-------------|--------|
| Visual | 4 | VLM Analyzer, GAN Fingerprint, Frequency Analyzer, Blending Detector |
| Audio | 3 | Voice Clone Detector, Lip-Sync Analyzer, Vocoder Identifier |
| Biological | 3 | rPPG Analyzer, Eye Blink Detector, Micro Expression Analyzer |
| Verdict | 2 | CrewAI Panel (12인), AutoGen Debate (6~9인) |
| External (A2A) | 2 | Fact-Check Agent, Content Provenance Agent |

---

### 7. ADAG Feedback Loop — 레드팀-블루팀 폐쇄 루프

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/adag_feedback_loop.py` |
| **역할** | Red Team 공격 → Blue Team 탐지 → DER 계산 → 파라미터 자동 조정 (최대 5회 반복) |
| **조기 종료 조건** | DER < 10% |
| **심각도 기준** | DER > 50%: HIGH → 가중치 대폭 상향 / 30~50%: MEDIUM / < 30%: LOW |

---

### 8. Celery Beat Auto-Loop — 스케줄링 기반 자동 실행

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/core/celery_app.py`, `src/api/celery_tasks.py` |
| **프레임워크** | Celery + Redis |
| **스케줄** | 매일 02:00 ADAG 자동 레드팀 / 03:00 DB 백업 / 04:00 파일 정리 |

---

### 9. DSPy Prompt Optimizer — 자동 프롬프트 최적화

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/dspy_optimizer.py` |
| **프레임워크** | DSPy (Stanford) |
| **역할** | 12개 Signature에 대해 BootstrapFewShot / MIPROv2로 프롬프트 자동 최적화 |
| **12 Signatures** | Visual, Audio, Biometric, OCR, AV-Sync, Diffusion, Frequency, Legal, LipSync, VoiceClone, Adversarial, Synthesis |

---

### 10. LlamaIndex RAG — 위협 인텔리전스 지식 기반

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/threat_knowledge_rag.py` |
| **프레임워크** | LlamaIndex + ChromaDB |
| **역할** | 52개 이상의 딥페이크 생성 도구에 대한 시맨틱 검색 및 RAG 컨텍스트 주입 |
| **임베딩** | HuggingFace Embeddings |
| **청크** | SentenceSplitter (512 tokens, overlap 50) |

---

### 11. Handoff Router + Guardrails — 동적 라우팅 및 안전장치

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/handoff_router.py` |
| **프레임워크** | OpenAI Agents SDK 영감 Handoff Pattern |
| **역할** | 미디어 특성 기반 동적 전문가 라우팅 + I/O 가드레일 |
| **가드레일** | 입력 검증, 신뢰도 보정, 증거 인용 확인, 환각 탐지, 프롬프트 주입 탐지 (10개 정규식 패턴) |

---

### 12. Structured Output Parser — 구조화된 출력 검증

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/structured_output.py` |
| **프레임워크** | PydanticAI 영감 Pydantic v2 |
| **역할** | 4단계 폴백 파싱 (JSON → Markdown → Key-Value → Regex) |
| **스키마** | EvidenceItem, ForensicVerdict, ExpertAnalysis, DebateTranscript |

---

### 13. Adaptive Router — 동적 분석 모드 전환

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/adaptive_router.py` |
| **역할** | 미디어 프로파일 분석 후 4개 모드 중 최적 선택 |

| 모드 | 시간 제한 | 용도 |
|------|-----------|------|
| REALTIME | < 500ms | 라이브스트림 |
| FAST | < 5s | 사전 스크리닝 |
| PRECISE | < 30s | 다중 탐지기 정밀 분석 |
| FORENSIC | < 5min | 종합 포렌식 분석 |

---

### 14. Proactive Defense — 선제적 딥페이크 방어

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/proactive_defense.py` |
| **역할** | 비가시 적대적 섭동으로 딥페이크 생성 사전 차단 |
| **대상 모델** | DeepFaceLab, InsightFace, LivePortrait, FaceSwap, Ghost, SimSwap, FaceFusion, Ensemble (8종) |
| **섭동 기법** | PGD, FGSM, MI-FGSM, C&W, Universal Adversarial, Ensemble Transfer (6종) |

---

### 15. Deep Reversion — 딥페이크 원본 복원 및 출처 추적

| 항목 | 내용 |
|------|------|
| **파일** | `services/ai-core/src/agents/deep_reversion.py` |
| **역할** | UNet 기반 역매핑으로 딥페이크 원본 추정, 출처 ID 클러스터링 |
| **품질 평가** | PSNR / SSIM |
| **개인정보 모드** | FULL_DETAILS / ANONYMIZED / HASH_ONLY |

---

## Part 2. 39 Detection Modules (탐지 모듈)

TruthLens의 탐지 엔진은 6개 도메인에 걸쳐 39개 모듈로 구성된다.

---

### A. Visual / Deepfake Detection (시각 탐지 — 14개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 1 | **ViT Detector** | `detectors/vit_detector.py` | Vision Transformer 기반 딥페이크 분류 |
| 2 | **DIRE Detector** | `detectors/dire_detector.py` | Diffusion Reconstruction Error 기반 탐지 (+ DistilDIRE) |
| 3 | **Diffusion Fake Detector** | `detectors/diffusion_fake_detector.py` | 확산 모델 생성물 전용 탐지 |
| 4 | **DM Detection Orchestrator** | `detectors/dm_detection_orchestrator.py` | Diffusion Model 3단계 파이프라인 (스크리닝→고속→정밀) |
| 5 | **SeDID Detector** | `detectors/sedid_detector.py` | Semantic Denoising Error 기반 탐지 |
| 6 | **Blending Boundary Detector** | `detectors/blending_boundary_detector.py` | 얼굴 합성 경계면 탐지 |
| 7 | **Frequency Analyzer** | `detectors/frequency_analyzer.py` | FFT / DCT / Wavelet 주파수 도메인 분석 |
| 8 | **Gaze Analyzer** | `detectors/gaze_analyzer.py` | 시선 방향 및 일관성 분석 |
| 9 | **VLM Analyzer** | `detectors/visual/vlm_analyzer.py` | Vision-Language Model 멀티모달 분석 |
| 10 | **Ensemble Models** | `detectors/visual/ensemble_models.py` | Xception / Biological 앙상블 조합 |
| 11 | **Ensemble Optimizer** | `detectors/visual/ensemble_optimizer.py` | 동적 가중치 앙상블 최적화 |
| 12 | **Few-Shot Learner** | `detectors/visual/few_shot_learner.py` | Foundation Model + MAML 기반 소수샘플 학습 |
| 13 | **Beauty Filter Detector** | `detectors/beauty_filters.py` | 뷰티 필터 4종 탐지 (Mesh Warping, Frequency, Semantic Seg, GAN-lite) |
| 14 | **3-Class Classifier** | `detectors/three_class_classifier.py` | REAL / FAKE / ANTI-FORENSIC 3분류 |

---

### B. Audio Detection (오디오 탐지 — 5개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 15 | **Audio SSL Detector** | `detectors/audio_ssl_detector.py` | Self-Supervised Learning 기반 오디오 탐지 |
| 16 | **Audio E2E Detector** | `detectors/audio_e2e_detector.py` | End-to-End 오디오 딥페이크 탐지 (AASIST, RawNet2, RawGATST) |
| 17 | **Vocoder Fingerprint Detector** | `detectors/vocoder_fingerprint_detector.py` | 보코더 핑거프린트 식별 |
| 18 | **AV Sync Analyzer** | `detectors/audio/av_sync_analyzer.py` | 영상-음성 동기화 검증 |
| 19 | **Environment Consistency Analyzer** | `detectors/environment_consistency_analyzer.py` | 환경 음향 일관성 분석 |

---

### C. Biological / Physiological Detection (생체 신호 탐지 — 3개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 20 | **rPPG Analyzer** | `detectors/biological/rppg_analyzer.py` | Remote Photoplethysmography — 원격 심박수 탐지 (CHROM/POS) |
| 21 | **Blink Analyzer** | `detectors/biological/blink_analyzer.py` | 눈 깜빡임 패턴 분석 (KS-test) |
| 22 | **Biological Signal Detector** | `detectors/biological/biological_signal_detector.py` | 생체 신호 통합 탐지 (rPPG + Blink + Heart Rate) |

---

### D. Temporal / Video Detection (시간적/영상 탐지 — 9개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 23 | **Temporal Advanced Detector** | `detectors/temporal_advanced_detector.py` | VideoMAE + TALL 기반 시간적 비일관성 탐지 |
| 24 | **Optical Flow Analyzer** | `detectors/optical_flow_analyzer.py` | 광학 흐름 분석 |
| 25 | **Head Pose Dynamics** | `detectors/head_pose_dynamics.py` | 머리 자세 역학 검증 |
| 26 | **Lip Forensics Detector** | `detectors/lip_forensics_detector.py` | 립싱크 포렌식 분석 |
| 27 | **Micro Expression Analyzer** | `detectors/micro_expression_analyzer.py` | 미세 표정 탐지 |
| 28 | **Cross-Modal Verifier** | `detectors/temporal/cross_modal_verifier.py` | 교차 모달리티 검증 (ForgeFinder) |
| 29 | **Forensic Tracker** | `detectors/temporal/forensic_tracker.py` | 포렌식 추적 분석기 |
| 30 | **Stream Detector** | `detectors/temporal/stream_detector.py` | 스트리밍 비디오 탐지 (Webcam/RTSP) |
| 31 | **Stream Enhanced** | `detectors/temporal/stream_enhanced.py` | 강화형 스트림 탐지기 |

---

### E. Text / Document Detection (텍스트/문서 탐지 — 2개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 32 | **OCR Analyzer** | `detectors/text/ocr_analyzer.py` | 광학 문자 인식 분석기 |
| 33 | **Text Forensics** | `detectors/text/text_forensics.py` | AI 생성 텍스트 포렌식 분석 |

---

### F. Metadata / Authentication / Fingerprinting (인증/핑거프린팅 — 4개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 34 | **C2PA Analyzer** | `detectors/c2pa_analyzer.py` | C2PA 콘텐츠 인증 메타데이터 분석 (Trust Anchors, AI Assertions) |
| 35 | **SynthID Detector** | `detectors/synthid_detector.py` | Google SynthID 워터마크 탐지 (이미지/오디오/텍스트) |
| 36 | **Content Fingerprint** | `detectors/content_fingerprint.py` | 콘텐츠 핑거프린팅 |

---

### G. Realtime / Pipeline (실시간 탐지 — 3개)

| # | 모듈 | 파일 | 설명 |
|---|------|------|------|
| 37 | **Realtime Pipeline** | `detectors/realtime_pipeline.py` | 실시간 탐지 파이프라인 |
| 38 | **Lightweight Detector Chain** | `detectors/realtime_pipeline.py` (내부 클래스) | 경량 탐지기 체인 (실시간 추론용) |
| 39 | **Streaming Detector** | `detectors/temporal/streaming_detector.py` | 스트리밍 탐지기 변형 |

---

## Part 3. Architecture Overview

```
                          ┌─────────────────────────────────────┐
                          │        Handoff Router (#11)         │
                          │   + Guardrails + Prompt Injection   │
                          └──────────────┬──────────────────────┘
                                         │
                          ┌──────────────▼──────────────────────┐
                          │      Adaptive Router (#13)          │
                          │  REALTIME / FAST / PRECISE / FORENSIC│
                          └──────────────┬──────────────────────┘
                                         │
              ┌──────────────────────────▼───────────────────────────┐
              │              LangGraph Orchestrator (#1)              │
              │           + Graph-of-Thought (#2) DAG 라우팅          │
              └───┬────────┬────────┬────────┬────────┬─────────┬───┘
                  │        │        │        │        │         │
              ┌───▼──┐ ┌──▼──┐ ┌──▼──┐ ┌──▼──┐ ┌──▼──┐ ┌───▼───┐
              │Visual│ │Audio│ │Bio  │ │Temp │ │Text │ │Meta/  │
              │14모듈│ │5모듈│ │3모듈│ │9모듈│ │2모듈│ │Auth 4 │
              └───┬──┘ └──┬──┘ └──┬──┘ └──┬──┘ └──┬──┘ └───┬───┘
                  │        │        │        │        │       │
              ┌───▼────────▼────────▼────────▼────────▼───────▼───┐
              │            Fusion + Ensemble Optimizer              │
              └──────────────────────┬────────────────────────────┘
                                     │
                    ┌────────────────▼─────────────────┐
                    │  CrewAI 12인 전문가 합의 (#3)     │
                    │  + AutoGen 적대적 토론 (#4)       │
                    └────────────────┬─────────────────┘
                                     │
              ┌──────────────────────▼────────────────────────────┐
              │  Structured Output (#12) + DSPy Optimizer (#9)    │
              │  + LlamaIndex RAG (#10) 위협 인텔리전스            │
              └──────────────────────┬────────────────────────────┘
                                     │
                          ┌──────────▼──────────┐
                          │    최종 판정 출력     │
                          │  (ForensicVerdict)   │
                          └──────────┬──────────┘
                                     │
       ┌─────────────────────────────▼─────────────────────────────┐
       │              ADAG Red Team Feedback Loop (#5,#7,#8)        │
       │   Red Team 공격 → Blue Team 재탐지 → DER → 파라미터 조정   │
       └───────────────────────────────────────────────────────────┘
```

---

## Part 4. Framework 기술 스택 요약

| # | Framework | 기반 기술 | 에이전트 수 | 핵심 역할 |
|---|-----------|-----------|-------------|-----------|
| 1 | LangGraph Orchestrator | LangGraph StateGraph | 38 노드 | DAG 파이프라인 오케스트레이션 |
| 2 | Graph-of-Thought | LangGraph (Custom) | 30+ 모달리티 | 조건부 분기 라우팅 |
| 3 | CrewAI Verdict | CrewAI | 12 전문가 | 다중 전문가 합의 판정 |
| 4 | AutoGen Debate | AutoGen (MS) | 6~9 에이전트 | 적대적 토론 시스템 |
| 5 | ADAG Red Team | Custom 5-Layer | 4 공격 에이전트 | 레드팀 자동 테스트 |
| 6 | A2A Protocol | Google ADK 영감 | 20 에이전트 | 계층적 에이전트 트리 |
| 7 | ADAG Feedback Loop | Custom | - | 레드-블루 폐쇄 루프 |
| 8 | Celery Beat | Celery + Redis | - | 스케줄 기반 자동 실행 |
| 9 | DSPy Optimizer | DSPy (Stanford) | 12 시그니처 | 프롬프트 자동 최적화 |
| 10 | LlamaIndex RAG | LlamaIndex + ChromaDB | - | 위협 인텔리전스 RAG |
| 11 | Handoff Router | OpenAI Agents SDK 영감 | 5 전문가 | 동적 라우팅 + 가드레일 |
| 12 | Structured Output | PydanticAI 영감 | 4 스키마 | 구조화 출력 검증 |
| 13 | Adaptive Router | Custom | 4 모드 | 동적 분석 모드 전환 |
| 14 | Proactive Defense | Custom | 8 대상 모델 | 선제적 딥페이크 방어 |
| 15 | Deep Reversion | Custom (UNet) | - | 원본 복원/출처 추적 |

**총 100+ 에이전트/컴포넌트가 15개 프레임워크에 걸쳐 협업 동작**

---

> *All file paths are relative to `services/ai-core/src/`*
> 
> *한국 AI 기본법 제15조 준수: 모든 판정 결과에 XAI 시각화 및 감사 로그(SHA-256 해시 체인) 포함*
