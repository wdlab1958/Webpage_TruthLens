> ⚠️ **미검증 고지 (2026-11-26)** — 이 문서에 나오는 정확도·탐지율·성능 수치는 재현 가능한 측정이 뒷받침되지 않는 **미검증 수치 또는 목표치**입니다. 제품의 현재 정확도는 검증되지 않았습니다. 기준 문서: `docs/ACCURACY_STATUS.md` · 릴리스 범위: `docs/RELEASE_SCOPE.md`

# TruthLens — 오류 점검 결과 및 Phase별 고도화 구현 계획서

| 항목 | 내용 |
|---|---|
| 대상 | TruthLens Deepfake Detection Platform (Dashboard v3.0 / AI Core API Rev2.0) |
| 점검 환경 | `http://10.10.10.64:7001` (Vite dev server) → `/api/v1` (FastAPI, 134 endpoints) |
| 점검일 | 2026-10-28 |
| 작성 | WDLAB / A3-AI WG |
| 점검 방식 | 블랙박스 + 그레이박스 — 브라우저에서 프론트엔드 소스(Vite 노출), OpenAPI 스펙, 실제 API 응답(GET 전용), 분석 이력 47건 데이터 교차 검증, 36개 라우트 렌더링 스캔 |
| 한계 | 백엔드 Python 소스는 직접 열람하지 않았음. 백엔드 원인은 **API 동작에서 역추적한 추정**이며 `[추정]`으로 표기. 쓰기(PUT/POST/DELETE) 계열은 파괴적 테스트를 하지 않았음 |

---

## 0. Executive Summary

1. **프론트엔드는 안정적**이다. 36개 라우트 전부 런타임 오류 없이 렌더링되고, 콘솔 에러도 없다.
2. **백엔드는 "보이는 기능"과 "실제 추론" 사이에 큰 간극이 있다.** 모듈별 상세 분석 대시보드(ViT, Foundation, Audio SSL, Gaze, Lip, Temporal 등)의 수치는 실제 모델 추론이 아닌 **공통 시드에서 파생된 합성값**으로 판단된다. 포렌식 제품에서 이는 가장 치명적인 신뢰성 결함이다.
3. **인증이 사실상 꺼져 있다.** 토큰 없이도, 혹은 임의의 Bearer 값으로도 사용자 목록(19명, 이메일 포함)·조직·분석 이력이 조회된다.
4. **판정이 결정론적이지 않다.** 동일 영상(`Younghune.mp4`)을 10회 분석한 결과가 REAL 0.57 ~ FAKE 1.00 ~ UNCERTAIN 0.99로 흩어진다. 시각 판정이 LLM 자유서술 파싱에 의존하는 구조가 원인이다.
5. **Fail-open 구조**다. 빈 파일·깨진 파일·`.exe`도 판정(UNCERTAIN 0.6, three-class "real")을 받는다. 실패·누락 신호가 기본값(0.35, 0.6, −100 dB)으로 채워져 "증거"로 쓰인다.
6. 2026년 기술 수준 대비 가장 큰 격차는 **(a) in-the-wild 일반화 평가 체계 부재, (b) 완전 합성 T2V(Veo 3.1·Sora 2·Kling·Seedance 2.0) 탐지, (c) 근거 기반(grounded) MLLM 설명, (d) 주입 공격(Injection Attack) 방어, (e) C2PA/SynthID 및 AI기본법 대응**이다.

**권고:** 신규 기능 확장 이전에 Phase 0–1(보안·Fail-closed·결정론)을 먼저 게이트로 통과시킨 뒤, Phase 2의 평가 하네스를 기준선으로 삼아 탐지 코어를 교체한다.

---

## 1. 현재 아키텍처 재분석

### 1.1 구성 요약

| 계층 | 구성 | 관찰 |
|---|---|---|
| Dashboard | React 18 + Vite + TanStack Query + Zustand + Recharts, i18n 4개(ko/en/ja/zh), 36 라우트 | `npm run dev` 상태로 네트워크에 노출 |
| API Gateway | FastAPI "TruthLens AI Core API Rev2.0", `/api/v1`, 134 paths, 29 schemas | `/ai/*`와 무접두 경로가 이중 노출 |
| Pipeline | 14 노드: preprocess → parallel_analysis → few_shot → ocr_text_forensics → cross_modal → fusion → autogen_debate → xai → make_verdict → tgd_analysis → c2pa_analysis → synthid_detection → forensic_tracking → generate_tracking_report | 온톨로지 v1.0.0, SWRL 규칙 6, StateKey 27 |
| Detector Modules | 40개 (visual 14, audio 4, av_sync 1, biological 3, temporal 9, text 2, metadata 3, infra 3, tgd 1) | 대부분 `parallel_analysis` 노드 |
| Fusion | 고정 가중치: biological 0.30 / visual 0.25 / audio 0.15 / av_sync 0.15 / few_shot 0.10 / ocr_text 0.05 | 가용 모달리티에 따른 재정규화 없음 `[추정]` |
| LLM/VLM | Ollama(localhost:11434). primary/fast/VLM 3슬롯 모두 `exaone-deep:7.8b`, korean `qwen2.5:7b` | 설치 모델: qwen3:4b·1.7b, gemma3:4b·1b, exaone-deep:7.8b, qwen2.5:7b |
| Multi-Agent | AutoGen debate, DSPy optimize, RAG, A2A, guardrails | 판정 경로에 LLM 토론이 개입 |
| 부가 기능 | ADAG Red Team, MC-Fusion 시뮬레이션, Proactive Defense(PGD/FGSM 등), Model Fingerprinter, TGD Registry(788 모델), Threat Intel(52 도구), Audit Hash Chain(11건 무결) | 일부는 정적 카탈로그 성격 |
| 운영 | 비동기 큐(workers 4), `/metrics`(Prometheus text) | 큐 카운터가 영속되지 않음 |

