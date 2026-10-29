# TruthLens ADR(Architecture Decision Record) 목록 — 중요도 순

| 항목 | 내용 |
|---|---|
| 작성일 | 2026-10-29 |
| 대상 | 2026-10-29 현재 **구현되어 있는** 결정만 수록 (계획·미구현 Phase 3~7 제외) |
| 순위 기준 | ① 판정의 신뢰성·법적 효력에 미치는 영향 ② 보안 경계 ③ 시스템 구조 전체에 대한 파급 ④ 교체 비용. 상위일수록 뒤집을 때 비용이 크고 영향이 넓다 |
| 상태 표기 | **Accepted** = 구현·테스트 완료 / **Accepted(부분)** = 구현됐으나 한계 명시 / **Superseded** = 대체됨 |
| 근거 | 각 항목의 "근거" 열은 코드·문서 경로. 테스트 수치는 `docs/TEST_REPORT_20261029.md` |

---

## Tier 1 — 판정 신뢰성·보안 경계 (뒤집으면 제품의 신뢰 자체가 무너지는 결정)

### ADR-001 Fail-closed 원칙: 검증 불가 입력은 판정을 생성하지 않는다
- **상태** Accepted (2026-10-29)
- **결정** 매직바이트·확장자·디코딩 사전검사·최소 해상도/길이를 통과하지 못한 입력은 422 + `verdict: null` 로 거부하고, 파일을 삭제하며, 이력·감사기록에 남기지 않는다. 모듈이 산출 불가하면 상수 대신 `INSUFFICIENT` 를 반환한다.
- **이유** 점검에서 `empty.jpg`, `evil.exe` 가 UNCERTAIN 0.6 판정을 받았다(C-03). 근거 없는 판정은 법적 증거·감사에서 오히려 독이 된다.
- **근거** `services/ai-core/src/core/media_validator.py`, `module_result.py`, `tests/test_media_validator.py`, E2E C-03
- **결과** 무효 입력 판정 생성 0건. 대신 정상 미디어라도 임계 미만(64px, 0.5s)은 거부되므로 임계값은 환경변수(`TRUTHLENS_MIN_*`)로 조정한다.

### ADR-002 모든 HTTP 경로에 JWT/RBAC 를 미들웨어로 강제하고, 미명시 경로는 fail-closed
- **상태** Accepted (2026-10-29)
- **결정** FastAPI 전역 미들웨어가 화이트리스트(`/health*`, `/auth/*`, `/docs`) 외 전 경로에 HS256 JWT 또는 API 키를 요구한다. 역할 서열 VIEWER<ANALYST<ADMIN, 권한은 토큰 클레임이 아닌 **저장소의 현재 role** 로 평가한다. 규칙에 없는 GET 은 VIEWER, 없는 쓰기는 ADMIN 이 기본값이다. 자가 가입은 ADMIN 을 얻을 수 없다.
- **이유** 점검 당시 `Bearer abc` 로 사용자 19명이 노출됐다(C-01). 엔드포인트가 130개를 넘어 경로별 `Depends` 누락이 재발할 수밖에 없어 미들웨어 + 매트릭스 테스트로 구조적으로 막았다.
- **근거** `src/core/auth.py`, `src/api/server.py (_auth_rbac_middleware)`, `tests/security/test_authz_matrix.py`(514 cases), `docs/SECURITY_AUTHZ_MATRIX.md`
- **결과** WebSocket 은 HTTP 미들웨어 밖이라 미인증(한계). 게이트웨이와 ai-core 가 서로 다른 JWT 비밀키를 쓴다(ADR-013 참조).

### ADR-003 판정 의미 재정의: VerdictV2 5단계 + `p_fake` / `uncertainty` 분리
- **상태** Accepted (2026-10-29), 레거시 `verdict` 3단계는 병기(Superseded 예정)
- **결정** `verdict_v2 ∈ {AUTHENTIC, LIKELY_AUTHENTIC, INCONCLUSIVE, LIKELY_MANIPULATED, MANIPULATED}`, `p_fake` 는 [0.01, 0.99] 클리핑, `uncertainty = 0.6(1−coverage) + 0.4·min(1, 2σ)`, `confidence = 1 − uncertainty` 로 p_fake 와 독립. `confidence < 0.7`, INSUFFICIENT, LLM 충돌 시 `human_review_required`.
- **이유** "final 0.40 → UNCERTAIN 인데 confidence 0.99", "FAKE 에 confidence 1.0" 같은 모순(H-03)은 분석가와 법정에서 설명 불가능하다.
- **근거** `src/core/module_result.py`, `versioning.py (VERDICT_THRESHOLDS)`, `docs/VERDICT_SEMANTICS.md`, 대시보드 `ResultsPage.tsx`
- **결과** 임계값(0.85/0.62/0.38/0.15)은 Phase 2 기준선 확보 전까지 잠정값이며 `config_hash` 에 포함돼 변경 시 캐시가 무효화된다.

