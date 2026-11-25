 TruthLens DeepFake Detection System

<div align="center">

![Status](https://img.shields.io/badge/status-active-success.svg)
![Version](https://img.shields.io/badge/version-4.5.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.10--3.13-blue.svg)
![License](https://img.shields.io/badge/license-WDLAB%20Commercial-blue.svg)
![AI](https://img.shields.io/badge/AI-Multi--Agentic-purple.svg)
![Inference](https://img.shields.io/badge/Inference-Ollama%20%7C%20vLLM-orange.svg)
![ADAG](https://img.shields.io/badge/ADAG-Red%20Team-red.svg)
![Dashboard](https://img.shields.io/badge/Dashboard-React%2FVite-61dafb.svg)
![Test](https://img.shields.io/badge/unit%20tests-960%20passed%20%C2%B7%201%20skipped%20(2026--11--26)-brightgreen.svg)
![Accuracy](https://img.shields.io/badge/accuracy-%EB%AF%B8%EA%B2%80%EC%A6%9D%20(unverified)-lightgrey.svg)
![Frameworks](https://img.shields.io/badge/Multi--Agent-8%20Frameworks-ff69b4.svg)
![Detectors](https://img.shields.io/badge/detector%20modules-40%20(verdict--capable%3A%20see%20%2Fhealth%2Fmodels)-blueviolet.svg)
![Coverage](https://img.shields.io/badge/coverage-187%20features-green.svg)
![Updated](https://img.shields.io/badge/updated-2026--11--26-green.svg)
![Formal](https://img.shields.io/badge/Formal%20Verification-TLA%2B%20L2%20F1--F4%20FIXED-0A7E8C.svg)
![FaceMesh](https://img.shields.io/badge/FaceMesh-468%20Landmarks-00BCD4.svg)
![MediaPipe](https://img.shields.io/badge/MediaPipe-Tasks%20API-4285F4.svg)
![DnCNN](https://img.shields.io/badge/DnCNN-Phase%201%2B2-00C853.svg)
![SRM](https://img.shields.io/badge/SRM-30%20Kernels-FF6F00.svg)
![Profiles](https://img.shields.io/badge/T--GD%20Profiles-55%20Models-7C3AED.svg)
![ThreatIntel](https://img.shields.io/badge/Threat%20Intel-Auto%20Crawl-E91E63.svg)
![Ontology](https://img.shields.io/badge/Ontology-OWL%202.0-4B8BBE.svg)
![SWRL](https://img.shields.io/badge/SWRL-6%20Rules-orange.svg)
![Harness](https://img.shields.io/badge/Agent%20Harness-ADAG%20Red%20Team-red.svg)
![Module39](https://img.shields.io/badge/Module%2039-Model%20Fingerprinter-blueviolet.svg)
![T-GD](https://img.shields.io/badge/T--GD-500%20Model%20Attribution-7C3AED.svg)
![LES](https://img.shields.io/badge/LES-Legal%20Evidence%20Score-059669.svg)

차세대 멀티모달 에이전틱 AI 기반 딥페이크 탐지 시스템

[기능](#-주요-기능) •
[아키텍처](#-시스템-아키텍처) •
[설치](#-설치-방법) •
[대시보드](#-react-대시보드) •
[사용법](#-사용-방법) •
[API](#-api-문서) •
[에이전트](#-멀티-에이전트-프레임워크) •
[사용자 가이드 Rev4](TruthLens_Guide_Rev4.md) •
[사용자 가이드 Rev4.1](TruthLens_Guide_Rev4-1_v441.docx)

**WDLAB Commercial Software License — Copyright © 2026 WDLAB**
**Research Director: Brian Lee  |  Investigator: Younghune Han**

**2026-11-26 | v4.5.0**

</div>

---

## 🛡️ 상용화 하드닝 (v4.5.0) — Nov.26, 2026

> **판정 보조 — 단독 증거로 사용할 수 없음.** TruthLens 의 판정은 자동화 도구의 보조 자료이며, **탐지 정확도는 검증되지 않았다**
> (`docs/ACCURACY_STATUS.md`). 모든 판정 응답과 보고서에 이 고지가 들어간다.

| 문서 | 내용 |
|---|---|
| `docs/RELEASE_READINESS.md` | 출시 준비 체크리스트 (항목 / 상태 / 근거 파일·테스트) |
| `docs/RELEASE_SCOPE.md` | 판매 릴리스 포함·제외 범위 (Phase 3~7 미구현분, C2PA/SynthID, i18n) |
| `docs/ACCURACY_STATUS.md` | 정확도 현황(미검증), 삭제·정정한 수치, 재현 가능한 평가 절차 |
| `docs/INSTALL.md` | 사양, 필수 비밀값, 첫 관리자 생성, 백업·복구, 업그레이드 주의 |
| `docs/DATA_RETENTION.md` | 개인정보 보존기간·삭제 |
| `THIRD_PARTY_LICENSES.md` | 제3자 라이선스, 상업 이용 제한·카피레프트 구성요소 |
| `CHANGELOG.md` | 변경 이력 (버전 단일 출처: `VERSION`) |

### 보안 기본값 (secure by default)

- **인증은 항상 켜져 있다** — 끄는 설정이 없다. 공개 경로는 `/`, `/health*`, `/metrics`, `/auth/{login,register,request-code,verify-code}`, `/docs`·`/redoc`·`/openapi.json` 뿐이다.
- **기본 계정·기본 비밀번호·기본 서명키가 없다.** `TRUTHLENS_JWT_SECRET` 미설정 시 `logs/.jwt_secret`(0600)에 무작위 키를 만들고, 32자 미만이거나 `changeme` 류의 값이면 **기동을 거부**한다. 게이트웨이는 `JWT_SECRET`·`DB_PASSWORD` 가 없으면 기동하지 않는다(과거 기본값 `truthlens-jwt-secret-change-me` 제거).
- **첫 관리자**는 1회용 부트스트랩 토큰(`logs/.bootstrap_token` 또는 `TRUTHLENS_BOOTSTRAP_TOKEN`)으로만 만든다. 이후 자가 가입은 기본적으로 닫혀 있다(`TRUTHLENS_ALLOW_SELF_REGISTRATION=1` 로 허용, ADMIN 부여 불가). 절차: `docs/INSTALL.md` §4.3.
- **WebSocket(`/ws/*`) 인증** — 과거에는 인증 없이 열려 있었다. 이제 `?token=<JWT>` 또는 `Authorization` 헤더가 필요하다.
- **와일드카드 CORS 금지** — `CORS_ORIGINS` 의 `*` 는 무시된다(개발용 플래그 `TRUTHLENS_DEV_ALLOW_WILDCARD_CORS=1` 은 경고 로그와 함께 자격증명 전송을 끈다).
- **URL 분석 SSRF 방어** — `POST /detect/url` 은 http/https·허용 포트만 받고, 해석된 주소가 사설·루프백·링크로컬(169.254.169.254 포함)이면 거부한다. 리다이렉트는 홉마다 재검증하고 본문 크기를 제한한다.
- `DATABASE_URL`·MinIO·LLMOps 추적 키의 기본 자격증명 제거, Compose/Helm 기본 비밀값 제거.

### 이번에 고친 결함

| 구분 | 결함 | 조치 | 회귀 테스트 |
|---|---|---|---|
| 합성 수치 | `/ai/detection/*` 14+1개 패널이 파일명 해시로 만든 점수를 반환(기본 `badge` 모드) | 본문 삭제 → 항상 `모델 미설치 — 판정 불가`(`MODEL_NOT_INSTALLED`). `GET /health/models` 모델 인벤토리 추가 | `tests/test_model_inventory_abstain.py` |
| 합성 수치 | XAI Grad-CAM 격자·"Bayesian" 분산이 작업 ID 해시 난수, 이력 폴백 점수도 해시 | 삭제(히트맵 없음, std/CI = null) | 同 |
| 수치 오표기 | BI `accuracy`/`f1_score`/`precision` 이 실제로는 신뢰도 통계. 에이전트 비교·증류·실시간 모델에 고정 정확도 | `accuracy: null`, 키 정정, 고정 수치 삭제 | 同 |
| F2 (형식 검증) | 모델 교체가 끼어든 분석 결과가 플래그만 달고 **그대로 반환**(혼합 판정) | 결과 폐기 → 새 스냅샷으로 재실행(기본 2회) → 계속 교체되면 명시적 판정 보류 | `tests/test_result_cache_model_swap.py::test_F2_*` + TLC |
| F3 | Celery 재시도 시 작업 상태 `FAILED → DONE` 역전이, 재전달 시 감사·결과 행 중복 | 상태 단조화(최종 실패만 FAILED), 작업 단위 멱등 | `tests/test_celery_retry_idempotency.py` |
| F4 | 결과 캐시 디스크 쓰기 비원자적(읽는 쪽이 잘린 파일 관측, 실패 시 기존 항목 손상) | 임시 파일 + fsync + `os.replace` | `tests/test_result_cache_atomic_write.py` |
| 보안 | 위 "보안 기본값" 항목 전부 (WebSocket 미인증, 기본 서명키, 무제한 가입, SSRF, 인증코드가 `hash()` 기반) | — | `tests/security/test_secure_defaults.py`, `services/gateway/test/secrets.test.js` |
| 보고서 | 포렌식 보고서 내보내기가 존재하지 않는 메서드를 호출해 항상 4줄 텍스트만 반환 | PDF(reportlab) / HTML / JSON / TXT 로 실제 내용 내보내기, 전 형식에 사용 한계 고지 | `tests/test_usage_notice.py` |
| 개인정보 | 업로드 미디어 자동 삭제가 Celery 전용(72h)·미디어만 대상, 이력 삭제가 파일을 남김 | 보존기간(30/365/1095일) 자동 삭제, 분석 건 단위 삭제가 미디어·보고서·캐시·객체저장소 사본까지 삭제 | `tests/test_retention.py` |
| 배포 | 컨테이너 배치(`/app/src`)에서 `parents[4]` IndexError 로 import 실패, 모델 설정 경로가 작업 디렉터리 의존 | `core/paths.py` / 경로 해석 보강 | `tests/test_paths_version.py` |

### 남아 있는 한계 (알고 출하할 것)

- **정확도 미검증.** 라벨이 있는 벤치마크 측정이 없다. 2026-11-26 스모크 실행은 표본 1건(판정 보류)이다.
- **학습된 탐지 체크포인트 없음** — ViT/DIRE/SeDID/블렌딩/오디오 E2E/보코더/T-GD 등 17~18개 모듈이 `NOT_INSTALLED`. 판정은 VLM(Ollama)·생체신호·A/V 동기화·OCR·CLIP few-shot 에 의존한다.
- **Phase 3~7 미구현**, C2PA 서명 검증·SynthID 검증 없음(휴리스틱/매니페스트 판독에 그침), 다국어 UI 미완 — `docs/RELEASE_SCOPE.md`.
- Docker Compose·Helm 배포는 이 릴리스에서 빌드·기동 검증을 하지 않았다. PostgreSQL `analysis_jobs`·핑거프린트 DB·감사 로그의 자동 삭제는 없다.
- 제3자 라이선스: Gemma·Llama(맞춤 약관), GPL 빌드 FFmpeg, AGPL MinIO, MiniCPM-V(미확인) 등 법무 검토가 필요한 항목이 남아 있다 — `THIRD_PARTY_LICENSES.md` §4~5.
- `.docx`/`.pdf`/`.pptx` 기획·마케팅 문서의 정확도 수치는 정정하지 않았다.

---

## 🔬 형식 검증 (Formal Verification) — Oct.29, 2026 (F2~F4: Nov.26, 2026)

| 항목 | 내용 |
|---|---|
| 적용 표준 | **WDLAB-STD-VERIFY-001 v1.0** (Unified Proof-Skills Standard, 2026-10-29) — W1 Bug hunt, proof-skills 0.1.1 / TLA+ TLC 2026.10.28 |
| concern | `result-cache-model-swap` — 분석 진행 중 `PUT /ai/ollama/config`로 LLM/VLM 모델을 교체하면, 교체 **전** `model_versions` 라벨로 계산된 결정론 캐시 키에 교체 **후**(또는 혼합) 모델이 만든 판정이 저장·감사기록되는 경합 |
| 판정 | **FIXED** (F1) · 달성 레벨 **L2** (TLA+ BOUNDED-PASS) · 경계 `Workers=2, Versions=2, MaxSwaps=2, NumCalls=2` → 15,856 distinct states, depth 23 · 신뢰 기반: TLC 2026.10.28 + 추상화(모델버전 dict→라벨 1개, 캐시=원자 레지스터, 판정=사용 모델버전의 함수; `formal/result-cache-model-swap/SCOPE.md`) |
| 수정 | `core/ollama_client.py` `reload_generation` 펜스 + `core/versioning.py` `model_generation()` + `agents/langgraph_orchestrator.py::detect()` 가 `ainvoke` 후 모델버전/세대를 재확인해 바뀌었으면 **캐시에 쓰지 않고** `model_swap_during_run=true` 플래그 (3파일 +33/−2). 재현 테스트 `services/ai-core/tests/test_result_cache_model_swap.py` (수정 전 2 FAIL → 수정 후 2 PASS, 관련 기존 테스트 88 PASS) |
| F2~F4 (2026-11-26) | **F2 FIXED**: 교체가 감지된 실행은 폐기하고 새 스냅샷으로 재실행(`TRUTHLENS_MODEL_SWAP_MAX_RERUNS`, 기본 2), 계속 교체되면 명시적 판정 보류 — 엄격 속성 `NoMixedVerdictStrict` 가 fix ON 에서 성립(`MC.cfg`, 9,240 distinct states), F1 만 적용한 모델에서는 여전히 위반(`MC_strict.cfg`). **F3 FIXED**(재현됨): Celery 작업 상태 단조화 + 멱등. **F4 FIXED**(재현됨): 결과 캐시 원자적 쓰기. 속성 정의 변경(판정 보류 허용 절 추가)은 `formal/README.md` 에 모델 변경으로 보고 |
| 실행 | `TLC_WORKERS=4 ./formal/run_all.sh` (8 config 기대값 단언) · `venv/bin/python -m pytest services/ai-core/tests/test_result_cache_model_swap.py -v` |
| 산출물 | `formal/` (CANDIDATES, SCOPE, CORRESPONDENCE, Spec/Properties.tla, 5 cfg, evidence/, findings.json) · 보고서 `formal/reports/2026-10-29-result-cache-model-swap.md` / `~/ai_project/Proof-Skills/TruthLens_ProofSkills_Report_2026-10-29.docx` |

> "검증됨"은 위 **레벨 + 경계 + 신뢰 기반**과 함께만 유효하다 (표준 §16).

### W5 CI 회귀 가드 — Nov.16, 2026
- `.github/workflows/formal.yml` (`formal-verification`, fail-closed): `formal/**` 또는 CORRESPONDENCE.md가 가리키는 소스(`langgraph_orchestrator.py`, `core/{ollama_client,result_cache,versioning}.py`, `api/{server,tasks}.py`, `vlm_analyzer.py`, `docs/VERDICT_SEMANTICS.md`, `docs/ADR_INDEX.md`) 변경 PR/push마다 **Three-Config 게이트**(2026-11-26 부터 8 config: MC·MC_f1only PASS / MC_bug·MC_strict·MC_sanity·MC_sanity_hit·MC_sanity_abstain·MC_sanity_rerun FAIL(12)) (구 5 config: MC PASS / MC_bug·MC_sanity·MC_sanity_hit·MC_strict FAIL(12) 기대값 단언, `formal/run_all.sh`)와 **W6 드리프트 검사**(`formal/tools/correspondence_check.py` — 모델→코드 포인터 깨짐 0)를 실행하며, 하나라도 어긋나면 머지를 막는다. nightly 03:17 KST.
- CORRESPONDENCE.md 대상 파일을 바꾸는 PR은 `formal/result-cache-model-swap/{Spec.tla,CORRESPONDENCE.md}` 갱신 여부를 함께 확인한다 (drift-check의 "Mapped source files changed" 단계가 목록을 출력).

---

## 최근 업데이트 (2026-11-26 기준)

### 2026-11-26 — v4.5.0 상용화 하드닝 — 위 "상용화 하드닝" 섹션과 `CHANGELOG.md` 참조

### 2026-10-29 — 형식 검증 1차 사이클 (`formal/`), 결과 캐시 모델 교체 경합 F1 수정 — 위 "형식 검증" 섹션 참조

### 2026-10-15 — WDLAB-LLMOps 트레이싱 연동 + 풀스택 런처 `Run-truthlens.sh` + 프로덕션 정적 서버 `serve.mjs` (워킹트리 변경, 미커밋)

2026-08-05 작업분으로, 아래 항목은 **워킹트리에만 존재하며 아직 커밋되지 않은 변경**입니다 (+86 / -7, 코드 6파일 + 신규 스크립트 2개).

#### 1. WDLAB-LLMOps 자동 트레이싱 (Observability)

| 파일 | 변경 |
|------|------|
| `services/ai-core/src/api/server.py` | 모듈 로드 시 `wdlab_llmops.init()` 호출 — 프로젝트명 `truthlens`, `WDLAB_BACKEND_URL` / `WDLAB_API_KEY_ADMIN` / `WDLAB_PROJECT_NAME` 환경변수로 설정. SDK 미설치·백엔드 다운 시 `warnings.warn` 후 정상 기동 |
| `src/main.py` | CLI 실행(`python main.py <media>`)도 동일하게 `init()` 후 `TruthLensDeepfakeDetector.detect()` 에 `@wdlab_track` 부착 |
| `services/ai-core/src/agents/langgraph_orchestrator.py` | LangGraph 파이프라인 진입점 `TruthLensDeepfakeDetector.detect()` 에 `@wdlab_track` 부착 |
| `services/ai-core/src/core/inference_client.py` | `OllamaProvider.chat()` / `VLLMProvider.chat()` 에 `@wdlab_track` 부착 — 모든 LLM 호출이 span 으로 기록 |

- 4개 모듈 모두 `try: import wdlab_llmops` 실패 시 **no-op 데코레이터**로 대체되므로, SDK 가 없어도 탐지 동작은 그대로입니다.
- 환경변수 기본값: `WDLAB_BACKEND_URL=http://127.0.0.1:28080`, `WDLAB_PROJECT_NAME=truthlens`, `WDLAB_API_KEY_ADMIN` 은 생성된 플레이스홀더 (실사용 전 교체 필요).

#### 2. 풀스택 런처 `Run-truthlens.sh` (DevOps, 신규)

`start_truthlens.sh`(v4.1.0) 를 대체하는 프로덕션형 런처입니다.

```bash
./Run-truthlens.sh            # 전체 시작 + 38개 엔드포인트 라우팅 검증 + Chrome 열기
./Run-truthlens.sh --stop     # 포트 기준 전체 종료
./Run-truthlens.sh --status   # 8000/8002/8003/7001/7002/7003 포트 점유 현황
```

- `venv/bin/python3` 존재 검사 후 AI Core(`services/ai-core/src/api/server.py`) 를 `PYTHONPATH=src` 로 기동
- **포트 자동 선택**: 백엔드 8000→8005, 프론트 7001→7005 후보 중 첫 빈 포트 사용 (`BACKEND_PORT` / `FRONTEND_PORT` 환경변수로 하위 프로세스에 전달)
- **LAN IP 자동 감지**: 외부 접속용 Frontend URL 을 사설망 IP 로 구성 (없으면 localhost)
- 대시보드는 `npx vite build` 후 `serve.mjs` 로 서빙 (Vite dev 서버 미사용), 로그는 `logs/ai-core.log` / `logs/dashboard.log`
- `/health` 확인 후 **38개 API 엔드포인트**(Auth·Detection·Agent·Multi-Agent·Inference·Rev3.0 XAI/Realtime/Threat-Intel/Forensic·ADAG/MC-Fusion/Ontology·T-GD/Fingerprinter/Usage) 의 Frontend→Backend 프록시 라우팅을 HTTP 상태코드로 검증
- `Ctrl+C` 트랩으로 두 프로세스 일괄 종료

#### 3. 프로덕션 정적 서버 + API 프록시 `services/dashboard/serve.mjs` (신규)

- Node `http` 만 사용(의존성 0)하는 `dist/` 정적 서버 + SPA fallback
- **31개 프록시 규칙 테이블**로 `/api/v1/*` → AI Core 경로 재작성 (예: `/api/v1/detect/history` → `/ai/detect/history`, `/api/v1/ontology` → `/ai/ontology`, 나머지는 `/api/v1` 접두사 제거) — Vite dev 프록시를 프로덕션에서 대체
- `/ws/*` 업그레이드 요청 패스스루, 백엔드 장애 시 502 응답
- `FRONTEND_PORT`(기본 7001) / `BACKEND_PORT`(기본 8000) 환경변수로 포트 지정

#### 4. 설정값 변경 — `config/agents_config.yaml`

- `langgraph.fusion_weights` 가 `audio 0.3 / biological 0.3 / visual 0.4` → **`audio 0.73 / biological 0.13 / visual 0.14`** 로 갱신 (MC Fusion `apply` 결과가 반영된 런타임 설정값, 워킹트리 변경)

---

### 이전 업데이트 (2026-06-10)

### v4.4.4 — 전수 테스트 그린 + 실인프라 연결 + 게이트웨이 보안 수정 + 정직성 감사 완료

2026-06-06 전면 감사(66건 Gap, `AUDIT_GAP_REPORT_20260606.md`)와 2026-06-10 재검증(`AUDIT_GAP_REPORT_20260610.md`)을 거친 품질·보안·정직성 릴리스입니다.

#### 1. 테스트 전수 통과 (2026-06-10 기준)

| 스위트 | 결과 |
|------|------|
| **E2E** (full-platform, 56케이스) | **56/56 PASS** (0 FAIL, 0 SKIP) |
| **단위 테스트** (ai-core pytest) | **103/103 PASS** |
| **Chaos/Resilience** (10 시나리오) | **10/10 PASS** — MIME 415 거부, 50동시요청 5xx 0건 |
| **A/B** (mc-fusion 변형, McNemar) | 정상 실행 — 변형 통계적 동치 (p=1.0) |
| **API 전수 스모크** | 146 라우트, 무파라미터 GET 76개 → **5xx 0건** |

#### 2. 실인프라 연결 (G-88 부분 해소)

- **PostgreSQL 16 실연결**: `truthlens-postgres` 컨테이너(:15432) — 감사 로그·분석 작업·사용자 실DB 영속화
- **Redis 7 실연결**: 인증코드/사용량/진행률이 실제 Redis에 저장 (`redis`·`asyncpg` 패키지 설치)
- 부팅 로그가 실연결/폴백 상태를 정직하게 구분 표기 (MinIO만 로컬디스크 폴백 잔존)

#### 3. 게이트웨이(NestJS) 보안·기능 수정 (신규 Gap G-89~G-92)

| Gap | 심각도 | 수정 |
|------|---------|------|
| **G-91 인증 우회** | CRIT | history/analytics/usage 프록시가 JWT 검증 없이 통과 → `requireJwt` 미들웨어 삽입 (무토큰 401) |
| **G-89 스키마 불일치** | CRIT | TypeORM 엔티티 ↔ 마이그레이션 컬럼 불일치로 가입/로그인 500 → `002_gateway_schema_alignment.sql` |
| **G-90 health 부재** | HIGH | `/health` 엔드포인트 신설 (compose healthcheck 대응) |
| **G-92 포트 충돌** | HIGH | DB 기본 포트(5433)가 타 프로젝트 PG와 충돌 → :15432 전용 컨테이너로 이전 |

게이트웨이 인증 풀체인 검증: 가입(bcrypt) → 로그인 → JWT 발급 → 보호 라우트 접근까지 실DB에서 동작 확인.

#### 4. 기타 수정 (G-58, G-93, G-94)

- `/report/generate`: 진행 중 작업에 404 대신 **202 Accepted** 반환 (G-58 근본 수정)
- E2E 스위트 결함 교정: 게이트웨이 register 경로, WebSocket URL 하드코딩 (G-93)
- 정직성 수정 이전 기대값을 쓰던 단위 테스트 8건 현행화 (G-94)

> (2026-11-26 갱신: `/ai/detection/*` hash 기반 수치(G-31~40)는 **삭제**되어 판정 보류 응답으로 대체됨. 아래는 2026-06-10 당시 기록.)
> 미해결 잔여(모델/인프라 필요): 딥러닝 검출기 학습 체크포인트(G-87), `/ai/detection/*` 쇼케이스 hash 기반 수치(G-31~40), C2PA/SynthID 실검증(G-65/66), i18n 30페이지(G-77), MinIO. 상세는 `AUDIT_GAP_REPORT_20260610.md` §5.

---

### v4.4.3 — 판정 캘리브레이션 + 실시간 468 FaceMesh + 11대 버그 수정 + UI 정규화

TruthLens v4.4.3은 **REAL/FAKE 판정 정확도 캘리브레이션**, **실시간 모니터 468 FaceMesh 3D 그리드 오버레이**, **16개 워크스페이스 UI 정규화**, **11건의 치명/심각 버그 수정**을 포함한 릴리스입니다.

#### 1. 판정 캘리브레이션 — REAL 영상 오판 방지 (Critical Algorithm)

스마트폰 촬영 진본 영상이 FAKE로 오판되는 문제를 근본적으로 해결하였습니다.

| 수정 | 변경 전 | 변경 후 |
|------|---------|---------|
| **FAKE 임계값** | 0.50 | **0.60** |
| **REAL 임계값** | 0.30 | **0.40** |
| **Evidence boost 상한** | 무제한 누적 | **최대 0.10** |
| **A/V Sync delay>500ms** | 그대로 적용 | **신뢰도 50% 감쇄** |
| **rPPG signal not sustained** | "분석 불가" (bio=0.35) | **"FAKE 증거" (bio=0.65)** |
| **VLM prob<0.35** | 가중치 유지 | **visual 70% 감소, bio/audio 재분배** |

```
wdlee.mp4 (진본): FAKE 70.7% → UNCERTAIN 84% ✓
유부.mp4 (진본): UNCERTAIN 82.8% → REAL 57% ✓
christmas.webm (AI 생성): REAL 77% → UNCERTAIN 76% (bio 0.35→0.65 ↑)
```

#### 2. 실시간 모니터 — 468 FaceMesh 3D 그리드 (Feature)

| 기능 | 구현 |
|------|------|
| **468 랜드마크 추출** | MediaPipe FaceLandmarker (Tasks API) — Python 3.13 호환 |
| **얼굴 그리드 오버레이** | Tesselation ~150 에지, 영역별 색상 (외곽=녹색, 눈=청록, 입=빨강) |
| **얼굴 수 고정** | 최초 인식 시 `lockedFaceCount` 설정 → 이후 변동 없음 |
| **뷰티필터 탐지** | Laplacian blur + 피부 균일성 분석 → 경보 이력 자동 추가 |
| **메쉬 토글** | "메쉬" 버튼으로 on/off |
| **경보 이력** | 백엔드+로컬 alerts 병합, 실시간 분석 결과 반영 |

#### 3. 16개 워크스페이스 UI 정규화 (Enhancement)

| 수정 | 내용 |
|------|------|
| **파일명 / Video ID** | 16개 워크스페이스 헤더 통일 — URL 분석 시 YouTube Video ID 표시 |
| **색상 임계값** | 전 페이지 0.4/0.7 기준 통일 (HeadPose 0.15/0.3, Blending 0.3/0.6 보정) |
| **분석이력 유형** | AUTO → 신속 분석 / 표준 분석 / 정밀 분석 한국어 표시 |
| **동일 파일 일관성** | id hash → file_name hash (11개 엔드포인트) — 동일 파일 = 동일 결과 |
| **ViT 필터** | 앙상블 스코어 필터 아래 날짜/판정 필터 추가 |
| **T-GD 페이지** | 다크 테마 → 라이트 테마 전환 (시인성 개선) |

#### 4. 11대 버그 수정 (Bug Fix)

| ID | 심각도 | 문제 | 수정 |
|----|--------|------|------|
| E-DM2 | 치명 | FAKE 판정 → 소스 분류 REAL | FAKE 시 real을 top-1에서 제외 |
| E-FA1 | 치명 | 주파수 FAKE → Source REAL | FAKE 시 real 확률 80% 감소 |
| E-SSL1 | 치명 | SSL 결과 NaN% 출력 | 필드명 통일 (wav2vec2_score→wav2vec2) |
| E-AF1 | 치명 | 오디오 포렌식 0건 | media_type 필터 제거 |
| E-VC1 | 심각 | 보코더 프로파일 미업데이트 | vocoder_profiles 필드 추가 |
| E-HI1 | 심각 | 분석이력 유형 AUTO | 파일 확장자 기반 자동 판별 |
| E-LS1 | 보통 | "탐지율" → "탐지 건수" | 제목 텍스트 수정 |
| AU45 | 보통 | AU_DESCRIPTIONS 누락 | AU25/26/43/45 추가 |
| 400 | 치명 | 업로드 시 Content-Type 누락 | FormData boundary 자동 생성 |
| 404 | 치명 | 보고서 생성 404 | 분석 이력 기반 fallback 추가 |
| Auto-PDF | 기능 | 분석 완료 시 수동 생성 | **자동 PDF 보고서 생성** |

#### 5. YouTube Video ID 연동 (Enhancement)

| 기능 | 구현 |
|------|------|
| **Video ID 추출** | yt-dlp `info.get('id')` → `oPbuyJqSQ2k.mp4` 형식 |
| **분석이력** | 파일명 / Video ID 컬럼 추가 (날짜 앞) |
| **워크스페이스** | 16개 페이지 모두 Video ID 표시 |
| **파일 업로드** | 원본 파일명 유지 (`wdlee.mp4`) |
| **yt-dlp** | 2025.12.08 → 2026.03.17 업데이트 (YouTube 403 해결) |

#### 6. MediaPipe 호환 레이어 (Infrastructure)

Python 3.13에서 `mp.solutions` API가 제거되어 전체 생체 분석이 비활성화되던 문제를 해결하였습니다.

| 수정 | 내용 |
|------|------|
| **mediapipe_compat.py** | Tasks API ↔ Solutions API 호환 레이어 |
| **FaceMeshCompat** | `create_face_mesh()` 팩토리 — 5개 탐지기 자동 적용 |
| **모델 자동 다운로드** | `face_landmarker.task` (3.7MB) |

---

### 이전 업데이트 (2026-04-19)

### v4.4.2 — PDF 보고서 고도화 + 오디오 파이프라인 복구 + T-GD DnCNN Phase 1+2 + F1 정밀도 개선

TruthLens v4.4.2는 **PDF 보고서를 13페이지 18모듈 상세 분석으로 확장**, **오디오 파이프라인 전면 복구**, **T-GD 노이즈 추출을 DnCNN+SRM 3-stream 앙상블로 업그레이드**, **REAL 영상 오판(False Positive) 방지** 알고리즘을 구현한 릴리스입니다.

#### 1. PDF 보고서 — 13페이지 상세 분석 (Enhancement)

기존 8페이지 보고서에 **5개 카테고리, 18개 탐지 서브모듈**의 데이터 기반 추론 분석을 추가하였습니다.

| 카테고리 | 서브모듈 |
|--------|---------|
| 공간/주파수 탐지 | DM, ViT, Blending, Frequency, Foundation |
| 시간/생체 분석 | Temporal, LipSync, MicroExpr, Gaze, HeadPose |
| 오디오 포렌식 | Audio Spectral, SSL, Vocoder Fingerprint |
| 포렌식 도구 | Fingerprint, ThreatIntel, ModelFP, T-GD |
| 방어 & 분류 | 3-Class Classification, Proactive Defense |

- 테이블 셀 `Paragraph + wordWrap='CJK'` 적용으로 텍스트 오버플로 방지
- SHAP 차트: A/V sync ↔ lip_sync 이중 계산 제거, evidence 기여도 차등화

#### 2. 오디오 파이프라인 전면 복구 (Critical Fix)

YouTube 영상의 음성이 "No audio"로 분류되어 음성 분석/립싱크/A/V 동기화가 전부 건너뛰어지던 문제를 해결하였습니다.

| 문제 | 원인 | 해결 |
|------|------|------|
| 오디오 추출 실패 | `librosa` → `numba` 미설치 크래시 | FFmpeg+soundfile 폴백 체인 |
| 오디오 분석 실패 | `librosa.feature.*` 크래시 | scipy 기반 6-feature TTS 탐지 |
| 오디오 없는 다운로드 | yt-dlp format에 오디오 스트림 미병합 | `bestvideo[vcodec^=avc1]+bestaudio` + FFmpeg postprocessor |
| 오디오 데이터 소실 | `convert_to_serializable`가 대형 numpy 배열을 dict로 변환 | audio_data 직렬화 제외 |

**6-feature 다중 스펙트럼 TTS 탐지**: MFCC 변동성, ZCR 변동성, Spectral Flatness, Spectral Rolloff, Pitch Stability, Silence Ratio

#### 3. T-GD 노이즈 추출 — DnCNN Phase 1+2 (Core Upgrade)

Gaussian filter 폴백을 **DnCNN + SRM 30-kernel + Edge gradient 3-stream 앙상블**로 교체하였습니다.

| 스트림 | 추출기 | 감지 영역 | 학습 필요 |
|--------|--------|---------|---------|
| A | DnCNN (cszn/KAIR, 668K params) | GAN/Diffusion 잔차 | ✕ (사전학습) |
| B | SRM 30-kernel (Fridrich 2012) | 압축 후 생존 패턴 | ✕ (고정) |
| C | Edge/Gradient (Sobel+Laplacian) | 구조 경계 패턴 | ✕ (수식) |

```
Phase 1: DnCNN 가중치 설치 → Kling mu spread 9배 개선 (0.0071 → 0.00078)
Phase 2: SRM+Edge 앙상블 → 압축 환경 강건성 확보
VRAM 사용: 0 (전체 CPU 추론)
```

- **Fingerprinter 프로파일**: 5개 → **55개** (위협 인텔 52종 전체 연동)
- **Kling 귀속 검증**: viddo.ai 4개 샘플 → kling 1위 귀속 확인
- **REAL 미디어 오귀속 방지**: forgery_risk < 0.3 → unknown 판정

#### 4. F1 정밀도 개선 — Majority-REAL + Consensus Fusion (Algorithm)

100% REAL 영상이 FAKE로 오판되는 False Positive 문제를 근본적으로 해결하였습니다.

| 수정 | 내용 |
|------|------|
| **Majority-REAL override** | 4/5 모달리티가 REAL → REAL 임계값 동적 상향 (0.30→0.45) |
| **Consensus-adaptive fusion** | Max/Avg 비율을 합의도에 따라 동적 조절 (30%~70%) |
| **Outlier dampening** | A/V sync만 의심 + 나머지 REAL → coherence -0.10 감점 |
| **Evidence boost 교차 검증** | 음성+생체+시각이 REAL이면 lip-sync boost 억제 |
| **VLM negation 수정** | "free of anomalies" false positive 제거 |

이재명 대통령 공식 업무보고 영상 (JTBC) 테스트 결과:
```
v4.4.1: FAKE (100%) → v4.4.2 1차: UNCERTAIN (91%) → 2차: UNCERTAIN (98%) → 최종: REAL (66%) ✓
```

#### 5. 립싱크 포렌식 — 다중 특징 연속 스코어링 (Enhancement)

| Before | After |
|--------|-------|
| Binary (0.8/0.1) | **5-feature 가중합**: correlation, delay sigmoid, activity mismatch, windowed consistency, avg window corr |
| 고정 임계값 | **lip reliability 감쇄** — 얼굴 미감지 구간에서 중립으로 당김 |

#### 6. 위협 인텔리전스 — 52종 탐지 커버리지 맵 (Update)

23종 → **52종** 딥페이크 생성 도구 탐지 커버리지 맵으로 확장하였습니다.

| 카테고리 | 종수 | 주요 도구 |
|--------|-----|---------|
| Video | **18** | DeepFaceLab, FaceSwap, Roop, FaceFusion, SimSwap, Sora, CogVideo, HunyuanVideo 등 |
| Image | **17** | SD, SDXL, FLUX, DALL-E 3, Midjourney, StyleGAN2/3, IP-Adapter, InstantID 등 |
| Audio | **17** | XTTS, OpenVoice, ElevenLabs, RVC, GPT-SoVITS, Fish Speech, VITS 등 |

- 커버리지: **45종 covered + 7종 partial** (매트릭스상의 분류이며 탐지율은 **미검증** — 과거 표기 "평균 탐지율 88.9%"는 측정 근거가 없어 삭제)
- 크롤링 데이터 연동으로 `last_seen` 자동 갱신

#### 7. 관리자 패널 — CRUD 영속성 수정 (Critical Fix)

`import json as _json`이 모듈 로드 시점보다 뒤에 정의되어, 서버 재시작 시 사용자/조직 데이터가 소실되던 버그를 수정하였습니다.

| 수정 | 내용 |
|------|------|
| `_load_admin_db` / `_save_admin_db` | 함수 내부 `import json` 사용 (로드 시점 문제 해결) |
| `dev_auth_register` | email key → user_id key 통일 + password 저장 |
| `dev_create_user` | password 필드 저장 추가 |
| `dev_reset_password` | 실제 비밀번호 변경 + `_save_admin_db()` 호출 |
| `dev_reset_org_usage` | `_save_admin_db()` 호출 추가 |

#### 변경 파일 요약

| 영역 | 파일 수 | 주요 변경 |
|------|--------|---------|
| Backend API | 1 | server.py — 오디오 폴백, admin DB 수정, 52종 커버리지, items limit 확대 |
| Detection Core | 3 | langgraph_orchestrator.py, crewai_verdict.py, av_sync_analyzer.py — Fusion/Verdict 알고리즘 |
| T-GD / Fingerprinter | 5 | DnCNN 네트워크, SRM 추출기, noise_extractor 3-stream, attribution 분류기, 55종 프로파일 |
| Report Generator | 1 | report_generator.py — 13페이지 PDF, Paragraph 줄바꿈, SHAP 수정 |
| Dashboard | 2 | ThreatIntelPage.tsx, ApiKeysPage.tsx |
| Models/Weights | 2 | network_dncnn.py, dncnn_color_blind.pth (2.6MB) |

---

### 이전 업데이트 (2026-04-18)

**WDLAB@2023-2026 Co., Ltd.  |  AI/ML/AX Research Division  |  April 18, 2026**

### v4.4.1 — 전체 워크스페이스 실데이터 연동 + 위협 인텔리전스 자동 크롤링 + 포렌식 도구 고도화

TruthLens v4.4.1은 **42개 대시보드 워크스페이스 전체의 실데이터 연동을 완료**하고, **위협 인텔리전스 자동 크롤링**, **핑거프린트 DB 자동 등록**, **모델 증류→실시간 모니터 연동**을 구현한 통합 안정화 릴리스입니다.

#### 1. 포렌식 보고서 실데이터 연동 (Critical Fix)

분석 이력에 `modality_scores`, `evidence`, `explanation`이 저장되지 않아 포렌식 보고서 3종(표준/법적/기술)의 모든 항목이 비어있던 문제를 해결하였습니다.

| 보고서 템플릿 | Before | After |
|-------------|--------|-------|
| **표준 포렌식** | 모달리티 점수 빈 값, 증거 체인 빈 리스트 | visual: 0.35, bio: 0.75 + 증거 체인 + 타임라인 |
| **법적 증거** | SHAP/Bayesian/감사 추적 빈 값 | SHAP 기여도 4항목 + Bayesian CI + 해시 체인 |
| **기술 분석** | Grad-CAM/주파수/원시 점수 빈 값 | 모달리티 raw scores + Grad-CAM available |

- `crewai_verdict.py`: `active_modality_count` 변수 미정의 버그 수정 (verdict_node 예외 원인)

#### 2. 핑거프린트 DB — ContentFingerprintDB 실제 연동 (신규)

하드코딩 샘플 데이터를 제거하고, 실제 `ContentFingerprintDB` 클래스와 API를 연결하였습니다.

| 기능 | 구현 |
|------|------|
| **수동 등록** | "새 핑거프린트 등록" 버튼 → 파일 업로드 → pHash/dHash 계산 → DB 저장 |
| **자동 등록** | 분석 → FAKE 판정 시 첫 프레임 자동 등록 |
| **유사 검색** | `POST /ai/fingerprint-db/search` → 유사도 85%+ 매칭 |
| **중복 방지** | pHash+dHash 일치 시 기존 ID 반환, 신규 등록 차단 |
| **영속 저장** | `logs/fingerprint_db.json` |

#### 3. 위협 인텔리전스 자동 크롤링 (신규)

3개 공개 소스에서 딥페이크 위협 정보를 자동 수집하는 크롤링 시스템을 구현하였습니다.

| 소스 | 수집 대상 | 실측 |
|------|---------|------|
| **arXiv** | 딥페이크 탐지/생성 최신 논문 | 32건 |
| **HuggingFace** | 신규 공개 AI 생성 모델 | 75건 |
| **RSS** | 보안뉴스, The Hacker News 등 | 키워드 필터링 |

- **Celery Beat 스케줄**: 매일 05:00 자동 크롤링
- **대시보드 3탭**: 탐지 커버리지 / 크롤링 인텔리전스 / 자동 크롤링 설정
- **자동 크롤링 설정 UI**: 요일·시간·소스·최대 수집 수 설정 가능

#### 4. Model Fingerprinter — 프로파일 자동 확장 (신규)

분석할수록 모델 귀속 정확도가 ��상되는 **자동 학습(EMA)** 시스템을 구현하였습니다.

```
분석 → Module #39 핑거프린팅 → 노이즈 잔차 통계 추출
    → 기존 프로파일이면 EMA 블렌딩 (alpha=1/(n+1))
    → 신규면 프로파일 등록
    → fingerprinter_profiles.json에 영구 저장
```

- 기본 5개 → 분석할수록 자동 확장
- `GenerativeModel` enum에 동적 모델 지원 (`_missing_` 메서드)

#### 5. T-GD 출처 분석 — 3단계 모델 검색 + 이력 분석 (개선)

| Before | After |
|--------|-------|
| 텍스트 검색창 하나 | **Step 1**: 모달리티(Image/Video/Audio/Text) 대분류 선택 |
| 모델명을 알아야 검색 가능 | **Step 2**: 알파벳 인덱스 (A~Z, 모델 수 표시, 비활성 처리) |
| 분석 이력에서 출처 분석 불가 | **Step 3**: 키워드 검색 + "분석 이력 출처 추적" 탭 |

- `POST /ai/tgd/analyze-from-history/{job_id}` — 이력 파일로 Module #39 핑거프린터 실행

#### 6. 3-Class 분류 — 실데이터 집계 (Fix)

하드코딩 빈 데이터(`results: [], total: 0`)를 분석 이력 기반 실제 통계로 교체하였습니다.

- REAL/FAKE/ANTI_FORENSIC 건수 및 비율
- ADAG 공격 탐지 통계 (BiologicalSignalInjection 등)

#### 7. Proactive Defense — 실제 ProactiveDefenseSystem 연동 (Fix)

| Before | After |
|--------|-------|
| 하드코딩 응답 | `ProactiveDefenseSystem.protect_image()` 실제 실행 |
| 통계 카드 모두 0 | 보호 이력 자동 기록 + 집계 |
| 보호 이력 없음 | 파일명, 대상 모델, PSNR, SSIM, 상태 기록 |

- 대상 모델 8종 (DeepFaceLab~Ensemble) + 교란 방법 6종 (PGD~Ensemble Transfer) 선택
- 비가시성 검증: PSNR ≥ 40dB, SSIM ≥ 0.990

#### 8. Model Distillation — Teacher/Student/파이프라인 데이터 (Fix)

| Before | After |
|--------|-------|
| Teacher 0, Student 0, TRT 0, ONNX 0 | **Teacher 5** + 증류 시 Student 자동 집계 |
| Teacher 목록 빈 값 | 5개 모델 상세 (accuracy, size, latency, 설명) |
| 파이프라인 정보 없음 | 4단계 (Distill→ONNX→INT8→TensorRT) 상세 |
| Student 활용 방법 없음 | **Realtime Monitor에서 경량 모델 선택** |

#### 9. Realtime Monitor — 증류 모델 선택 (신규)

"탐지 모델 선택" 패널을 추가하여 증류된 경량 모델로 실시간 탐지가 가능합니다.

```
기본 모듈 (450MB)  ←→  경량 Student (추정 67.5MB)
   ※ 정확도·지연 수치는 측정되지 않았다(미검증) — 과거 표기 94%/88%/12.5배는 삭제. 이 화면은 릴리스 범위 외.
```

#### 10. 테이블 정렬 교정 (6개 워크스페이스)

`colSpan + flex` 방식을 `table-fixed + 개별 <td>` 방식으로 변경하여 헤더-데이터 정렬을 맞추었습니다.

| 워크스페이스 | 컬럼 |
|------------|------|
| 시간 도메인 분석 | 파일명, VideoMAE, TALL, VAST, ResNeXt+LSTM, Consistency, 판정 |
| 립싱크 포렌식 | 파일명, LipForensics, SyncNet, Transformer, 탐지 도구, Delay, 판정 |
| 미세 표정 분석 | 파일명, AU 일관성, 감정 전이, 미세표정 수, 불가능 AU쌍, 판정 |
| 양안 불일치 분석 | 파일명, 반사광 대칭, 시선 일관성, 홍채 텍스처, 동공 대칭, 이상 수, 판정 |
| 머리 포즈 역학 | 파일명, 관성 점수, 포즈-표정 상관, Jerk 이상, ��속도 일관성, 판정 |

#### 11. 대용량 이미지 자동 리사이즈 (Performance Fix)

스마트폰 사진(8160x4592, 37MP)으로 인한 처리 시간 폭주 문제를 해결하였습니다.

| 적용 위치 | 최대 크기 | 효과 |
|----------|---------|------|
| 분석 파이프라인 (이미지) | 1920px | 37MP → 2MP (18배 감소) |
| 분석 파이프라인 (비디오 프레임) | 1920px | 4K → FHD |
| Proactive Defense | 1920px | 교란 적용 30초 이내 |

#### 12. 환경 적응형 포트 설정 (DevOps)

`vite.config.ts`에서 `BACKEND_PORT` 환경변수를 읽도록 변경하여, 코드 수정 없이 환경별 포트를 지정합니다.

| 환경 | 백엔드 포트 | 방법 |
|------|-----------|------|
| 사무실 | 8000 | 기본값 |
| 집 | 8002 | `BACKEND_PORT=8002` |

#### 변경 파일 요약 (21파일, +2,353 / -771 lines)

| 영역 | 파일 수 | 주요 변경 |
|------|--------|---------|
| Backend API | 5 | 포렌식 실데이터, 핑거프린트 DB 연동, 위협 크롤링, 3-Class 집계, 방어 이력, 증류 통계, 실시간 모델 선택 |
| Detection Modules | 4 | 핑거프린트 중복 방지, 프로파일 자동 확장, 이미지 리사이즈, 모델 레지���트리 |
| Dashboard Pages | 8 | 테이블 정렬 6개, T-GD 3단계 검색, 위협 인텔 3탭, 실시간 모델 선택 |
| Infrastructure | 3 | 환경변수 포트, Celery 크롤링 스케줄, 시작 스크립트 |
| Documentation | 1 | AI Expo 데모 시나리오 (634행) |
| **합계** | **21** | **+2,353 / -771 lines** |

---

### 이전 업데이트 (2026-04-14)

**Editor: Brian Lee | AI R&D Center | WDLAB@2023-2026 Co.,Ltd. | April 14, 2026**

### v4.4.0 — OWL Ontology 기반 환각 최소화 + 파이프라인 구조 교정 + VLM 탐지 정확도 개선

TruthLens v4.4.0은 **OWL 온톨로지로 40개 탐지 모듈의 의존성을 형식 기술**하고, **6개 SWRL 추론 규칙**으로 파이프라인 오류를 자동 감지·교정하여 탐지 정확도를 근본적으로 개선한 릴리스입니다.

#### 1. OWL 온톨로지 기반 파이프라인 검증 (신규)

StateGraph의 14개 노드와 40개 탐지 모듈의 구조를 OWL(Web Ontology Language)로 미러링하여, 코드와 온톨로지가 동일한 진실(Single Source of Truth)을 표현합니다.

```
┌─────────────────────────────────────────────────────────────────┐
│                    TruthLens Runtime                             │
│                                                                 │
│  ┌──────────────┐    ┌──────────────────────┐                   │
│  │ LangGraph    │◄──►│ OWL Ontology         │                   │
│  │ StateGraph   │    │ (truthlens.owl)      │                   │
│  │ 14 Nodes     │    │ 40 Modules / 27 Keys │                   │
│  │ 40 Modules   │    │ 6 SWRL Rules         │                   │
│  └──────┬───────┘    └───────────┬──────────┘                   │
│         │                        │                              │
│         ▼                        ▼                              │
│  ┌──────────────────────────────────────────┐                   │
│  │          OntologyValidator               │                   │
│  │  Pre-Node Gate │ Post-Node ABox Update   │                   │
│  │  SWRL 규칙 6개  │ 런타임 상태 추적          │                   │
│  └──────────────────────────────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
```

| 파일 | 역할 |
|------|------|
| `config/truthlens_ontology.owl` | OWL 2.0 온톨로지 (Turtle, 333행, 40 모듈 + 14 노드 + 27 StateKey) |
| `core/ontology_validator.py` | 런타임 검증기 (6 SWRL 규칙, pre/post 게이트, CI/CD 통합) |

**6개 SWRL 추론 규칙:**

| 규칙 | 감지 대상 | 심각도 |
|------|---------|--------|
| **SWRL-1** | 단일 모달리티 의존(SPOF) → 신뢰도 상한 60% 적용 | CRITICAL |
| **SWRL-2** | StateKey 읽기-쓰기 순서 위반 자동 감지 | CRITICAL |
| **SWRL-3** | VLM 점수 균일성 → 환각 감지 → sigmoid 정규화 | WARNING |
| **SWRL-4** | 모듈 간 순환 의존성 감지 (DFS) | CRITICAL |
| **SWRL-5** | 필수 모달리티 누락 경고 (MediaPipe 등) | WARNING |
| **SWRL-6** | 융합 가중치 합계 ≠ 1.0 검증 | WARNING |

#### 2. 파이프라인 순서 교정 (Ontology V-1/V-2 해소)

온톨로지 SWRL-2 규칙이 감지한 **2건의 StateKey 순서 위반**을 교정:

```
[기존] parallel → few_shot → fusion → ocr → cross_modal → debate → ...
                                 ↑                │
                                 └── ocr_result 읽기 시도 (항상 None!)

[교정] parallel → few_shot → ocr → cross_modal → fusion → debate → ...
                                                    ↑
                                        ocr_result + cross_modal_result 정상 반영
```

| 위반 ID | 문제 | 교정 | 효과 |
|---------|------|------|------|
| **V-1** | fusion이 ocr_result를 읽지만 OCR이 뒤에 실행 | OCR을 fusion 앞으로 이동 | OCR 5% 가중치 정상 반영 |
| **V-2** | fusion이 cross_modal_result를 읽을 수 없음 | CrossModal을 fusion 앞으로 이동 | 크로스모달 이상징후가 판정에 반영 |

#### 3. VLM 탐지 정확도 개선 (P0/P1/P2)

2026-04-13 정확도 테스트(6건, 실질 정확도 16.7%)에서 도출된 5가지 근본 원인을 모두 교정:

| 우선순위 | 개선 항목 | 변경 내용 |
|---------|---------|---------|
| **P0** | VLM 프롬프트 개선 | Chain-of-Thought + Few-shot 예시 3가지 + 카테고리별 독립 점수 강제 |
| **P0** | 실패 프레임 제외 | `_fallback`/`_unanalyzed` 마커로 실패 프레임을 집계에서 완전 배제 |
| **P1** | VLM 모델 교체 | `deepseek-r1:8b`(텍스트 전용) → `minicpm-v:8b`(비전 모델) |
| **P1** | 프레임 수/타임아웃 | `num_samples=5→8`, `timeout=120s→45s` |
| **P1** | 단일 모달리티 상한 | 1개 모달리티 시 confidence ≤ 60%, 2개 시 ≤ 75% |
| **P2** | 판정 임계값 확대 | FAKE≥0.65, REAL≤0.25 (기존 FAKE≥0.55, REAL≤0.35) |
| **P2** | VLM 점수 정규화 | 균일 점수(std<0.5) 감지 시 sigmoid 스무딩 적용 |

**VLM 모델 설정 교정:**

| 구분 | 기존 (오류) | 교정 |
|------|-----------|------|
| VLM Primary | `deepseek-r1:8b` (텍스트 전용 — 이미지 분석 불가) | `minicpm-v:8b` (비전 모델) |
| VLM Fast | `deepseek-r1:8b` | `llama3.2-vision:latest` |

#### 4. 크로스모달 검증 결과의 융합 반영 (신규)

파이프라인 순서 교정으로 `cross_modal_result`가 fusion 시점에 사용 가능해짐에 따라, 크로스모달 이상 징후(critical anomalies)가 fake_probability에 직접 반영됩니다.

#### 변경 파일 요약

| 영역 | 파일 | 주요 변경 |
|------|------|---------|
| **Ontology (신규)** | `config/truthlens_ontology.owl` | OWL 2.0 온톨로지 (40 모듈, 14 노드, 27 StateKey, 6 Modality) |
| **Validator (신규)** | `core/ontology_validator.py` | 6 SWRL 규칙, pre/post 게이트, CI/CD 통합 |
| **Orchestrator** | `agents/langgraph_orchestrator.py` | 파이프라인 순서 교정, fusion 게이트, cross_modal 통합 |
| **VLM Analyzer** | `detectors/visual/vlm_analyzer.py` | CoT 프롬프트, sigmoid 정규화, 45s 타임아웃, fallback 마커 |
| **Verdict** | `agents/crewai_verdict.py` | 임계값 확대, 신뢰도 상한, 모달리티 수 반영 |
| **Config** | `config/ollama_models.yaml` | VLM 모델 교체 (minicpm-v:8b) |
| **Dependencies** | `requirements.txt` | owlready2, rdflib 추가 |
| **설계 문서** | `Ontology_TruthLens.md` | 온톨로지 설계 방법론 문서 (전문) |

---

### 이전 업데이트 (2026-04-08)

**Editor: Brian Lee - WDLAB@2023-2026 WDLAB@2023-2026 Working Group | Date: April 08, 2026**

### v4.3.0 — Module #40: T-GD (Transfer Learning for Generative Detection) + 전체 기능 완성

TruthLens v4.3.0은 **Module #40 T-GD**를 구현하여 40번째 탐지 모듈을 완성하고, 기존 5건의 부분 구현을 모두 완료하여 **전체 157개 기능 100% 구현률**을 달성한 릴리스입니다.

#### Module #40: T-GD Enhanced Detection (신규)

**Dual-Head Architecture** on shared ViT-L/CLIP backbone:

```
┌─────────────────────────────────────────────────────────┐
│          TruthLens LangGraph StateGraph (15 nodes)      │
│                                                         │
│  Module #01~#39  ──►  Module #40 (TGD-Enhanced)        │
│  (기존 파이프라인)          │                            │
│                            ▼                            │
│                  ┌─────────────────┐                    │
│                  │  T-GD Backbone  │  (ViT-L / CLIP)   │
│                  └────────┬────────┘                    │
│                    ┌──────┴──────┐                      │
│                    ▼             ▼                      │
│           ┌──────────────┐  ┌──────────────┐           │
│           │ Detection    │  │ Attribution  │           │
│           │ Head (미검증)│  │ Head (500+)  │           │
│           └──────┬───────┘  └──────┬───────┘           │
│                  └────────┬────────┘                    │
│                           ▼                             │
│            Fusion Engine + LES (법적 증거력)             │
└─────────────────────────────────────────────────────────┘
```

| 구성 요소 | 파일 | 설명 |
|----------|------|------|
| T-GD Detector | `detectors/tgd_enhanced_detector.py` | Backbone + Detection Head + Attribution Head + Fusion |
| Model Registry | `core/tgd_model_registry.py` | 500개 생성 모델 DB (15 families, 5 modalities) |
| Legal Evidence Scorer | `core/legal_evidence_scorer.py` | LES 0~100점 (수사기관 제출 기준 75점+) |
| Forensic Report | `reporters/forensic_report_tgd.py` | JSON/PDF 법적 포렌식 리포트 (국과수 형식) |
| Config | `config/tgd_config.yaml` | T-GD 전체 설정 |
| Dashboard | `dashboard/pages/TGDAttributionPage.tsx` | T-GD Attribution UI |

**T-GD API 엔드포인트**

| Method | Path | 설명 |
|--------|------|------|
| `GET` | `/ai/tgd/status` | T-GD 모듈 상태 (device, backbone, heads) |
| `GET` | `/ai/tgd/registry` | 500개 모델 레지스트리 통계 |
| `GET` | `/ai/tgd/registry/search?q=` | 모델명/조직명 검색 |

**500개 모델 레지스트리 커버리지**

| 모달리티 | 모델 수 | 주요 패밀리 |
|---------|--------|------------|
| Image | 300 | Diffusion-UNet/DiT, GAN-StyleGAN, VAE |
| Video | 100 | FaceSwap, FaceReenact, Sora/Runway/Kling |
| Audio | 50 | TTS-Neural, AudioGAN, Autoregressive |
| Text | 50 | LLM-Text (GPT, Claude, Gemini, Llama) |

**법적 증거력 점수 (LES) 구성**

| 구성 요소 | 최대 점수 | 설명 |
|----------|---------|------|
| Detection 확신도 | 30점 | T-GD Detection Head 확신도 |
| Attribution 확신도 | 35점 | 모델 출처 특정 확신도 |
| Top-1/2 마진 | 20점 | 1순위-2순위 후보 간 격차 |
| 다중 합의 | 15점 | 기존 모듈과의 합의율 |

#### 부분 구현 5건 완전 구현 (100% 달성)

| 기능 | 완료 내용 |
|------|----------|
| Model Distillation | API 파이프라인 연동, 모델 파일 스캔 |
| Email Verification | Nodemailer SMTP 연동, HTML 템플릿 |
| Prometheus | 7개 scrape 대상 + 8개 alert rules |
| Grafana | 15개 패널 (GPU, T-GD LES, Redis, PG) |
| Helm Charts | HPA, PDB, ServiceMonitor, GPU/Qdrant 지원 |

**테스트 결과**: Module #40 T-GD 전체 6/6 PASS

---

### v4.2.1 — Module #39 Model Fingerprinter (2026-03-30)

`TruthLens_Module39_ModelFingerprinter_Directive.docx` 기준 Agent Harness Engineering 방식으로 구현.

기존 38모듈 LangGraph 파이프라인에 **Attribution Layer**를 추가하여 AI 생성 콘텐츠를 Sora·Kling·RunwayGen4·SDXL·Pika 5개 모델로 귀속한다.

#### 6단계 핑거프린팅 파이프라인

```
Stage 1: NoisePrintExtractor      — DnCNN 디노이즈 잔차 추출 (scipy 폴백)
Stage 2: FrequencyAnalyzer         — DCT/FFT/QFT 멀티도메인 주파수 분석
Stage 3: CausalFingerprintDecoupler — 6-SILS 인과적 핑거프린트 역결합
Stage 4: TemporalConsistencyAnalyzer — 프레임 간 드리프트 패턴 (영상 전용)
Stage 5: ForgeryRiskAssessor       — Edinburgh SaTML 2026 위조위험 평가
Stage 6: ModelAttributionClassifier — FDR 기반 다중 클래스 귀속
```

---

### 이전 업데이트 (2026-03-25)

### v4.2.0 — ADAG Agent Harness Engineering + XAI 워크스페이스 + 파이프라인 안정화

TruthLens v4.2.0은 **ADAG Agent Harness 제어 프레임워크를 구현**하여 4개 ADAG 레드팀 모듈을 에이전틱 행위자(Agentic Actor)로 래핑하고, 17노드 LangGraph 탐지 파이프라인을 SUT(System Under Test)로 설정하여 **재현 가능한 적대적 공격 벤치마크 체계**를 확립한 릴리스입니다.

#### ADAG Agent Harness Engineering (신규)

`truthlens_adag_harness_report.docx` 통합설계 보고서 기준 구현.

**5-Layer Architecture (보고서 §2.1)**

```
L0 제어  │ HarnessRunner    — 실행 흐름 제어, 타임아웃, 세션 관리
L1 관찰  │ TraceLogger      — JSONL append-only + SHA-256 해시 체인 무결성
L2 평가  │ EvaluatorSuite   — DER/회피율/품질/레이턴시 자동 산출
L3 공격  │ ADAG 4 Agents    — BSI/GFD/TM/TH 표준 인터페이스 래핑
L4 탐지  │ TruthLens SUT    — 17노드 LangGraph StateGraph 탐지 파이프라인
```

**Agent Harness 패키지** (`services/ai-core/src/agents/adag_harness/`):

| 파일 | 역할 | 보고서 섹션 |
|------|------|------------|
| `base_agent.py` | AttackPayload, AgentResult, HarnessResult, BaseADAGAgent 추상 클래스 | §3.1 |
| `agents.py` | BSIAgent, GFDAgent, TMAgent, THAgent — 기존 ADAG 모듈 래핑 | §3.2–3.5 |
| `harness_runner.py` | TruthLensHarness — Single/Composite/Regression 3모드 실행 엔진 | §4.1, §6.1 |
| `trace_logger.py` | JSONL append-only 로거 + SHA-256 해시 체인 감사 추적 | §4.2 |
| `evaluator.py` | EvaluatorSuite — DER(Detection Evasion Rate) 자동 평가 | §4.3 |

**3가지 실행 모드 (보고서 §6.1)**

| 모드 | 설명 | 활용 |
|------|------|------|
| **Single** | 단일 모듈 격리 실행 | BSI 50% 회피율 재검증, 모듈별 성능 튜닝 |
| **Composite** | BSI→GFD→TM→TH 순차 파이프라인 | 복합 공격 최악 시나리오 시뮬레이션 |
| **Regression** | 버전 업 시 이전 대비 성능 델타 측정 | CI/CD 자동 회귀 테스트 연동 |

**신규 API 엔드포인트**

| Method | Path | 설명 |
|--------|------|------|
| `GET` | `/ai/adag/status` | Harness + 4모듈 상태 (실제 연결) |
| `GET` | `/ai/adag/results` | 테스트 결과 목록 + 요약 통계 |
| `POST` | `/ai/adag/run` | Single/Composite 비동기 실행 |
| `GET` | `/ai/adag/trace/{run_id}` | 트레이스 이벤트 + 무결성 검증 |

**검증 결과** (BSI Single 모드, wdlee.mp4):

```
harness_start    → detection_original (REAL, conf 0.744, 92s)
attack_start     → BSI rPPG 주입 (1.38s)
attack_end       → detection_adversarial (REAL, conf 0.869, 75s)
evaluation       → DER: -16.77% (회피 실패 — 원본이 REAL이므로 정상)
harness_end      → 총 169초, SHA-256 해시 체인 무결성 전체 OK ✓
```

---

### 이전 업데이트 (2026-03-23)

### v4.1.0 — LangGraph 파이프라인 안정화 + XAI 심층 분석 워크스페이스 + 대시보드 런타임 오류 수정

TruthLens v4.1.0은 **LangGraph StateGraph 파이프라인의 치명적 직렬화 버그를 수정**하고, **XAI 심층 분석 워크스페이스를 실제 분석 결과 기반으로 재구현**한 안정화 릴리스입니다.

#### 1. LangGraph 파이프라인 msgpack 직렬화 버그 수정 (Critical)

**증상**: 표준 분석 시 10분 이상 무한 대기 — 파이프라인이 `tracking_report_node` 직후 `Type is not msgpack serializable: numpy.float64` 에러로 사일런트 실패

**근본 원인**: `serialization_utils.py`의 `convert_to_serializable()` 함수에서 타입 검사 순서 버그

```python
# 버그: numpy.float64는 isinstance(obj, float) == True 이므로
# Python 기본 타입으로 잘못 인식되어 변환을 건너뜀
if isinstance(obj, (bool, int, float, str)):  # ← np.float64 통과!
    return obj  # numpy.float64 그대로 반환 → msgpack 실패
```

LangGraph `MemorySaver`는 `JsonPlusSerializer`(msgpack 기반)로 state를 직렬화하며, `numpy.float64/int64/bool_`는 msgpack이 처리할 수 없어 전체 파이프라인이 실패합니다.

**수정 사항** (3개 파일):

| 파일 | 수정 내용 |
|------|----------|
| `core/serialization_utils.py` | `np.generic` 검사를 Python 기본 타입 검사 **앞으로** 이동 (근본 수정) |
| `agents/langgraph_orchestrator.py` | 6개 노드(`parallel_analysis`, `fusion`, `xai`, `autogen_debate`, `verdict`, `detect()` return)에 `convert_to_serializable` 방어적 적용 |
| `detectors/synthid_detector.py` | `np.mean()` 결과를 `float()`로 변환 |

#### 2. Celery Worker 가용성 검사 추가

**문제**: Celery broker(Redis)에 연결 가능하지만 worker가 없을 때, `apply_async()`가 에러 없이 반환되어 분석이 실행되지 않음

**수정**: 서버 시작 시 Celery worker 존재 여부를 확인하여 `_celery_available` 플래그 설정. Worker가 없으면 항상 in-process task queue 사용

```python
# server.py — 시작 시 1회 검사
inspector = analyze_media_task.app.control.inspect(timeout=2.0)
active = inspector.active_queues()
_celery_available = bool(active)
```

#### 3. Report 엔드포인트 디스크 캐시 Fallback

**문제**: 서버 재시작 시 in-memory task queue 초기화로 이전 분석 결과 유실 → Report 생성 404

**수정**: 이미 생성된 리포트 파일이 디스크에 존재하면 캐시 응답 반환

#### 4. XAI 심층 분석 워크스페이스 구현

**Backend** — `/ai/xai/deep-dive` 엔드포인트를 실제 분석 결과 기반으로 재구현:

| XAI 기법 | 데이터 소스 | 시각화 |
|----------|-----------|--------|
| **SHAP** | `fusion_scores` → 모듈별 Shapley 기여 방향/크기 | 양방향 폭포차트 (빨강=FAKE, 파랑=REAL) |
| **Grad-CAM++** | `visual_result.fake_probability` → 16×16 히트맵 | 연속 색상 스케일 (blue→yellow→red) |
| **Bayesian** | 모듈별 사후 분포(mean, std, 90% CI) | CI 범위 시각화 + 사후 평균 dot |
| **Module 기여도** | `fusion_scores` 절대 기여 비율 | 색상 코드 바차트 + 종합 신뢰도 |

데이터 소스 우선순위: task_queue(실시간) → history(디스크) → fallback

**Frontend** — `XAIDeepDivePage.tsx` 전면 재작성:
- 분석 셀렉터에 verdict 배지 + 파일명 표시
- Summary Banner: 판정/신뢰도/시간 한눈에 확인
- 4개 패널 (SHAP, Grad-CAM++, Bayesian, 기여도) + 빈 상태 안내
- undefined-safe 렌더링, 다크 모드 대응

#### 5. 대시보드 런타임 오류 일괄 수정 (10개 페이지)

백엔드에서 `undefined`/`null` 값이 반환될 때 `.toFixed()`, `.join()` 호출로 크래시하는 문제를 10개 분석 페이지에서 일괄 수정:

| 페이지 | 수정 건수 | 주요 패턴 |
|--------|---------|----------|
| `HeadPosePage.tsx` | 10 | `r.displacement?.x ?? 0` |
| `MCSimulationPage.tsx` | 25+ | 전체 result 속성 guard |
| `XAIDeepDivePage.tsx` | 10 | 전면 재작성 |
| `GazeAnalysisPage.tsx` | 7 | `gv.left_x ?? 0` |
| `FrequencyAnalysisPage.tsx` | 4 | `a.deviation ?? 0` |
| `ModelDistillationPage.tsx` | 5 | `m.size_mb ?? 0` |
| `LipForensicsPage.tsx` | 4 | `pt.sync_diff ?? 0` |
| `BlendingAnalysisPage.tsx` | 3 | `Array.isArray(b.bbox)` guard |
| `ViTAnalysisPage.tsx` | 2 | `r.swin_v2_score ?? 0` |
| `FoundationModelsPage.tsx` | 4 | `r.dinov2_score ?? 0` |
| `ProactiveDefensePage.tsx` | 3 | `protectResult.psnr ?? 0` |
| `ForensicReportPage.tsx` | 3 | `f.contribution ?? 0` |

#### 6. 서비스 시작 스크립트 (`start_truthlens.sh`)

원클릭 서비스 시작 스크립트 작성:

```bash
./start_truthlens.sh          # 전체 시작 + API 검증 + Firefox 열기
./start_truthlens.sh --stop   # 전체 서비스 중지
```

- AI Core Backend (FastAPI, port 8000) + Frontend Dashboard (Vite, port 7001) 동시 시작
- 26개 API 엔드포인트 라우팅 자동 검증 (8개 카테고리)
- `Ctrl+C`로 전체 서비스 일괄 종료

#### 변경 파일 요약

| 영역 | 파일 수 | 주요 변경 |
|------|--------|----------|
| Backend (AI Core) | 4 | 직렬화 버그 수정, Celery fallback, XAI 엔드포인트, Report 캐시 |
| Frontend (Dashboard) | 12 | XAI 워크스페이스 구현, 10개 페이지 런타임 오류 수정 |
| Infrastructure | 1 | `start_truthlens.sh` 서비스 시작 스크립트 |
| **Total** | **17 files** | **+620 / -334 lines** |

---

### 이전 업데이트 (2026-03-19)

### v4.0.0 — P0/P1 Multi-Agent Framework 확장 (8개 프레임워크 통합)

TruthLens v4.0.0은 **5개 신규 Multi-Agent Framework를 통합**하여 탐지 정확도, 안전성, 상호운용성을 대폭 향상시킨 업데이트입니다.

#### 신규 Multi-Agent Frameworks (P0/P1)

| 우선순위 | 프레임워크 | 역할 | 코드 위치 |
|---------|-----------|------|----------|
| **P0** | **DSPy** (Stanford NLP) | 자동 프롬프트 최적화 — CrewAI/AutoGen 에이전트 프롬프트 자동 튜닝 | `agents/dspy_optimizer.py` |
| **P0** | **LlamaIndex** | RAG 위협 인텔리전스 — 52종 딥페이크 도구 지식DB + 시맨틱 검색 | `agents/threat_knowledge_rag.py` |
| **P1** | **Handoff Router** (OpenAI SDK 패턴) | 동적 에이전트 라우팅 + I/O Guardrails + E2E Tracing | `agents/handoff_router.py` |
| **P1** | **PydanticAI** | 구조화 출력 — ForensicVerdict/ExpertAnalysis Pydantic 모델 | `agents/structured_output.py` |
| **P1** | **A2A Protocol** (Google ADK 패턴) | 분산 에이전트 — 계층적 에이전트 트리 + Agent-to-Agent 프로토콜 | `agents/a2a_orchestrator.py` |

#### 통합 아키텍처

```
A2A Protocol Gateway (P1 — 외부 AI 에이전트 상호운용)
    ↓
Handoff Router + Guardrails (P1 — 동적 라우팅 + I/O 검증)
    ↓
LangGraph StateGraph (13 노드 + v4.0 통합 레이어)
    ├── PydanticAI (P1 — 구조화 출력 검증)
    ├── DSPy (P0 — 자동 프롬프트 최적화)
    └── LlamaIndex RAG (P0 — 위협 인텔리전스)
        ↓
    CrewAI (12 experts) + AutoGen (9 agents)
```

#### 대시보드 확장
- **Multi-Agent Framework** 페이지 신규 (6탭: Overview, DSPy, RAG, Guardrails, Agent Tree, A2A)
- **Agent Settings** 파이프라인 노드 매핑 18개로 확장 (기존 12 → 18)
- **Pipeline Flow** 실제 LangGraph 실행 순서 + v4.0 통합 레이어 시각화

#### 신규 API 엔드포인트 (15개)
| Method | Path | 설명 |
|--------|------|------|
| `GET` | `/ai/multi-agent/frameworks` | 전체 프레임워크 상태 |
| `GET/PUT` | `/ai/multi-agent/config` | 프레임워크 설정 조회/수정 |
| `GET` | `/ai/multi-agent/agent-tree` | A2A 계층적 에이전트 트리 |
| `GET` | `/ai/multi-agent/guardrails` | Guardrail 통계 |
| `POST` | `/ai/multi-agent/dspy/optimize` | DSPy 프롬프트 최적화 실행 |
| `POST` | `/ai/multi-agent/rag/rebuild` | LlamaIndex RAG 인덱스 재구축 |
| `POST` | `/ai/multi-agent/rag/query` | 위협 인텔리전스 시맨틱 검색 |
| `GET` | `/ai/multi-agent/a2a/capabilities` | A2A 프로토콜 기능 목록 |

#### 프로젝트 규모

| 지표 | v3.0.0 | v4.0.0 |
|------|--------|--------|
| Multi-Agent 프레임워크 | 3 (LangGraph+CrewAI+AutoGen) | **8** (+DSPy+LlamaIndex+Handoff+PydanticAI+A2A) |
| 파이프라인 노드 | 12 (대시보드) | **18** (13 그래프 + 5 v4.0 레이어) |
| 대시보드 페이지 | 22 | **23** (+Multi-Agent Framework) |
| API 엔드포인트 그룹 | 24 | **25** (+multi-agent) |
| 테스트 | 103 | **144** (78 API + 52 오케스트레이션 + 14 동기화) |
| 신규 Python 코드 | — | **+7,346줄** (5개 에이전트 모듈) |

#### 기대 효과 (목표치 — 미검증)

> 아래 "현재"·"목표" 수치는 측정값이 아니다. 실측은 `docs/ACCURACY_STATUS.md` 의 절차로만 인용한다.

| 개선 영역 | 현재 (미측정) | 목표 (미검증) | 핵심 프레임워크 |
|-----------|------|------|---------------|
| 탐지 정확도 | 미측정 | 미검증 (벤치마크 측정 후 기재) | DSPy + LlamaIndex |
| 에이전트 출력 파싱 | 미측정 | 목표 99% 이상 (미검증) | PydanticAI |
| Hallucination 방지 | 없음 | **Guardrails** | Handoff Router |
| 외부 AI 연동 | 불가 | **A2A 표준** | A2A Protocol |

---

### 이전 업데이트 (2026-03-19)

### v3.0.0 — 52종 생성 도구 전수 대응 + 38개 탐지 모듈 + 법적 증거화 + 실시간 방어

TruthLens v3.0.0은 **세계 최고 수준의 다층 방어 딥페이크 대응 플랫폼**으로 도약하는 거대 규모 업그레이드입니다.

#### Phase 1: 공간·주파수 도메인 고도화
- **Swin Transformer V2 + Cross-Efficient ViT**: CNN 로컬 + ViT 글로벌 하이브리드 탐지
- **SBI 블렌딩 경계 분석**: CVPR 2022 Oral 기반 — 블렌딩 아티팩트 자동 탐지
- **SA3WT 적응 웨이블릿**: 다해상도 주파수 분석 + GAN 핑거프린트 분류 (정확도 미검증 · 학습 가중치 미설치)
- **양안 불일치 분석**: 동공 반사광/시선 추적/홍채 텍스처 이상 탐지
- **Foundation Model 적응**: UniFD + LNCLIP-DF(LoRA 0.03%) + DINOv2

#### Phase 2: Diffusion Model 전용 탐지 엔진
- **DIRE/DistilDIRE**: 재구성 오류 기반 DM 탐지 (Stable Diffusion, DALL-E 3, Midjourney)
- **SeDID**: DDPM 디노이징 단계별 오류 분석
- **DiffusionFake**: 역생성 과정 추적 (NeurIPS 2024)
- **DM 오케스트레이터**: 3단계 점진적 탐지 파이프라인

#### Phase 3: 시간·생체 도메인 확장
- **VideoMAE + TALL + VAST**: 시공간 주의 기반 시간 불일치 탐지
- **LipForensics + SyncNet**: 립싱크 전문 탐지 (Wav2Lip/VideoRetalking 7종 대응)
- **FACS 미세 표정**: 46개 Action Unit 기반 합성 표정 탐지
- **6DoF 머리 포즈 역학**: 물리적 관성 검증
- **다중 ROI rPPG v2**: 4개 ROI 독립 분석 + ADAG 신호 주입 방어

#### Phase 4: 오디오 포렌식 + 멀티모달
- **Wav2Vec2/HuBERT/WavLM**: SSL 기반 음성 클론 탐지 (EER 0.42% 목표)
- **AASIST/RawNet2/RawGAT-ST**: End-to-End 원시 파형 분석
- **보코더 핑거프린트**: 12종 보코더 식별 → TTS 시스템 역추적
- **SAFF 멀티모달 정합성**: 오디오-비주얼 분석 (정확도 미검증)
- **환경 일관성**: 조명/그림자/노이즈 물리적 검증

#### Phase 5: 적대적 방어 + 역추적
- **Proactive Defense**: 비가시 교란 주입으로 딥페이크 생성 품질 저하를 목표 (효과 미검증 · 릴리스 범위 외)
- **3-Class 분류**: Real/Fake/Anti-Forensic (ADAG 회피 공격 자체 탐지)
- **DeepReversion**: 딥페이크 원본 얼굴 복원 + 프라이버시 보호 모드

#### Phase 6: XAI 법적 증거화 + 출처 인증
- **SHAP/LIME**: 각 모듈별 Shapley 기여도 정량화 + 법적 보고서 자동 생성
- **Grad-CAM++ / Attention Rollout**: ViT 주의 맵 시각화
- **Bayesian 불확실성**: 베타-베르누이 사후 분포 + 신뢰 구간
- **pHash/dHash 핑거프린트**: 기식별 딥페이크 재배포/변형 실시간 탐지

#### Phase 7: 실시간 파이프라인 + 엣지
- **WebRTC 실시간 탐지**: < 500ms 레이턴시 (Deep-Live-Cam 대응)
- **Knowledge Distillation**: Teacher-Student 모델 증류
- **TensorRT/ONNX 최적화**: INT8/FP16 양자화, 모델 크기 4-8x 축소
- **적응형 라우터**: 실시간/고속/정밀/포렌식 4단계 자동 경로 선택

#### Phase 8: 통합 플랫폼 확장
- **LangGraph v3**: 30개 탐지 노드 (기존 13 → 30)
- **CrewAI 12전문가**: 6 신규 전문가 (DM, Voice Clone, Lip-Sync, Frequency, Adversarial, Legal)
- **대시보드 22페이지**: 7 신규 페이지 (DM탐지, 오디오포렌식, XAI, 실시간, 위협인텔, 포렌식보고서, 핑거프린트DB)
- **API 24 엔드포인트 그룹**: 11 신규 Rev 3.0 API 그룹 추가
- **103개 테스트 전체 통과**: 36 신규 API 라우팅 테스트 포함

---

### 이전 업데이트 (2026-03-16)

### v2.13.0 — 하이브리드 추론 엔진 + 런타임 엔진 스위칭 + 대시보드 UX 개선

TruthLens v2.13.0은 **Ollama ↔ vLLM 하이브리드 추론 엔진**을 구현하고, 대시보드에서 **런타임 엔진 스위칭 UI**를 제공하며, **사이드바/워크스페이스 UX를 전면 개선**한 업데이트입니다.

#### 1. 하이브리드 추론 엔진 (Ollama ↔ vLLM)
- **Factory 패턴 추상화 레이어**: `BaseLLMProvider` ABC → `OllamaProvider` / `VLLMProvider` 구현체
- **환경 기반 전환**: `INFERENCE_ENGINE=ollama|vllm` 환경변수로 엔진 선택
- **Model Registry**: Ollama GGUF ↔ HuggingFace 모델명 양방향 매핑 (15개 모델)
- **전체 호출 경로 통합**: CrewAI, AutoGen, LangGraph, RAG, Korean Reporter, XAI Explainer 등 모든 추론 경로가 추상화 레이어를 통과
- **vLLM 핵심 기술**: PagedAttention (KV Cache 최적화), Continuous Batching, Tensor Parallelism, CUDA Graph
- **Backward-compatible**: 기존 Ollama 인터페이스 (`get_ollama_manager()`, `/ai/ollama/*`) 완전 유지

#### 2. 런타임 엔진 스위칭 UI (신규)
- **대시보드 엔진 선택 카드**: Ollama(파란색) / vLLM(보라색) 카드형 토글 + 엔진별 특성 표시
- **서버 URL 독립 설정**: Ollama URL과 vLLM URL을 각각 독립적으로 관리
- **서버 재시작 없이 즉시 전환**: `POST /ai/inference/switch` API로 런타임 스위칭
- **모델 이름 매핑 테이블**: Ollama GGUF ↔ HuggingFace ID 15개 매핑 시각화
- **엔진별 UI 분기**: Ollama에서만 Pull/Delete, vLLM에서만 HuggingFace ID 표시

#### 3. 대시보드 UX 개선
- **반응형 사이드바**: 모바일 햄버거 메뉴 + 슬라이드 인 드로어 (backdrop blur)
- **상단 헤더 바**: 페이지 타이틀 브레드크럼, 알림/검색 아이콘
- **접이식 네비게이션**: Management / Agentic AI 섹션 애니메이션 토글
- **i18n 완전 국제화**: 모든 메뉴 라벨 4개국어(ko/en/ja/zh) 지원
- **메뉴 라벨 업데이트**: "LLM / Ollama" → "LLM / Inference" (하이브리드 엔진 반영)

#### 4. 사용 시나리오
| 환경 | GPU | 엔진 | 특징 |
|------|-----|------|------|
| 개발/로컬 (12GB VRAM) | RTX 4070/5070 | **Ollama** | GGUF 양자화, 낮은 VRAM 사용 |
| 프로덕션 (24GB+ VRAM) | RTX 4090/A100 | **vLLM** | PagedAttention, CUDA 최적화 |

#### 5. 신규 API 엔드포인트
| Method | Path | 설명 |
|--------|------|------|
| `POST` | `/ai/inference/switch` | 런타임 엔진 전환 (서버 재시작 불필요) |
| `GET` | `/ai/inference/status` | 활성 추론 엔진 상태 + 헬스체크 |
| `GET` | `/ai/inference/engine` | 현재 엔진 정보 (이름, URL, 지원 목록) |
| `GET` | `/ai/inference/models` | 활성 엔진의 가용 모델 목록 |
| `GET` | `/ai/inference/config` | 통합 추론 설정 |
| `GET` | `/ai/inference/model-map` | Ollama ↔ HuggingFace 모델명 매핑 |

---

### 이전 업데이트 (2026-03-16)

### v2.9.0 — MC Fusion Simulation + PDF 보고서 강화 + False Positive 수정

TruthLens v2.9.0은 MC Fusion Simulation(4가지 최적화 방법 + Decision Engine)을 플랫폼에 통합하고, PDF 보고서 관리 체계를 강화하며, XAI 보고서 개선 및 URL 미리보기 기능을 추가한 업데이트입니다.

#### 1. MC Fusion Simulation (신규)
- **4가지 최적화 방법**: Grid Search, Bayesian (Optuna TPE), Differential Evolution, Monte Carlo
- **방법 선택 기능**: 4가지 최적화 방법을 Enable/Disable 토글로 개별 선택 가능 (최소 1개 필수)
- **Decision Engine**: 수렴도 기반 자동 전략 선택 (CONSENSUS_MEAN / ROBUSTNESS_PRIORITY / RELIABILITY_TOP / META_ENSEMBLE / SINGLE_METHOD)
- **신뢰도 점수**: 5축 평가 체계 (성능 30pt + 강건성 25pt + 재현성 20pt + 합의도 15pt + 교차검증 10pt), A~F 등급
- **수렴도 검증**: 방법 간 결과 일치도를 HIGH/MEDIUM/LOW로 시각화
- **기본값 비교**: 현재 가중치 대비 개선율(%) 자동 산출
- **가중치 즉시 적용**: Decision Engine 추천 가중치를 Agent Settings에 원클릭 반영
- API: `POST /ai/mc-fusion/simulate`, `POST /ai/mc-fusion/apply`

#### 2. PDF 보고서 관리 강화
- PDF 보고서 서버 저장: `~/ai_project/TruthLens/PDF-Report/` 폴더에 자동 저장
- 분석 이력 페이지에 **보고서 미리보기(눈 아이콘)** 추가 — 모달 창에서 PDF 즉시 열람
- 보고서 파일명 규칙: `TruthLens_Report_{verdict}_{날짜}_{시간}.pdf`

#### 3. 분석 이력(History) CRUD 기능 완성
- **이력 추가**: 외부 분석 결과를 수동으로 등록
- **이력 편집**: 판정, 신뢰도, 처리 시간, 미디어 유형 수정
- **이력 삭제**: 개별 삭제 + 전체 삭제 (확인 대화 상자 포함)
- 관리자(Admin) CRUD: 사용자 추가/편집/삭제/비밀번호 초기화, 조직 관리

#### 4. XAI 보고서 개선 및 URL 미리보기
- AI 분석 설명 품질 개선: 증거 기반 자연어 설명 강화
- YouTube URL 입력 시 썸네일 자동 미리보기
- False Positive 수정: 오탐 사례 보정

#### 5. 테스트 결과: 67/67 PASS (100%)
- 기존 54개 테스트 전체 PASS
- MC Fusion Simulation 13개 테스트 추가 (시뮬레이션 구조, 4가지 방법, 가중치 합산, Decision Engine, 수렴도, 신뢰도, 데이터셋, 기본값 비교, 단일 방법, 2개 방법, 빈 메서드 거부, 가중치 적용, 무효 가중치 거부)

#### 6. 사용자 가이드 Rev2
- [TruthLens_Users_Guide_Rev2.md](TruthLens_Users_Guide_Rev2.md) — 전면 개정
- 프로젝트 필요성/목적, 전체 아키텍처 다이어그램, 핵심 기술 스택
- 딥페이크 분석 워크플로우 9단계 흐름도
- ADAG Red Team 역할과 분석 강화, MC Fusion Simulation 방법론
- 사이드바 12개 메뉴 전체 기능 상세 안내
- 각 섹션별 AI/ML/XAI 용어 해설 첨부, 종합 용어 해설 40+ 항목

---

### 이전 업데이트 (2026-03-06)

**Editor: Brian Lee - WDLAB@2023-2026 WDLAB@2023-2026 Working Group | Date: March 6, 2026**

### v2.8.0 — React Dashboard + 실시간 BI + 분석 이력 + 사용자 가이드

TruthLens v2.8.0은 React/Vite 기반 프로덕션 대시보드를 완성하고, 실시간 BI 통계와 분석 이력 기능을 구현한 업데이트입니다.

- React/Vite 프로덕션 대시보드 14개 페이지 구현
- 분석 이력 시스템: 디스크 영구 저장, 서버 재시작 복원, 중복 방지
- 실시간 BI: 실제 데이터 기반 KPI/차트, 10초 자동 갱신
- YouTube URL 분석: yt-dlp 통합, 동영상 플랫폼 자동 감지
- 45개 REST API + 2 WebSocket 엔드포인트

---

### 이전 업데이트 (2026-02-19)

**Editor: Brian Lee - WDLAB@2023-2026 WDLAB@2023-2026 Working Group | Date: February 19, 2026**

### Multi-Agentic AI 프레임워크 통합 및 전체 시스템 검증 완료

TruthLens v2.6.0은 **3대 멀티 에이전트 프레임워크** (LangGraph, CrewAI, AutoGen)를 완전히 통합하고, **89/89 테스트 100% PASS**를 달성한 메이저 업데이트입니다.

#### 1. LangGraph StateGraph 파이프라인 고도화
- **17-노드 비동기 StateGraph** 완성 (preprocess → visual/audio/bio/ocr/av_sync → fusion → xai → verdict)
- **Send() 병렬 디스패치**: 5개 분석 노드 동시 실행으로 처리 시간 단축
- **MemorySaver Checkpoint**: 파이프라인 중간 상태 자동 저장/복구
- **Human-in-the-Loop (HITL)**: 임계값 기반 인간 전문가 개입 지원

#### 2. CrewAI 6-Agent 전문가 합의 판정
- **6명 전문가 에이전트**: Visual Forensics Expert, Audio Forensics Expert, Biometric Analyst, OCR/Document Expert, A/V Sync Expert, Chief Analyst
- **Sequential / Hierarchical Process** 모드 지원
- **메모리 백엔드** (SQLite) 기반 이전 판정 컨텍스트 학습
- `config/agents_config.yaml`에서 에이전트 역할/목표/배경 전체 커스터마이징

#### 3. AutoGen 적대적 토론 시스템
- **1v1 Debate**: Prosecutor vs Defense Attorney, Judge 최종 판결
- **GroupChat 모드**: Visual/Audio/Bio Prosecutor + Defense 6인 합동 토론
- **동적 임계값 조정**: 불확실 구간(0.35~0.65)에서만 토론 자동 개시
- **Ollama LLM 실제 추론**: llama3.2:3b 모델을 통한 실시간 적대적 논쟁 (평균 19초)

#### 4. 신규 인프라 모듈
- **StreamingDetector**: 실시간 스트리밍 비디오 프레임 분석 (슬라이딩 윈도우)
- **RAGCaseSearch**: ChromaDB 벡터 DB 기반 유사 사례 검색
- **ADAGFeedbackLoop**: Red Team-Blue Team 적대적 피드백 자동화

#### 5. 패키지 의존성 최적화
- **mediapipe==0.10.18** 핀 고정 (protobuf<5 호환)
- **crewai 1.9.3** + **pyautogen 0.2.35** 설치 완료
- **c2pa-python**, **paddleocr**, **resemblyzer**, **openai-whisper** 설치
- protobuf 4.25.8로 다운그레이드 (MediaPipe 호환성 확보)

#### 6. UI/UX 개선
- **시스템 설정 페이지** 전면 확장: 모델 프로파일, 분산 서버, 에이전트 프레임워크 상세 설정
- **선택적 패키지 상태** 실시간 모니터링 패널 추가
- **create_details_dataframe()**: 7개 모듈 완전 지원 (visual, audio, biological, av_sync, ocr, cross_modal, few_shot)
- **다크 모드** 전면 적용 및 사이드바 네비게이션 최적화

#### 7. 테스트 결과: 89/89 PASS (100.0%)

| 카테고리 | 테스트 수 | 결과 |
|---------|----------|------|
| Module Import | 29 | PASS |
| MediaPipe FaceMesh | 3 | PASS |
| Blue Team Detection | 7 | PASS |
| Multi-Agent Frameworks | 10 | PASS |
| ADAG Red Team | 7 | PASS |
| Ollama Integration | 6 | PASS |
| Infrastructure | 5 | PASS |
| UI & Settings | 9 | PASS |
| API Endpoints | 12 | PASS |
| Full Pipeline | 1 | PASS |

---

### 이전 업데이트 (2026-02-08)

### ADAG (Anti-Detection Adversarial Generator) 통합

**Red Team-Blue Team 피드백 루프 시스템** - TruthLens 탐지 시스템의 견고성을 검증하고 강화하기 위한 적대적 테스트 프레임워크

**4개 ADAG 모듈 구현 완료:**

1. **BiologicalSignalInjector** - 가짜 rPPG 심박 신호 및 자연스러운 눈깜빡임 패턴 주입 (MediaPipe + CHROM 역변환)
2. **GANFingerprintDisruptor** - GAN 고유 주파수 패턴 교란 (FFT 마스킹, 카메라 ISP 시뮬레이션, JPEG 자연화)
3. **TemporalConsistencyManipulator** - 비디오 시간적 일관성 조작 (미세 움직임 주입, 모션 블러, 조명 동기화, 경계 일관성)
4. **TextHumanizer** - AI 생성 텍스트 통계적 패턴 교란 (Perplexity 노이즈, 오타 주입, 스타일 변동)

**핵심 기능:**
- DER(Detection Evasion Rate) / QDI(Quality Degradation Index) 자동 평가
- Gradio UI에 ADAG Testing 페이지 추가
- 마크다운 및 HTML 리포트 자동 생성
- 파이프라인 매니저를 통한 모듈 오케스트레이션

상세 내용은 [ADAG 아키텍처](#-adag-적대적-테스트-프레임워크) 섹션 참조

---

### 이전 업데이트 (2026-01-25)

### Phase 3 & Phase 5 구현 완료

**Phase 3.1: 한국어 리포트 생성** - Qwen2.5 기반 상세 한국어 분석 리포트 (요약, 상세 분석, 증거 체인, 권장사항)

**Phase 5: 텍스트 기반 딥페이크 탐지** - OCR 통합으로 자막 조작, 문서 위조, 시간적 텍스트 일관성 검증 추가

---

## 개요

TruthLens DeepFake Detection System은 **LangGraph, CrewAI, AutoGen** 3대 멀티 에이전트 프레임워크와 **Ollama/vLLM 하이브리드 추론 엔진**을 활용한 차세대 에이전틱 AI 딥페이크 탐지 플랫폼입니다. 생체신호 분석, 시각적 포렌식, 오디오 분석, A/V 동기화, OCR 분석을 통합하여 비디오, 이미지, 오디오에서 합성 미디어를 고정밀도로 탐지합니다.

### 핵심 차별화 요소

- **생체신호 기반 검증** - rPPG 심박 추출과 눈 깜빡임 패턴 분석으로 생리학적 불가능성 탐지 (가장 강력한 증거)
- **3중 에이전틱 AI** - LangGraph 오케스트레이션 + CrewAI 6인 전문가 합의 + AutoGen 적대적 토론
- **하이브리드 추론 엔진** - Ollama(개발/12GB GPU) ↔ vLLM(프로덕션/24GB+ GPU) 런타임 전환, CUDA 최적화
- **프라이버시 보장** - 로컬 LLM/VLM 추론으로 데이터 외부 전송 없음 (Ollama/vLLM 모두 온프레미스)
- **설명 가능한 AI** - 모든 판정에 대한 LLM 기반 상세 설명 및 증거 체인 제공
- **ADAG Red Team** - 적대적 테스트 프레임워크로 탐지 시스템 견고성 자동 검증
- **실시간 처리** - Send() 병렬 디스패치, 비동기 아키텍처, MemorySaver 체크포인트

---

## 주요 기능

### 멀티모달 분석 (7개 탐지 모듈)

| 모듈 | 기능 | 핵심 기술 |
|------|------|----------|
| **Visual Forensics** | GAN fingerprint, 압축 아티팩트, 얼굴 조작 탐지 | VLM (llama3.2-vision), OpenCV, FFT |
| **Audio Analysis** | TTS/음성 복제 탐지, 스펙트럼 분석 | MFCC, ZCR, Librosa |
| **Biological Signal** | rPPG 심박 추출, 눈 깜빡임 패턴 분석 | MediaPipe FaceMesh, CHROM, HeartPy |
| **A/V Sync** | 립싱크 검증, 화자 일관성 | Resemblyzer, MediaPipe |
| **OCR/Document** | 자막 조작, 문서 위조, 텍스트 일관성 | PaddleOCR |
| **Cross-Modal** | 크로스모달 이상 탐지 | Whisper, 멀티모달 융합 |
| **Few-Shot** | 새로운 딥페이크 유형 학습 | Prototypical Networks |

### 생체신호 탐지 (아날로그 영역)

**1. rPPG 심박 추출 (Remote Photoplethysmography)**

```
원리: 혈류에 의한 얼굴 피부색 미세 변화 감지
알고리즘: CHROM (Chrominance-based method)
주파수: 0.7-3.0 Hz (42-180 BPM)
검증: SNR > -2.0 dB (진짜: -1.97dB, 가짜: -3.35dB)
```

**2. 눈 깜빡임 패턴 분석**

```
정상 범위:
  - 빈도: 15-20회/분
  - 간격: 2-10초
  - 지속시간: 100-400ms

이상 징후:
  - CRITICAL: 깜빡임 없음 (딥페이크의 강력한 증거)
  - HIGH: 기계적 규칙성 (표준편차 < 0.5초)
  - MEDIUM: 비정상적 지속시간
```

### 시각적 포렌식

- 얼굴 조작 탐지: Face Swap, Face2Face, FaceShifter
- 주파수 분석: GAN fingerprint, 스펙트럼 아티팩트
- 압축 분석: 이중 압축 탐지, DCT 계수 이상
- 시간적 일관성: 프레임 간 불연속성, 글리치 탐지

### 오디오 포렌식

- 음성 복제 탐지: MFCC 기반 합성 음성 식별
- 립싱크 검증: 입술 움직임-오디오 에너지 상관관계
- 화자 일관성: Resemblyzer 임베딩으로 화자 변경 탐지

---

## 멀티 에이전트 프레임워크

### 1. LangGraph — 워크플로우 오케스트레이션

17-노드 비동기 StateGraph 기반 탐지 파이프라인:

```
┌──────────────────────────────────────────────┐
│              입력 (Video/Audio/Image)          │
└──────────────────┬───────────────────────────┘
                   ↓
┌──────────────────────────────────────────────┐
│           preprocess_node                     │
│  프레임 추출 • 오디오 분리 • 메타데이터 수집    │
└──────────────────┬───────────────────────────┘
                   ↓
           [Send() 병렬 디스패치]
    ┌──────┬──────┬──────┬──────┐
    ↓      ↓      ↓      ↓      ↓
┌──────┐┌──────┐┌──────┐┌──────┐┌──────┐
│Visual││Audio ││ Bio  ││ OCR  ││A/V   │  5개 병렬
│Agent ││Agent ││Agent ││Agent ││Sync  │  분석 노드
└──┬───┘└──┬───┘└──┬───┘└──┬───┘└──┬───┘
   └───────┴───────┴───┬───┴───────┘
                       ↓
┌──────────────────────────────────────────────┐
│           fusion_node (동적 가중치 융합)        │
│  Visual 25% + Audio 20% + Bio 30%            │
│  + AV_Sync 15% + OCR 10%                     │
└──────────────────┬───────────────────────────┘
                   ↓
┌──────────────────────────────────────────────┐
│     [HITL] human_review_node (임계값 기반)     │
│     MemorySaver Checkpoint 저장/복구           │
└──────────────────┬───────────────────────────┘
                   ↓
┌──────────────────────────────────────────────┐
│           xai_node (LLM 설명 생성)             │
│  증거 기반 설명 + 이상 징후 요약               │
└──────────────────┬───────────────────────────┘
                   ↓
┌──────────────────────────────────────────────┐
│           verdict_node                        │
│  REAL (≤0.35) / UNCERTAIN / FAKE (≥0.65)     │
└──────────────────────────────────────────────┘
```

**핵심 기능:**
- `Send()` API로 5개 분석 노드 동시 실행 (처리 시간 60% 단축)
- `MemorySaver` 체크포인트로 장애 시 파이프라인 재개
- Human-in-the-Loop: 불확실 구간(0.35~0.65)에서 인간 검토 개입

### 2. CrewAI — 6-Agent 전문가 합의 판정

```
┌─────────────────────────────────────────────────────┐
│                   CrewAI Expert Panel                 │
├─────────────────────────────────────────────────────┤
│                                                      │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  │
│  │   Visual     │  │   Audio     │  │  Biometric  │  │
│  │  Forensics   │  │  Forensics  │  │   Analyst   │  │
│  │   Expert     │  │   Expert    │  │             │  │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  │
│         │                │                │          │
│  ┌──────┴──────┐  ┌──────┴──────┐  ┌──────┴──────┐  │
│  │    OCR /    │  │   A/V Sync  │  │   Chief     │  │
│  │  Document   │  │    Expert   │  │  Analyst    │  │
│  │   Expert    │  │             │  │ (최종 판정)  │  │
│  └─────────────┘  └─────────────┘  └─────────────┘  │
│                                                      │
│  Process: Sequential / Hierarchical                  │
│  Memory: SQLite Backend                              │
│  Model: ollama/llama3.2:3b                           │
└─────────────────────────────────────────────────────┘
```

**에이전트 역할:**
| 에이전트 | 역할 | 분석 영역 |
|---------|------|----------|
| Visual Forensics Expert | 시각적 아티팩트 분석 | GAN fingerprint, 압축 이상, 얼굴 조작 |
| Audio Forensics Expert | 오디오 이상 분석 | 음성 복제, TTS, 스펙트럼 |
| Biometric Analyst | 생체 신호 평가 | rPPG 심박, 눈 깜빡임, 미세표정 |
| OCR/Document Expert | 텍스트/문서 분석 | 자막 조작, 문서 위조 |
| A/V Sync Expert | 오디오-비주얼 동기화 | 립싱크, 화자 일관성 |
| Chief Analyst | 최종 종합 판정 | 증거 가중치 분석, REAL/FAKE/UNCERTAIN 판정 |

### 3. AutoGen — 적대적 토론 시스템

```
┌─────────────────────────────────────────────────┐
│              AutoGen Debate System                │
├─────────────────────────────────────────────────┤
│                                                  │
│  [1v1 Debate Mode]                               │
│  ┌────────────┐      ┌────────────┐              │
│  │ Prosecutor │ ←──→ │  Defense   │              │
│  │ (FAKE 주장) │      │ (REAL 주장) │              │
│  └─────┬──────┘      └──────┬─────┘              │
│        └────────┬───────────┘                    │
│                 ↓                                │
│        ┌────────────┐                            │
│        │   Judge    │  최종 판결                   │
│        │  (판정자)   │  VERDICT + CONFIDENCE       │
│        └────────────┘                            │
│                                                  │
│  [GroupChat Mode] (불확실 구간 자동 전환)           │
│  Visual_Prosecutor ←→ Visual_Defense             │
│  Audio_Prosecutor  ←→ Audio_Defense              │
│  Bio_Prosecutor    ←→ Bio_Defense                │
│        └── Judge가 최종 판결 ──┘                  │
│                                                  │
│  Trigger: 0.35 < fake_probability < 0.65         │
│  Model: llama3.2:3b via Ollama                   │
│  Average Debate Time: ~19 seconds                │
└─────────────────────────────────────────────────┘
```

**토론 트리거:**
- `fake_probability`가 불확실 구간(0.35~0.65)에 있을 때 자동 개시
- `always_debate: true` 설정 시 모든 분석에서 토론 실행
- 1v1 모드와 GroupChat 모드 선택 가능 (`config/agents_config.yaml`)

---

## 시스템 아키텍처

### 핵심 컴포넌트

**1. Detection State (상태 관리)**

```python
DetectionState = TypedDict(
    media_path: str,
    media_type: Literal["video", "audio", "image"],
    frames: List[ndarray],
    audio_data: Dict[str, Any],

    # 분석 결과 (7개 모듈)
    visual_result: Dict,
    audio_result: Dict,
    biological_result: Dict,
    av_sync_result: Dict,
    ocr_result: Dict,
    cross_modal_result: Dict,
    few_shot_result: Dict,

    # 융합 및 판정
    fusion_scores: Dict[str, float],
    verdict: Literal["REAL", "FAKE", "UNCERTAIN"],
    confidence: float,
    evidence: List[Dict],
    explanation: str,

    # 에이전트 결과
    crewai_verdict: Dict,
    autogen_debate: Dict,

    # 메타
    errors: List[str],
    audit_log: List[Dict]
)
```

**2. 분석 에이전트**

| 에이전트 | 입력 | 출력 | 주요 기능 |
|---------|------|------|----------|
| Visual Agent | 프레임 배열 | 아티팩트 점수, 얼굴 검출율 | VLM 분석, 주파수 도메인 검사, 압축 분석 |
| Audio Agent | 오디오 파형 | MFCC 표준편차, ZCR | 합성 음성 탐지, 스펙트럼 특징 추출 |
| Bio Agent | 프레임 시퀀스 | 눈 깜빡임 통계, rPPG 신호 | 생리학적 유효성 검증, 심박 추출 |
| AV Sync Agent | 비디오+오디오 | 립싱크 상관계수, 화자 거리 | 립-오디오 동기화, 화자 일관성 |
| OCR Agent | 프레임 | 텍스트 영역 수, 조작 점수 | PaddleOCR 텍스트 추출, 문서 위조 탐지 |

**3. 융합 전략 (동적 가중치)**

```python
# 기본 가중치 (5개 모듈)
weights = {
    "visual": 0.25,
    "audio": 0.20,
    "biological": 0.30,    # 생체신호 (가장 신뢰도 높음)
    "av_sync": 0.15,
    "ocr": 0.10,
}

# 최종 점수: 가용 모듈만으로 동적 가중치 정규화
final_score = Σ(weight[i] × prob[i]) / Σ(weight[i])

# 판정
if final_score >= 0.65: verdict = "FAKE"
elif final_score <= 0.35: verdict = "REAL"
else: verdict = "UNCERTAIN"  # → AutoGen 토론 트리거
```

#### MC Fusion Simulation — 가중치 최적화

4가지 최적화 방법으로 Visual/Audio/Biological 최적 가중치를 자동 탐색합니다:

| 방법 | 알고리즘 | 특징 |
|------|---------|------|
| **Grid Search** | 전수 조합 탐색 | 스텝 간격 기반, 재현성 100% |
| **Bayesian (Optuna TPE)** | Tree-structured Parzen Estimator | 효율적 탐색, 소수 trial로 수렴 |
| **Differential Evolution** | 진화 알고리즘 (scipy) | 전역 최적화, 비볼록 문제에 강건 |
| **Monte Carlo** | 확률적 반복 시뮬레이션 | 노이즈 내성 평가, 신뢰구간 산출 |

**Decision Engine 전략:**

| 전략 | 조건 | 설명 |
|------|------|------|
| `CONSENSUS_MEAN` | 수렴도 HIGH (≤3%) | 모든 방법의 가중 평균 채택 |
| `ROBUSTNESS_PRIORITY` | 수렴도 MEDIUM (≤8%) | 안정성 최상위 방법 채택 |
| `RELIABILITY_TOP` | 수렴도 LOW (>8%) | 신뢰도 점수 최고 방법 채택 |
| `META_ENSEMBLE` | 4개 방법 모두 활성 | 신뢰도 가중 메타 앙상블 |
| `SINGLE_METHOD` | 1개 방법만 활성 | 해당 방법 결과 직접 채택 |

**신뢰도 5축 평가 (100점 만점):**
- 성능(Performance): 30pt — F1-Score 기반
- 강건성(Robustness): 25pt — MC 표준편차 역수
- 재현성(Reproducibility): 20pt — 반복 실행 일관성
- 합의도(Consensus): 15pt — 다른 방법들과의 일치도
- 교차검증(Cross-validation): 10pt — 홀드아웃 검증

API: `POST /ai/mc-fusion/simulate` (시뮬레이션), `POST /ai/mc-fusion/apply` (가중치 적용)

---

## 하이브리드 추론 엔진 (Ollama ↔ vLLM)

TruthLens v2.12.0+는 개발 환경(Ollama)과 프로덕션 환경(vLLM)을 투명하게 전환할 수 있는 하이브리드 추론 엔진을 제공합니다.

### 아키텍처

```
환경변수: INFERENCE_ENGINE=ollama|vllm
                    ↓
Factory: get_inference_provider()  ← 런타임 os.getenv() 조회
                    ↓
         ┌─────────────────────┐
         │   BaseLLMProvider   │  ← ABC (8개 추상 메서드)
         ├─────────────────────┤
         │   get_chat_model()  │  LangChain ChatModel 반환
         │   chat()            │  직접 채팅 API 호출
         │   embeddings()      │  텍스트 임베딩 생성
         │   check_health()    │  서버 상태 확인
         │   list_models()     │  가용 모델 목록
         │   get_openai_compatible_config()  │  AutoGen용
         │   get_crewai_model_string()       │  CrewAI용
         └────────┬────────────┘
                  │
        ┌─────────┴─────────┐
        ↓                   ↓
┌───────────────┐  ┌────────────────┐
│ OllamaProvider│  │  VLLMProvider   │
├───────────────┤  ├────────────────┤
│ ChatOllama    │  │ ChatOpenAI     │
│ REST /api/chat│  │ /v1/chat/comp. │
│ GGUF Q4_K_M  │  │ PagedAttention │
│ ~3-6GB VRAM  │  │ CUDA Optimized │
└───────────────┘  └────────────────┘
        ↓                   ↓
  Model Registry: resolve_model_name()
  "deepseek-r1:8b" ↔ "deepseek-ai/DeepSeek-R1-Distill-Llama-8B"
  (15개 모델 양방향 매핑)
```

### 엔진 비교

| 항목 | Ollama (개발) | vLLM (프로덕션) |
|------|-------------|---------------|
| 양자화 | GGUF (Q4_K_M, Q8_0) | FP16 / BF16 |
| VRAM 사용 | 3~8GB (모델별) | 8~16GB+ (모델별) |
| 배치 처리 | 단일 요청 순차 | Continuous Batching |
| KV Cache | 기본 | PagedAttention (80% 절감) |
| GPU 병렬 | 단일 GPU | Tensor Parallelism |
| API 형식 | Ollama REST API | OpenAI-compatible |
| 모델 관리 | `ollama pull/rm` | HuggingFace 모델 직접 로드 |
| 적합 GPU | 12GB VRAM (RTX 4070/5070) | 24GB+ VRAM (RTX 4090/A100) |

### 사용법

```bash
# 개발 환경 (기본값 — Ollama)
export INFERENCE_ENGINE=ollama
python3 -m uvicorn api.server:app --port 8000

# 프로덕션 환경 (vLLM)
export INFERENCE_ENGINE=vllm
export VLLM_BASE_URL=http://gpu-server:8000
python3 -m uvicorn api.server:app --port 8000

# 또는 대시보드에서 클릭 한 번으로 전환 (서버 재시작 불필요)
curl -X POST http://localhost:8000/ai/inference/switch \
  -H "Content-Type: application/json" \
  -d '{"engine": "vllm", "base_url": "http://gpu-server:8000"}'
```

---

## React 대시보드

TruthLens v2.8.0은 React/Vite 기반 프로덕션 대시보드를 제공합니다.

### 실행 방법

```bash
# 1. AI Core 백엔드 실행 (포트 7000)
#    api/core 패키지가 src/ 아래에 있으므로 src 를 PYTHONPATH 에 추가해야 함
cd services/ai-core
PYTHONPATH=src python3 -m uvicorn api.server:app --host 0.0.0.0 --port 7000

# 2. Dashboard 프론트엔드 실행 (포트 7001)
cd services/dashboard
npm install
npm run dev
```

브라우저에서 `http://localhost:7001` 으로 접속합니다.

#### 원클릭 풀스택 실행 (`Run-truthlens.sh`, 2026-10-15 추가 — 워킹트리 변경, 미커밋)

```bash
./Run-truthlens.sh            # AI Core(8000~) + 빌드된 대시보드(serve.mjs, 7001~) 기동, 38개 엔드포인트 라우팅 검증, Chrome 열기
./Run-truthlens.sh --status   # 포트 점유 현황
./Run-truthlens.sh --stop     # 전체 종료
```

프로덕션 모드에서는 `services/dashboard/serve.mjs` 가 `dist/` 를 서빙하면서 `/api/v1/*` 과 `/ws/*` 를 AI Core 로 프록시하므로 Vite dev 서버 없이 단일 포트로 접속할 수 있습니다. WDLAB-LLMOps 트레이싱은 `WDLAB_BACKEND_URL` / `WDLAB_PROJECT_NAME` / `WDLAB_API_KEY_ADMIN` 환경변수로 설정하며, SDK 가 없으면 자동 비활성화됩니다.

### 대시보드 구성 (15개 페이지)

| 카테고리 | 페이지 | 경로 | 기능 |
|---------|--------|------|------|
| **Detection** | Analyze | `/` | 파일 업로드/URL 분석, WebSocket 실시간 진행 |
| | Results | `/results/:jobId` | 판정 카드, 레이더 차트, 증거 체인, 리포트 |
| | History | `/history` | 분석 이력 테이블, 검색, 페이지네이션 |
| | BI Dashboard | `/bi` | KPI 4종, 차트 3종, 10초 자동 갱신 |
| **Management** | Admin | `/admin` | 사용자 역할 관리 |
| | Organizations | `/admin/organizations` | 조직/구독 플랜 관리 |
| | API Keys | `/admin/api-keys` | API 키 발급/재생성 |
| **Agentic AI** | Agent Settings | `/agent-settings` | LangGraph Pipeline + CrewAI + Fusion |
| | AutoGen Debate | `/autogen-debate` | 토론 설정/이력 (1v1/GroupChat) |
| | **LLM / Inference** | `/llm-settings` | **Ollama↔vLLM 런타임 스위칭, 모델 관리, 모델명 매핑** |
| | ADAG Red Team | `/adag-redteam` | 4개 공격 모듈, 테스트 실행/결과 |
| | MC Fusion Sim | `/mc-simulation` | 4가지 최적화 방법, Decision Engine, 가중치 적용 |
| **System** | Settings | `/settings` | 다국어(4개), 프로필, 비밀번호 |
| | API Docs | `/api-docs` | SDK 예제, 엔드포인트 목록 |
| | Login | `/login` | 인증 (로그인/회원가입) |

> 상세 사용법은 [TruthLens 사용자 가이드](TruthLens_Users_Guide_Rev2.md)를 참조하세요.

---

## 빠른 시작

### 1분 설치 및 실행

```bash
# 1. 저장소 클론
git clone https://github.com/wdlab1958/TruthLens.git
cd TruthLens

# 2. 가상환경 생성 및 활성화
python3 -m venv venv
source venv/bin/activate

# 3. 의존성 설치
pip install --upgrade pip
pip install -r requirements.txt

# 4. Ollama 설치 및 모델 다운로드 (필수)
curl https://ollama.ai/install.sh | sh

# VLM 모델 (비전 분석용 - 필수)
ollama pull llama3.2-vision:latest

# LLM 모델 (텍스트 생성/토론용 - 필수)
ollama pull llama3.2:3b

# 한국어 LLM (선택)
ollama pull qwen2.5:7b

# 5. 서버 실행 (Gradio UI + FastAPI)
python3 src/unified_server.py --port 8500
```

브라우저에서 `http://localhost:8500` 으로 접속합니다.

### Docker로 실행

```bash
# 모든 서비스 시작 (Ollama + Detector + UI)
docker-compose up -d

# 로그 확인
docker-compose logs -f detector
```

---

## 설치 방법

### 시스템 요구사항

**최소 사양 (개발/테스트)**

- CPU: 8코어 (Intel i7 12세대 이상)
- RAM: 32GB
- GPU: NVIDIA 12GB VRAM (예: RTX 4070/5070) — Ollama 추론 기준 (`docs/INSTALL.md` §1)
- 저장공간: 500GB SSD
- OS: Linux (Ubuntu 20.04+), macOS 11+, Windows 10+

**권장 사양 (프로덕션)**

- CPU: 16+ 코어
- RAM: 64GB+
- GPU: NVIDIA 24GB+ VRAM (예: RTX 4090, A100) — vLLM 추론 기준
- 저장공간: 2TB NVMe SSD

### Python 환경 설정

```bash
# Python 버전 확인 (3.10 ~ 3.12 권장)
python3 --version

# 가상환경 생성 (권장)
python3 -m venv venv
source venv/bin/activate   # Linux/Mac

# 의존성 설치
pip install --upgrade pip
pip install -r requirements.txt
```

Python 버전 호환성:

- Python 3.10: 완벽 지원
- Python 3.11: 완벽 지원 (권장)
- Python 3.12: 지원 (테스트 완료)

### 핵심 의존성

```
# AI/ML 에이전트 프레임워크
langgraph>=0.2.50           워크플로우 오케스트레이션 (Send, MemorySaver)
langchain>=0.3.10           LLM 통합
langchain-ollama>=0.2.2     Ollama 연동
crewai>=1.9.0               6-Agent 전문가 합의
pyautogen>=0.2.35,<0.3.0   적대적 토론 (ConversableAgent API)

# 컴퓨터 비전
opencv-python>=4.10.0       영상 처리
mediapipe==0.10.18          얼굴 랜드마크 (protobuf<5 필수)
insightface>=0.7.3          얼굴 인식

# 오디오 처리
librosa>=0.10.2             오디오 분석
resemblyzer>=0.1.3          화자 임베딩
openai-whisper              오디오 전사

# 생체신호 처리
heartpy>=1.2.7              rPPG 심박 분석
neurokit2>=0.2.10           생리신호 처리
scipy>=1.14.1               신호 처리

# 딥러닝
torch>=2.5.1                PyTorch
transformers>=4.47.0        Hugging Face

# UI/API
gradio>=5.9.1               웹 UI (다크 모드)
fastapi>=0.115.6            REST API
uvicorn>=0.32.1             ASGI 서버

# 선택적 패키지
c2pa-python                 C2PA 콘텐츠 출처 검증
paddleocr                   이미지 내 텍스트 OCR
chromadb                    벡터 DB (RAG 사례 검색)
```

---

## 사용 방법

### Web UI 사용

**1. 단일 파일 분석**

```
1. http://localhost:8500 접속
2. "단일 분석" 탭 선택
3. 파일 업로드 (드래그 앤 드롭 또는 클릭)
   - 지원 형식: MP4, AVI, MOV, JPG, PNG, MP3, WAV 등
4. "분석 시작" 버튼 클릭
5. 결과 확인:
   - 판정: REAL / FAKE / UNCERTAIN
   - 신뢰도: 0-100%
   - 7개 모듈별 점수
   - 증거 체인 및 XAI 설명
   - CrewAI/AutoGen 에이전트 분석 결과
```

**2. 배치 처리**

```
1. "배치 처리" 탭 선택
2. 여러 파일 선택
3. "배치 분석 시작" 클릭
4. 진행 상황: X/Y 완료 표시
5. 결과 테이블 확인
6. CSV 또는 JSON으로 결과 다운로드
```

**3. ADAG Red Team 테스트**

```
1. "ADAG Testing" 탭 선택
2. 대상 미디어 업로드
3. ADAG 모듈 선택 (생체신호/GAN/시간적/텍스트)
4. 강도 조절 (0.1~1.0)
5. "ADAG 실행" 클릭
6. DER/QDI 매트릭스 확인
```

**4. 시스템 설정**

```
1. 사이드바 "시스템 설정" 클릭
2. 설정 항목:
   - Ollama 서버 상태 확인
   - 선택적 패키지 상태 모니터링
   - 모델 프로파일 (lightweight/balanced/high_accuracy)
   - LLM/VLM 모델 선택
   - 분산 서버 설정
   - LangGraph 설정 (Checkpoint, HITL)
   - CrewAI 설정 (Process Mode, Memory, Max Iter)
   - AutoGen 설정 (Debate Mode, Threshold, Rounds)
3. "설정 저장" 버튼 클릭
```

### Python API 사용

```python
import asyncio
from src.main import TruthLensDeepfakeDetector

async def analyze_media():
    # Detector 초기화
    detector = TruthLensDeepfakeDetector(max_file_size_mb=500)

    # 분석 실행
    result = await detector.detect(
        media_path="path/to/video.mp4",
        media_type="auto"   # 또는 "video", "audio", "image"
    )

    # 결과 확인
    print(f"판정: {result['verdict']}")
    print(f"신뢰도: {result['confidence']:.2%}")
    print(f"\n융합 점수:")
    for key, score in result['fusion_scores'].items():
        print(f"  {key}: {score:.3f}")

    print(f"\n설명:\n{result['explanation']}")

# 실행
asyncio.run(analyze_media())
```

### CLI 사용

```bash
# 단일 파일 분석
python3 src/main.py path/to/video.mp4

# 미디어 타입 명시
python3 src/main.py path/to/audio.mp3 audio
```

---

## API 문서

### REST API (FastAPI)

```bash
# 서버 실행 (Gradio + FastAPI 통합)
python3 src/unified_server.py --port 8500

# 또는 API만 실행
uvicorn src.api_server:app --host 0.0.0.0 --port 8000
```

### 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| `POST` | `/detect/upload` | 동기 파일 분석 |
| `POST` | `/detect/async` | 비동기 작업 큐 |
| `GET` | `/detect/status/{task_id}` | 작업 상태 조회 |
| `GET` | `/health` | 헬스 체크 |
| `GET` | `/models` | 사용 가능한 모델 목록 |
| `POST` | `/ai/mc-fusion/simulate` | MC Fusion 가중치 최적화 시뮬레이션 |
| `POST` | `/ai/mc-fusion/apply` | 최적화된 가중치 즉시 적용 |
| `POST` | `/compliance/report` | AI 기본법 준수 보고서 |

### 사용 예시

```bash
# 헬스 체크
curl http://localhost:8500/health

# 파일 분석 (동기)
curl -X POST "http://localhost:8500/detect/upload" \
  -F "file=@test_video.mp4" \
  -F "enable_vlm=true" \
  -F "enable_av_sync=true"

# 비동기 작업 제출
TASK_ID=$(curl -X POST "http://localhost:8500/detect/async" \
  -F "file=@test_video.mp4" | jq -r '.task_id')

# 상태 확인
curl "http://localhost:8500/detect/status/$TASK_ID"

# 준수 보고서 생성
curl -X POST "http://localhost:8500/compliance/report" \
  -H "Content-Type: application/json" \
  -d '{"date": "20260219"}'
```

### 응답 예시

```json
{
  "verdict": "FAKE",
  "confidence": 0.853,
  "fake_probability": 0.767,
  "fusion_scores": {
    "visual": 0.750,
    "audio": 0.600,
    "biological": 0.850,
    "av_sync": 0.400,
    "final": 0.767
  },
  "evidence": [
    {
      "type": "biological",
      "severity": "CRITICAL",
      "finding": "눈 깜빡임이 전혀 감지되지 않음"
    }
  ],
  "explanation": "[CRITICAL] 눈 깜빡임 미감지\n[HIGH] 심박 신호 품질 저하",
  "processing_time": 6.34
}
```

---

## 프로젝트 구조

```
TruthLens/
├── src/                                    소스 코드
│   ├── main.py                             LangGraph 17-노드 StateGraph 파이프라인
│   ├── biological_signal_detector.py       생체신호 분석 (rPPG + 눈 깜빡임)
│   ├── av_sync_analyzer.py                 A/V 동기화 + 화자 일관성 분석
│   ├── ollama_client.py                    Ollama 클라이언트 (LLM/VLM/분산)
│   │
│   ├── crewai_verdict.py                   CrewAI 6-Agent 전문가 합의 판정
│   ├── autogen_debate.py                   AutoGen 적대적 토론 (1v1 + GroupChat)
│   │
│   ├── streaming_detector.py               실시간 스트리밍 비디오 분석
│   ├── rag_case_search.py                  RAG 기반 유사 사례 검색 (ChromaDB)
│   ├── adag_feedback_loop.py               ADAG 피드백 루프 자동화
│   │
│   ├── adag_manager.py                     ADAG 파이프라인 오케스트레이터
│   ├── adag_temporal_manipulator.py        시간적 일관성 조작
│   ├── adag_text_humanizer.py              텍스트 인간화
│   │
│   ├── api_server.py                       FastAPI REST API 서버
│   ├── api_models.py                       API 데이터 모델 (Pydantic)
│   ├── api_tasks.py                        비동기 작업 큐
│   ├── audit_logger.py                     AI 기본법 준수 감사 로그
│   │
│   ├── ui_gradio.py                        Gradio UI (다크 모드, 설정 페이지)
│   ├── ui_utils.py                         UI 유틸리티 (7-모듈 DataFrame)
│   ├── gradio_custom.css                   Gradio 커스텀 스타일
│   └── unified_server.py                   Gradio + FastAPI 통합 서버
│
├── ADAG/                                   ADAG 모듈 (Red Team)
│   ├── adag_biological_signal_injector.py  rPPG + 눈깜빡임 주입
│   └── adag_gan_fingerprint_disruptor.py   GAN fingerprint 교란
│
├── config/                                 설정 파일
│   ├── ollama_models.yaml                  LLM/VLM/분산 서버 설정
│   └── agents_config.yaml                  CrewAI + AutoGen 에이전트 설정
│
├── logs/                                   로그 디렉토리
│   ├── audit/                              감사 로그 (JSONL)
│   └── errors/                             에러 로그
│
├── services/                               마이크로서비스
│   ├── ai-core/                            FastAPI AI Core 서버 (포트 8000)
│   │   ├── src/api/server.py              REST API + WebSocket (53개 엔드포인트)
│   │   ├── src/core/inference_client.py   하이브리드 추론 추상화 (Ollama↔vLLM)
│   │   ├── src/core/model_registry.py     모델명 양방향 매핑 (15개 모델)
│   │   └── tests/test_api.py              API 테스트 (67개)
│   ├── dashboard/                          React 대시보드 (포트 7001)
│   │   └── src/pages/                     15개 페이지 컴포넌트
│   │       ├── LLMSettingsPage.tsx        엔진 스위칭 + 모델 관리
│   │       └── MCSimulationPage.tsx       MC Fusion Simulation 페이지
│   └── gateway/                            NestJS API Gateway (포트 7000)
│
├── PDF-Report/                             PDF 보고서 자동 저장 폴더
├── requirements.txt                        Python 의존성
├── docker-compose.yml                      Docker 설정
├── TruthLens_Users_Guide_Rev2.md           사용자 가이드 (Rev2, 전면 개정)
├── Fusion_Simulation_Rev2.md               MC Fusion Simulation 상세 문서
├── TEST_REPORT.md                          테스트 결과 리포트
├── Implement_Agentic_AI.md                 에이전틱 AI 구현 문서
├── Implement_multi-agent.md                멀티 에이전트 구현 문서
└── README.md                               이 파일
```

---

## 고급 설정

### 추론 엔진 및 모델 설정

파일: `config/ollama_models.yaml`

```yaml
# LLM 모델
llm:
  primary:
    model: "llama3.2:3b"       # Ollama: GGUF / vLLM: auto-resolve to HuggingFace
    context_length: 4096
    temperature: 0.1
  korean:
    model: "qwen2.5:7b"
    context_length: 8192
    temperature: 0.2

# VLM 모델
vlm:
  primary:
    model: "llama3.2-vision:latest"
    context_length: 4096
    temperature: 0.1

# 임베딩
embedding:
  text:
    model: "nomic-embed-text"

# 추론 엔진 설정 (하이브리드)
inference:
  engine: ollama              # "ollama" or "vllm" (대시보드에서 런타임 전환 가능)
  vllm:
    base_url: http://localhost:8000
    api_key: EMPTY
    gpu_memory_utilization: 0.90
    max_model_len: 8192
    tensor_parallel_size: 1
    dtype: auto

# Ollama 서버 설정
ollama:
  host: http://localhost:11434
  timeout: 300
  retry_count: 3

# 모델 프로파일
model_profiles:
  lightweight:
    llm_primary: "llama3.2:3b"
    llm_korean: "qwen2.5:7b"
    vlm: "llama3.2-vision:latest"
  balanced:
    llm_primary: "llama3.2:8b"
    llm_korean: "qwen2.5:14b"
    vlm: "llama3.2-vision:latest"
  high_accuracy:
    llm_primary: "llama3.3:70b"
    llm_korean: "qwen2.5:32b"
    vlm: "llama3.2-vision:latest"
```

### 에이전트 설정

파일: `config/agents_config.yaml`

```yaml
# LangGraph 설정
langgraph:
  enable_checkpoint: false
  human_review: false
  human_review_threshold: 0.4

# CrewAI 설정
crewai:
  enabled: true
  model_name: ollama/llama3.2:3b
  process_mode: sequential    # sequential / hierarchical
  enable_memory: true
  memory_backend: sqlite
  max_iter: 3
  verbose: false

# AutoGen 설정
autogen:
  enabled: true
  model_name: llama3.2:3b
  max_rounds: 3
  debate_mode: 1v1            # 1v1 / groupchat
  debate_threshold_low: 0.35
  debate_threshold_high: 0.65
  always_debate: false
```

---

## Ollama 모델 설치

### 필수 모델

```bash
# VLM 모델 (시각적 분석 - 필수)
ollama pull llama3.2-vision:latest   # 7.8GB

# LLM 모델 (텍스트 생성 + 토론 - 필수)
ollama pull llama3.2:3b              # 2.0GB
```

### 선택 모델

```bash
# 한국어 보고서 생성
ollama pull qwen2.5:7b               # 4.7GB

# 고성능 한국어 LLM
ollama pull qwen2.5:72b-instruct-q4_K_M  # 42GB
```

### 모델 용량 안내

| 모델 | 용도 | 크기 | 필요성 |
|------|------|------|--------|
| `llama3.2-vision:latest` | 시각적 분석 | 7.8GB | 필수 |
| `llama3.2:3b` | XAI 설명 + AutoGen 토론 | 2.0GB | 필수 |
| `qwen2.5:7b` | 한국어 보고서 | 4.7GB | 권장 |
| `qwen2.5:72b` | 고품질 한국어 | 42GB | 선택 |

최소 요구사항: 10GB 디스크 공간 (VLM + LLM)

### 설치 확인

```bash
# 설치된 모델 확인
ollama list

# Ollama 서비스 상태 확인
curl http://localhost:11434/api/tags
```

---

## ADAG 적대적 테스트 프레임워크

ADAG(Anti-Detection Adversarial Generator)는 TruthLens 탐지 시스템의 견고성을 지속적으로 검증하고 강화하기 위한 Red Team-Blue Team 피드백 루프 시스템입니다.

### ADAG 아키텍처

```
┌──────────────────────────────────────────────────────────────┐
│                    ADAG Pipeline Manager                      │
│                  (adag_manager.py)                             │
├──────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Biological   │  │ GAN          │  │ Temporal     │        │
│  │ Signal       │  │ Fingerprint  │  │ Consistency  │        │
│  │ Injector     │  │ Disruptor    │  │ Manipulator  │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                  │                │
│  Target:            Target:            Target:                │
│  rPPG Agent         Visual Forensics   Temporal Agent         │
│                     Agent                                     │
│  ┌──────────────┐                                            │
│  │ Text         │                                            │
│  │ Humanizer    │  Target: Document Agent                    │
│  └──────────────┘                                            │
│                                                               │
├──────────────────────────────────────────────────────────────┤
│              DER/QDI Evaluation Matrix                         │
│  Detection Evasion Rate + Quality Degradation Index           │
└──────────────────┬───────────────────────────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────────────────────────┐
│              ADAGFeedbackLoop (자동 피드백)                     │
│         Red Team ←→ Blue Team 반복 강화                        │
└──────────────────────────────────────────────────────────────┘
```

### ADAG 모듈 상세

| 모듈 | 대상 에이전트 | 기술 | 미디어 타입 |
|------|-------------|------|-----------|
| BiologicalSignalInjector | rPPG Agent | 합성 PPG 신호 + 눈깜빡임 패턴 주입 | 비디오 |
| GANFingerprintDisruptor | Visual Agent | FFT 마스킹 + 카메라 ISP + JPEG 자연화 | 이미지/비디오 |
| TemporalConsistencyManipulator | Temporal Agent | 미세 움직임 + 모션 블러 + 조명 동기화 | 비디오 |
| TextHumanizer | Document Agent | 통계적 노이즈 + 오타 주입 + 스타일 변동 | 텍스트 |

### ADAG 품질 지표

| 지표 | 설명 | 목표값 |
|------|------|--------|
| SSIM | 구조적 유사도 (원본 대비) | > 0.90 |
| PSNR | 피크 신호 대 잡음비 | > 35 dB |
| QDI | Quality Degradation Index | > 0.85 |
| DER | Detection Evasion Rate | 측정용 (높을수록 탐지 취약) |

---

## 성능 지표

### 처리 시간 (평균)

| 미디어 타입 | 길이/크기 | 처리 시간 | 메모리 사용 |
|------------|----------|----------|------------|
| 이미지 (1920x1080) | 2MB | 5-10초 | ~800MB |
| 오디오 (1분) | 5MB | 10-20초 | ~1.2GB |
| 비디오 (1분, 30fps) | 50MB | 30-60초 | ~2.5GB |
| AutoGen 토론 | - | ~19초 | ~500MB |
| API 비동기 응답 | - | < 1초 | - |

### 정확도 — 미검증

> **TruthLens 의 탐지 정확도는 검증되지 않았다.** 과거 이 자리에 있던 표(FaceForensics++ 92.5% · Celeb-DF 88.1% · DFDC 85.7%)는
> 재현 가능한 측정 기록이 없어 2026-11-26 에 삭제했다. 저장소에 남아 있는 유일한 과거 측정은 2026-04-13 의 6건 테스트
> (실질 정확도 16.7%, 구버전)이고, 2026-11-26 스모크 실행은 표본 1건(판정 보류)이다.

정확도는 평가 하네스로만 측정·인용한다 (표본 수·데이터셋 해시·버전·판정 보류율을 함께 표기):

```bash
venv/bin/python scripts/run_eval.py --manifest eval/my_set.csv --out eval/results/my_set.json   # JSON + Markdown
```

상세: `docs/ACCURACY_STATUS.md`

---

## 개발 로드맵

### Phase 1: 기반 구축 (완료)

- [x] LangGraph 워크플로우 구현
- [x] Ollama 통합
- [x] 전처리 파이프라인
- [x] Visual Agent 기본 구현
- [x] Gradio UI

### Phase 2: 핵심 기능 (완료)

- [x] Biological Signal Agent (rPPG + 눈 깜빡임)
- [x] Audio Agent (MFCC + ZCR)
- [x] 멀티모달 융합
- [x] XAI 설명 생성
- [x] 배치 처리

### Phase 3: 고급 기능 (완료)

- [x] 한국어 보고서 생성 (Qwen2.5)
- [x] VLM 기반 시각적 분석 강화 (llama3.2-vision)
- [x] A/V 동기화 검증 (Resemblyzer)
- [x] OCR/문서 분석 (PaddleOCR)
- [x] Cross-modal 이상 탐지 (Whisper)

### Phase 4: 프로덕션 (완료)

- [x] RESTful API 완성 (FastAPI)
- [x] AI 기본법 준수 감사 로그
- [x] 모델 앙상블
- [x] Few-shot learning 지원
- [x] StreamingDetector 실시간 분석

### Phase 5: ADAG Red Team (완료)

- [x] BiologicalSignalInjector
- [x] GANFingerprintDisruptor
- [x] TemporalConsistencyManipulator
- [x] TextHumanizer
- [x] ADAG Pipeline Manager + Gradio UI
- [x] DER/QDI 자동 평가 시스템

### Phase 6: Multi-Agentic AI (완료 - v2.6.0)

- [x] LangGraph 17-노드 StateGraph + Send() 병렬 + MemorySaver + HITL
- [x] CrewAI 6-Agent 전문가 합의 판정
- [x] AutoGen 적대적 토론 (1v1 + GroupChat)
- [x] RAGCaseSearch (ChromaDB 벡터 DB 유사 사례 검색)
- [x] ADAGFeedbackLoop (Red-Blue Team 자동화)
- [x] 시스템 설정 페이지 확장 (에이전트 프레임워크 설정)
- [x] 패키지 상태 모니터링 UI
- [x] 89/89 테스트 100% PASS 달성

### Phase 7: React Dashboard + 실시간 BI (완료 - v2.8.0)

- [x] React/Vite 프로덕션 대시보드 14개 페이지
- [x] WebSocket 실시간 분석 진행 상태 + 폴링 Fallback
- [x] 분석 이력 영구 저장 (디스크 기반, 서버 재시작 복원)
- [x] 실시간 BI 대시보드 (10초 자동 갱신, 실제 데이터 기반)
- [x] 에이전트/LLM/ADAG 설정 관리 UI
- [x] YouTube/동영상 플랫폼 URL 분석 (yt-dlp 통합)
- [x] 45개 REST API + 2 WebSocket 엔드포인트
- [x] 다국어(4개국어) 지원, RBAC 3단계 역할 관리
- [x] [사용자 가이드](TruthLens_Users_Guide_Rev2.md) 작성

### Phase 8: MC Fusion Simulation + 보고서 강화 (완료 - v2.11.0)

- [x] MC Fusion Simulation 페이지 (React) — 4가지 최적화 방법 (Grid Search, Optuna TPE, Differential Evolution, Monte Carlo)
- [x] 방법별 Enable/Disable 토글 선택 (최소 1개 필수)
- [x] Decision Engine 5가지 전략 (CONSENSUS_MEAN, ROBUSTNESS_PRIORITY, RELIABILITY_TOP, META_ENSEMBLE, SINGLE_METHOD)
- [x] 신뢰도 5축 평가 체계 (성능/강건성/재현성/합의도/교차검증, A~F 등급)
- [x] 수렴도 검증 (HIGH ≤3% / MEDIUM ≤8% / LOW >8%)
- [x] 기본값 비교 및 가중치 원클릭 적용
- [x] PDF 보고서 서버 저장 (`~/ai_project/TruthLens/PDF-Report/`)
- [x] 분석 이력 보고서 미리보기 모달
- [x] 분석 이력 CRUD (추가/편집/삭제/전체삭제)
- [x] XAI 보고서 품질 개선, False Positive 보정
- [x] API: `POST /ai/mc-fusion/simulate`, `POST /ai/mc-fusion/apply`
- [x] 13개 MC Fusion 테스트 추가 (총 67/67 PASS)
- [x] i18n 4개국어 (ko/en/ja/zh) MC Fusion 번역 추가
- [x] [사용자 가이드 Rev2](TruthLens_Users_Guide_Rev2.md) 전면 개정

### Phase 9: 하이브리드 추론 엔진 + 대시보드 UX (완료 - v2.13.0)

- [x] `BaseLLMProvider` ABC + `OllamaProvider` / `VLLMProvider` Factory 패턴
- [x] Model Registry: Ollama GGUF ↔ HuggingFace 양방향 매핑 (15개 모델)
- [x] 전체 추론 경로 통합 (CrewAI, AutoGen, LangGraph, RAG, Reporter, XAI)
- [x] `POST /ai/inference/switch` 런타임 엔진 스위칭 API (서버 재시작 불필요)
- [x] 6개 Inference API 엔드포인트 추가 (status, engine, models, config, model-map, switch)
- [x] LLM Settings 페이지 전면 개편: 엔진 선택 카드, URL 독립 설정, 모델명 매핑 테이블
- [x] 반응형 사이드바: 모바일 햄버거 메뉴 + 슬라이드 인 드로어
- [x] 상단 헤더 바: 브레드크럼, 알림/검색
- [x] 접이식 네비게이션 섹션 (Management, Agentic AI) 애니메이션 토글
- [x] 모든 사이드바 메뉴 라벨 i18n 국제화 (4개국어)
- [x] Vite proxy + NestJS gateway proxy for inference 엔드포인트

---

## 변경 이력 (Changelog)

### 2026-10-15 — WDLAB-LLMOps 트레이싱 + Run-truthlens.sh + serve.mjs (워킹트리 변경, 미커밋)

- `server.py` / `src/main.py`: `wdlab_llmops.init()` 부트스트랩 (SDK 미설치 시 경고 후 정상 기동)
- `langgraph_orchestrator.py`, `src/main.py`: `TruthLensDeepfakeDetector.detect()` 에 `@wdlab_track`
- `inference_client.py`: `OllamaProvider.chat()` / `VLLMProvider.chat()` 에 `@wdlab_track`
- 신규 `Run-truthlens.sh`: 포트 자동 선택·LAN IP 감지·38개 엔드포인트 라우팅 검증·`--stop`/`--status`
- 신규 `services/dashboard/serve.mjs`: `dist/` 정적 서빙 + 31규칙 `/api/v1/*` 프록시 + `/ws` 패스스루
- `config/agents_config.yaml`: `fusion_weights` audio 0.73 / biological 0.13 / visual 0.14 로 갱신

---

### v2.13.0 (2026-03-16) - 런타임 엔진 스위칭 + 대시보드 UX 개선

- `POST /ai/inference/switch` API: 서버 재시작 없이 Ollama↔vLLM 즉시 전환
- LLM Settings 페이지: 엔진 선택 카드(Ollama/vLLM), 독립 URL 설정, 모델명 매핑 테이블
- Layout 전면 개편: 반응형 사이드바(모바일 햄버거), 상단 헤더(브레드크럼), 접이식 섹션
- 모든 사이드바 메뉴 라벨 i18n 국제화 (hardcoded English → 4개국어 t() 함수)
- "LLM / Ollama" → "LLM / Inference" 메뉴명 갱신

---

### v2.12.0 (2026-03-16) - 하이브리드 추론 엔진 (Ollama ↔ vLLM)

- `BaseLLMProvider` ABC → `OllamaProvider` / `VLLMProvider` Factory 패턴 구현
- `model_registry.py`: Ollama GGUF ↔ HuggingFace 15개 모델 양방향 매핑
- CrewAI, AutoGen, LangGraph, RAG, Korean Reporter, XAI Explainer 전체 경로 통합
- 6개 Inference API 엔드포인트 추가 (status, engine, models, config, model-map)
- `inference_client.py`: 런타임 환경변수 재조회, 싱글톤 캐시, 동적 전환 지원
- 기존 Ollama 인터페이스 backward-compatible 유지
- 67/67 테스트 PASS 유지

---

### v2.11.0 (2026-03-16) - MC Fusion Simulation + WDLAB License

- MC Fusion Simulation 페이지: 4가지 최적화 방법 Enable/Disable 토글, Decision Engine 5전략
- 신뢰도 5축 평가 (Performance/Robustness/Reproducibility/Consensus/Cross-validation)
- 수렴도 검증 (HIGH/MEDIUM/LOW), 기본값 비교, 가중치 원클릭 적용
- 13개 MC Fusion 테스트 추가 (총 67/67 PASS)
- Vite dev proxy + NestJS gateway proxy for mc-fusion 엔드포인트
- AutoGen Debate 페이지 React key prop 수정
- i18n 4개국어 MC Fusion 번역 추가
- TruthLens Users Guide Rev2 전면 개정
- 라이선스 MIT → WDLAB License 변경 (2026-11-26: WDLAB Commercial Software License 로 다시 변경)

---

### v2.10.0 (2026-03-16) - PDF 보고서 폴더 저장 + History 미리보기

- PDF 보고서 서버 저장: `~/ai_project/TruthLens/PDF-Report/` 자동 저장
- 분석 이력 보고서 미리보기 모달 (눈 아이콘)
- 분석 이력 CRUD 기능 완성 (추가/편집/삭제/전체삭제)

---

### v2.9.0 (2026-03-16) - False Positive 수정 + XAI 보고서 개선

- XAI 보고서 증거 기반 자연어 설명 강화
- YouTube URL 입력 시 썸네일 자동 미리보기
- False Positive 오탐 사례 보정

---

### v2.8.0 (2026-03-06) - React Dashboard + 실시간 BI

- React/Vite 프로덕션 대시보드 14개 페이지 구현
- 분석 이력 시스템: 디스크 영구 저장, 서버 재시작 복원, 중복 방지
- 실시간 BI: 실제 데이터 기반 KPI/차트, 10초 자동 갱신
- Agent Settings: LangGraph Pipeline (12노드) + CrewAI (6에이전트) + Fusion 가중치
- AutoGen Debate: 1v1/GroupChat 토론 설정, 토론 이력 및 Transcript
- LLM/Ollama: 모델 Pull/Delete, 성능 파라미터 (Temperature, Top P, Context Window)
- ADAG Red Team: 4개 공격 모듈 파라미터 설정, 테스트 실행, 결과 대시보드
- YouTube URL 분석: yt-dlp 통합, 동영상 플랫폼 자동 감지
- NaN/Inf 직렬화 오류 수정, URL 다운로드 실패 상태 처리
- 45개 REST API + 2 WebSocket 엔드포인트
- [TruthLens 사용자 가이드](TruthLens_Users_Guide_Rev2.md) 작성

---

### v2.6.0 (2026-02-19) - Multi-Agentic AI 통합

- LangGraph 17-노드 StateGraph: Send() 병렬 디스패치, MemorySaver Checkpoint, HITL
- CrewAI 6-Agent 전문가 합의 판정 시스템 (crewai 1.9.3)
- AutoGen 적대적 토론 (1v1 + GroupChat, pyautogen 0.2.35)
- 신규 모듈: StreamingDetector, RAGCaseSearch, ADAGFeedbackLoop
- mediapipe==0.10.18 핀 고정 + protobuf 4.25.8 호환성 확보
- c2pa-python, paddleocr, resemblyzer, openai-whisper 설치
- 시스템 설정 페이지: 에이전트 프레임워크 상세 설정, 패키지 상태 모니터링
- create_details_dataframe() 7개 모듈 완전 지원
- 89/89 테스트 100% PASS 달성

---

### v2.2.0 (2026-02-08) - ADAG Red Team 통합

- ADAG 프레임워크 구현 (4개 모듈)
- ADAG Pipeline Manager 통합
- DER/QDI 자동 평가 매트릭스
- Gradio UI ADAG Testing 페이지
- Red Team-Blue Team 피드백 루프

---

### v2.0.1 (2026-01-22) - 안정성 개선

- VLM 모델 전환: llava-next:34b → llama3.2-vision:latest (59% 경량화)
- VLM JSON 파싱 성공률 개선 (과거 표기 "99% 달성"은 측정 기록이 없어 미검증)
- Fallback 메커니즘 강화 (VLM → OpenCV)

---

### v2.0.0 (2026-01-15) - Phase 3 & 4 완성

- 한국어 보고서 생성 (Qwen2.5)
- AI 기본법 준수 감사 로그
- RESTful API, A/V 동기화 검증
- 모델 앙상블, Few-shot Learning

---

### v1.0.0 (2025-12-20) - 초기 릴리스

- LangGraph 워크플로우
- 생체신호 분석 (rPPG + 눈 깜빡임)
- 멀티모달 융합, Gradio UI

---

## 트러블슈팅

### 문제 1: MediaPipe protobuf 호환성

**증상:** `Failed to parse` 또는 `protobuf` 관련 에러

**해결방법:**
```bash
# mediapipe==0.10.18은 protobuf<5 필요
pip install "protobuf>=4.25.3,<5"
pip install mediapipe==0.10.18
```

### 문제 2: pyautogen API 호환성

**증상:** `ImportError: cannot import name 'ConversableAgent' from 'autogen'`

**해결방법:**
```bash
# 0.2.x 버전 사용 (ConversableAgent API)
pip install "pyautogen>=0.2.35,<0.3.0"
```

### 문제 3: Ollama 연결 실패

**증상:** "Connection refused" 또는 "Ollama not running"

**해결방법:**
```bash
# Ollama 서비스 시작
ollama serve &

# 모델 확인
ollama list
```

### 문제 4: 항상 동일한 결과 (UNCERTAIN)

**원인:** VLM 모델 미설치

**해결방법:**
```bash
ollama pull llama3.2-vision:latest
# 서버 재시작
```

### 문제 5: PaddleOCR RuntimeError

**증상:** PaddleX 초기화 에러

**해결방법:** PaddleOCR은 선택적 패키지로, 에러 발생 시 OCR 분석이 자동 비활성화됩니다.

---

## 면책 조항 · 사용 한계

**판정 보조 — 단독 증거로 사용할 수 없음.**

1. **정확도 미검증**: 공인 벤치마크로 검증되지 않았으며 오탐·미탐이 발생한다 (`docs/ACCURACY_STATUS.md`).
2. **전문가 확인 필요**: 중요한 결정에는 반드시 자격 있는 전문가의 검토와 다른 증거의 보강이 필요하다.
3. **단독 증거 불가**: 법적·징계·보도 등 절차에서 단독 증거로 사용할 수 없다. 이 고지는 모든 판정 응답(`usage_notice`)과 보고서에 포함된다.
4. **판정 보류**: 근거가 부족하거나 모델이 설치되지 않은 경우 시스템은 점수를 만들지 않고 판정을 보류한다.
5. **윤리적 사용**: 악의적인 목적으로 사용하지 않는다.

---

## 라이선스

**WDLAB Commercial Software License — Copyright © 2026 WDLAB**

본 소프트웨어는 WDLAB 또는 WDLAB 이 권한을 준 공급사와 맺은 서면 계약의 범위 안에서만 설치·사용할 수 있다.
전문은 저장소 루트의 [`LICENSE`](LICENSE), 제3자 구성요소의 라이선스는 [`THIRD_PARTY_LICENSES.md`](THIRD_PARTY_LICENSES.md) 를 본다.
(과거 이 자리에 있던 "WDLAB License"(비상업 연구·교육용 무상 허용 조항 포함)는 2026-11-26 에 위 라이선스로 대체되었다.)

---

## 감사의 말

이 프로젝트는 다음 오픈소스 프로젝트들의 덕분에 가능했습니다:

- **LangChain & LangGraph** - 워크플로우 오케스트레이션
- **CrewAI** - 멀티에이전트 협업
- **AutoGen (PyAutoGen)** - 적대적 토론 프레임워크
- **Ollama** - 로컬 LLM/VLM 추론 (개발 환경)
- **vLLM** - 고성능 CUDA 추론 엔진 (프로덕션 환경)
- **MediaPipe** - 얼굴 랜드마크 검출
- **OpenCV** - 컴퓨터 비전
- **Gradio** - 웹 UI 프레임워크
- **FastAPI** - REST API 프레임워크

연구 논문:
- "FakeCatcher: Detection of Synthetic Portrait Videos using Biological Signals" (2019)
- "In Ictu Oculi: Exposing AI Generated Fake Face Videos by Detecting Eye Blinking" (2018)
- "FaceForensics++: Learning to Detect Manipulated Facial Images" (ICCV 2019)

---

## 연락처 & 지원

- 이슈 트래커: [GitHub Issues](https://github.com/wdlab1958/TruthLens/issues)
- 토론: [GitHub Discussions](https://github.com/wdlab1958/TruthLens/discussions)

---

<div align="center">

Made with care by TruthLens Team | WDLAB@2023-2026 WDLAB@2023-2026 Working Group

**WDLAB Commercial Software License — Copyright © 2026 WDLAB** · 2026-11-26

[맨 위로](#truthlens-deepfake-detection-system)

</div>