### 1.2 현재 데이터 흐름

```mermaid
flowchart LR
  U[Upload / URL] --> P[preprocess]
  P --> PA[parallel_analysis<br/>40 modules]
  PA --> FS[few_shot ✗ ImportError]
  FS --> OCR[ocr_text_forensics]
  OCR --> CM[cross_modal<br/>기본값 0.6 고정]
  CM --> F[fusion<br/>고정 가중치]
  F --> AG[autogen_debate<br/>LLM 비결정성]
  AG --> X[xai]
  X --> V[make_verdict]
  V --> T[tgd / c2pa / synthid / tracking]
  T --> R[report]
```

핵심 구조적 문제: **결정(verdict)의 최종 단계에 비결정적 LLM 토론과 자유서술 파싱이 끼어 있고**, 결측 신호가 상수로 채워진 채 융합된다. 이는 WDLAB 설계 원칙(fail-closed, deterministic auditability)과 정면으로 충돌한다.

---

## 2. 오류 점검 결과

심각도: **P0** 즉시 조치(보안/무결성) · **P1** 판정 신뢰성 · **P2** 운영/품질

### 2.1 P0 — Critical

| ID | 결함 | 근거(재현) | 영향 | 조치 |
|---|---|---|---|---|
| **C-01** | **인증 미적용** | Authorization 헤더 없이 `GET /users/me` → 200, role=ANALYST. `Bearer abc` 같은 임의 값도 200. `GET /users` → 19명(id/email/name/role) 노출. `/organizations`, `/ai/detect/history`(36 KB)도 무인증 조회 | 개인정보·분석 대상 미디어 경로 유출, 권한 상승 가능성. 쓰기 엔드포인트도 열려 있을 가능성 큼 `[추정]` | 의존성 주입 단계에서 JWT 검증 강제, `AUTH_DISABLED`류 플래그 제거, RBAC 데코레이터 전 라우터 적용, 회귀 테스트 |
| **C-02** | **모듈 상세 대시보드 수치가 실제 추론이 아님** | `broken.jpg` 1건에 대해 Audio SSL(wav2vec2 0.698/hubert 0.696/wavlm 0.67), Foundation(UniFD 0.698/LNCLIP 0.696/DINOv2 0.67), Frequency(FFT 0.698), Gaze(corneal 0.698/0.696/0.67), Lip(0.698/0.696/0.67), Temporal(VideoMAE 0.698/0.696/0.67)이 **동일 수열**. 이미지·`.exe`에 TTS 판별("ElevenLabs","Bark")과 파일별 EER(1.03%) 부여. ViT attention heatmap이 주기적 등차 패턴 | 포렌식 결과의 진정성 붕괴. 감사·법적 증거로 사용 불가 | 실제 추론이 없는 패널은 `DEMO` 배지 또는 비활성화. 결과는 반드시 `pipeline run_id`의 실제 모듈 출력에서만 파생 |
| **C-03** | **Fail-open 입력 처리** | `empty.jpg`, `broken.jpg`, `evil.exe`가 큐에 들어가 UNCERTAIN 0.6 판정, three-class는 `empty.jpg`를 "real"(0.48)로 분류. visual은 "No frames"로 skip인데 cross_modal은 SUSPICIOUS 0.6, visual_text 1.0 | 무효 입력이 유효 판정처럼 기록·집계됨 | MIME 매직바이트 검증, 디코딩 사전검사, 최소 해상도/길이 조건 미충족 시 **422 + 판정 미생성** |
| **C-04** | **few_shot 모듈 상시 실패** | 모든 영상 분석에서 `few_shot: SKIPPED — No module named 'few_shot_learner'`. 온톨로지상 파일은 `detectors/visual/few_shot_learner.py` | 가중치 0.10이 매번 비어 있음 → 융합 왜곡 | import 경로 수정(`detectors.visual.few_shot_learner`), 기동 시 모듈 로드 self-test로 fail-fast |
| **C-05** | **VLM 슬롯에 텍스트 전용 모델 배정** | `/health`, `/models`: vlm_primary/high_precision/fast 모두 `exaone-deep:7.8b`(텍스트 추론 모델) | VLM Analyzer가 이미지를 실제로 보지 못함 → 시각 근거 환각 | 멀티모달 모델로 교체(설치된 `gemma3:4b` 즉시 사용 가능, 중기적으로 Qwen2.5-VL 계열), 기동 시 vision capability 검사 |