### ADR-004 결정론적 감사 가능성: 동일 입력은 동일 결과
- **상태** Accepted(부분) (2026-10-29)
- **결정** LLM/VLM temperature 0 + seed 고정, 프레임 선택은 무작위성 없는 균등 그리드 ∪ 장면전환, LangGraph thread_id 도 입력 해시 기반. 결과는 `sha256(media | pipeline_version | model_versions | config_hash)` 키로 캐시하여 재분석 시 비트 단위 동일 결과를 반환한다(`force_reanalyze` 로 우회).
- **이유** 같은 영상이 REAL 0.57 ~ FAKE 1.0 으로 흔들리면(H-01) 어떤 판정도 재현·방어할 수 없다.
- **근거** `src/core/result_cache.py`, `versioning.py`, `inference_client.py`, `langgraph_orchestrator.py (select_analysis_frames)`, `truthlens-eval determinism`
- **결과** 캐시 경로 20회 분산 0. 캐시 우회 원시 파이프라인은 분산 8.4e-8(Ollama GPU 추론 한계) — "비트 동일" 은 캐시가 보장하고 "실질 동일" 은 seed 가 보장한다고 문서화했다.

### ADR-005 LLM 은 판정하지 않는다: 수치 경로 결정, LLM 은 의견·설명 전용
- **상태** Accepted (2026-10-29)
- **결정** 기본값 `TRUTHLENS_LLM_DECIDES=0`. CrewAI/AutoGen 토론은 호출하지 않거나(`TRUTHLENS_LLM_OPINION=1` 이면) `llm_opinion` 으로만 기록하고, 수치 판정과 충돌하면 HITL 큐로 보낸다. VLM 출력은 Ollama `format` JSON Schema 로 강제하고 파싱 실패는 FAILED 처리, 자유서술 정규식 점수 추정은 폐지.
- **이유** LLM 자유서술에서 정규식으로 점수를 뽑는 구조(H-02)는 비결정적이고 근거 추적이 불가능하다. 2026년 MLLM 연구 흐름도 "탐지기 근거에 grounding 된 설명" 쪽이다.
- **근거** `langgraph_orchestrator.py (verdict_node)`, `detectors/visual/vlm_schema.py`, `vlm_analyzer.py (STRICT_STRUCTURED_OUTPUT)`
- **결과** 설명 품질은 LLM 에 의존하되 판정은 의존하지 않는다. 레거시 동작은 플래그로만 남겨 감사 목적 비교가 가능하다.

### ADR-006 ModuleResult 표준 스키마와 동적 가중치 재정규화
- **상태** Accepted (2026-10-29)
- **결정** 모든 탐지 노드는 `{module, version, status OK/INSUFFICIENT/FAILED/SKIPPED/NOT_IMPLEMENTED, p_fake, uncertainty, evidence[], latency_ms, input_hash}` 로 정규화된 뒤 융합된다. OK 모듈 가중치만으로 합 1 이 되도록 재정규화하고, coverage < 0.40 이면 INSUFFICIENT_EVIDENCE → INCONCLUSIVE. 근거(evidence)는 OK 모듈에서만 생성한다.
- **이유** 결측 모달리티를 상수(cross_modal 0.6, biological 0.35)로 채우면 판정이 입력이 아닌 상수에 끌려간다(H-04, H-06).
- **근거** `src/core/module_result.py`, `tests/test_module_result.py`, 감사기록 `module_results`
- **결과** 오디오 없는 이미지는 coverage 가 낮아 INCONCLUSIVE 가 늘어난다. 이는 의도된 보류(abstain)다.

### ADR-007 감사 로그는 SHA-256 해시체인이며 재현 컨텍스트 전체를 포함한다
- **상태** Accepted (초기 구현 Rev2.0, 2026-10-29 확장)
- **결정** `AuditRecord` 는 `previous_hash`/`record_hash` 로 체인을 이루고, 입력 해시·`pipeline_version`·`config_hash`·`verdict_v2`·`p_fake`·`uncertainty`·`module_results` 전체·`cache_hit` 를 포함한다. 한국 AI기본법 제15조 표시 의무 필드를 모든 기록에 둔다.
- **이유** 사후 변조 탐지와 "그 판정이 어떤 코드·모델·설정에서 나왔는가" 의 완전한 재현이 법적 증거 요건이다.
- **근거** `src/core/audit_logger.py`, `docs/compliance/*`
- **결과** 기록 크기가 커졌다(ModuleResult 전체). 외부 앵커링(타임스탬프 서버)은 Phase 5 과제.

