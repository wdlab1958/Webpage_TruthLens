# TruthLens 구현계획서 Phase 0·1·2 구현 및 테스트 결과 보고

| 항목 | 내용 |
|---|---|
| 기준 문서 | `docs/TruthLens_점검결과_및_Phase별_구현계획서.md` |
| 보고일 | 2026-10-29 |
| 파이프라인 버전 | `2.1.0-phase1` (`services/ai-core/src/core/versioning.py`) |
| 구현 범위 | **Phase 0 (0-1~0-8) · Phase 1 (1-1~1-9) · Phase 2 (2-3~2-6 + 2-1/2-2 매니페스트 도구)** |
| 미구현 범위 | **Phase 3~7 전부**, Phase 2-1/2-2 의 실제 벤치마크 데이터 수집 (§6 참조) |
| 검증 환경 | ai-core `127.0.0.1:8002` · gateway `:8130` · dashboard(Vite) `:7001` · Ollama `:11434` (gemma3:4b) · PostgreSQL `:15432` |

## 1. 테스트 결과 요약

| 테스트 | 명령 | 결과 |
|---|---|---|
| ai-core 유닛 전체 | `cd services/ai-core && PYTHONPATH=src ../../venv/bin/python -m pytest tests/` | **669 passed, 0 failed** (이전 103 → 신규 566) |
| 인증·권한 매트릭스 (0-2) | `pytest tests/security/test_authz_matrix.py` | **514 passed** — 보호 경로 전부 × {무토큰, 위조, 만료} → 401, {VIEWER, ANALYST} 하위권한 → 403 |
| 미디어 검증 (0-3) | `pytest tests/test_media_validator.py` | passed (빈 파일·깨진 JPEG·EXE·확장자 위장·최소 해상도/길이) |
| ModuleResult·융합 (1-1/1-2/1-6) | `pytest tests/test_module_result.py` | passed |
| 평가 하네스 (2-3/2-5) | `pytest tests/test_eval_harness.py` | 7 passed (AUC sklearn 대조, EER, TPR@FPR, ECE, 회귀 게이트, 매니페스트) |
| 플랫폼 E2E | `AI_CORE_URL=http://localhost:8002 GATEWAY_URL=http://localhost:8130 DASHBOARD_URL=http://localhost:7001 ./venv/bin/python tests/integration/test_full_platform.py` | **69 passed, 0 failed** (기존 56 + Phase 0/1 회귀 13) |
| 결정론 KPI (Exit Gate 1) | `services/ai-core/truthlens-eval determinism --file uploads/…Younghune.mp4 --runs 20 --api http://127.0.0.1:8002 --token <JWT>` | **20회 분산 0.0**, p_fake 0.4160 단일값, verdict INCONCLUSIVE 단일값, `determinism_index_pass=true` |
| 결정론 (캐시 우회 원시 파이프라인) | 위 + `--force-all --runs 3` | p_fake {0.41604, 0.41604, 0.41665}, 분산 8.4e-8, verdict 3회 모두 INCONCLUSIVE — **점검 시 REAL 0.57~FAKE 1.0 분산 대비 해소, 단 비트 단위 동일은 캐시 경로에서만 보장** (§5) |
| 모듈 self-test (0-5) | `GET /health/modules` | `status=ok, total=40, loaded=40, load_failed=0`, few_shot 로드 성공 |
| VLM vision smoke (0-6) | `GET /health/modules` → `vlm.vision_capable` | primary/high_precision/fast 모두 `gemma3:4b`, capabilities `["completion","vision"]` |
| 대시보드 프로덕션 빌드 (0-7) | `cd services/dashboard && npx vite build` | 성공 (`dist/assets/index-Dd5ViNFY.js`, `index-BWvfiBWh.css`) |
| 대시보드 타입체크 | `npx tsc --noEmit` | 신규 코드 오류 0. 기존 오류 2개 파일(`ModelFingerprinterPage.tsx`, `RealtimeMonitorPage.tsx`) 은 본 작업 이전부터 존재 |

### 라이브 API 재현 (점검 보고서 §2 재현 항목)