### 2.2 P1 — 판정 신뢰성

| ID | 결함 | 근거 | 조치 |
|---|---|---|---|
| **H-01** | 판정 비결정성 | `Younghune.mp4` 10회: REAL 0.5718~0.6694, UNCERTAIN 0.8752~0.9929, FAKE 1.0. audio/av_sync 점수는 매번 동일한데 visual(0.28~0.52)·final만 변동 | LLM temperature=0·seed 고정, 입력 SHA-256 기반 결과 캐시, LLM은 판정이 아닌 설명 전용으로 분리 |
| **H-02** | 시각 점수를 LLM 자유서술에서 정규식 파싱 | 설명문에 "Score: 0"인데 파싱 결과 3, 문장이 잘린 채 저장("is**\n\n* **Face…") | JSON Schema 강제 출력(Ollama `format`), 파싱 실패 시 FAILED 상태 |
| **H-03** | Confidence 의미 불일치 | final 0.40 → UNCERTAIN인데 confidence 0.99. FAKE에 confidence 1.0 다수 | `p_fake`(보정 확률)와 `confidence`(불확실성) 분리 정의, 1.0 금지(클리핑), 보정(ECE) 관리 |
| **H-04** | 실패 sentinel이 증거로 둔갑 | rPPG `SNR −100.00 dB`(log(0) 추정)이 [HIGH] 근거. biological 0.35/0.40 상수 반복. 깜빡임 2회로 분당 13.98회 산출 후 "정상 15–20회" 위반으로 HIGH | 모듈 결과에 `status: OK/INSUFFICIENT/FAILED` 도입, OK가 아니면 융합·근거에서 제외. 임계치 문헌 재검토, 최소 관측 길이 조건 |
| **H-05** | av_sync 내부 모순 | summary "Lip-sync issue detected (corr −0.39, delay −917 ms)"인데 `is_suspicious=false`, 근거 severity LOW, delay 부호가 −917/+917 혼재 | 판정 규칙 단일화, 부호 규약 문서화, 단위 테스트 |
| **H-06** | cross_modal 기본값 고정 | 거의 모든 건이 SUSPICIOUS / 0.6, 프레임 없을 때도 동일 | 입력 부족 시 INSUFFICIENT 반환 |
| **H-07** | 영상 프레임 샘플링 과소 | 약 95초 처리에 `num_frames_analyzed` 1~2 | 장면 전환 기반 + 균등 샘플링(최소 16~32 프레임), 얼굴 트랙 단위 집계 |
| **H-08** | 생체신호 가중치 과대 | biological 0.30이 최대 가중치. 최근 연구는 고품질 딥페이크가 원본(driving) 영상의 심박을 물려받는다고 보고 | 가중치 축소 + 학습형 융합으로 대체(Phase 3) |

### 2.3 P2 — 운영·품질

| ID | 결함 | 근거 | 조치 |
|---|---|---|---|
| M-01 | Dev 서버 네트워크 노출 | `/src/*.tsx`, `jsxDEV` 메타데이터에 `/home/tlqjf/ai_project/TruthLens/...` 절대경로, HMR 소켓 | `vite build` 산출물을 Nginx/Caddy로 서빙, dev는 localhost 바인딩 |
| M-02 | 서버 절대경로 응답 노출 | history `media_path: /home/ubuntu-02/ai_project/TruthLens/uploads/...` | 응답 DTO에서 제거, 객체 키/서명 URL로 대체 |
| M-03 | 큐 통계 비영속 | 이력 47건인데 `total_processed: 0` | Redis/DB 카운터, Prometheus counter로 이관 |
| M-04 | 잘못된 모델 매핑 | `llama3.2:8b → meta-llama/Llama-3.2-8B-Instruct`(존재하지 않는 크기) | 매핑 정리, 기동 시 HF 존재 검증 |
| M-05 | 이중 라우팅 | 대부분 `/ai/x`와 `/x` 모두 200, `ontology`만 `/ai` 전용 | 단일 prefix, 구 경로는 deprecation 헤더 후 제거 |
| M-06 | SynthID "탐지" 모듈의 실효성 | SynthID 검출기는 Google 전용(포털·Gemini·Enterprise API)이며 공개 라이브러리가 아님 | Google API 연동(옵트인, 데이터 반출 고지) 또는 "미지원"으로 명시 |
| M-07 | 근거 없는 성능 표기 | realtime 모델 `accuracy: 0.94`, `latency_ms: 1200` 하드코딩, Threat Intel coverage 93.3%, Fingerprinter 프로파일 `sample_count: 0` | 평가 하네스 산출값으로만 표시 |
| M-08 | 테스트 데이터 혼입 | 운영 이력에 `empty.jpg`, `evil.exe`, 중복 test 파일 다수 | 환경 분리(dev/stage/prod DB), 시드 데이터 태깅 |
| M-09 | 토큰 localStorage 보관 | `truthlens-auth`에 JWT | HttpOnly·SameSite 쿠키 + CSRF 토큰, 또는 짧은 만료+refresh |
| M-10 | 404/에러 바운더리 부재 | 잘못된 경로에서 React Router 기본 ErrorBoundary | 커스텀 NotFound·ErrorBoundary |