### ADR-008 센티넬 값 금지와 생체신호 최소 관측 조건
- **상태** Accepted (2026-10-29)
- **결정** rPPG SNR 산출 불가(≤ −50 dB) → INSUFFICIENT, 깜빡임은 최소 관측 30초·이벤트 5회·얼굴 검출률 50% 미만이면 INSUFFICIENT. av_sync 는 `is_suspicious = p > 0.6` 단일 규칙에서 summary/severity 가 파생되며 `delay_ms` 부호 규약(+ = 오디오 선행)을 응답에 명시한다.
- **이유** `SNR −100 dB`(log 0) 가 [HIGH] 근거로, 깜빡임 2회가 13.98/min 으로 둔갑했다(H-04, H-05).
- **근거** `detectors/biological/biological_signal_detector.py`, `detectors/audio/av_sync_analyzer.py`
- **결과** 짧은 클립은 생체 모듈이 거의 항상 INSUFFICIENT 가 된다. 가중치 0.30 재설정(H-08)은 기준선 측정 후로 유보.

---

## Tier 2 — 시스템 구조 (전체 코드베이스의 형태를 결정)

### ADR-009 모노레포 + 3 서비스 분리(ai-core / gateway / dashboard) + 공유 패키지
- **상태** Accepted (Rev2.0 Phase 1)
- **결정** `services/ai-core`(Python 3.12 FastAPI, 탐지 로직), `services/gateway`(NestJS, 인증·RBAC·레이트리밋·프록시), `services/dashboard`(React 18 + Vite + TS + Tailwind + Zustand), `packages/truthlens-sdk`(Python)·`packages/js-sdk` 를 하나의 저장소에 둔다.
- **이유** 탐지 코어(Python ML 생태계)와 플랫폼 계층(Node 생태계)의 언어 분리, 단일 PR 로 API 계약 변경을 추적.
- **근거** 디렉터리 구조, `infra/docker-compose.yml`
- **결과** ai-core 가 인증을 직접 갖게 되면서(ADR-002) 게이트웨이의 역할과 중복이 생겼다(ADR-013).

### ADR-010 탐지 파이프라인은 LangGraph 상태 그래프로 오케스트레이션
- **상태** Accepted (Rev2.0 Phase 3)
- **결정** `preprocess → parallel_analysis(visual/audio/biological/av_sync/few_shot/ocr) → fusion → verdict → xai` 를 LangGraph `StateGraph` 로 구성하고, `DetectionState` 가 모든 중간 산출을 들고 간다. Graph-of-Thought·Adaptive Router·A2A 는 보조 경로.
- **이유** 노드 단위 재시도·체크포인트·병렬 실행과 상태 추적을 프레임워크에 위임. thread_id 를 입력 해시로 묶어 결정론(ADR-004)과 결합.
- **근거** `src/agents/langgraph_orchestrator.py`, `graph_of_thought.py`, `docs/TECHNICAL_ARCHITECTURE.md §4`
- **결과** 노드 추가는 쉽지만 `langgraph_orchestrator.py` 가 2,000줄 이상으로 비대하다.

### ADR-011 로컬 추론 우선: Ollama 를 LLM/VLM/임베딩의 기본 엔진으로
- **상태** Accepted (초기), 2026-10-29 모델 재배정
- **결정** 추론은 `localhost:11434` Ollama 를 통하며 `InferenceClient` 추상화 뒤에 둔다. 슬롯(primary/high_precision/fast/korean)별 모델을 `config/ollama_models.yaml` 로 관리. VLM 슬롯은 반드시 vision capability 가 있는 모델(현재 `gemma3:4b`)이며 기동 시 `/api/show` 로 검증한다.
- **이유** 분석 대상 미디어(개인정보·수사자료)를 외부 API 로 보내지 않는다. 점검에서 텍스트 전용 모델이 VLM 슬롯에 배정돼 있던 사고(C-05)를 구조적으로 막기 위해 capability 검증을 넣었다.
- **근거** `src/core/ollama_client.py`, `inference_client.py`, `config/ollama_models.yaml`, `/health/modules.vlm`
- **결과** GPU 메모리에 따라 모델 선택이 제약된다. 모델명·버전은 `model_versions` 로 캐시 키에 들어간다.

