# G0 — 후보 관심사 (TruthLens, 2026-10-29)

기준: WDLAB-STD-VERIFY-001 v1.0 §5 G0, §11 "TruthLens" 행(목표 L1→L2, 1순위 후보 "추론 워커 풀·캐시 무효화, 판정 결과 상태기계", 핵심 속성 "모델 버전 교체 중 혼합 판정 결과 없음").
검사 commit: `9b7c37959e5d9565beb90aada692ea9fab21863b` (main, 2026-10-29 10:30 KST).

실코드 범위: `services/ai-core/src` (Python, FastAPI + LangGraph + asyncio TaskQueue 4 워커). `src/` 루트는 레거시 사본, `services/gateway`(NestJS)·`services/dashboard`(React)는 프록시/UI.

| # | 후보 | 위치 | Blast radius | Concurrency | 순위 | 비고 |
|---|---|---|---|---|---|---|
| C1 | **결과 캐시 라벨 vs. 모델 버전 교체** — `detect()`가 `model_versions()`를 첫 `await` 이전에 스냅샷해 캐시 키를 만들고, 노드들은 공유 `OllamaModelManager.config`를 호출 시점에 읽음; `PUT /ai/ollama/config`(`save_config`+`reload_models`)가 같은 이벤트 루프에서 그 사이에 끼어들 수 있음 → 다른/혼합 모델이 만든 판정이 옛 라벨로 캐시·감사기록됨 | `agents/langgraph_orchestrator.py:2195-2312`, `core/ollama_client.py:125-183, 294-311`, `api/server.py:1565-1611`, `core/result_cache.py` | **H** — 결정론 캐시는 영구(디스크) 저장, 이후 모든 동일 미디어 요청과 감사체인(ADR 결정론, §7)에 전파 | **H** — 4 워커 × 관리자 설정 변경, await 경계마다 교차 가능 | **1** | §11 지정 속성과 정확히 일치. **선택.** |
| C2 | TaskQueue 작업 상태기계 (`QUEUED→PROCESSING→COMPLETED/FAILED`) + `cleanup_old_tasks`가 `tasks` dict에서 삭제하는 동안 `_url_job_task_map` 역참조 | `api/tasks.py:46-60, 236-300, 436-470` | M — 상태 조회 404/진행률 손실 | M — 단일 루프, 정리 주기 24h | 2 | 상태 전이는 단일 코루틴 내 순차 대입이라 교차 폭이 작음 |
| C3 | Celery `analyze_media_task`: 예외 시 DB `status=FAILED` 기록 후 `self.retry` → 재시도 성공 시 `FAILED→DONE` 역전이, 감사로그 중복 | `api/celery_tasks.py:15-125` | M — 운영 DB 경로(현재 서버는 in-process 큐 우선) | M — 브로커 재전달 | 3 | 외부 서비스(PG/Redis/Celery) 필요; fake 대체 비용 큼 |
| C4 | `result_cache.put` 디스크 쓰기 비원자적(`write_text`) — 동시 `get`이 부분 파일을 읽으면 JSON 오류 후 `None`(캐시 미스로 폴백) | `core/result_cache.py:50-62` | L — 미스로 안전 폴백 | L | 4 | fail-safe 방향으로 이미 닫힘 |
| C5 | `get_ollama_manager()` / `get_inference_provider()` 지연 초기화 싱글톤 — 스레드풀(`run_in_executor`)에서 첫 호출 시 이중 생성 | `core/ollama_client.py:411-422`, `core/inference_client.py:405-433` | L — 중복 객체, 상태 없음 | L | 5 | 상태가 없어 가시적 영향 없음 |
| C6 | 실시간 모니터 모델 선택 `_rt_session["detection_model"]` 전역 dict — 세션 간 공유 | `api/server.py:3785-3800` | L — 데모 경로 | L | 6 | 쇼케이스 코드 |

## 선택

**C1 → concern `result-cache-model-swap`** (`formal/result-cache-model-swap/`). 모델링 도구 TLA+/TLC (asyncio 인터리빙, §7 "async/await 인터리빙 — 캐시 채우기 vs 무효화 경합"). 패턴 출발점: proof-skills `CacheAside` (generation/lease 펜스).

C2~C6는 **부수 관찰**로만 기록하며 이번 사이클에서 수정하지 않는다(표준 §5 G8).

## 2026-11-26 갱신

- **C3** (Celery `FAILED→DONE`, 감사로그 중복) = findings F3 — fake 기반 테스트로 **재현 후 수정** (`services/ai-core/tests/test_celery_retry_idempotency.py`).
- **C4** (`result_cache.put` 비원자 쓰기) = findings F4 — **재현 후 수정** (`services/ai-core/tests/test_result_cache_atomic_write.py`). 위 표의 "fail-safe 방향으로 이미 닫힘" 평가는 읽기 쪽에만 해당했고, 쓰기 실패 시 기존 항목이 손상되는 경로가 있었다.
- **C6** (실시간 모니터 전역 세션 dict) — 실시간 모니터는 판매 릴리스 범위에서 제외(`docs/RELEASE_SCOPE.md`), 미수정.
- C2, C5 — 미수정(부수 관찰 유지).