### 2.4 정상 확인 항목

- 프론트엔드 36 라우트 렌더링, 콘솔 에러 없음 (`/admin/organizations`, `/admin/api-keys`는 중첩 라우트로 정상)
- Ollama 연결, 큐 워커 4, 감사 해시체인 11/11 무결
- 온톨로지 무결성 검사 위반 0건

---

## 3. 2026년 기술 수준 대비 Gap 분석

### 3.1 기술 동향 요약

- **일반화 위기:** Deepfake-Eval-2024(실유통 딥페이크, 영상 45h·오디오 56.5h·이미지 1,975장, 52개 언어)에서 오픈소스 SOTA의 AUC가 영상 50%, 오디오 48%, 이미지 45% 하락. 상용 탐지기도 포렌식 분석가 수준에는 못 미침. 학계 벤치마크 성능 상승이 상당 부분 shortcut learning이라는 분석도 있음.
- **단순 기준선의 재평가:** 사전학습 백본(UniversalFakeDetect 계열)을 튜닝한 단순 모델이 Deepfake-Eval-2024에서 약 81%로, 선두 상용(82%)에 근접.
- **완전 합성 영상:** Veo 3.1(네이티브 오디오, 최대 4K), Sora 2, Kling, Runway Gen-4, Seedance 2.0 등. 얼굴 아티팩트 중심 탐지로는 부족하며, D3(2차 특징 기반 training-free), DeMamba/GenVideo, 물리 기반 검증(PIVOT), 워터마크 제거 견고성(RobustSora)이 화두.
- **MLLM 근거 추론:** FakeVLM, BusterX++, Veritas(HydraFake), VIGIL(부위 근거 구조화 추론, OmniFake), Skyra(근거 기반 아티팩트 추론) 등 "탐지 + 위치 근거 + 설명" 일체형으로 이동.
- **오디오:** 대형 다국어 판별형 SSL(XLS-R, WavLM-Large, UniSpeech-SAT)이 일관되게 우수(Spoof-SUPERB). XLS-R+SLS, AASIST 계열, MoE-LoRA(MoLEx, ASVspoof5 EER 5.56%). 코덱·노이즈 증강이 핵심.
- **생체신호의 한계:** 고품질 딥페이크가 driving 영상의 rPPG(심박)를 계승 → 전역 심박 유무가 아닌 얼굴 내 국소 혈류의 시공간 패턴 분석으로 전환 필요.
- **Provenance:** C2PA Content Credentials 확산, SynthID는 OpenAI·NVIDIA·Kakao·ElevenLabs로 확장, 2026-10-07 공개 Detector 포털 오픈, Google Cloud에 AI Content Detection API. 단 C2PA 부재가 위조의 증거는 아님.
- **규제:** 한국 AI기본법 2026-01-22 시행(생성물 표시 의무, 최대 3,000만 원 과태료, 1년 이상 계도기간). EU AI Act 제50조(합성 콘텐츠 기계판독 표시) 2026-08-02 발효.
- **실시간·KYC:** 가상카메라/스트림 주입 공격이 liveness를 우회. CEN/TS 18099가 ISO 30107-3(PAD)과 별도로 주입공격탐지(IAD) 클래스를 규정.
- **평가 지표:** 저 FPR 구간(TPR@FPR=0.1%)에서 급락 — TalkingHeadBench. 정적 모델 대신 지속 갱신형(BitMind BMF 등) 운영 모델 부상.

### 3.2 Gap 매트릭스