### ADR-012 가중 융합(late fusion)과 가중치의 버전 관리
- **상태** Accepted (초기), 2026-10-29 재정규화 결합
- **결정** 모달리티별 점수를 고정 기본 가중치(visual 0.25 · audio 0.15 · biological 0.30 · av_sync 0.15 · few_shot 0.10 · ocr 0.05)로 융합하되, 가중치는 `versioning.FUSION_BASE_WEIGHTS` 한 곳에 두고 `config_hash` 에 포함한다. MC Fusion 시뮬레이터(`/ai/mc-fusion/*`)는 가중치 실험용이다.
- **이유** 학습형 융합은 라벨 데이터셋(Phase 2)이 있어야 하므로, 그 전까지는 투명한 선형 융합이 설명·감사에 유리하다.
- **근거** `src/core/versioning.py`, `module_result.fuse`, `server.py mc_fusion_*`
- **결과** 가중치가 근거 없이 정해져 있다는 점(H-08)은 기준선 측정 후 재설정한다.

### ADR-013 게이트웨이는 외부 경계, ai-core 는 자체 인증 — 이중 인증 계층
- **상태** Accepted(부분)
- **결정** NestJS 게이트웨이(Passport JWT + API 키 전략, Throttler, TypeORM/PostgreSQL)가 `/api/v1/*` 외부 경계를 맡고, ai-core 도 ADR-002 로 자체 인증을 갖는다. 게이트웨이는 `/auth/*` 같은 공개 경로만 투명 프록시하며, 보호 경로는 ai-core 토큰을 그대로 전달해야 한다.
- **이유** 게이트웨이가 내려가 있거나 우회(직접 8002 호출)될 때도 ai-core 가 스스로 닫혀 있어야 한다는 심층 방어.
- **근거** `services/gateway/src/auth/*`, `proxy.module.ts`, `src/core/auth.py`
- **결과** 두 계층의 JWT 비밀키·발급자가 다르다. 단일 발급자로 통합하거나 게이트웨이가 ai-core 토큰을 교환 발급하는 결정이 아직 없다(열린 과제).

### ADR-014 40개 모듈 레지스트리와 "판정 경로 연결 여부"(wired) 의 명시
- **상태** Accepted (2026-10-29)
- **결정** 40개 탐지 모듈을 `module_registry.MODULES` 에 ID·파일·그래프 노드·`wired` 플래그로 등록하고, 기동 시 전부 import self-test 한다(`TRUTHLENS_STRICT_MODULES=1` 이면 실패 시 기동 거부). `/health/modules` 가 로드 상태와 `implemented_in_verdict_path`(현재 13) 를 공개한다.
- **이유** 문서상 40개 모듈이 "있다" 와 판정에 "쓰인다" 는 다르다. few_shot 이 수개월간 import 실패 상태로 SKIPPED 되던 것(C-04)이 바로 이 구분이 없어서였다.
- **근거** `src/core/module_registry.py`, `GET /health/modules`
- **결과** 나머지 27개 모듈은 코드만 존재(NOT_IMPLEMENTED/showcase)임이 명시된다.

### ADR-015 합성 수치 패널의 격리: DEMO 플래그·배지·feature flag
- **상태** Accepted (2026-10-29)
- **결정** 실제 추론과 연결되지 않은 14개 `/ai/detection/*` 패널(+상세 4개)은 `@demo_panel` 데코레이터로 `demo:true, implemented:false, data_source:"DEMO_SYNTHETIC"` 를 응답에 주입하고 대시보드가 DEMO 배지를 띄운다. `TRUTHLENS_DEMO_PANELS=off` 면 501.
- **이유** 해시 기반 합성값이 실측처럼 표시되면(C-02) 분석가가 근거로 오인한다. 삭제 대신 격리한 것은 UI 쇼케이스 가치를 유지하면서 오인을 막기 위함.
- **근거** `src/core/module_registry.py (demo_panel)`, `dashboard/src/components/DemoBadge.tsx`
- **결과** 실데이터 교체(Phase 4-4)까지 임시 조치. `off` 모드가 운영 기본값이 되어야 한다.

### ADR-016 비동기 작업은 Celery + Redis, 동기 업로드 경로 병존
- **상태** Accepted (Rev2.0 Phase 2)
- **결정** 장시간 분석은 Celery 워커(큐)와 Celery Beat(ADAG 자동 루프)로, 진행률은 WebSocket `/ws/task/*` 로 전달. `/detect/upload` 동기 경로는 유지.
- **이유** VLM 포함 분석은 수십 초~분 단위라 HTTP 요청 수명 안에 끝낼 수 없다.
- **근거** `src/core/celery_app.py`, `redis_client.py`, `infra/docker-compose.yml (celery-worker, celery-beat, flower)`
- **결과** 동기 경로와 비동기 경로의 응답 모델(`DetectionResponse`)을 같은 V2 필드로 맞춰야 했다.

