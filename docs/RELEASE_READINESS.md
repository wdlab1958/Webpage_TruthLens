# TruthLens 출시 준비 체크리스트 (Release Readiness)

**기준일: 2026-11-26 · 제품 버전 4.5.0 · 대상: 미커밋 작업 트리 (HEAD `cf5041c` 위)**

상태: ✅ 완료·검증됨 · ⚠️ 부분 완료 또는 검증에 한계가 있음 · ❌ 미완료(출시 차단 또는 결정 필요)

테스트 실행 결과 (2026-11-26, 로컬):

| 스위트 | 명령 | 결과 |
|---|---|---|
| ai-core 단위 테스트 | `cd services/ai-core && ../../venv/bin/python -m pytest tests -q` | **960 passed, 1 skipped** (하드닝 전 기준선 696 passed). skip 1건 = PDF 렌더 테스트(`reportlab` 미설치) |
| 게이트웨이 보안 기본값 | `cd services/gateway && npm run test:secure-defaults` | 12 passed |
| 대시보드 WS 프록시 | `cd services/dashboard && node scripts/test-serve-ws.mjs` | PASS |
| 대시보드 빌드 | `npx vite build` | 성공 (`npx tsc -b` 는 기존 오류 3건으로 실패 — 이번 변경과 무관한 파일) |
| TLA+ (TLC) | `TLC_WORKERS=4 FORMAL_SKIP_TESTS=1 bash formal/run_all.sh` | 8/8 config 기대값 일치 |
| 대응표 드리프트 | `python3 formal/tools/correspondence_check.py formal/ --root .` | 50 pointers, 0 broken |
| 플랫폼 E2E / Chaos / 부하 | `tests/integration`, `tests/chaos`, `tests/load` | **미실행** — 가동 중인 서버가 필요(이번 작업에서 서비스를 기동하지 않음). E2E 스위트에는 4.5.0 이전 동작을 기대하는 단언이 남아 있어 갱신이 필요하다(`test_c02_demo_flags` 만 갱신, 실행 확인은 못 함) |
| 평가 하네스 실모델 스모크 | `scripts/run_eval.py` | 1건 실행 완료 (판정 보류) — `docs/eval/smoke_20261126.md` |

## 체크리스트