| 영역 | 2026 기준 | TruthLens 현재 | Gap |
|---|---|---|---|
| 평가 체계 | in-the-wild 다중 벤치마크, 저FPR·보정 지표, 회귀 게이트 | 평가 하네스 없음, 성능 수치 하드코딩 | **Critical** |
| 시각 백본 | CLIP ViT-L/14·DINOv2/v3 등 VFM + 경량 어댑터 | 대시보드에 이름만 존재, 실추론 미확인 | **Critical** |
| 완전 합성 T2V | D3/DeMamba/물리일관성/AV 동시생성 검증 | 얼굴 중심 모듈, 1~2 프레임 | **High** |
| MLLM 설명 | 부위 근거·구조화 추론, 탐지기 출력에 grounding | 텍스트 LLM 자유서술 + 정규식 | **High** |
| 오디오 | XLS-R/WavLM 동결 + AASIST/SLS, 코덱 증강, ASVspoof5 | MFCC/ZCR 등 수작업 특징 | **High** |
| 생체신호 | 국소 혈류 시공간 맵, 낮은 가중치 | 전역 심박·깜빡임 규칙, 최대 가중치 | **High** |
| 융합/판정 | 학습형 융합, 확률 보정, abstain(보류) | 고정 가중치, 결측=상수, LLM 토론 개입 | **High** |
| Provenance | C2PA 검증, SynthID API, 법규 리포트 | 모듈 존재, 실효성 미확인 | **Medium** |
| 실시간 | 주입공격탐지(IAD), 챌린지-응답, SLO | 프레임 분석 API | **Medium** |
| MLOps | 지속 재학습, 드리프트 감시, 모델 레지스트리 | Distillation 모델 0, 레지스트리 정적 | **Medium** |

---

## 4. Phase별 구현 계획

> 원칙: **Fail-closed · Deterministic auditability · Phase-gated · HITL.** 각 Phase는 **Exit Gate**를 통과해야 다음 Phase로 진행한다. 일정은 1인 아키텍트 + Claude Code 보조 기준 추정치.

### Phase 0 — 긴급 안정화 (1~2주) · P0 해소

| # | 작업 | 산출물 |
|---|---|---|
| 0-1 | JWT 검증을 FastAPI 전역 Depends로 강제, 무인증 화이트리스트(`/health`, `/auth/*`)만 허용, RBAC(ADMIN/ANALYST/VIEWER) | `core/security.py`, 권한 매트릭스 문서 |
| 0-2 | 인증 회귀 테스트: 134 경로 × {무토큰, 위조토큰, 만료토큰, 하위권한} → 401/403 기대 | `tests/security/test_authz_matrix.py` |
| 0-3 | 입력 검증 fail-closed: 매직바이트(libmagic), 확장자 화이트리스트, ffprobe/PIL 디코딩 사전검사, 최소 해상도·길이 | 422 응답 스키마 `InvalidMediaError` |
| 0-4 | 합성 수치 패널 격리: 실제 출력이 없는 모듈 페이지에 `DEMO` 배지 또는 feature flag로 비활성 | 모듈별 `implemented: bool` 레지스트리 |
| 0-5 | few_shot import 수정 + 기동 시 40개 모듈 로드 self-test, 실패 시 서비스 기동 거부 또는 모듈 명시적 비활성 | `/health/modules` |
| 0-6 | VLM 슬롯을 멀티모달 모델로 교체(즉시: `gemma3:4b`), 기동 시 이미지 입력 smoke test | `config/models.yaml` |
| 0-7 | 프로덕션 빌드 서빙, dev 서버 localhost 바인딩, 응답에서 절대경로 제거 | Nginx 설정, DTO 수정 |
| 0-8 | 운영 DB에서 테스트 데이터 분리·태깅 | 마이그레이션 스크립트 |

**Exit Gate 0:** 인증 매트릭스 100% 통과 · 무효 입력 0건이 판정 생성 · 모듈 로드 self-test 통과 · 외부에서 `/src/*` 접근 불가

### Phase 1 — 판정 신뢰성·결정론 (2~3주) · P1 해소

| # | 작업 | 상세 |
|---|---|---|
| 1-1 | **ModuleResult 표준 스키마** | `{module, version, status: OK/INSUFFICIENT/FAILED/SKIPPED, p_fake, uncertainty, evidence[], latency_ms, input_hash}`. OK가 아니면 융합·근거에서 제외 |
| 1-2 | **동적 가중치 재정규화** | 가용 모달리티만으로 합이 1이 되도록. 가용 비중이 임계 미만이면 `INSUFFICIENT_EVIDENCE` 판정 |
| 1-3 | **결정론 보장** | LLM temperature 0·seed 고정, 프레임 샘플링 seed 고정, `(media_sha256, pipeline_version, model_versions)` 키 캐시. 동일 입력 재분석 시 비트 단위 동일 결과 |
| 1-4 | **LLM 역할 축소** | AutoGen 토론·VLM은 판정에 개입하지 않고 설명·검토 의견만 생성(판정은 수치 경로가 결정). 판정과 LLM 의견이 충돌하면 HITL 큐로 |
| 1-5 | **구조화 출력** | Ollama `format`에 JSON Schema 지정, 파싱 실패 = FAILED |
| 1-6 | **판정 의미 재정의** | `verdict ∈ {AUTHENTIC, LIKELY_AUTHENTIC, INCONCLUSIVE, LIKELY_MANIPULATED, MANIPULATED}`, `p_fake`(보정 확률), `confidence`(1−불확실성). 확률 0.01~0.99 클리핑 |
| 1-7 | **센티넬 제거 및 규칙 재검토** | rPPG SNR 산출 불가 시 INSUFFICIENT, 깜빡임은 최소 관측 30초·이벤트 수 하한, av_sync 부호 규약·판정 규칙 단일화 |
| 1-8 | **프레임 샘플링** | 장면 전환 + 균등 샘플링 최소 16~32 프레임, 얼굴 트랙 단위 집계 |
| 1-9 | **감사 체인 확장** | 판정마다 입력 해시·모델 버전·설정 해시·ModuleResult 전체를 해시체인에 기록 |