### ADR-017 영속 계층: PostgreSQL(SQLAlchemy 8 모델) + Redis + MinIO, dev 는 JSON 파일
- **상태** Accepted(부분)
- **결정** 운영 스키마는 `core/database.py` 의 Organization/User/AnalysisJob/AnalysisResult/AuditLog/ModelPerformance 등 SQLAlchemy 모델 + `infra/db` 마이그레이션. 객체 저장은 MinIO. 개발 모드는 `logs/admin_db.json`, `logs/analysis_history.json`, `logs/result_cache/` 파일.
- **이유** 단일 호스트 개발 편의와 운영 요구를 분리.
- **근거** `src/core/database.py`, `minio_client.py`, `infra/db`, `docker-compose.yml`
- **결과** 사용자 저장소·결과 캐시가 아직 파일 기반이라 다중 인스턴스에서 공유되지 않는다(운영 전환 과제).

---

## Tier 3 — 운영·배포·플랫폼 (교체 가능하나 일관성이 중요한 결정)

### ADR-018 Docker Compose 12 서비스 + Nginx 단일 진입점
- **상태** Accepted (Rev2.0 Phase 1/5)
- **결정** `infra/docker-compose.yml`(ai-core, gradio, gateway, dashboard, celery-worker, celery-beat, postgres, redis, minio, ollama, nginx, flower) 와 `docker-compose.prod.yml`. Nginx 가 `/` → dashboard, `/api/` → gateway, `/ai/` → ai-core 로 라우팅. Prometheus/Grafana·Helm 차트 동봉.
- **근거** `infra/nginx/*.conf`, `infra/helm`, `infra/prometheus`, `infra/grafana`
- **결과** 라우팅 prefix 가 Nginx·Vite 프록시·게이트웨이 세 곳에 중복된다(ADR-024).

### ADR-019 Dev 서버는 localhost 바인딩, 외부 서빙은 프로덕션 빌드만
- **상태** Accepted (2026-10-29)
- **결정** Vite dev 서버 host 기본 `127.0.0.1`(`VITE_HOST` 로만 변경), 외부 노출은 `npx vite build` 산출물을 `serve.mjs`/Nginx 로 서빙. 응답 DTO 에서 서버 절대경로(`media_path`) 제거.
- **이유** dev 서버가 LAN 에 열려 `/src/*.tsx` 와 홈 디렉터리 경로가 노출됐다(M-01, M-02).
- **근거** `services/dashboard/vite.config.ts`, `Run-truthlens.sh`, `serve.mjs`, `server.py (_history_dto)`

### ADR-020 평가 하네스 `truthlens-eval` 과 회귀 게이트를 코드베이스 안에 둔다
- **상태** Accepted (2026-10-29, 데이터셋 미확보)
- **결정** AUC·EER·TPR@FPR(1%/0.1%)·ECE·p95·INCONCLUSIVE 비율·coverage 를 계산하는 러너와 `gate`(기준선 대비 하락 시 exit 1), `determinism` KPI 를 `services/ai-core/src/evalharness` + CLI 로 제공. MLflow 는 선택 의존.
- **이유** 성능 수치 하드코딩(M-07) 을 없애려면 측정 경로가 먼저 있어야 한다.
- **근거** `src/evalharness/*`, `truthlens-eval`, `tests/test_eval_harness.py`
- **결과** 패키지명을 `eval` 이 아닌 `evalharness` 로 한 것은 내장 함수 섀도잉 회피.

### ADR-021 성능 수치는 측정값만 표시한다 (`metrics_source`)
- **상태** Accepted (2026-10-29)
- **결정** 모델 카드·실시간 모델 목록의 `accuracy`/`latency_ms` 는 평가 하네스 측정값이 없으면 `null` + `metrics_source: "unmeasured"`.
- **이유** `accuracy 0.94` 같은 근거 없는 숫자(M-07) 는 규제 대응 시 허위 표시가 된다.
- **근거** `server.py (_REALTIME_MODELS)`, E2E M-07

