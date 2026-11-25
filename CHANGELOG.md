# Changelog

제품 버전의 단일 출처는 저장소 루트의 `VERSION` 파일이다 (`services/ai-core/src/core/version.py` 가 읽는다).
`PIPELINE_VERSION`(`core/versioning.py`)은 판정 파이프라인의 의미 버전으로 결정론 캐시 키에 들어가는 별개의 값이다.
4.4.x 이하의 이력은 `README.md` "최근 업데이트" 절에 남아 있다.

## [4.5.0] - 2026-11-26

상용화 하드닝. 라이선스: **WDLAB Commercial Software License — Copyright © 2026 WDLAB**.
`PIPELINE_VERSION` 은 `2.1.0-phase1` 그대로다(판정 계산식 변경 없음).

### 호환성에 영향을 주는 변경 (업그레이드 전 확인 — `docs/INSTALL.md` §7)

- 자가 가입(`POST /auth/register`)이 기본적으로 닫힘. 첫 관리자는 1회용 부트스트랩 토큰 필요. `TRUTHLENS_ALLOW_SELF_REGISTRATION=1` 로 허용.
- `TRUTHLENS_JWT_SECRET` 이 32자 미만이거나 알려진 기본값이면 ai-core 기동 거부. 게이트웨이는 `JWT_SECRET`·`DB_PASSWORD` 없으면 기동 거부(기본 서명키 `truthlens-jwt-secret-change-me` 제거), `CORS_ORIGINS=*` 거부.
- WebSocket `/ws/task/*`, `/ws/stream/*` 가 인증 필요(`?token=<JWT>` 또는 `Authorization`/`X-API-Key` 헤더).
- `POST /detect/url`: 사설·루프백·링크로컬 주소, http/https 외 스킴, 80/443/8080/8443 외 포트 거부. 리다이렉트 홉마다 재검증.
- 보존기간 자동 삭제 활성: 미디어·객체저장소 사본·결과 캐시 30일, 보고서 365일, 이력 1095일 (`TRUTHLENS_*_RETENTION_DAYS`, 0 = 끔). 첫 실행은 기동 60분 뒤.
- `DELETE /ai/detect/history[/{id}]` 가 이력뿐 아니라 미디어·보고서·캐시·객체저장소 사본도 삭제(`?purge_media=false` 로 이전 동작).
- 릴리스 범위 외 기능의 API 가 기본 501 `FEATURE_NOT_IN_RELEASE` (`/ai/detection/*`, `/ai/xai/*`, `/ai/realtime/*`, `/ai/distillation/*`, `/ai/mc-fusion/*`, `/ai/adag/*`, `/ai/defense/*`, `/ai/tgd/*`, `/ai/agents/{comparison,benchmark}`, `/ai/multi-agent/dspy/*`). `TRUTHLENS_ENABLE_EXPERIMENTAL=1` 로 개발용 개방.
- `/ai/detection/*` 패널 응답이 합성 수치 대신 `{"status": "MODEL_NOT_INSTALLED", "abstain": true, "results": []}`. `TRUTHLENS_DEMO_PANELS=badge` 모드 제거.
- `GET /ai/detect/analytics`: `accuracy` 는 `null`, `model_performance[]` 의 키가 `high_confidence_rate`/`mean_confidence`/`decided_rate`/`abstention_rate` 로 변경.
- `GET /ai/agents/comparison` 고정 수치 삭제, `POST /ai/agents/benchmark` 는 501. 증류·실시간 모델의 `accuracy`/`latency_ms` 는 `null`.
- XAI: `gradcam_regions` 는 항상 `[]`, `bayesian[].std/ci_*` 는 `null`.
- `DATABASE_URL`, `MINIO_ROOT_USER/PASSWORD`, `WDLAB_API_KEY_ADMIN` 의 기본값 제거(미설정 시 해당 기능 비활성). Compose/Helm 의 기본 비밀값 제거(미설정 시 오류).
- 모델 교체가 끼어든 분석은 재실행되므로 최대 3배 지연될 수 있고, 한도 초과 시 `abstained: true` 판정 보류를 반환.
- PDF 보고서 사본 파일명 끝에 작업 ID 앞 8자가 붙음. 500 응답의 `detail` 이 예외 메시지 대신 예외 클래스 이름.
- `requirements*.txt` 에서 `insightface`, `heartpy` 삭제(미사용 · 비상업/GPL), `PyJWT` 추가.

### Added