**Exit Gate 1:** 동일 입력 20회 재분석 결과 분산 0 · 모든 근거 항목이 status=OK 모듈에서만 생성 · 판정·confidence 의미 문서화 및 UI 반영

### Phase 2 — 평가 하네스 & 데이터 기반 (3~4주)

| # | 작업 | 상세 |
|---|---|---|
| 2-1 | 벤치마크 수집·정규화 | 영상: FF++, Celeb-DF v2, DF40, **Deepfake-Eval-2024**, TalkingHeadBench, GenVidBench / 이미지: GenImage, AIGIBench / 오디오: ASVspoof 2019 LA·2021 DF·**ASVspoof5**, In-the-Wild |
| 2-2 | 한국어 도메인셋 | 국내 방송·SNS·보이스피싱 시나리오(동의·라이선스 확보), Korean TTS(국산 TTS 포함) |
| 2-3 | 지표 | AUC, EER, **TPR@FPR=1%/0.1%**, ECE(보정), 모듈별 커버리지, p95 지연 |
| 2-4 | 평가 러너 | `truthlens-eval` CLI — 데이터셋×파이프라인 버전 매트릭스, 결과를 MLflow에 기록 |
| 2-5 | 회귀 게이트 | 모델/가중치 변경 PR마다 핵심 셋 자동 평가, 기준선 대비 하락 시 merge 차단 |
| 2-6 | 대시보드 연동 | M-07 하드코딩 수치를 평가 결과로 대체 |

**Exit Gate 2:** 현재 파이프라인의 기준선 리포트 확정(모달리티별·데이터셋별) · 회귀 게이트 CI 가동

### Phase 3 — 탐지 코어 현대화 (4~6주)

| 영역 | 구현 | 비고 |
|---|---|---|
| 이미지/프레임 | VFM 백본(CLIP ViT-L/14, DINOv2·v3) 동결 + LoRA/선형 프로브 앙상블 | 단순 백본 튜닝이 in-the-wild에서 상용 근접 |
| 얼굴 조작 | 부위(눈·입·턱선) 단위 특징 + 블렌딩 경계(SBI 계열 자기합성 증강) | VIGIL식 part-grounding과 연결 |
| 완전 합성 영상 | D3(training-free 2차 시간 특징) + 시간 트랜스포머(VideoMAE 계열) + 물리 일관성 검사 | Veo 3.1/Sora 2/Kling/Seedance 샘플을 평가셋에 지속 추가 |
| 오디오 | XLS-R 300M / WavLM-Large 동결 + AASIST 또는 SLS 백엔드, 코덱·노이즈·채널 증강 | MFCC 규칙 모듈은 보조 특징으로 강등 |
| AV 동기 | SyncNet 계열 임베딩 + 지연 추정, AV 동시생성 영상용 교차모달 일관성 | H-05 해소 후 |
| 생체신호 | 전역 심박 → 얼굴 영역별 혈류 시공간 맵 일관성 | 가중치는 학습형 융합에서 결정 |
| 융합 | 고정 가중치 → 스태킹(로지스틱/GBM) + Temperature/Isotonic 보정 + abstain 임계 | 결측 모달리티 마스킹 학습 |
| 경량화 | 실시간 경로용 증류 모델(Distillation 메뉴 실가동) | p95 지연 SLO와 연동 |

**Exit Gate 3:** Deepfake-Eval-2024 영상/오디오/이미지에서 Phase 2 기준선 대비 유의미한 개선(목표치는 기준선 확정 후 설정) · ECE ≤ 0.05 목표 · 고정 가중치 코드 제거

### Phase 4 — Grounded MLLM 설명·XAI (3~4주)