| # | 항목 | 상태 | 근거 (파일 · 테스트) |
|---|---|:---:|---|
| C1 | 라이선스: `LICENSE`(WDLAB Commercial Software License, © 2026 WDLAB), README·패키지 메타데이터·문서의 라이선스 표기 통일 | ✅ | `LICENSE`, `README.md` §라이선스, `services/*/package.json`, `packages/*`, `docs/compliance/model_card.md` |
| C1-a | 바이너리 문서(`.docx/.pdf/.odt/.pptx`, `README.pdf`, `README.odt`)와 R&D 제안서(`2026_rnd_*.md`)의 과거 라이선스 문구(MIT 공개 계획 등) | ⚠️ | 수정하지 않음 — 제안서는 과거 계획 문서라 원문 유지, 바이너리는 편집 불가. 외부 배포 전 정리 필요 |
| C2 | 제3자 라이선스 목록 | ⚠️ | `THIRD_PARTY_LICENSES.md` — 설치 메타데이터 기준. venv 미설치 패키지 약 38개와 일부 모델은 **미확인** (§5) |
| C2-a | 상업 이용 제한·카피레프트 구성요소 | ⚠️ | `THIRD_PARTY_LICENSES.md` §4 — 릴리스 경로에서 실제 사용 중인 금지 구성요소는 발견되지 않음. `insightface`·`heartpy` 는 requirements 에서 삭제. **법무 결정 필요**: Gemma/Llama 약관, GPL 빌드 FFmpeg 재배포, AGPL MinIO, MiniCPM-V(코드 폴백 기본값, 라이선스 미확인) |
| C3 | 인증 기본 ON, 끄는 스위치 없음 | ✅ | `core/auth.py` · `tests/security/test_authz_matrix.py`(전 경로 무토큰 401), `test_secure_defaults.py::test_no_auth_opt_out_switch_exists_in_code`, `::test_default_config_rejects_unauthenticated` |
| C3-a | 기본 자격증명·하드코딩 비밀 없음, 약한 비밀이면 기동 거부 | ✅ | `test_secure_defaults.py::test_weak_or_default_jwt_secret_refuses_to_start`, `::test_lifespan_fails_fast_on_weak_secret`, `::test_no_default_tracing_key_or_db_password_in_source`, `services/gateway/test/secrets.test.js` |
| C3-b | 첫 관리자 부트스트랩 토큰, 자가 가입 기본 닫힘 | ✅ | `test_secure_defaults.py::test_first_admin_requires_bootstrap_token`, `::test_self_registration_closed_by_default_and_never_admin_when_opened` |
| C3-c | 와일드카드 CORS 금지 | ✅ | `::test_cors_default_has_no_wildcard_and_wildcard_is_dropped`, `::test_cors_preflight_from_unknown_origin_gets_no_allow_origin` |
| C3-d | WebSocket 인증 | ✅ | `::test_websocket_rejects_unauthenticated`, `::test_websocket_accepts_valid_token_via_query_or_header` |
| C3-e | Compose/Helm 기본 비밀값 제거 | ⚠️ | `infra/docker-compose.yml`(`${VAR:?…}`), `infra/helm/truthlens/{values.yaml,templates/deployment.yaml}` — **`docker compose config`·`helm lint` 로 검증하지 않음**(helm 미설치, 컨테이너 미기동 원칙) |
| C3-f | 레거시 무인증 진입점(Gradio UI, 루트 `src/` 서버) | ⚠️ | 개발 플래그 없이는 기동 거부 + 127.0.0.1 바인딩 (`::test_legacy_unauthenticated_entry_points_are_gated_and_local_only`). 코드 자체는 저장소에 남아 있음 — 출하 패키지에서 제외 권장 |
| C3-g | `/metrics`, `/docs`, `/openapi.json`, `/health/modules`, `/health/models` 공개 | ⚠️ | 의도된 공개 경로(`::test_public_surface_is_exactly_the_documented_whitelist`). 운영에서는 리버스 프록시로 내부망 제한 권장 |
| T8 | URL 입력 SSRF 방어 | ✅ | `core/url_guard.py` · `::test_url_guard_rejects`(21 케이스), `::test_safe_download_revalidates_redirects_and_caps_size`, `::test_detect_url_endpoint_rejects_internal_targets` |
| T8-a | yt-dlp 경로(영상 플랫폼 URL)의 내부 리다이렉트 | ⚠️ | 호스트 검증 후 yt-dlp 에 위임 — yt-dlp 내부의 후속 요청은 검증하지 않음. 플랫폼 호스트 판별은 호스트명 기준(`::test_video_platform_detection_uses_hostname_not_substring`) |
| C4/T1 | F2 혼합 모델 판정 반환 → 재실행 후 판정 보류 | ✅ | `agents/langgraph_orchestrator.py` · `tests/test_result_cache_model_swap.py::test_F2_*`(수정 전 3 FAIL) · TLC `MC.cfg` PASS / `MC_strict.cfg` FAIL(12) · `formal/findings.json` |
| C4/T1-a | F2 동결 속성 문면 수정(판정 보류 허용 절) | ⚠️ | `formal/README.md` "모델 변경 보고" — **G2 검토(Brian) 대기** |
| C4/T1-b | F3 Celery 재시도 상태 역전이·중복 기록 | ⚠️ | `api/celery_tasks.py` · `tests/test_celery_retry_idempotency.py`(수정 전 3 FAIL → 3 PASS). **fake 기반 재현 — 실제 Celery 브로커/PostgreSQL 로는 실행하지 않음**(미설치) |
| C4/T1-c | F4 결과 캐시 비원자 쓰기 | ✅ | `core/result_cache.py` · `tests/test_result_cache_atomic_write.py`(수정 전 2 FAIL) |
| C4-d | TLA+ CI 워크플로 | ⚠️ | `.github/workflows/formal.yml` 은 `run_all.sh` 를 호출하므로 수정 불필요하나 **GitHub Actions 에서 실행해 보지 않음** |
| T2-a | 근거 없는 정확도 수치 삭제·미검증 표기 (README, docs, API, UI) | ✅ | `docs/ACCURACY_STATUS.md` §3 · `tests/test_model_inventory_abstain.py::test_analytics_does_not_call_confidence_statistics_accuracy`, `::test_realtime_and_distillation_models_carry_no_invented_accuracy`, `tests/test_api.py::…::test_agent_comparison_has_no_invented_numbers` |
| T2-a2 | 바이너리 문서(`.docx/.pdf/.pptx/.xlsx`)의 정확도 수치 | ❌ | 수정하지 않음(편집 불가) — 외부 배포 전 검토 필요 |
| T2-b | 재현 가능한 평가 하네스 (혼동행렬, 정확도, P/R/F1, AUROC, 판정 보류율, 모달리티별, 모델 버전, 데이터셋 해시, JSON+MD) | ✅ | `services/ai-core/src/evalharness/`, `scripts/run_eval.py` · `tests/test_eval_harness.py`(13, 스텁 탐지기) |
| T2-c | **실제 정확도 측정** | ❌ | 라벨이 있는 데이터셋이 없음. 스모크 1건만 실행(판정 보류, n=1) — `docs/eval/smoke_20261126.{json,md}`. **정확도는 미검증** |
| T3 | 합성(해시·난수) 시연 점수 제거, 모델 없으면 "모델 미설치 — 판정 불가" | ✅ | `core/module_registry.py`, `api/server.py` · `tests/test_model_inventory_abstain.py`(81; 수정 전 77 FAIL) |
| T3-a | 모델 인벤토리 `GET /health/models` | ✅ | `core/model_inventory.py` · `::test_health_models_is_public_and_lists_every_detector`, `::test_inventory_status_follows_artifacts_not_configuration` |
| T3-b | 인벤토리의 "설치됨" 판정 방식 | ⚠️ | 산출물 존재 검사(파일·HF 캐시·패키지·Ollama 태그)이며 모델을 메모리에 올려 검증하지 않는다. 요구 산출물 표는 코드의 로더를 읽고 수작업으로 작성 |
| T3-c | 판정 경로 안의 미학습 가중치 사용 여부 전수 검토 | ⚠️ | 서버 계층과 등록된 패널은 전수 처리. `detectors/*` 내부(약 3만 줄)는 과거 감사(G-4/5/6)의 차단에 의존 — 이번에 전수 재검토하지 않음 |
| T4 | 릴리스 범위 문서, 제외 기능 API 501·UI 숨김 | ✅ | `docs/RELEASE_SCOPE.md`, `core/release_scope.py`, `dashboard/src/components/ReleaseScope.tsx` · `tests/test_release_scope.py`(47) |
| T4-a | 대시보드 숨김 동작의 브라우저 확인 | ⚠️ | 빌드만 확인(`npx vite build`). 브라우저에서 화면을 열어 확인하지 않음(서비스 미기동) |
| T4-b | C2PA 서명 검증 / SynthID 검증 | ❌ | 미구현 — 결과에 검증 수준 표기만 추가(`::test_synthid_result_is_labelled_heuristic_not_verified`, `::test_c2pa_result_never_claims_a_verified_signature`) |
| T4-c | 다국어(i18n) | ❌ | 신규 문구만 4개 언어 키 추가. 기존 118개 영어 하드코딩(27파일) + 한국어 하드코딩 다수 잔존 — 한국어 UI 만 릴리스 대상 |
| T5 | "판정 보조 — 단독 증거로 사용할 수 없음" 고지 (API 응답, 보고서, 포렌식 내보내기, UI) | ✅ | `core/usage_notice.py` · `tests/test_usage_notice.py`(14) |
| T5-a | PDF 보고서의 고지 렌더링 | ⚠️ | 코드 반영(표지 + 전 페이지 하단)했으나 `reportlab` 미설치로 **PDF 생성 테스트는 skip** |
| T6 | 보존기간 자동 삭제 + 분석 건 단위 삭제 | ✅ | `core/retention.py`, `docs/DATA_RETENTION.md` · `tests/test_retention.py`(19) |
| T6-a | 감사 로그·핑거프린트 DB·PostgreSQL `analysis_jobs`·서버 로그의 자동 삭제 | ❌ | 미구현(문서에 명시). MinIO 삭제는 fake 클라이언트로만 테스트 |
| C5/T7 | 버전 단일 출처(`VERSION`), `CHANGELOG.md`, 설치 문서, 사양 표기 통일(12 GB / 24 GB+) | ✅ | `VERSION`, `core/version.py`, `CHANGELOG.md`, `docs/INSTALL.md` · `tests/test_paths_version.py` |
| C5-a | 사양의 성능 근거 | ⚠️ | 12 GB / 24 GB+ 는 저장소에 있던 운용 기준을 유지한 것 — 처리량 벤치마크 없음. 12 GB 에서 영상 1건 약 26초 실측 1회 |
| C5-b | 백업·복구 | ⚠️ | 절차 문서화(`docs/INSTALL.md` §6) — 복구 리허설 미실시 |
| C5-c | Docker 이미지 | ⚠️ | 컨테이너 배치의 import 오류 수정(`core/paths.py`, 배치 모의 테스트) — **이미지 빌드·기동은 하지 않음** |
| C6 | README 갱신, 본 문서 | ✅ | `README.md` "상용화 하드닝 (v4.5.0)" 절 |

## 출시 판단에 필요한 결정 (소유자)

1. **정확도 미검증 상태로 판매할 것인가** — 라벨 데이터셋 확보·측정 전에는 "판정 보조"로만 표기 가능 (T2-c).
2. **제3자 라이선스 법무 검토** — C2-a 항목.
3. **F2 동결 속성 수정 승인** (G2).
4. **레거시 코드·바이너리 문서의 출하 포함 여부** — C1-a, C3-f, T2-a2.
5. **보존기간 기본값(30/365/1095일) 확정** — 기존 설치에 적용되면 오래된 파일이 삭제된다 (`docs/DATA_RETENTION.md` §4).
