# TruthLens 인증·권한 매트릭스 (Phase 0-1 / 0-2)

| 항목 | 내용 |
|---|---|
| 적용 범위 | AI Core FastAPI (`services/ai-core/src/api/server.py`) 의 모든 HTTP 경로 |
| 구현 | `services/ai-core/src/core/auth.py` + `@app.middleware("http")` (`_auth_rbac_middleware`) |
| 회귀 테스트 | `services/ai-core/tests/security/test_authz_matrix.py` — 전 경로 × {무토큰, 위조토큰, 만료토큰, 하위권한} |
| 해소 결함 | C-01 (인증 미적용), M-09 일부 (토큰 만료 12h 기본) |

## 1. 인증 방식

| 방식 | 헤더 | 설명 |
|---|---|---|
| JWT (HS256) | `Authorization: Bearer <token>` | `/auth/login`, `/auth/register` 가 발급. `iss=truthlens-ai-core`, `exp` 기본 720분 (`TRUTHLENS_JWT_EXPIRES_MIN`) |
| API Key | `X-API-Key: tl_…` | `/users/me/api-key` 로 발급·조회. 키 소유자의 role 로 평가 |

* 비밀키: `TRUTHLENS_JWT_SECRET` → 없으면 `logs/.jwt_secret`(0600) 에 자동 생성·영속.
* 비밀번호: PBKDF2-HMAC-SHA256 260k. 기존 평문 계정은 **최초 로그인 성공 시 자동 해시 이전**.
* 토큰의 `role` 클레임은 참고용이며, 권한 평가는 항상 **저장소의 현재 role** 로 한다 (권한 변경 즉시 반영).
* 자가 가입(`/auth/register`): 저장소에 사용자가 0명일 때만 ADMIN(부트스트랩), 이후는 `TRUTHLENS_DEFAULT_REGISTER_ROLE`(기본 ANALYST). **자가 가입으로 ADMIN 획득 불가**.

## 2. 응답 규약

| 상황 | 상태 | 본문 `code` |
|---|---|---|
| 토큰 없음 | 401 + `WWW-Authenticate: Bearer` | `missing_credentials` |
| 위조·형식 오류 | 401 | `token_invalid` |
| 만료 | 401 | `token_expired` |
| 비활성 사용자 | 401 | `user_inactive` |
| 권한 부족 | 403 | `insufficient_role` (+`required_role`) |

## 3. 무인증 화이트리스트

`/`, `/health`, `/health/modules`, `/metrics`, `/auth/login`, `/auth/register`, `/auth/request-code`, `/auth/verify-code`, `/docs`, `/redoc`, `/openapi.json`

## 4. 권한 규칙 (첫 매치 우선)

역할 서열: `VIEWER(1) < ANALYST(2) < ADMIN(3)`.
**명시되지 않은 GET/HEAD → VIEWER, 명시되지 않은 POST/PUT/PATCH/DELETE → ADMIN (fail-closed).**

| 메서드 | 경로 패턴 | 최소 역할 | 비고 |
|---|---|---|---|
| GET | `/users/me` | VIEWER | 호출자 본인 (C-01: 과거엔 첫 사용자 반환) |
| GET, PUT | `/users/me/api-key` | VIEWER | 본인 키 |
| PUT | `/users/me/password` | VIEWER | 현재 비밀번호 검증 |
| GET | `/organizations/me`, `/organizations/me/quota` | VIEWER | |
| GET, POST | `/users` | ADMIN | 사용자 목록·생성 |
| GET, PUT, DELETE | `/users/{id}…` | ADMIN | 역할 변경·비밀번호 초기화·삭제 |
| GET, POST | `/organizations` | ADMIN | |
| PUT, DELETE | `/organizations/{id}…` | ADMIN | |
| POST | `/detect/*` | ANALYST | 업로드·URL·비동기 |
| GET | `/detect/status/*` | VIEWER | |
| POST, PUT | `/ai/detect/history…` | ANALYST | 수동 이력 |
| DELETE | `/ai/detect/history…` | ADMIN | |
| POST | `/report/generate/*`, `/compliance/report` | ANALYST | |
| POST | `/ai/realtime/(select-model|start|stop|analyze-frame|landmarks)` | ANALYST | |
| POST | `/ai/fingerprinter/analyze`, `/ai/fingerprint-db/search`, `/ai/tgd/analyze-from-history/*`, `/ai/forensic-report/export`, `/ai/mc-fusion/simulate`, `/ai/agents/benchmark`, `/ai/multi-agent/rag/query`, `/ai/detection/vocoder-id/analyze`, `/ai/defense/protect` | ANALYST | |
| PUT | `/ai/*/config` | ADMIN | pipeline/agents/autogen/multi-agent/ollama/inference |
| POST | `/ai/ollama/pull`, `/ai/inference/switch`, `/ai/mc-fusion/apply`, `/ai/multi-agent/dspy/optimize`, `/ai/multi-agent/rag/rebuild`, `/ai/distillation/start`, `/ai/threat-intel/crawl…`, `/ai/fingerprint-db/register`, `/ai/adag/run` | ADMIN | |
| DELETE | `/ai/ollama/models/*` | ADMIN | |

기계 판독 버전: `GET /auth/permissions` (인증 필요).

## 5. 알려진 한계 / 후속

* WebSocket(`/ws/task/*`, `/ws/stream/*`) 은 HTTP 미들웨어 대상이 아니다. 진행률·결과 스트림만 전달하며 job_id(UUID) 를 알아야 구독 가능. Phase 6 에서 토큰 쿼리 파라미터 검증을 추가한다.
* 대시보드는 여전히 JWT 를 `localStorage`(`truthlens-auth`) 에 보관한다 (M-09). HttpOnly 쿠키 전환은 NestJS 게이트웨이 경로와 함께 Phase 5 이후 진행.
* 사용자 저장소는 `logs/admin_db.json` (dev 모드). 운영은 PostgreSQL 사용자 테이블로 이전해야 한다.