| # | 작업 |
|---|---|
| 4-1 | 로컬 VLM 정비: 판정 근거 설명 전용(Qwen2.5-VL 7B 또는 gemma3 계열), 구조화 출력 |
| 4-2 | **Grounding 규칙:** VLM은 탐지기가 제시한 영역·프레임·주파수 근거만 서술 가능. 탐지기 근거 없는 주장은 자동 폐기 |
| 4-3 | 실제 Grad-CAM/Attention Rollout(VFM), 오디오 시간축 saliency, SHAP는 융합 모델 입력 기준으로 계산 |
| 4-4 | XAI Deep Dive 페이지를 실데이터로 교체(C-02 해소의 마지막 단계) |
| 4-5 | 한국어 포렌식 보고서 템플릿(판정·근거·한계·재현정보), 분석가 HITL 서명 |

**Exit Gate 4:** 설명문 근거의 100%가 ModuleResult evidence ID로 역추적 가능

### Phase 5 — Provenance & 규제 대응 (2~3주)

| # | 작업 |
|---|---|
| 5-1 | C2PA 검증: `c2pa-rs`/`c2patool`로 매니페스트·서명 체인 검증, "부재 ≠ 위조" 원칙을 UI·보고서에 명시 |
| 5-2 | SynthID: Google AI Content Detection API 연동(옵트인, 데이터 반출 고지·HITL 승인), 미연동 시 "미검사" 표기 |
| 5-3 | 워터마크 견고성 평가: 재인코딩·크롭·워터마크 제거 시나리오(RobustSora 류) |
| 5-4 | 컴플라이언스 리포트: 한국 AI기본법 표시 의무, EU AI Act 제50조 매핑, 증거 보존(해시체인 외부 앵커링 옵션) |

**Exit Gate 5:** C2PA 표준 샘플셋 검증 통과 · 법규 매핑 리포트 자동 생성

### Phase 6 — 실시간 & 주입공격 방어 (3~4주)

| # | 작업 |
|---|---|
| 6-1 | WebRTC 스트리밍 수집, 슬라이딩 윈도우 판정, p95 지연 SLO(업무 마감시간 기준 정의) |
| 6-2 | 주입공격탐지(IAD): 가상카메라 드라이버·에뮬레이터 신호, 센서 노이즈(PRNU) 일관성, 프레임 타이밍 지터 |
| 6-3 | 무작위 챌린지-응답(가림·측면 회전·조명 변화)으로 실시간 face-swap 스트레스 |
| 6-4 | CEN/TS 18099 · ISO/IEC 30107-3 정렬 테스트 계획 |
| 6-5 | 실시간 모델 카드: 정확도·지연은 Phase 2 하네스 측정값만 표기 |

**Exit Gate 6:** 내부 레드팀(ADAG) 주입 시나리오 탐지율 리포트 · SLO 충족

### Phase 7 — 지속 진화 운영 (상시)

| # | 작업 |
|---|---|
| 7-1 | Threat Intel 크롤러 → 신규 생성기 샘플 자동 수집 → 라벨링 큐(HITL) → 평가셋/학습셋 편입 |
| 7-2 | 월간 재학습 + 카나리 배포 + 롤백, 모델 레지스트리(MLflow) |
| 7-3 | 드리프트 감시: 입력 분포·점수 분포·INCONCLUSIVE 비율 |
| 7-4 | ADAG Red Team을 CI 단계로 편입(적대적 섭동·rPPG 주입·워터마크 제거) |
| 7-5 | WDLAB-LLMOps / ARGUS 연계: 품질 진단 지표와 실시간 감시 이벤트 연동 |

---

## 5. 일정 개요

```mermaid
gantt
  dateFormat  YYYY-MM-DD
  title TruthLens 고도화 로드맵 (추정)
  section 안정화
  Phase 0 긴급 안정화        :p0, 2026-11-02, 12d
  Phase 1 신뢰성·결정론      :p1, after p0, 18d
  section 기반
  Phase 2 평가 하네스        :p2, after p1, 24d
  section 코어
  Phase 3 탐지 코어 현대화   :p3, after p2, 40d
  Phase 4 Grounded XAI       :p4, after p3, 24d
  section 확장
  Phase 5 Provenance·규제    :p5, after p2, 18d
  Phase 6 실시간·IAD         :p6, after p4, 24d
```

Phase 5는 탐지 코어와 독립적이므로 Phase 2 이후 병행 가능.

---

## 6. KPI 정의

| KPI | 정의 | 측정 시점 |
|---|---|---|
| 결정론 지수 | 동일 입력 N회 재분석 시 verdict·p_fake 분산 | Phase 1 이후 상시 (목표: 0) |
| In-the-wild AUC | Deepfake-Eval-2024 모달리티별 AUC | Phase 2 기준선 → Phase 3 비교 |
| 저FPR 재현율 | TPR@FPR=1%, 0.1% | Phase 2~ |
| 보정 오차 | ECE | Phase 3~ (목표 ≤ 0.05) |
| 근거 추적률 | 설명 문장 중 evidence ID 연결 비율 | Phase 4 (목표 100%) |
| 무효 입력 차단율 | 무효 미디어 중 판정 미생성 비율 | Phase 0 (목표 100%) |
| 인증 커버리지 | 보호 대상 엔드포인트 중 401/403 정상 비율 | Phase 0 (목표 100%) |
| INCONCLUSIVE 비율 | 보류 판정 비중(과다 시 커버리지 부족 신호) | 상시 모니터링 |