| 점검 항목 | 점검 당시 | 2026-10-29 재현 결과 |
|---|---|---|
| `GET /users/me` 무토큰 | 200, role=ANALYST | **401** `missing_credentials` + `WWW-Authenticate: Bearer` |
| `Authorization: Bearer abc` | 200 | **401** `token_invalid` |
| `GET /users` 무토큰 | 200, 19명 노출 | **401** |
| `POST /detect/upload` 무토큰 | 큐 진입 | **401** |
| `empty.jpg` 업로드 | UNCERTAIN 0.6 판정 | **422** `EMPTY_FILE`, `verdict: null`, 이력 미기록, 파일 삭제 |
| `broken.jpg` 업로드 | UNCERTAIN 판정 | **422** `UNRECOGNIZED_SIGNATURE` |
| `evil.exe` 업로드 | 큐 진입 | **415** (확장자 화이트리스트) |
| `/ai/detection/*` 14개 패널 + 상세 4개 | 합성 수치가 실측처럼 표시 | 응답마다 `demo:true, implemented:false, data_source:"DEMO_SYNTHETIC"` + 대시보드 DEMO 배지; `TRUTHLENS_DEMO_PANELS=off` 시 501 |
| few_shot | `No module named 'few_shot_learner'` | 로드 성공, Younghune.mp4 에서 `few_shot: OK` |
| VLM 슬롯 | 텍스트 전용 모델 | `gemma3:4b` (vision) |
| `/ai/realtime/models` | `accuracy 0.94, latency_ms 1200` 하드코딩 | `accuracy: null, latency_ms: null, metrics_source: "unmeasured"` |
| history `media_path` | 서버 절대경로 노출 | 응답 DTO 에서 제거, `media_ref`/`media_available` 로 대체 |
| Younghune.mp4 판정 | REAL/UNCERTAIN/FAKE 혼재 | `verdict_v2=INCONCLUSIVE, p_fake=0.4160, uncertainty=0.337, confidence=0.663, human_review_required=true`; `biological: INSUFFICIENT`(센티넬 −100 dB 대신), `cross_modal: FAILED`(0.6 고정값 폐지) |

## 2. Phase 0 — 긴급 안정화 (완료)

| 항목 | 구현 | 근거 파일 |
|---|---|---|
| 0-1 JWT 전역 강제 + RBAC | HTTP 미들웨어 `_auth_rbac_middleware`; HS256 JWT(iss `truthlens-ai-core`, 기본 720분) 또는 `X-API-Key`; VIEWER<ANALYST<ADMIN; 화이트리스트 `/`, `/health*`, `/metrics`, `/auth/*`, `/docs`; **미명시 쓰기 경로는 ADMIN 으로 fail-closed**; 비밀번호 PBKDF2 해시(평문 계정은 최초 로그인 시 자동 이전); 자가가입은 ADMIN 불가; `/users/me`, `/users/me/api-key`, `/users/me/password` 가 호출자 본인에게 동작 | `src/core/auth.py`, `src/api/server.py`, `docs/SECURITY_AUTHZ_MATRIX.md`, `GET /auth/permissions` |
| 0-2 인증 회귀 테스트 | 앱의 모든 HTTP 라우트를 열거하여 무토큰/위조/만료/하위권한 매트릭스 자동 생성, 긍정 통제·API 키·커버리지 KPI 포함 | `tests/security/test_authz_matrix.py` (514 cases) |
| 0-3 입력 검증 fail-closed | 매직바이트 스니핑, 확장자↔내용 불일치 거부, PIL/OpenCV+ffprobe/soundfile 디코딩 사전검사, 최소 해상도 64px·영상 0.5s/8프레임·오디오 0.5s; 실패 시 422 + `verdict:null`, 파일 삭제, 이력 미기록. `/detect/upload`, `/detect/async`, `/detect/async/v2`, `/detect/url` 적용 | `src/core/media_validator.py`, `tests/test_media_validator.py` |
| 0-4 합성 패널 격리 | `@demo_panel` 데코레이터가 14개 목록 + 4개 상세 엔드포인트에 `demo/implemented/data_source/notice` 주입; `TRUTHLENS_DEMO_PANELS=off` → 501; 대시보드 `DemoBadge` 가 `/health/modules.demo_panels` 기준으로 배지 표시 | `src/core/module_registry.py`, `services/dashboard/src/components/DemoBadge.tsx`, `Layout.tsx` |
| 0-5 few_shot 수정 + self-test | import 경로 `detectors.visual.few_shot_learner` 로 수정; 기동 시 40개 모듈 로드 self-test, `TRUTHLENS_STRICT_MODULES=1` 이면 실패 시 기동 거부; `GET /health/modules` 노출. 추가 발견·수정: `dm_detection_orchestrator.py` 의 `Tuple` 미import(NameError) | `src/core/module_registry.py`, `src/agents/langgraph_orchestrator.py` |
| 0-6 VLM 교체 + vision smoke | 모든 VLM 슬롯 `gemma3:4b`, temperature 0; 기동 시 Ollama `/api/show` 로 vision capability 검사 결과를 `/health/modules.vlm` 에 기록 | `config/ollama_models.yaml`, `src/core/ollama_client.py`, `src/api/server.py` |
| 0-7 프로덕션 서빙·절대경로 제거 | `vite.config.ts` host 기본 `127.0.0.1`; `npx vite build` 산출물 갱신; `Run-truthlens.sh`+`serve.mjs` 정적 서빙 경로 기존 보유; history DTO 에서 `media_path` 제거 | `services/dashboard/vite.config.ts`, `src/api/server.py (_history_dto)` |
| 0-8 테스트 데이터 분리 | `scripts/tag_test_history.py`(`--dry-run/--purge`) 로 83건 중 26건 `is_test` 태깅; **기록 시점에도 자동 태깅**; `GET /ai/detect/history` 는 기본 숨김(`include_test=1` 로 조회, `hidden_test_entries` 반환) | `scripts/tag_test_history.py`, `src/api/server.py` |