### ADR-022 테스트 데이터는 운영 이력과 분리·태깅한다
- **상태** Accepted (2026-10-29)
- **결정** 파일명 패턴(`test_*`, `empty.*`, `evil.*` 등)으로 `is_test` 를 **기록 시점에** 부여하고, 이력 API 는 기본 숨김(`include_test=1` 로 조회). 소급 태깅·분리 스크립트 `scripts/tag_test_history.py`.
- **근거** `server.py (_is_test_media_name, _record_history)`, `scripts/tag_test_history.py`
- **결과** **2026-10-29 FIX-04:** 조직 레코드에도 적용 — `_is_test_org()` 패턴(`Test Org`, `Unit test`, `Integration test`, `pytest`)으로 생성 시 `is_test` 태깅, 기동 시 미태깅 레코드 소급 태깅(22건 숨김, 삭제 없음), `GET /organizations` 기본 제외·`?include_test=true` 로 포함, 관리 화면 "테스트 데이터 표시" 토글. 유닛 테스트는 `TRUTHLENS_ADMIN_DB_PATH` 로 임시 복사본을 쓰므로 dev 저장소에 쓰지 않는다. E2E 는 생성한 조직을 마지막에 삭제한다.

### ADR-023 비밀번호는 PBKDF2-HMAC-SHA256, 평문 계정은 로그인 시 자동 이전
- **상태** Accepted (2026-10-29)
- **결정** 신규 비밀번호는 PBKDF2 260k 반복으로 저장. 기존 평문 계정은 최초 로그인 성공 시 해시로 교체(강제 리셋 없음). JWT 비밀키는 `TRUTHLENS_JWT_SECRET` 또는 `logs/.jwt_secret`(0600) 자동 생성.
- **이유** 운영 중 계정을 깨지 않고 이전. passlib 미설치 환경이라 표준 라이브러리만 사용.
- **근거** `src/core/auth.py`

### ADR-024 라우팅 prefix: 백엔드는 `/ai/*` 단일, 구 경로는 프록시 rewrite 로만 유지
- **상태** Accepted(부분)
- **결정** ai-core 의 정식 경로는 `/ai/*`(예: `/ai/detect/history`). 대시보드 `/api/v1/*` 는 Vite 프록시·Nginx·게이트웨이가 rewrite 한다.
- **이유** 이중 라우팅(M-05)을 백엔드에서 제거하되 프론트 호환을 깨지 않기 위해.
- **결과** deprecation 헤더·구 경로 제거 일정은 미정.

### ADR-025 i18n 4개 언어(ko/en/ja/zh)를 프론트(i18next)와 백엔드(`core/i18n`) 양쪽에 둔다
- **상태** Accepted (Rev2.0 Phase 5)
- **근거** `dashboard/src/i18n/locales/*.json`, `src/core/i18n`, `tests/test_i18n.py`
- **결과** 신규 필드(verdict_v2 등) 추가 시 4개 로케일을 동시에 갱신해야 한다.

### ADR-026 한국 AI기본법 제15조·컴플라이언스 문서를 코드와 함께 버전 관리
- **상태** Accepted (Rev2.0 Phase 5)
- **결정** 모든 감사 기록에 표시 의무 필드, `/compliance/report` 엔드포인트, `docs/compliance/{model_card, ai_risk_assessment, data_processing_record, incident_response_plan}.md`.
- **근거** `src/core/audit_logger.py`, `docs/compliance/*`
- **결과** EU AI Act 제50조 매핑·C2PA 검증은 Phase 5 미구현.

### ADR-027 SDK 를 Python·JS 두 벌로 제공하고 Postman 컬렉션을 동봉
- **상태** Accepted (Rev2.0 Phase 4)
- **근거** `packages/truthlens-sdk`, `packages/js-sdk`, `docs/postman`
- **결과** ADR-002 이후 SDK 는 토큰 주입이 필수가 됐다(SDK 측 갱신 필요 여부 확인 과제).

---

## Tier 4 — 탐지 알고리즘·에이전트 보조 결정 (국소적, 교체 비용 낮음)

### ADR-028 프레임 샘플링: 균등 그리드 ∪ 장면전환, 최소 32 프레임, VLM 은 5 프레임
- **상태** Accepted (2026-10-29)
- **결정** 32×32 썸네일 차분으로 장면전환 상위 프레임을 뽑고 균등 그리드와 합집합(`TRUTHLENS_MIN_SAMPLED_FRAMES=32`). VLM 호출 비용 때문에 그중 5 프레임(`TRUTHLENS_VLM_FRAMES`)만 VLM 에 보내고 OpenCV 지표는 전체 그리드에서 계산.
- **이유** 95초 처리에 1~2 프레임(H-07)은 통계적으로 무의미. 얼굴 트랙 단위 집계는 미구현.
- **근거** `langgraph_orchestrator.py (select_analysis_frames)`