- `LICENSE` (WDLAB Commercial Software License), `THIRD_PARTY_LICENSES.md`, `VERSION`, `CHANGELOG.md`.
- `GET /health/models` — 탐지기별 모델 인벤토리(READY / NOT_INSTALLED / NOT_WIRED / LOAD_FAILED) (`core/model_inventory.py`).
- `GET /release/scope` — 판매 릴리스 포함·제외 기능 (`core/release_scope.py`), 대시보드 메뉴 숨김·안내 화면.
- 사용 한계 고지 "판정 보조 — 단독 증거로 사용할 수 없음": 판정 응답의 `usage_notice`, WebSocket 결과 메시지, PDF/HTML/Excel 보고서, 포렌식 내보내기, 대시보드 상단 (`core/usage_notice.py`).
- 포렌식 보고서 내보내기 형식 `pdf|html|json|txt` (`reporters/forensic_export.py`).
- 보존기간·삭제: `core/retention.py`, `GET /admin/retention`, `POST /admin/retention/purge`, `StorageClient.purge`, `result_cache.purge`.
- 평가 하네스 확장: CSV 매니페스트, 혼동행렬·precision/recall/F1·판정 보류율·모달리티별 분해·`dataset_sha256`·Markdown 리포트, `scripts/run_eval.py`.
- SSRF 방어 `core/url_guard.py`, 설치 루트 해석 `core/paths.py`, 부트스트랩 토큰·서명키 강도 검사(`core/auth.py`), 게이트웨이 `src/config/secrets.ts`.
- 대시보드 `serve.mjs` WebSocket 업그레이드 프록시(이전에는 `/ws/*` 가 프록시되지 않았음).
- 문서: `docs/INSTALL.md`, `docs/RELEASE_SCOPE.md`, `docs/RELEASE_READINESS.md`, `docs/ACCURACY_STATUS.md`, `docs/DATA_RETENTION.md`, `docs/eval/smoke_20261126.*`.
- 테스트: `tests/security/test_secure_defaults.py`, `test_model_inventory_abstain.py`, `test_release_scope.py`, `test_usage_notice.py`, `test_retention.py`, `test_celery_retry_idempotency.py`, `test_result_cache_atomic_write.py`, `test_paths_version.py`, `test_eval_harness.py`(확장), `test_result_cache_model_swap.py`(F2), `services/gateway/test/secrets.test.js`, `services/dashboard/scripts/test-serve-ws.mjs`.

### Fixed

- **F2** (formal): 모델 교체가 끼어든 분석 결과가 반환되던 문제 — 폐기 후 재실행, 한도 초과 시 판정 보류. TLA+ 모델·속성 갱신(8 config).
- **F3** (formal): Celery `analyze_media_task` 의 `FAILED → DONE` 역전이와 재전달 시 감사·결과 행 중복.
- **F4** (formal): 결과 캐시 비원자 디스크 쓰기.
- `/ai/detection/*` 14+1 패널, XAI 히트맵·분산, 이력 폴백 점수의 해시·난수 기반 합성 수치 삭제.
- 포렌식 보고서 내보내기가 존재하지 않는 `ReportGenerator.generate_pdf()` 를 호출해 항상 텍스트 대체물만 반환하던 문제.
- 이메일 인증 코드가 `hash()` 로 생성되고 만료·시도 제한이 없던 문제(CSPRNG, 10분, 5회).
- URL 분석의 플랫폼 판별이 URL 전체 부분 문자열 검색이어서 임의 호스트가 yt-dlp 로 전달되던 문제.
- 컨테이너 배치에서 `Path(__file__).parents[4]` IndexError 로 import 가 실패하던 문제. 모델 설정 파일 경로의 작업 디렉터리 의존.
- 단위 테스트가 운영 `config/agents_config.yaml` 을 덮어쓰고 운영 업로드·이력 경로를 쓰던 문제(임시 사본으로 격리).
- HTML 보고서에 파일명 등이 이스케이프 없이 삽입되던 문제.
- C2PA/SynthID 결과가 검증 수준을 밝히지 않던 문제(`verification`, `verification_note`, `used_in_verdict: false`).

### Changed

- README·모델 카드·매뉴얼·UI 의 근거 없는 정확도 수치 삭제 또는 "미검증/목표치" 표기, 기획·마케팅 문서 18개에 미검증 고지 배너.
- 하드웨어 사양 표기 통일(개발 12 GB VRAM / 운영 24 GB+ VRAM).
- 모든 패키지 버전을 4.5.0 으로 통일(`services/dashboard`, `services/gateway`, `packages/js-sdk`, `packages/truthlens-sdk`).

### Known limitations

`docs/RELEASE_READINESS.md` 의 ⚠️/❌ 항목과 `README.md` "남아 있는 한계" 참조. 요약: 정확도 미검증, 학습된 탐지 체크포인트 없음,
Phase 3~7 미구현, C2PA/SynthID 실검증 없음, Compose/Helm 미검증, 제3자 라이선스 법무 검토 잔여.