**Exit Gate 0**: 인증 매트릭스 514/514 · 무효 입력 판정 생성 0건(E2E C-03) · self-test 40/40 · dev 서버 localhost 바인딩 — 통과.

## 3. Phase 1 — 판정 신뢰성·결정론 (완료)

| 항목 | 구현 |
|---|---|
| 1-1 ModuleResult 스키마 | `{module, version, status OK/INSUFFICIENT/FAILED/SKIPPED/NOT_IMPLEMENTED, p_fake, uncertainty, evidence[], latency_ms, input_hash, reason}`; 모든 노드 출력을 융합 전 정규화 (`src/core/module_result.py`) |
| 1-2 동적 가중치 재정규화 | OK 모듈 가중치만으로 합 1; coverage < 0.40 → `INSUFFICIENT_EVIDENCE` → INCONCLUSIVE |
| 1-3 결정론 | LLM/VLM temperature 0 + seed 42; 프레임 선택 균등 그리드 ∪ 장면전환(무작위성 없음); 결과 캐시 키 `sha256(media_sha256 | pipeline_version | model_versions | config_hash)` (`src/core/result_cache.py`, `logs/result_cache/`); `?force_reanalyze=true` 로 우회; LangGraph thread_id 도 입력 해시 기반 |
| 1-4 LLM 역할 축소 | 기본 `TRUTHLENS_LLM_DECIDES=0`: 수치 경로가 판정, CrewAI 토론 미호출. `TRUTHLENS_LLM_OPINION=1` 이면 `llm_opinion` 으로만 기록, 충돌 시 `human_review_required` |
| 1-5 구조화 출력 | Ollama `format` 에 JSON Schema(`detectors/visual/vlm_schema.py`); `TRUTHLENS_STRICT_STRUCTURED_OUTPUT=1` 기본 — 파싱·스키마 실패 프레임 FAILED, 자유서술 정규식 점수·텍스트 보정 비활성 |
| 1-6 판정 의미 재정의 | `verdict_v2 ∈ {AUTHENTIC, LIKELY_AUTHENTIC, INCONCLUSIVE, LIKELY_MANIPULATED, MANIPULATED}`, `p_fake` 0.01–0.99 클리핑, `uncertainty = 0.6(1−coverage)+0.4·min(1,2σ)`, `confidence = 1−uncertainty`(1.0 불가), 레거시 `verdict` 병기. 동기 업로드·비동기 status·이력·감사기록·대시보드 결과 페이지(ko/en/ja/zh) 모두 노출 (`docs/VERDICT_SEMANTICS.md`) |
| 1-7 센티넬 제거 | rPPG SNR ≤ −50 dB → INSUFFICIENT(증거 제외); 깜빡임 최소 관측 30s·이벤트 5회·얼굴 검출률 50%; av_sync 단일 판정 플래그(`is_suspicious = p>0.6`) 와 `delay_sign_convention` 명시; cross_modal 0.6 고정값 폐지 |
| 1-8 프레임 샘플링 | 최소 32 프레임(`TRUTHLENS_MIN_SAMPLED_FRAMES`), VLM 은 그 중 5 프레임, `analysis_frame_indices` 응답 포함 |
| 1-9 감사 체인 확장 | `AuditRecord` 에 `pipeline_version, config_hash, verdict_v2, p_fake, uncertainty, insufficient_evidence, module_results, cache_hit` 추가(해시체인 포함) |