### ADR-029 생체신호 탐지는 MediaPipe 랜드마크 + rPPG(CHROM/POS) + EAR 깜빡임 통계
- **상태** Accepted (Rev2.0 Phase 3), ADR-008 로 제약
- **근거** `detectors/biological/*`, `core/mediapipe_compat.py`, `docs/TECHNICAL_ARCHITECTURE.md §3.1`
- **결과** 고품질 딥페이크가 driving 영상의 심박을 계승한다는 2026년 연구로 가중치 재검토 대상.

### ADR-030 A/V 동기 분석은 립싱크 상관 + 지연 추정, 부호 규약 고정
- **상태** Accepted, ADR-008 로 규약 명시
- **근거** `detectors/audio/av_sync_analyzer.py`

### ADR-031 다중 에이전트 프레임워크 공존(CrewAI·AutoGen·DSPy·A2A·RAG)은 보조 경로로 격하
- **상태** Accepted(부분) (2026-10-29)
- **결정** `agents/` 의 CrewAI 판정·AutoGen 토론·DSPy 최적화·Threat Knowledge RAG·A2A 는 유지하되 판정 경로에서 분리(ADR-005). 엔드포인트는 ADMIN/ANALYST 권한 하에 노출.
- **이유** 각 프레임워크가 판정에 개입하면 결정론과 근거 추적이 깨진다.
- **근거** `src/agents/crewai_verdict.py`, `autogen_debate.py`, `dspy_optimizer.py`, `threat_knowledge_rag.py`

### ADR-032 ADAG(적대적 생성) 레드팀을 Celery Beat 자동 루프로 운용
- **상태** Accepted (Rev2.0 Phase 4)
- **결정** 생체신호 주입·GAN 지문 교란·시간축 조작·텍스트 휴먼화 생성기를 `adag_manager` 가 주기 실행하고 결과를 `services/logs/adag_results.json` 에 축적.
- **근거** `src/agents/adag_*`, `adag_harness/`
- **결과** CI 게이트 편입(Phase 7-4)은 미구현. **2026-10-29 FIX-01/02/03 (ADR-037 로 분리):** 결과 API 스키마 변경 — run `status ∈ {done, partial, failed, error, timeout}`, 실패 실행은 `adversarial_detection=null` + `evaluation={evaluable:false, reason}`(회피율 필드 없음), `summary` 에 `evaluable_tests`·`failed_tests`·`partial_tests`·`mean_der_pct`·`per_agent` 추가, `evasion_rate_pct = evasion_count / evaluable_tests` (분모 0 → `null`), `most_vulnerable` 없으면 `null`. 과거 저장분은 조회 시 재정규화(원본 불변). 단일 실행 조회 `GET /ai/adag/results/{run_id}` 신설. 대시보드는 `results`/`summary.evasion_rate_pct` 를 읽고 숫자 계산을 하지 않는다.

### ADR-033 모델 레지스트리는 Ollama 태그 ↔ HF 모델 ID 매핑 테이블로 관리, 존재하지 않는 매핑 금지
- **상태** Accepted, 2026-10-29 정정(`llama3.2:8b` 제거, M-04; FIX-05 T-GD 플레이스홀더 제거)
- **근거** `src/core/model_registry.py`, `tgd_model_registry.py`
- **결과** **2026-10-29 FIX-05:** T-GD 레지스트리가 "500개" 를 맞추기 위해 생성하던 `Diffusion-Model-NNN` 류 가짜 항목 338개를 로드 시 제외하고(`placeholders_excluded`), 패딩 루프를 삭제했다. `/ai/tgd/registry` 는 `source_breakdown {curated, crawled_huggingface}` 를 반환하며 화면은 이 값만 표시한다(ADR-021). 현재 큐레이션 162 + HF 크롤링 288 = 450.

### ADR-034 Provenance 모듈(C2PA 분석·SynthID 검출)은 "부재 ≠ 위조" 원칙으로만 보고
- **상태** Accepted(부분)
- **결정** C2PA 매니페스트 파싱과 SynthID 워터마크 검사는 판정 경로에 연결된 13개 모듈에 포함되나, 매니페스트 부재는 조작 근거로 쓰지 않는다. 서명 체인 검증(c2pa-rs)·Google API 연동은 미구현.
- **근거** `detectors/c2pa_analyzer.py`, SynthID 검출기, `module_registry` wired 목록

### ADR-035 관측성: Loguru 구조화 로깅 + Prometheus `/metrics` + 선택적 WDLAB-LLMOps 트레이싱
- **상태** Accepted
- **결정** 전 모듈 Loguru, `/metrics` 는 무인증 공개(화이트리스트), LLMOps 훅은 모듈 부재 시 경고 후 비활성(소프트 의존).
- **근거** `src/core/metrics.py`, `server.py` 상단 `wdlab_llmops` import 가드