---

## 7. 즉시 실행 체크리스트 (이번 주)

- [ ] C-01 인증 강제 및 권한 매트릭스 테스트
- [ ] C-03 입력 검증 fail-closed (매직바이트·디코딩 사전검사)
- [ ] C-04 few_shot import 경로 수정 + 모듈 로드 self-test
- [ ] C-05 VLM 슬롯 `gemma3:4b`로 교체 후 이미지 smoke test
- [ ] C-02 합성 수치 패널 `DEMO` 배지 처리
- [ ] M-01/M-02 프로덕션 빌드 서빙, 응답 절대경로 제거
- [ ] H-01 LLM temperature 0 · 입력 해시 캐시 (Phase 1 선행 착수)

---

## 부록 A. 재현 절차 (토큰 값은 기재하지 않음)

```bash
BASE=http://10.10.10.64:7001/api/v1
# C-01 무인증 접근
curl -s -o /dev/null -w "%{http_code}\n" $BASE/users/me
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer abc" $BASE/users/me
curl -s $BASE/users | jq 'length'
# C-05 모델 슬롯
curl -s $BASE/models | jq '.models[] | {model_type, model_name}'
# C-04 few_shot 실패
curl -s "$BASE/ai/detect/history?limit=50" | jq '.items[] | .details.few_shot.reason' | sort | uniq -c
# C-02 수치 동일성
for m in audio-ssl foundation-models frequency-analysis gaze-analysis lip-forensics temporal-analysis; do
  curl -s $BASE/ai/detection/$m | jq -c --arg id e6fe2475-be7f-4251-9e03-531c6292c3c2 \
    '.results[] | select(.id==$id) | [to_entries[] | select(.value|type=="number") | .value][0:3]'
done
# H-01 비결정성
curl -s "$BASE/ai/detect/history?limit=50" | jq -r '.items[] | select(.file_name=="Younghune.mp4") | "\(.verdict) \(.confidence) \(.modality_scores.final)"'
```

## 부록 B. 참고 자료

- Deepfake-Eval-2024 (CVPR 2026 Workshops / arXiv 2503.02857): https://arxiv.org/pdf/2503.02857
- Deepfake-Eval-2024 기준선 재평가 요약: https://www.emergentmind.com/topics/deepfake-eval-2024-225af502-90fe-4f7f-8baf-c42dc70123cd
- Deepfake Detection that Generalizes Across Benchmarks (2026): https://www.researchgate.net/publication/404573457_Deepfake_Detection_that_Generalizes_Across_Benchmarks
- March 2026 Deepfake Detection Papers (GazeCLIP, VIGIL 등): https://www.insightface.ai/blog/march-2026-deepfake-detection-papers
- TalkingHeadBench: https://arxiv.org/html/2505.24866v2
- Continuously Evolving Deepfake Detection (BitMind BMF): https://arxiv.org/abs/2607.13234
- Deepfake Video Detection in 2026 — Sora 2, Veo 3: https://couldthisbetrue.com/blog/deepfake-video-detection-2026/
- PIVOT: Physics-Grounded Verification for AI-Generated A/V: https://arxiv.org/pdf/2609.15562
- Skyra: Grounded Artifact Reasoning: https://arxiv.org/pdf/2512.15693
- RobustSora: https://arxiv.org/pdf/2512.10248
- Spoof-SUPERB (ICASSP): https://arxiv.org/abs/2603.01482
- MoLEx (ASVspoof5): https://arxiv.org/pdf/2509.09175
- Towards Scalable AASIST: https://arxiv.org/html/2507.11777v1
- High-quality deepfakes have a heart! (Frontiers in Imaging 2025): https://www.frontiersin.org/journals/imaging/articles/10.3389/fimag.2025.1504551/full
- SynthID Detector 공개(2026-10): https://ecosistemastartup.com/google-abre-synthid-detector-para-detectar-contenido-de-ia/
- C2PA vs SynthID 검증 가이드: https://c2paviewer.com/articles/verify-ai-generated-image-c2pa-synthid
- AI기본법 시행·표시 의무: https://mobile.newsis.com/view/NISX20260121_0003484769 , https://wikidocs.net/blog/@openwiki/25888/
- 주입공격과 Liveness 한계: https://www.signzy.com/blogs/liveness-detection-bypass-deepfake-injection , https://neurovision.ru/?p=5135