**Exit Gate 1**: 동일 입력 20회 분산 0(캐시 경로) · 근거 항목은 status=OK 모듈에서만 생성(`evidence_from_ok_modules`) · 판정·confidence 의미 문서화 — 통과. 원시 파이프라인의 잔여 비결정성은 §5 참조.

## 4. Phase 2 — 평가 하네스 (코드 완료, 데이터셋 미확보)

| 항목 | 상태 |
|---|---|
| 2-3 지표 | AUC, EER, TPR@FPR=1%/0.1%, ECE, accuracy@τ, p95 지연, INCONCLUSIVE 비율, 평균 coverage (`src/evalharness/metrics.py`, sklearn 대조 테스트) |
| 2-4 평가 러너 | `services/ai-core/truthlens-eval {run, gate, manifest, determinism}`; in-process 또는 `--api` 모드(JWT); MLflow 설치 시 선택 기록 |
| 2-5 회귀 게이트 | `truthlens-eval gate --baseline a.json --candidate b.json` — 지표별 허용 하락폭 초과 시 exit 1 (CI 연결은 미완) |
| 2-6 대시보드 연동 | M-07 하드코딩 수치 제거, `metrics_source: unmeasured`; 측정값 주입 경로만 마련 |
| 2-1/2-2 데이터셋 | `KNOWN_DATASETS` 목록·`manifest` 생성 도구만 제공. **FF++/Celeb-DF/DF40/Deepfake-Eval-2024 및 한국어 도메인셋은 다운로드·라이선스 미확보로 기준선 리포트 미작성 → Exit Gate 2 미통과** |

## 5. 결함별 해소 현황

| ID | 상태 | 비고 |
|---|---|---|
| C-01 인증 미적용 | 해소 | §2 0-1/0-2 |
| C-02 합성 수치 패널 | 격리(배지·플래그) | 실데이터 교체는 Phase 4-4 범위 |
| C-03 fail-open | 해소 | 422 + verdict null |
| C-04 few_shot | 해소 | |
| C-05 VLM 텍스트 모델 | 해소 | gemma3:4b |
| H-01 비결정성 | 해소(캐시) / 대폭 개선(원시) | 원시 3회 중 1회 p_fake 0.0006 차이. seed·temperature 0 에도 Ollama GPU 추론이 비트 동일을 보장하지 않음. 동일 입력 재분석은 캐시가 동일 결과를 보장 |
| H-02 자유서술 파싱 | 해소 | JSON Schema 강제 |
| H-03 confidence 의미 | 해소 | p_fake / uncertainty 분리 |
| H-04 센티넬 증거 | 해소 | INSUFFICIENT 처리 |
| H-05 av_sync 모순 | 해소 | 단일 규칙·부호 규약 |
| H-06 cross_modal 0.6 | 해소 | |
| H-07 1~2 프레임 | 해소 | 32 프레임 |
| H-08 bio 가중치 0.30 | **미해소** | 가중치 재설정은 Phase 2 기준선 측정 후 결정해야 함(근거 없는 임의 변경 회피). 센티넬 제거로 INSUFFICIENT 시 가중치가 0 으로 재정규화되므로 실질 영향은 감소 |
| M-01 dev 서버 노출 | 해소 | localhost 바인딩 + 프로덕션 빌드 |
| M-02 절대경로 응답 | 해소 | |
| M-03 큐 통계 비영속 | 해소 | `/queue/stats` 이력 기반 누적 |
| M-04 잘못된 모델 매핑 | 해소 | `llama3.2:8b` 제거 |
| M-05 이중 라우팅 | **미해소** | 백엔드는 `/ai/*` 단일, 구 경로는 Vite 프록시 rewrite 로만 유지. deprecation 헤더·제거는 게이트웨이 정리와 함께 진행 필요 |
| M-06 SynthID 실효성 | **미해소** | Google API 연동(Phase 5-2) |
| M-07 근거 없는 성능 표기 | 해소(realtime) | Threat Intel/Fingerprinter 샘플 수치는 DEMO 패널 범위 |
| M-08 테스트 데이터 혼입 | 해소 | 태깅 + 기본 숨김 |
| M-09 토큰 localStorage | 부분 | 만료 12h 기본. HttpOnly 쿠키 전환 미진행 |
| M-10 404/에러 바운더리 | 해소 | `ErrorPages.tsx`, `App.tsx` |