### ADR-036 대시보드 상태는 Zustand, 차트는 Recharts, 라우팅은 React Router 6 + 커스텀 404/ErrorBoundary
- **상태** Accepted (Rev2.0 Phase 4, 2026-10-29 M-10 보완)
- **근거** `dashboard/package.json`, `src/App.tsx`, `src/components/ErrorPages.tsx`
- **결과** JWT 를 `localStorage`(`truthlens-auth`) 에 보관하는 결정(M-09)은 HttpOnly 쿠키로 대체 예정이라 **Superseded 후보**.

### ADR-037 ADAG 레드팀 결과의 fail-closed 평가 규약
- **상태** Accepted (2026-10-29, FIX-01/02/03)
- **결정** 공격 산출물(`adversarial_path`)이 없는 실행은 SUT 를 호출하지 않고 `status=failed`, `evaluation.evaluable=false` 로만 기록한다. 회피율·회피 성공 필드는 `evaluable=true` 인 실행에만 존재한다. 요약 회피율은 "회피 성공 / 평가 가능 실행" 이며 분모가 0 이면 `null` 이다(0·NaN 금지). 실행 전에 에이전트 `media_types` 와 입력 미디어 타입을 대조해 불일치면 `unsupported_media_type` 으로 실패 처리한다(API 는 415, 텍스트 전용 에이전트에 텍스트가 없으면 400). 에이전트 래퍼는 하위 모듈의 실제 반환 타입(str / list / ndarray)을 쓰고 품질 지표는 실측값만 기록한다. 응답·저장 파일의 NaN/Inf 는 `null` 로 정규화한다.
- **이유** 점검에서 실패 실행 10건이 회피율 통계에 들어가 19.61 % 라는 산식 불일치 수치가 표시됐고(ADR-001 위반), 4개 에이전트가 입력 타입 불일치로 전부 예외였다.
- **근거** `src/agents/adag_harness/{harness_runner,evaluator,base_agent,agents}.py`, `tests/test_adag_harness.py`, `dashboard/src/pages/ADAGRedTeamPage.tsx`(응답 타입 정의)
- **결과** 텍스트 에이전트(TextHumanizer)는 공격은 성공해도 SUT(`/detect`)가 텍스트 파일을 받지 않아 `evaluable=false (SUT detection error)` 로 남는다. 텍스트 탐지 경로 연결은 열린 과제.

---

## 부록 A. 열린 결정 (ADR 미작성, 구현 전)

| 주제 | 관련 ADR | 비고 |
|---|---|---|
| 게이트웨이 ↔ ai-core 단일 토큰 발급자 | 002, 013 | 비밀키·issuer 통합 또는 토큰 교환 |
| WebSocket 인증 | 002 | 쿼리 토큰 검증, Phase 6 |
| 융합 가중치·임계값의 데이터 기반 재설정 | 003, 012 | Phase 2 기준선 확보 후 |
| 사용자 저장소·결과 캐시의 PostgreSQL/Redis 이전 | 017 | 다중 인스턴스 전제 |
| 구 라우팅 경로 deprecation 일정 | 024 | |
| 토큰 저장 방식(HttpOnly 쿠키) | 036 | M-09 |
| 텍스트 모달리티의 SUT 탐지 경로(TextHumanizer 평가) | 037 | `/detect` 가 .txt 를 거부 |
| 탐지 결과 내 비유한 값(`spectral_flatness: inf`) 원천 차단 | 008, 037 | forensic tracker 산출값, 현재는 ADAG 응답에서만 null 정규화 |
| 영상 SUT 실행 간 신뢰도 분산과 ADAG 회피 판정 임계값 | 037, 003 | SSIM 1.0 영상도 DER 30 % → 대조군(동일 파일 2회) 측정 후 임계값 재설정 |

## 부록 B. 상태 변경 이력

| 날짜 | 변경 |
|---|---|
| 2026-10-29 (FIX) | ADR-037 신규. ADR-022 조직 적용, ADR-032 결과 스키마 변경, ADR-033 T-GD 플레이스홀더 제외 (docs/TruthLens_FIX_ORDER_2026-10-29.md) |
| 2026-10-29 | ADR-001~008, 014, 015, 019~023, 028 신규 Accepted. ADR-003 으로 레거시 3단계 verdict 는 병기 단계. ADR-005 로 ADR-031 의 에이전트 판정 개입 폐지. ADR-033 매핑 정정 |
