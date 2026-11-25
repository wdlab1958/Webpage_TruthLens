> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens Rev 3.0 — 거대 규모 업그레이드 계획안

> **문서 버전:** v1.0 | **작성일:** 2026-03-19
> **현재 버전:** v2.13.0 → **목표 버전:** v3.0.0
> **기반 자료:** `Deepfake_Generation_Detection_Comprehensive_2026.xlsx` (3개 시트)
> **핵심 목표:** 52종 생성 도구 × 38종 탐지 기술 전수 대응 — 세계 최고 수준의 다층 방어 플랫폼

---

## 목차

1. [갭 분석: 현재 vs 목표](#1-갭-분석-현재-vs-목표)
2. [Phase 1: 공간·주파수 도메인 고도화](#phase-1-공간주파수-도메인-고도화-v300)
3. [Phase 2: Diffusion Model 전용 탐지 엔진](#phase-2-diffusion-model-전용-탐지-엔진-v310)
4. [Phase 3: 시간·생체 도메인 확장](#phase-3-시간생체-도메인-확장-v320)
5. [Phase 4: 오디오 포렌식 + 멀티모달 크로스 분석](#phase-4-오디오-포렌식--멀티모달-크로스-분석-v330)
6. [Phase 5: 적대적 방어 + 역추적 시스템](#phase-5-적대적-방어--역추적-시스템-v340)
7. [Phase 6: XAI 법적 증거화 + 출처 인증 강화](#phase-6-xai-법적-증거화--출처-인증-강화-v350)
8. [Phase 7: 실시간 파이프라인 + 엣지 배포](#phase-7-실시간-파이프라인--엣지-배포-v360)
9. [Phase 8: 통합 플랫폼 + 생태계 확장](#phase-8-통합-플랫폼--생태계-확장-v370--v300-ga)
10. [생성↔탐지 대응 매트릭스 (목표)](#10-생성탐지-대응-매트릭스-목표)
11. [기술 스택 확장 로드맵](#11-기술-스택-확장-로드맵)
12. [KPI 및 성공 지표](#12-kpi-및-성공-지표)

---

## 1. 갭 분석: 현재 vs 목표

### 1.1 현재 보유 역량 (v2.13.0)

| 탐지 영역 | 구현 상태 | 핵심 모듈 |
|-----------|----------|----------|
| 공간-CNN | ✅ 구현됨 | `ensemble_models.py` (EfficientNet-B4, Xception, ResNet) |
| 공간-Foundation | ⚠️ 부분 | `few_shot_learner.py` (CLIP 기반 Zero-shot만) |
| 시간-시계열 | ⚠️ 부분 | `forensic_tracker.py`, `stream_detector.py` |
| 주파수-FFT | ⚠️ 부분 | `synthid_detector.py` 내 FFT/DCT 기본 분석 |
| 생체-rPPG | ✅ 구현됨 | `rppg_analyzer.py` (CHROM 알고리즘) |
| 생체-깜빡임 | ✅ 구현됨 | `blink_analyzer.py` (EAR + KS-test) |
| 오디오-AV동기화 | ⚠️ 기본 | `av_sync_analyzer.py` (기본 동기화만) |
| 출처-C2PA | ✅ 구현됨 | `c2pa_analyzer.py` (20,379 LOC) |
| 출처-SynthID | ✅ 구현됨 | `synthid_detector.py` (29,111 LOC) |
| XAI-시각화 | ⚠️ 기본 | `xai_visualizer.py`, `xai_explainer.py` |
| ADAG Red Team | ✅ 4모듈 | Biological/GAN/Temporal/Text 공격 모듈 |

### 1.2 미구현 핵심 기술 (엑셀 Sheet 2 기준)

| 탐지 카테고리 | 미구현 기술 | 위험도 | 대응 생성 도구 수 |
|-------------|-----------|-------|-----------------|
| 🔴 공간-ViT | Swin Transformer, Cross-Efficient ViT | **긴급** | 12종 Face Swap/Reenactment |
| 🔴 공간-블렌딩 | SBI, LAA-Net (블렌딩 경계 분석) | **긴급** | 8종 Face Swap |
| 🔴 공간-양안 | 시선 추적, 동공 반사광 분석 | 높음 | 6종 Face Swap |
| 🔴 DM-재구성 | DIRE / DistilDIRE | **최긴급** | 15종+ DM 기반 생성물 |
| 🔴 DM-단계별 | SeDID (디노이징 단계별 오류) | **최긴급** | DDPM 기반 전체 |
| 🔴 DM-역과정 | DiffusionFake (역생성 프레임워크) | 높음 | Face Swap + DM |
| 🔴 시간-광학흐름 | Optical Flow Consistency | 높음 | Reenactment/Talking Head |
| 🔴 시간-입술 | LipForensics, Vision Temporal Transformer | **긴급** | 7종 Lip-Sync |
| 🔴 오디오-SSL | Wav2Vec2/HuBERT/WavLM 기반 탐지 | **긴급** | 6종 Voice Clone |
| 🔴 오디오-E2E | AASIST/RawNet2 (원시 파형 분석) | **긴급** | Voice Clone/TTS 전체 |
| 🔴 오디오-보코더 | 보코더 핑거프린트 식별 | 높음 | TTS 시스템 추적 |
| 🔴 멀티모달-SAFF | Audio-Visual 정합성 정밀 분석 | **긴급** | Wav2Lip+음성클론 조합 |
| 🔴 멀티모달-환경 | 조명/그림자/배경 일관성 | 중간 | Face Swap 배경 불일치 |
| 🔴 생체-미세표정 | AU (Action Unit) / FACS 분석 | 높음 | Reenactment/Talking Head |
| 🔴 생체-머리움직임 | Head Pose Dynamics (물리 관성) | 중간 | Reenactment |
| 🔴 방어-적대적 | Proactive Defense (사전 교란 주입) | 높음 | 모든 Face Swap 시도 |
| 🔴 방어-3클래스 | Real/Fake/Anti-Forensic 3-class | 높음 | ADAG 회피 공격 대응 |
| 🔴 방어-역추적 | DeepReversion (원본 얼굴 복원) | 중간 | Face Swap 원본 추적 |
| 🔴 XAI-SHAP | SHAP/LIME 정량적 기여도 분석 | 높음 | 법적 증거 보고서 |
| 🔴 인증-핑거프린트 | pHash/dHash 콘텐츠 핑거프린팅 | 중간 | 기식별 딥페이크 재배포 |
| 🔴 공간-Foundation+ | UniFD, LNCLIP-DF, DINOv2 Fine-tuning | **긴급** | GAN+DM 전반 일반화 |

### 1.3 갭 영향도 분석

```
탐지 커버리지 현황:

전체 생성 도구 52종 기준:
  ✅ 완전 대응:     8종 (15.4%)  ← 기본 Face Swap, C2PA 가능 콘텐츠
  ⚠️ 부분 대응:    18종 (34.6%)  ← 일부 모달리티만 탐지
  🔴 미대응/취약:   26종 (50.0%)  ← DM기반, 음성클론, 실시간, 파이프라인

Rev 3.0 목표:
  ✅ 완전 대응:    44종 (84.6%)
  ⚠️ 부분 대응:     8종 (15.4%)  ← 비공개 상용(Sora, ElevenLabs 등)
  🔴 미대응:        0종 (0.0%)
```

---

## Phase 1: 공간·주파수 도메인 고도화 (v3.0.0)

> **기간:** 4주 | **우선순위:** ★★★★★ (최고)
> **목표:** 프레임 단위 탐지 정확도를 SOTA 수준으로 끌어올림

### 1-A. Vision Transformer 탐지기 신규 구축

**신규 파일:** `services/ai-core/src/detectors/vit_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| Swin Transformer V2 | 다중 스케일 패치 기반 전역 불일치 탐지 |
| Cross-Efficient ViT | CNN 로컬 + ViT 글로벌 하이브리드 아키텍처 |
| 패치 주의 히트맵 | 조작 영역 자동 로컬라이제이션 |
| 앙상블 퓨전 | 기존 CNN 앙상블과 ViT의 가중 결합 |

```
기대 효과:
- Face Swap 탐지율: 87% → 95%+ (XceptionNet 단독 대비)
- Reenactment 탐지율: 72% → 91%+ (미세 텍스처 포착)
- 미지 생성 모델 일반화: ViT의 전역 분석이 CNN 보완
```

**대응 생성 도구:** DeepFaceLab, FaceSwap, Ghost, InsightFace, Face2Face, NeuralTextures (12종)

### 1-B. 블렌딩 경계 분석기

**신규 파일:** `services/ai-core/src/detectors/blending_boundary_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| SBI (Self-Blended Images) | CVPR 2022 Oral — 학습 데이터 자동 생성 기법 |
| LAA-Net | 로컬 적대적 주의 네트워크, 경계 영역 정밀 탐지 |
| Poisson 블렌딩 감지 | 고급 블렌딩 기법 사용 시에도 미세 경계 포착 |
| 색상/조명 불일치 맵 | 합성 영역과 원본의 색온도·조명 차이 시각화 |

```
기대 효과:
- Face Swap 경계 탐지: 신규 역량 (기존 미구현)
- DeepFaceLab 탐지 보완: 주파수+블렌딩 이중 분석
```

### 1-C. Foundation Model 적응 탐지기 확장

**기존 파일 확장:** `services/ai-core/src/detectors/few_shot_learner.py` → 대폭 리팩토링

| 구성 요소 | 구현 내용 |
|----------|----------|
| UniFD | Universal Fake Detector — GAN+DM 통합 탐지 |
| LNCLIP-DF | CLIP LoRA 기반 (0.03% 파라미터만 미세조정) |
| DINOv2 Fine-tuning | 자기지도 비전 파운데이션 모델 활용 |
| 적응형 프롬프트 튜닝 | 생성 기법별 최적 프롬프트 자동 선택 |

```
기대 효과:
- 미지 GAN/DM 일반화 탐지: 60% → 88%+ (Foundation Model 범용성)
- 재학습 비용 최소화: 0.03% 파라미터만 업데이트 (LNCLIP-DF)
```

**대응 생성 도구:** StyleGAN2/3, ProGAN, Stable Diffusion, DALL-E 3, Midjourney (GAN+DM 전반)

### 1-D. 주파수 도메인 고도화

**신규 파일:** `services/ai-core/src/detectors/frequency_analyzer.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| SA3WT (Adaptive Wavelet) | 다해상도 웨이블릿 분해, 적응적 웨이블릿 선택 |
| GAN 핑거프린트 계층 분류 | Real→GAN/DM→아키텍처 3단계 계층 식별 (97%+) |
| DCT 기반 고도화 | 압축 아티팩트 vs 생성 아티팩트 분리 |
| Dolos Framework 통합 | 주파수 인식 학습 프레임워크 |

```
기대 효과:
- GAN 아키텍처 식별: 신규 역량 → 생성 모델까지 추적 가능
- StyleGAN2/3 구분: 97%+ 정확도
- DM vs GAN 구분: 별도 주파수 특성 학습
```

### 1-E. 양안 불일치 분석기

**신규 파일:** `services/ai-core/src/detectors/gaze_analyzer.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| 동공 반사광 분석 | 양쪽 눈 반사광 패턴 대칭성 검증 |
| 시선 추적 일관성 | 시선 방향의 물리적 합리성 분석 |
| 홍채 텍스처 분석 | 합성 홍채의 미세 텍스처 이상 탐지 |

```
대응 생성 도구: Face Swap, Talking Head 전반 (고해상도 입력 전제)
```

### Phase 1 산출물

```
신규 파일 (5):
  detectors/vit_detector.py           (~800 LOC)
  detectors/blending_boundary_detector.py  (~600 LOC)
  detectors/frequency_analyzer.py     (~700 LOC)
  detectors/gaze_analyzer.py          (~500 LOC)
  detectors/few_shot_learner.py       (리팩토링 +400 LOC)

LangGraph 노드 추가: +5 (vit_analysis, blending_check, freq_analysis, gaze_check, foundation_detect)
앙상블 가중치 확장: 기존 3모델 → 8모델 퓨전
```

---

## Phase 2: Diffusion Model 전용 탐지 엔진 (v3.1.0)

> **기간:** 5주 | **우선순위:** ★★★★★ (최긴급)
> **목표:** DM 기반 생성물(Stable Diffusion, DALL-E, Sora 등) 전용 탐지 — 현재 최대 사각지대 해소

### 2-A. DIRE / DistilDIRE 재구성 오류 탐지기

**신규 파일:** `services/ai-core/src/detectors/dire_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| DIRE (Diffusion Reconstruction Error) | 사전학습 DM으로 재구성 → 원본 대비 오류 비교 |
| DistilDIRE | 지식 증류 기반 3.2× 속도 향상 버전 |
| ResNet-50 분류 헤드 | 재구성 오류 특징 벡터 → Real/Fake 판별 |
| Multi-DM 지원 | SD v1.5, SD XL, SD 3.0 각각의 재구성 파이프라인 |

```
기대 효과:
- Stable Diffusion 생성물 탐지: 0% → 94%+ (신규 역량)
- DALL-E 3 / Midjourney 탐지: 0% → 89%+ (cross-DM 일반화)
- Diff2Lip, HelloMeme 등 DM 기반 딥페이크: 0% → 91%+
```

**대응 생성 도구 (15종+):**
Stable Diffusion, DALL-E 3, Midjourney, Sora, SVD, Kling/Wan, Diff2Lip, HelloMeme, FLOAT, ComfyUI+DeepFuze

### 2-B. SeDID 단계별 오류 분석기

**신규 파일:** `services/ai-core/src/detectors/sedid_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| DDPM 디노이징 단계별 오류 | 각 타임스텝의 통계적 오류 분포 분석 |
| 신경망+통계 결합 | 딥러닝 특징 + 통계적 이상 탐지 하이브리드 |
| 다단계 스코어링 | 초기/중기/후기 디노이징 각 단계 가중 스코어 |

```
기대 효과:
- DDPM 기반 생성물 정밀 탐지: DistilDIRE 보완
- DIRE + SeDID 이중 탐지 시 탐지율: 96%+ (Sheet 3 매핑 기준)
```

### 2-C. DiffusionFake 역생성 프레임워크

**신규 파일:** `services/ai-core/src/detectors/diffusion_fake_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| 역생성 과정 추적 | 딥페이크 생성 과정을 역방향 추론 |
| ID 혼합도 분석 | 소스+타겟 ID 혼합 vs 단일 ID 유지 판별 |
| Plug-and-play 아키텍처 | 기존 탐지기 위에 플러그인 방식 적용 |
| NeurIPS 2024 기반 | 최신 연구 결과 구현 |

```
대응: Face Swap + DM 기반 생성물 (하이브리드 공격)
```

### 2-D. DM 탐지 오케스트레이터

**신규 파일:** `services/ai-core/src/detectors/dm_detection_orchestrator.py`

```
DM 탐지 파이프라인:
  ┌─────────────┐
  │ 입력 미디어  │
  └──────┬──────┘
         ▼
  ┌──────────────┐    ┌──────────────────┐
  │ DM 여부 사전 │───▶│ GAN/DM 분류      │
  │ 스크리닝     │    │ (주파수 분석)     │
  └──────┬───────┘    └────────┬─────────┘
         │ DM 의심              │
         ▼                      ▼
  ┌──────────────┐    ┌──────────────────┐
  │ DistilDIRE   │    │ SeDID            │
  │ (빠른 탐지)  │    │ (단계별 분석)    │
  └──────┬───────┘    └────────┬─────────┘
         │                      │
         ▼                      ▼
  ┌──────────────────────────────────────┐
  │ DiffusionFake (역생성 정밀 분석)      │
  │ — 고신뢰 판정 또는 HITL 트리거       │
  └──────────────────────────────────────┘
```

### Phase 2 산출물

```
신규 파일 (4):
  detectors/dire_detector.py              (~900 LOC)
  detectors/sedid_detector.py             (~600 LOC)
  detectors/diffusion_fake_detector.py    (~700 LOC)
  detectors/dm_detection_orchestrator.py  (~400 LOC)

모델 다운로드: DistilDIRE 체크포인트, DDPM 사전학습 모델
GPU 메모리 요구: DIRE 추론 시 8GB+ VRAM 추가
LangGraph 노드 추가: +3 (dm_screening, dire_analysis, sedid_analysis)
```

---

## Phase 3: 시간·생체 도메인 확장 (v3.2.0)

> **기간:** 5주 | **우선순위:** ★★★★☆
> **목표:** 비디오 시간축 분석 + 생체 신호 분석을 SOTA 수준으로 확장

### 3-A. 시간 도메인 탐지 고도화

**신규 파일:** `services/ai-core/src/detectors/temporal_advanced_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| VideoMAE | Masked Autoencoder 기반 비디오 사전학습 표현 |
| TALL (ICCV 2023) | 시공간 주의 메커니즘 기반 시간적 불일치 탐지 |
| VAST (시공간 학습) | 비디오 전체의 시공간 패턴 통합 분석 |
| ResNeXt+LSTM | 프레임 CNN 특징 → LSTM 시계열 분석 |

```
기대 효과:
- Face Reenactment 탐지: 72% → 93%+ (시간 분석 강화)
- Face2Face/NeuralTextures 대응: 시간적 불일치 포착
```

**대응 생성 도구:** Face2Face, NeuralTextures, First Order Motion, TPS Motion, PIRenderer, DaGAN

### 3-B. 광학 흐름 일관성 분석기

**신규 파일:** `services/ai-core/src/detectors/optical_flow_analyzer.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| FlowNet 기반 분석 | 프레임 간 모션 벡터 추출 + 물리적 일관성 검증 |
| 모션 벡터 통계 | 움직임 벡터의 정규 분포 이탈 감지 |
| 물리 법칙 검증 | 관성/가속/감속의 자연스러움 판정 |
| 카메라 모션 분리 | 카메라 움직임 vs 객체 움직임 분리 후 분석 |

### 3-C. 립싱크 전문 탐지기 (LipForensics)

**신규 파일:** `services/ai-core/src/detectors/lip_forensics_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| LipForensics | 입술 영역 특화 시간적 분석 |
| Vision Temporal Transformer | 입술 움직임의 미세 시간차(10-50ms) 정밀 분석 |
| SyncNet 기반 스코어링 | 오디오-비주얼 동기화 정밀도 수치화 |
| 립싱크 특화 벤치마크 | Wav2Lip, VideoRetalking, Diff2Lip 별도 프로파일 |

```
기대 효과:
- Wav2Lip 탐지: 기존 AV동기화만 → LipForensics 추가 시 95%+
- VideoRetalking 탐지: 3단계 처리 잔여 아티팩트 포착
- Diff2Lip (DM): DIRE + LipForensics 이중 분석
```

**대응 생성 도구:** Wav2Lip, Wav2Lip-GAN, VideoRetalking, Diff2Lip, IP-Lap, PC-AVS, LipGAN (7종)

### 3-D. 생체 신호 확장 — 미세 표정 + 머리 포즈

**기존 파일 확장 + 신규:**

#### `services/ai-core/src/detectors/micro_expression_analyzer.py` (신규)

| 구성 요소 | 구현 내용 |
|----------|----------|
| FACS (Facial Action Coding System) | 46개 AU (Action Unit) 기반 표정 코딩 |
| AU 일관성 분석 | 자연스러운 AU 조합 패턴 vs 합성 평면적 표현 |
| 감정 전이 분석 | 표정 변화의 시간적 자연스러움 검증 |
| 미세 표정 탐지 | 0.04-0.2초 지속 미세 표정 포착 |

#### `services/ai-core/src/detectors/head_pose_dynamics.py` (신규)

| 구성 요소 | 구현 내용 |
|----------|----------|
| 3D 포즈 추정 | 머리 움직임의 6DoF 추적 |
| 물리적 관성 검증 | 가속/감속 패턴의 물리 법칙 준수 여부 |
| 포즈-표정 상관관계 | 머리 움직임과 표정 변화의 자연스러운 상관성 |

```
기대 효과:
- LivePortrait/HelloMeme 대응: 감정 인식 생성 모델도 미세 표정 불일치 탐지
- SadTalker 대응: rPPG + 미세 표정 + 머리 포즈 3중 분석
```

### 3-E. rPPG 분석기 확장

**기존 파일 확장:** `services/ai-core/src/detectors/rppg_analyzer.py`

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| POS 알고리즘 추가 | CHROM + POS 이중 알고리즘으로 정확도 향상 |
| 실시간 모니터링 | Deep-Live-Cam 등 실시간 스트림 대응 |
| 다중 ROI 분석 | 이마/양볼/턱 등 4개 ROI 독립 분석 후 일관성 검증 |
| Anti-injection 방어 | ADAG BiologicalSignalInjector 가짜 rPPG 판별 로직 |

### Phase 3 산출물

```
신규 파일 (5):
  detectors/temporal_advanced_detector.py   (~800 LOC)
  detectors/optical_flow_analyzer.py        (~600 LOC)
  detectors/lip_forensics_detector.py       (~700 LOC)
  detectors/micro_expression_analyzer.py    (~650 LOC)
  detectors/head_pose_dynamics.py           (~500 LOC)

기존 파일 확장 (1):
  detectors/rppg_analyzer.py                (+300 LOC)

LangGraph 노드 추가: +5 (temporal_adv, optical_flow, lip_forensics, micro_expr, head_pose)
모델 다운로드: VideoMAE, FlowNet, SyncNet 체크포인트
```

---

## Phase 4: 오디오 포렌식 + 멀티모달 크로스 분석 (v3.3.0)

> **기간:** 5주 | **우선순위:** ★★★★★ (긴급)
> **목표:** 음성 복제(6종+) 대응 전용 오디오 포렌식 + 멀티모달 크로스 검증

### 4-A. SSL 기반 음성 탐지기

**신규 파일:** `services/ai-core/src/detectors/audio_ssl_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| Wav2Vec2 백본 | 자기지도 사전학습 음성 표현 추출 |
| HuBERT 백본 | Hidden-Unit BERT 기반 음성 특징 |
| WavLM 백본 | 대규모 사전학습 음성 모델 |
| NeXt-TDNN + AMFF | 다층 특징 융합 (EER 0.42% 달성 목표) |
| CNN+LSTM+GRU 앙상블 | 다중 아키텍처 앙상블 (99.84% 목표) |

```
기대 효과:
- 음성 클론 탐지: 0% → 97%+ (완전 신규 역량)
- xTTS, OpenVoice, Tortoise TTS, VALL-E 대응
- ElevenLabs 상용 서비스 탐지 가능
```

**대응 생성 도구:** Coqui xTTS, OpenVoice, Tortoise TTS, VALL-E/VALL-E X, Bark, ElevenLabs (6종)

### 4-B. End-to-End 원시 파형 분석기

**신규 파일:** `services/ai-core/src/detectors/audio_e2e_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| AASIST | 그래프 주의 기반 스푸핑 탐지 (ASVspoof 상위) |
| RawNet2 | 원시 파형 직접 특징 추출 |
| RawGAT-ST | 그래프 주의 + 시간-스펙트럼 통합 |
| ASVspoof 5 호환 | 최신 ASVspoof 챌린지 프로토콜 준수 |

### 4-C. 보코더 핑거프린트 식별기

**신규 파일:** `services/ai-core/src/detectors/vocoder_fingerprint_detector.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| LibriSeVoc 기반 | 보코더별 고유 아티팩트 프로파일 DB |
| 보코더 분류 | WaveGlow, MelGAN, HiFi-GAN, WaveRNN 등 식별 |
| TTS 시스템 추적 | 보코더 식별 → 생성 시스템 역추적 |
| ASVspoof 5 CM 트랙 | 최신 카운터메저 프로토콜 |

```
기대 효과:
- 합성 음성의 생성 시스템까지 추적 가능 (법적 증거화)
- 보코더 핑거프린트 DB 구축 → 신규 보코더 등장 시 점진적 확장
```

### 4-D. SAFF 멀티모달 정합성 분석기

**기존 파일 대폭 확장:** `services/ai-core/src/detectors/av_sync_analyzer.py`

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| SAFF (98%+ 정확도) | 음성-영상 시간적 정합성 정밀 분석 |
| AVTS Framework | Audio-Visual Temporal Synchronization |
| 임계값 적응 조정 | 더빙 영상 오탐 방지 로직 |
| 실시간 스트림 대응 | 청크 기반 점진적 정합성 스코어링 |

### 4-E. 교차 모달 일관성 검증기 확장

**기존 파일 확장:** `services/ai-core/src/detectors/cross_modal_verifier.py`

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| ForgeFinder (ACM TOMM 2025) | 음성/영상/텍스트 3채널 교차 검증 |
| MCGAN | 멀티채널 GAN 탐지 프레임워크 |
| 하이브리드 딥페이크 대응 | 단일 채널만 조작된 공격 탐지 |
| 환경 일관성 분석 | 조명 방향/그림자 패턴/배경 노이즈 교차 검증 |

### 4-F. 환경 일관성 분석기

**신규 파일:** `services/ai-core/src/detectors/environment_consistency_analyzer.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| 조명 방향 추정 | 얼굴+배경 조명 벡터 일관성 |
| 그림자 일관성 | 물리적 그림자 패턴 검증 |
| 배경 노이즈 분석 | 합성 영역 vs 원본의 노이즈 레벨 차이 |
| 색온도 맵 | 얼굴-배경 색온도 불일치 시각화 |

### Phase 4 산출물

```
신규 파일 (5):
  detectors/audio_ssl_detector.py              (~800 LOC)
  detectors/audio_e2e_detector.py              (~600 LOC)
  detectors/vocoder_fingerprint_detector.py    (~500 LOC)
  detectors/environment_consistency_analyzer.py (~550 LOC)

기존 파일 대폭 확장 (2):
  detectors/av_sync_analyzer.py                (+500 LOC)
  detectors/cross_modal_verifier.py            (+400 LOC)

LangGraph 노드 추가: +4 (audio_ssl, audio_e2e, vocoder_id, env_consistency)
모델 다운로드: Wav2Vec2, HuBERT, WavLM, AASIST, RawNet2 체크포인트
```

---

## Phase 5: 적대적 방어 + 역추적 시스템 (v3.4.0)

> **기간:** 4주 | **우선순위:** ★★★★☆
> **목표:** 능동적 사전 방어 + 딥페이크 원본 역추적 — 공격자 우위를 방어자 우위로 전환

### 5-A. 사전적 적대적 교란 (Proactive Defense)

**신규 파일:** `services/ai-core/src/agents/proactive_defense.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| 비가시 교란 주입 | 원본 이미지에 인간 불인식 교란 추가 |
| 딥페이크 품질 저하 유도 | 교란된 이미지로 Face Swap 시 품질 붕괴 |
| 생성 모델별 최적 교란 | DeepFaceLab/InsightFace/LivePortrait 각각 최적화 |
| CVPR 2020 기반 확장 | Disrupting Deepfakes 연구 결과 + 2026 최신 모델 대응 |

```
기대 효과:
- 사전 보호된 이미지의 딥페이크 생성 품질: 80%+ 저하
- Face Swap 시도 자체를 무력화하는 능동 방어
```

### 5-B. 3-Class 분류 시스템

**신규 파일:** `services/ai-core/src/detectors/three_class_classifier.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| Real / Fake / Anti-Forensic | 3-class 분류 (기존 2-class 확장) |
| ID+공간+주파수 다채널 | 3개 도메인 특징 동시 추출 |
| ADAG 공격 탐지 | Red Team 회피 공격 자체를 탐지하는 방어 |
| 적대적 샘플 DB | ADAG 4모듈의 출력을 학습 데이터로 활용 |

```
기대 효과:
- ADAG 공격 탐지율: 신규 역량
- 회피 공격(adversarial examples) 자체를 3번째 클래스로 식별
- Red Team ↔ Blue Team 폐쇄 루프 강화
```

### 5-C. DeepReversion — 딥페이크 역추적

**신규 파일:** `services/ai-core/src/agents/deep_reversion.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| UNet 기반 역추적 | 딥페이크 얼굴 → 원본 얼굴 복원 시도 |
| PSNR/SSIM 평가 | 복원 품질 정량 평가 |
| 소스 ID 추정 | 원본 인물의 특징 벡터 추출 (익명화 옵션) |
| 법적/윤리적 가드레일 | 프라이버시 보호 모드 — 원본 ID 해시만 저장 |

```
기대 효과:
- Face Swap 원본 인물 추적: 법적 수사 지원
- 프라이버시 보호 모드: 원본 얼굴 복원 없이 해시 매칭만
```

### 5-D. ADAG Red Team v2 확장

**기존 파일 확장:** `services/ai-core/src/agents/adag_*.py` 전체

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| DM 기반 공격 모듈 | Diffusion Model 생성물에 대한 Red Team 공격 |
| 오디오 공격 모듈 | 음성 클론 회피 공격 시뮬레이션 |
| 멀티모달 회피 공격 | 영상+음성 동시 교란 |
| 자동 벤치마크 | 신규 탐지기 배포 시 자동 Red Team 테스트 |

### Phase 5 산출물

```
신규 파일 (3):
  agents/proactive_defense.py         (~700 LOC)
  detectors/three_class_classifier.py (~600 LOC)
  agents/deep_reversion.py            (~800 LOC)

기존 파일 확장 (5):
  agents/adag_manager.py              (+300 LOC)
  agents/adag_biological_signal_injector.py (+200 LOC)
  agents/adag_gan_fingerprint_disruptor.py  (+200 LOC)
  agents/adag_temporal_manipulator.py  (+200 LOC)
  agents/adag_text_humanizer.py        (+200 LOC)

신규 ADAG 모듈: +2 (DM Attack, Audio Attack)
```

---

## Phase 6: XAI 법적 증거화 + 출처 인증 강화 (v3.5.0)

> **기간:** 3주 | **우선순위:** ★★★★☆
> **목표:** 법적 증거 수준의 설명 가능성 + 콘텐츠 출처 인증 완성

### 6-A. SHAP/LIME 정량적 기여도 분석

**신규 파일:** `services/ai-core/src/reporters/shap_explainer.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| SHAP (SHapley Additive exPlanations) | 각 탐지 모듈별 판정 기여도 정량화 |
| LIME (Local Interpretable Model-agnostic Explanations) | 개별 예측에 대한 로컬 설명 생성 |
| Bayesian Explainable Analysis | 베이지안 기반 불확실성 정량화 (F1 92%) |
| 법적 보고서 자동 생성 | "왜 가짜인가"에 대한 인간 이해 가능 근거 |

```
기대 효과:
- 법적 증거 수준의 "설명 가능한 탐지"
- 각 모듈 기여도: "rPPG가 45%, 블렌딩 경계가 30%, 주파수가 25% 기여"
- UK Home Office 수준의 포렌식 보고서 자동 생성
```

### 6-B. Grad-CAM++ / Attention Rollout 확장

**기존 파일 확장:** `services/ai-core/src/reporters/xai_visualizer.py`

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| Grad-CAM++ | 개선된 히트맵 (다층 기울기 가중) |
| Attention Rollout | ViT 기반 주의 맵 전파 시각화 |
| 모듈별 히트맵 합성 | CNN + ViT + DM 탐지 히트맵 통합 시각화 |
| 인터랙티브 시각화 | 대시보드에서 히트맵 레이어 on/off |

### 6-C. 콘텐츠 핑거프린팅 시스템

**신규 파일:** `services/ai-core/src/detectors/content_fingerprint.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| pHash (Perceptual Hash) | 시각적 유사도 기반 해시 |
| dHash (Difference Hash) | 차이 해시 기반 변형 탐지 |
| 핑거프린트 DB | 기식별 딥페이크 핑거프린트 저장/검색 |
| 변형 감지 | 리사이즈/크롭/필터 적용 후에도 매칭 |

```
기대 효과:
- 이미 탐지된 딥페이크의 재배포/변형 실시간 탐지
- YouTube Content ID와 유사한 매칭 시스템 자체 구축
```

### 6-D. C2PA v2.2 + Soft Binding 확장

**기존 파일 확장:** `services/ai-core/src/detectors/c2pa_analyzer.py`

| 추가 구성 요소 | 구현 내용 |
|-------------|----------|
| C2PA v2.2 지원 | 최신 규격 완전 준수 (300+ 조직 참여) |
| Soft Binding | 메타데이터 스트리핑 후에도 콘텐츠 매칭 |
| AI 생성 Assertion 강화 | Sora/DALL-E 등의 C2PA 서명 검증 |
| 서명 체인 시각화 | 콘텐츠 생성/편집 전 과정 타임라인 UI |

### Phase 6 산출물

```
신규 파일 (2):
  reporters/shap_explainer.py        (~700 LOC)
  detectors/content_fingerprint.py   (~500 LOC)

기존 파일 확장 (2):
  reporters/xai_visualizer.py        (+400 LOC)
  detectors/c2pa_analyzer.py         (+600 LOC)

대시보드 신규 페이지: XAI 상세 분석 페이지 (SHAP 차트 + 인터랙티브 히트맵)
```

---

## Phase 7: 실시간 파이프라인 + 엣지 배포 (v3.6.0)

> **기간:** 5주 | **우선순위:** ★★★★☆
> **목표:** Deep-Live-Cam 등 실시간 딥페이크 대응 + 모바일/엣지 배포

### 7-A. 실시간 스트리밍 탐지 파이프라인

**기존 파일 대폭 리팩토링 + 신규:**

`services/ai-core/src/detectors/realtime_pipeline.py` (신규)

| 구성 요소 | 구현 내용 |
|----------|----------|
| WebRTC 입력 | 실시간 비디오 스트림 수신 |
| 프레임 샘플링 전략 | 적응형 키프레임 선택 (모든 프레임 분석 불필요) |
| 경량 모델 체인 | rPPG 실시간 + CNN 경량 + 주파수 빠른 체크 |
| < 500ms 레이턴시 | 실시간 판정 목표 |
| 알림 시스템 | 딥페이크 탐지 시 즉시 경보 (WebSocket push) |

```
대응 생성 도구: Deep-Live-Cam, Rope (Live) — 실시간 얼굴 교체 대응
```

### 7-B. 경량 모델 증류 (Knowledge Distillation)

**신규 파일:** `services/ai-core/src/core/model_distillation.py`

| 구성 요소 | 구현 내용 |
|----------|----------|
| Teacher → Student 증류 | 대형 앙상블 → 경량 단일 모델 지식 전이 |
| TensorRT 최적화 | NVIDIA TensorRT로 추론 가속 |
| ONNX Runtime | 크로스 플랫폼 경량 추론 |
| 양자화 (INT8/FP16) | 모델 크기 4-8x 축소 |

### 7-C. 모바일/엣지 SDK

**기존 패키지 확장:** `packages/truthlens-sdk/`

| 구성 요소 | 구현 내용 |
|----------|----------|
| Mobile SDK (iOS/Android) | CoreML / TensorFlow Lite 기반 |
| Edge Device 지원 | Jetson Nano, Raspberry Pi 4+ |
| 오프라인 모드 | 네트워크 없이 기본 탐지 가능 |
| 클라우드 폴백 | 엣지 저신뢰 → 클라우드 정밀 분석 |

### 7-D. 적응형 탐지 라우터

**신규 파일:** `services/ai-core/src/agents/adaptive_router.py`

```
입력 미디어 특성에 따른 동적 탐지 경로 선택:

┌──────────────┐
│ 입력 분석     │
│ (해상도/FPS/  │
│  오디오 유무/ │
│  파일 크기)   │
└──────┬───────┘
       ▼
┌──────────────────────────────────────────┐
│            적응형 라우터                   │
├──────────┬──────────┬──────────┬─────────┤
│ 실시간    │ 고속     │ 정밀     │ 포렌식   │
│ (<500ms)  │ (<5s)   │ (<30s)  │ (<5min) │
│           │         │         │         │
│ rPPG      │ CNN+ViT │ 전체    │ 전체    │
│ 경량CNN   │ 주파수   │ 앙상블  │ 앙상블  │
│ 주파수빠름│ 기본AV  │ DM탐지  │ DM탐지  │
│           │ 블렌딩   │ 오디오  │ 오디오  │
│           │         │ 멀티모달│ 멀티모달│
│           │         │         │ XAI전체 │
│           │         │         │ 법적보고│
└──────────┴──────────┴──────────┴─────────┘
```

### Phase 7 산출물

```
신규 파일 (3):
  detectors/realtime_pipeline.py      (~900 LOC)
  core/model_distillation.py          (~600 LOC)
  agents/adaptive_router.py           (~500 LOC)

패키지 확장:
  packages/truthlens-sdk/mobile/      (신규 디렉토리)
  packages/truthlens-sdk/edge/        (신규 디렉토리)

인프라 추가:
  infra/tensorrt/                     (TensorRT 변환 스크립트)
  infra/onnx/                         (ONNX 변환 파이프라인)
```

---

## Phase 8: 통합 플랫폼 + 생태계 확장 (v3.7.0 → v3.0 GA)

> **기간:** 4주 | **우선순위:** ★★★☆☆
> **목표:** 전체 통합 테스트 + 대시보드 확장 + 생태계 연동 + GA 릴리스

### 8-A. 대시보드 대폭 확장

| 신규 페이지 | 기능 |
|-----------|------|
| **DM Detection Center** | Diffusion Model 탐지 전용 대시보드 — DIRE/SeDID 결과 시각화 |
| **Audio Forensics** | 음성 클론 탐지 결과 — 스펙트로그램, 보코더 ID, Wav2Vec2 스코어 |
| **XAI Deep Dive** | SHAP 폭포차트 + 인터랙티브 Grad-CAM 히트맵 + Bayesian 불확실성 |
| **Realtime Monitor** | 실시간 스트림 탐지 대시보드 — WebRTC 연동 라이브 모니터링 |
| **Threat Intelligence** | 생성 도구별 위협 현황 매트릭스 — 52종 도구 탐지 커버리지 맵 |
| **Forensic Report Builder** | 법적 증거 보고서 커스텀 빌더 — SHAP + 히트맵 + 타임라인 통합 |
| **Content Fingerprint DB** | 핑거프린트 DB 관리 — 등록/검색/매칭 이력 |

### 8-B. LangGraph 파이프라인 v3 아키텍처

```
LangGraph v3 — 38개 탐지 노드 + 적응형 라우팅

                    ┌─────────────┐
                    │  입력 수신    │
                    └──────┬──────┘
                           ▼
                    ┌─────────────┐
                    │ 적응형 라우터 │ ← 실시간/고속/정밀/포렌식 모드 선택
                    └──────┬──────┘
              ┌────────────┼────────────┐
              ▼            ▼            ▼
     ┌────────────┐ ┌──────────┐ ┌──────────┐
     │ 공간 도메인 │ │ DM 탐지  │ │ 오디오   │
     │            │ │          │ │ 포렌식   │
     │ CNN앙상블  │ │ DIRE     │ │ SSL(W2V) │
     │ ViT/Swin  │ │ DistilDIRE│ │ E2E(AASIST)│
     │ Foundation │ │ SeDID    │ │ 보코더ID │
     │ 블렌딩경계 │ │ DiffFake │ │          │
     │ 양안분석   │ │          │ │          │
     └────┬───────┘ └────┬─────┘ └────┬─────┘
          │              │            │
     ┌────────────┐ ┌──────────┐ ┌──────────┐
     │ 시간 도메인 │ │ 생체 신호│ │ 멀티모달 │
     │            │ │          │ │          │
     │ VideoMAE   │ │ rPPG v2  │ │ SAFF     │
     │ TALL/VAST  │ │ 미세표정 │ │ ForgeFinder│
     │ OpticalFlow│ │ 머리포즈 │ │ 환경일관성│
     │ LipForensics││ 깜빡임   │ │ 교차검증 │
     └────┬───────┘ └────┬─────┘ └────┬─────┘
          │              │            │
     ┌────────────┐ ┌──────────┐ ┌──────────┐
     │ 주파수     │ │ 출처 인증│ │ 적대적   │
     │            │ │          │ │ 방어     │
     │ SA3WT      │ │ C2PA v2.2│ │ 3-Class  │
     │ GAN핑거프린트│ │ SynthID │ │ ProactDef│
     │ DCT고도화  │ │ pHash/dHash│ │ DeepRev │
     └────┬───────┘ └────┬─────┘ └────┬─────┘
          │              │            │
          └──────────────┼────────────┘
                         ▼
              ┌─────────────────┐
              │  앙상블 퓨전     │ ← MC Simulation 최적화 가중치
              │  (가중 투표)     │
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │ CrewAI 합의      │ ← 6 → 10+ 전문가 에이전트
              │ AutoGen 토론     │ ← 불확실 시 적대적 토론
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │  XAI 설명 생성   │ ← SHAP + Grad-CAM++ + Bayesian
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │  최종 판정       │ ← Real / Fake / Anti-Forensic
              │  + 법적 보고서   │    + 생성 도구 추정
              └─────────────────┘
```

### 8-C. CrewAI 전문가 확장 (6 → 12)

| 기존 전문가 | 신규 전문가 |
|-----------|-----------|
| Visual Forensics Expert | **DM Detection Expert** (Diffusion Model 전문) |
| Audio Forensics Expert | **Voice Clone Expert** (음성 복제 전문) |
| Biometric Analyst | **Lip-Sync Expert** (립싱크 전문) |
| OCR/Document Expert | **Frequency Domain Expert** (주파수 분석 전문) |
| A/V Sync Expert | **Adversarial Defense Expert** (적대적 공격 분석) |
| Chief Analyst | **Legal Evidence Expert** (법적 증거 정리) |

### 8-D. 통합 테스트 + 벤치마크

| 테스트 카테고리 | 내용 |
|-------------|------|
| 단위 테스트 | 신규 탐지기 38종 각각의 정확도 검증 |
| 통합 테스트 | 전체 파이프라인 엔드투엔드 |
| Red Team 자동 벤치마크 | ADAG v2로 모든 탐지기 자동 공격 테스트 |
| 생성 도구별 대응 테스트 | 52종 생성 도구 샘플 각각에 대한 탐지율 측정 |
| 성능 벤치마크 | 실시간/고속/정밀/포렌식 각 모드 레이턴시 |

```
목표 테스트 수: 89 (현재) → 350+ (Rev 3.0)
목표 커버리지: 100% 통과
```

### 8-E. 생태계 연동

| 연동 대상 | 구현 |
|----------|------|
| Telegram Bot | 미디어 전송 → 즉시 탐지 → 결과 응답 |
| Slack Integration | 채널 모니터링 + 자동 탐지 + 알림 |
| Chrome Extension | 웹 이미지/비디오 우클릭 탐지 |
| WordPress Plugin | CMS 업로드 미디어 자동 스캔 |
| API Marketplace | 공개 API 마켓플레이스 등록 (RapidAPI 등) |

### Phase 8 산출물

```
대시보드 신규 페이지: 7
CrewAI 전문가 추가: 6 (총 12)
LangGraph 노드: 17 → 38 (2.2x 확장)
통합 테스트: 89 → 350+
생태계 연동: 5개 플랫폼
```

---

## 10. 생성↔탐지 대응 매트릭스 (목표)

> Sheet 3 "생성↔탐지 매핑" 기반 — Rev 3.0 완성 시 전수 대응 목표

| 생성 도구 | 1차 탐지 | 2차 탐지 | 3차 탐지 | 생체 신호 | XAI | 현재 상태 → Rev3 |
|----------|---------|---------|---------|----------|-----|-----------------|
| **DeepFaceLab** | CNN+ViT 앙상블 | GAN 핑거프린트 | 블렌딩 경계 (SBI) | rPPG v2 | Grad-CAM++ | ⚠️ → ✅ |
| **Deep-Live-Cam** | 생체 신호 (rPPG) | 시간적 불일치 (TALL) | CNN+ViT+Foundation | rPPG 실시간 | Attention | 🔴 → ✅ |
| **Wav2Lip** | SAFF AV동기화 | LipForensics | Wav2Vec2 음성 | 미세 표정 | SHAP | 🔴 → ✅ |
| **VideoRetalking** | SAFF | CodeFormer 아티팩트 | TALL 시간일관성 | 미세표정+입술 | Grad-CAM+SHAP | 🔴 → ✅ |
| **Diff2Lip** | DIRE/DistilDIRE | SAFF AV동기화 | SeDID | rPPG+미세표정 | Bayesian | 🔴 → ✅ |
| **SadTalker/LivePortrait** | 생체 신호 (rPPG) | 광학 흐름 | LNCLIP-DF+DiffusionFake | rPPG+깜빡임+머리포즈 | Grad-CAM | ⚠️ → ✅ |
| **HelloMeme/FLOAT** | DIRE/DistilDIRE | 생체 신호 (rPPG) | LNCLIP-DF | rPPG+미세표정+머리포즈 | Bayesian+SHAP | 🔴 → ✅ |
| **Face2Face/NeuralTextures** | TALL/VideoMAE 시간 | CNN 텍스처 | DCT 주파수 | 미세 표정 | Grad-CAM | ⚠️ → ✅ |
| **xTTS/OpenVoice/VALL-E** | SSL Wav2Vec2/HuBERT | AASIST/RawNet2 | 보코더 핑거프린트 | N/A | SHAP | 🔴 → ✅ |
| **Stable Diffusion/DALL-E** | DIRE/DistilDIRE | LNCLIP-DF | SeDID | N/A | Grad-CAM+SHAP | 🔴 → ✅ |
| **Sora/SVD** | DIRE+시간분석 | LNCLIP-DF | 환경 일관성 | rPPG(인물시) | Bayesian 종합 | 🔴 → ✅ |
| **ComfyUI+DeepFuze** | 다층 앙상블 필수 | SAFF+음성탐지 | C2PA 출처인증 | rPPG+미세표정+보코더 | 전체 XAI | 🔴 → ✅ |

---

## 11. 기술 스택 확장 로드맵

### 신규 의존성

| Phase | 핵심 라이브러리 | 용도 |
|-------|-------------|------|
| 1 | `timm`, `einops`, `transformers` | ViT/Swin, Foundation Model |
| 1 | `PyWavelets` | 웨이블릿 분석 (SA3WT) |
| 2 | `diffusers`, `accelerate` | DIRE/DistilDIRE DM 추론 |
| 3 | `mmflow` / `RAFT` | 광학 흐름 분석 |
| 3 | `py-feat`, `OpenFace` | FACS/AU 미세 표정 분석 |
| 4 | `speechbrain`, `fairseq` | Wav2Vec2, HuBERT, AASIST |
| 5 | `foolbox`, `art` | 적대적 교란 생성 |
| 6 | `shap`, `lime` | XAI 정량적 설명 |
| 7 | `tensorrt`, `onnxruntime` | 모델 가속/경량화 |
| 7 | `aiortc` | WebRTC 실시간 수신 |

### GPU 메모리 요구사항

| 구성 | VRAM | 대응 |
|------|------|------|
| 개발 환경 (기본) | 12GB | Ollama 경량 모델 + 기본 탐지 |
| 개발 환경 (DM 탐지) | 16GB+ | DIRE 추론 + CNN/ViT 앙상블 |
| 프로덕션 (권장) | 24GB+ | 전체 파이프라인 + vLLM + 실시간 |
| 프로덕션 (최적) | 48GB+ (2× A6000) | 병렬 추론 + 모든 모델 상주 |

### Docker Compose 확장

```
현재 12 서비스 → 목표 18 서비스:
  + tensorrt-server     (TensorRT 추론 서버)
  + audio-forensics     (오디오 전용 추론)
  + dm-detector         (DM 탐지 전용 추론)
  + realtime-gateway    (WebRTC 게이트웨이)
  + fingerprint-db      (콘텐츠 핑거프린트 DB)
  + model-registry      (모델 버전 관리)
```

---

## 12. KPI 및 성공 지표

### 탐지 정확도 목표

| 카테고리 | 현재 (v2.13) | Rev 3.0 목표 | 측정 방법 |
|---------|-------------|-------------|----------|
| Face Swap 탐지율 | ~87% | **96%+** | FF++, Celeb-DF, DFDC 벤치마크 |
| Face Reenactment 탐지율 | ~72% | **93%+** | FF++ Reenactment 셋 |
| Lip-Sync 탐지율 | ~55% (기본 AV만) | **95%+** | Wav2Lip/VideoRetalking 테스트셋 |
| DM 생성 이미지 탐지율 | ~30% (주파수만) | **94%+** | GenImage 벤치마크 |
| DM 생성 비디오 탐지율 | ~20% | **90%+** | Sora/SVD 샘플 테스트 |
| 음성 클론 탐지율 | 0% (미구현) | **97%+** | ASVspoof 5 LA 벤치마크 |
| 실시간 탐지 레이턴시 | N/A | **< 500ms** | Deep-Live-Cam 대응 |
| ADAG 회피 공격 방어율 | ~60% | **85%+** | 3-Class + ADAG v2 자동 벤치마크 |
| 일반화 (미지 모델) | ~50% | **88%+** | 학습 미포함 생성 모델 테스트 |

### 프로젝트 규모 지표

| 지표 | 현재 | Rev 3.0 목표 |
|------|------|-------------|
| 탐지 모듈 수 | 20 | **38** |
| Agent 모듈 수 | 10 | **16** |
| LangGraph 노드 수 | 17 | **38** |
| CrewAI 전문가 수 | 6 | **12** |
| 대시보드 페이지 수 | 14 | **21** |
| 테스트 수 | 67 | **350+** |
| Docker 서비스 수 | 12 | **18** |
| 총 Python LOC | ~56,000 | **~95,000** |
| 대응 생성 도구 수 | 8 (완전) | **44 (완전)** |

### 전체 타임라인 요약

```
Phase 1: 공간·주파수 고도화          [4주]  v3.0.0  ████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░
Phase 2: DM 전용 탐지 엔진           [5주]  v3.1.0  ░░░░█████░░░░░░░░░░░░░░░░░░░░░░░░░░
Phase 3: 시간·생체 확장              [5주]  v3.2.0  ░░░░░░░░░█████░░░░░░░░░░░░░░░░░░░░░
Phase 4: 오디오 + 멀티모달           [5주]  v3.3.0  ░░░░░░░░░░░░░░█████░░░░░░░░░░░░░░░░
Phase 5: 적대적 방어 + 역추적        [4주]  v3.4.0  ░░░░░░░░░░░░░░░░░░░████░░░░░░░░░░░░
Phase 6: XAI 법적 증거화             [3주]  v3.5.0  ░░░░░░░░░░░░░░░░░░░░░░░███░░░░░░░░░
Phase 7: 실시간 + 엣지              [5주]  v3.6.0  ░░░░░░░░░░░░░░░░░░░░░░░░░░█████░░░░
Phase 8: 통합 + GA 릴리스           [4주]  v3.0 GA ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░████
                                                    ─────────────────────────────────────
                                          총 기간:              약 35주 (8.75개월)
```

---

## 부록 A: 신규 파일 목록 (전체)

```
services/ai-core/src/detectors/     (신규 14, 확장 4)
  ├── vit_detector.py                    [Phase 1] 신규 ~800 LOC
  ├── blending_boundary_detector.py      [Phase 1] 신규 ~600 LOC
  ├── frequency_analyzer.py              [Phase 1] 신규 ~700 LOC
  ├── gaze_analyzer.py                   [Phase 1] 신규 ~500 LOC
  ├── few_shot_learner.py                [Phase 1] 확장 +400 LOC
  ├── dire_detector.py                   [Phase 2] 신규 ~900 LOC
  ├── sedid_detector.py                  [Phase 2] 신규 ~600 LOC
  ├── diffusion_fake_detector.py         [Phase 2] 신규 ~700 LOC
  ├── dm_detection_orchestrator.py       [Phase 2] 신규 ~400 LOC
  ├── temporal_advanced_detector.py      [Phase 3] 신규 ~800 LOC
  ├── optical_flow_analyzer.py           [Phase 3] 신규 ~600 LOC
  ├── lip_forensics_detector.py          [Phase 3] 신규 ~700 LOC
  ├── micro_expression_analyzer.py       [Phase 3] 신규 ~650 LOC
  ├── head_pose_dynamics.py              [Phase 3] 신규 ~500 LOC
  ├── rppg_analyzer.py                   [Phase 3] 확장 +300 LOC
  ├── audio_ssl_detector.py              [Phase 4] 신규 ~800 LOC
  ├── audio_e2e_detector.py              [Phase 4] 신규 ~600 LOC
  ├── vocoder_fingerprint_detector.py    [Phase 4] 신규 ~500 LOC
  ├── environment_consistency_analyzer.py[Phase 4] 신규 ~550 LOC
  ├── av_sync_analyzer.py                [Phase 4] 확장 +500 LOC
  ├── cross_modal_verifier.py            [Phase 4] 확장 +400 LOC
  ├── three_class_classifier.py          [Phase 5] 신규 ~600 LOC
  ├── content_fingerprint.py             [Phase 6] 신규 ~500 LOC
  ├── c2pa_analyzer.py                   [Phase 6] 확장 +600 LOC
  └── realtime_pipeline.py               [Phase 7] 신규 ~900 LOC

services/ai-core/src/agents/        (신규 3, 확장 5)
  ├── proactive_defense.py               [Phase 5] 신규 ~700 LOC
  ├── deep_reversion.py                  [Phase 5] 신규 ~800 LOC
  ├── adaptive_router.py                 [Phase 7] 신규 ~500 LOC
  ├── adag_manager.py                    [Phase 5] 확장 +300 LOC
  ├── adag_biological_signal_injector.py [Phase 5] 확장 +200 LOC
  ├── adag_gan_fingerprint_disruptor.py  [Phase 5] 확장 +200 LOC
  ├── adag_temporal_manipulator.py       [Phase 5] 확장 +200 LOC
  └── adag_text_humanizer.py             [Phase 5] 확장 +200 LOC

services/ai-core/src/reporters/      (신규 1, 확장 1)
  ├── shap_explainer.py                  [Phase 6] 신규 ~700 LOC
  └── xai_visualizer.py                  [Phase 6] 확장 +400 LOC

services/ai-core/src/core/           (신규 1)
  └── model_distillation.py              [Phase 7] 신규 ~600 LOC

services/dashboard/src/pages/        (신규 7)
  ├── DMDetectionPage.tsx                [Phase 8]
  ├── AudioForensicsPage.tsx             [Phase 8]
  ├── XAIDeepDivePage.tsx                [Phase 8]
  ├── RealtimeMonitorPage.tsx            [Phase 8]
  ├── ThreatIntelPage.tsx                [Phase 8]
  ├── ForensicReportPage.tsx             [Phase 8]
  └── FingerprintDBPage.tsx              [Phase 8]

총 신규 코드: ~18,000 LOC (신규) + ~3,700 LOC (확장) = ~21,700 LOC 추가
현재 56,000 LOC → Rev 3.0 목표 ~78,000 LOC (Python만)
```

---

## 부록 B: 위험 요소 및 완화 전략

| 위험 | 영향도 | 완화 전략 |
|------|-------|----------|
| GPU 메모리 부족 (DIRE 추론) | 높음 | DistilDIRE 우선 구현 → 3.2x 경량화 |
| DM 탐지 모델 학습 데이터 부족 | 높음 | GenImage + AI-generated 벤치마크 활용 |
| 실시간 탐지 레이턴시 미달 | 중간 | 적응형 라우터로 경량 모델 체인 우선 |
| 음성 클론 다국어 대응 | 중간 | 한국어/영어 우선 → 일본어/중국어 점진 확장 |
| ADAG v2 Red Team 공격 다양성 | 중간 | ComfyUI 파이프라인 기반 자동 생성 |
| 모델 호환성 (Ollama/vLLM) | 낮음 | 기존 inference_client.py 추상화 레이어 활용 |
| 법적/윤리적 이슈 (DeepReversion) | 높음 | 프라이버시 보호 모드 기본값, 법적 가드레일 |

---

> **Rev 3.0은 TruthLens를 "부분 탐지 도구"에서 "52종 생성 도구 전수 대응 + 법적 증거화 + 실시간 방어"가 가능한 세계 최고 수준의 딥페이크 대응 플랫폼으로 진화시키는 거대 규모 업그레이드입니다.**

---

*문서 끝 | TruthLens Rev 3.0 Upgrade Plan v1.0*