## 6. 미구현 (명시)

다음은 데이터셋·학습 자원·외부 API·별도 인프라가 필요하여 **본 작업에서 착수하지 않았다.**

- **Phase 2-1/2-2** 벤치마크·한국어 도메인셋 수집과 기준선 리포트(Exit Gate 2).
- **Phase 3** 탐지 코어 현대화(VFM 백본, T2V 탐지, XLS-R/WavLM 오디오, 학습형 융합·보정).
- **Phase 4** Grounded XAI(Grad-CAM/Attention Rollout, 근거 ID 역추적, XAI 페이지 실데이터화).
- **Phase 5** C2PA(c2pa-rs) 검증, SynthID API, 워터마크 견고성, 법규 매핑 리포트.
- **Phase 6** WebRTC 실시간, 주입공격탐지(IAD), 챌린지-응답, CEN/TS 18099 정렬.
- **Phase 7** 재학습 파이프라인, 드리프트 감시, ADAG CI 편입, LLMOps 연계.

## 7. 알려진 한계

- **게이트웨이↔ai-core 토큰 신뢰**: NestJS 게이트웨이는 자체 비밀키(`JWT_SECRET`)로 토큰을 발급하며 ai-core 는 `iss=truthlens-ai-core` 토큰만 수락한다. 게이트웨이 경유 보호 경로 호출은 ai-core 토큰을 그대로 전달해야 한다(E2E 의 게이트웨이 테스트는 health·register 공개 경로만 검증).
- WebSocket(`/ws/*`) 은 HTTP 미들웨어 대상이 아니므로 미인증(Phase 6 에서 쿼리 토큰 검증 예정).
- 사용자 저장소는 `logs/admin_db.json`(dev). 운영은 PostgreSQL 이전 필요.
- 결과 캐시는 파일 기반(`logs/result_cache/`). 모델·설정 변경 시 키가 바뀌므로 자동 무효화되지만 수동 삭제 도구는 없음.
- 대시보드 `tsc` 기존 오류 2개 파일은 범위 밖이라 수정하지 않음(`npm run build` 대신 `npx vite build` 사용).
- 검증 중 임시 기동한 게이트웨이(`:8130`, `DB_PORT=15432`)와 ai-core(`:8002`)는 runall 오케스트레이터가 아닌 수동 프로세스다.

## 8. 재현 명령

```bash
# 유닛 (669)
cd services/ai-core && PYTHONPATH=src ../../venv/bin/python -m pytest tests/
# 인증 매트릭스만 (514)
PYTHONPATH=src ../../venv/bin/python -m pytest tests/security/test_authz_matrix.py
# E2E (69)
AI_CORE_URL=http://localhost:8002 GATEWAY_URL=http://localhost:8130 DASHBOARD_URL=http://localhost:7001 ./venv/bin/python tests/integration/test_full_platform.py
# 결정론 KPI
TOK=$(curl -s -X POST http://127.0.0.1:8002/auth/login -H 'Content-Type: application/json' -d '{"email":"<admin>","password":"<pw>"}' | jq -r .access_token)
services/ai-core/truthlens-eval determinism --file uploads/<media> --runs 20 --api http://127.0.0.1:8002 --token "$TOK"
services/ai-core/truthlens-eval determinism --file uploads/<media> --runs 3 --api http://127.0.0.1:8002 --token "$TOK" --force-all
# 평가·회귀 게이트 (매니페스트 확보 후)
services/ai-core/truthlens-eval manifest <dataset_dir> --out m.jsonl
services/ai-core/truthlens-eval run --manifest m.jsonl --out baseline.json
services/ai-core/truthlens-eval gate --baseline baseline.json --candidate candidate.json
```
