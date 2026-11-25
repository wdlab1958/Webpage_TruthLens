# TruthLens 형식 검증 보고서 (WDLAB-STD-VERIFY-001)

| 항목 | 내용 |
|---|---|
| 프로젝트 | TruthLens — 멀티모달 에이전틱 딥페이크 탐지 플랫폼 (`~/ai_project/TruthLens`, `wdlab1958/TruthLens` main) |
| 표준 | WDLAB Unified Proof-Skills Standard v1.0 (WDLAB-STD-VERIFY-001, 2026-10-29), 워크플로 W1 Bug hunt |
| 보고일 | 2026-10-29 |
| 검사한 commit | `9b7c37959e5d9565beb90aada692ea9fab21863b` (main, 2026-10-29 10:30 KST) |
| 수정 commit | `fcf5de37845a227604ae70d7355990f098c868ea` |
| 도구 | proof-skills 0.1.1 · tla2tools v1.8.0 (TLC 2026.10.28) · OpenJDK 21.0.12.1 · Python 3.12.3 / pytest 9.0.2 · Lean 4 미설치 · 모델 claude-fable-5-1 |
| 작성 | Claude (Fable 5.1) 에이전트, Brian(이원대) 검토 대기 |

---

## 1. 판정 요약

| 항목 | 값 |
|---|---|
| concern | **`result-cache-model-swap`** — 분석 1건이 진행되는 동안 관리자가 LLM/VLM 모델 구성을 교체(`PUT /ai/ollama/config`)하면, 교체 **전** `model_versions` 라벨로 계산된 결정론 결과 캐시 키에 교체 **후**(또는 혼합) 모델이 만든 판정이 저장·반환·감사기록된다 |
| 판정 (§6.7) | **FIXED** (F1: CONFIRMED → 수정 → 모델·테스트 재통과 + mutation 확인) |
| 달성 레벨 | **L2** — TLA+/TLC bounded model check, BOUNDED-PASS |
| 경계 | `Workers={w1,w2}`, `Versions={v1,v2}`, `MaxSwaps=2`, `NumCalls=2` → **34,734 states generated / 15,856 distinct / depth 23**, 반례 없음 (fix ON) |
| 신뢰 기반 | TLC 2026.10.28 · 추상화 4건(§5): 모델버전 dict→라벨 1개, 캐시=원자 레지스터, 판정=사용 모델버전의 함수, 단일 미디어 |
| Three-Config | `MC.cfg` PASS(0) · `MC_bug.cfg` FAIL(12, `CacheLabelFaithful`) · `MC_sanity.cfg` FAIL(12) · 추가 `MC_sanity_hit.cfg` FAIL(12) · `MC_strict.cfg` FAIL(12, fix ON — 최소 수정의 한계 문서화) |
| 재현 | `services/ai-core/tests/test_result_cache_model_swap.py` 2 테스트 — 수정 전 **2 FAIL(속성 단언)** → 수정 후 **2 PASS**; 관련 기존 테스트 88 PASS |
| Findings | F1 **FIXED**(high) · F2 **CONFIRMED**(medium, HITL 설계 결정 필요) · F3·F4 **SUSPECTED**(low, 부수 관찰, 미수정) |
| HITL | G2 속성 동결 승인 pending · G7(F2) 설계 선택 pending |

**한 줄**: 표준 §11이 TruthLens에 요구한 핵심 속성 "모델 버전 교체 중 혼합 판정 결과 없음"은 **수정 전 코드에서 위반**되었고(캐시 오염이 영구 저장되어 설정 복귀 후에도 전파), 세대(generation) 펜스 1개로 **캐시 오염은 차단**되었다. 다만 교체가 감지된 그 1건의 결과 자체를 어떻게 처리할지(재실행/중단/HITL 큐)는 설계 결정으로 남겼다(F2).

---

## 2. 프로젝트 개요와 G0 후보

### 2.1 개요
- 실코드: `services/ai-core/src` — FastAPI 서버(`api/server.py`, 6,390행) + LangGraph 파이프라인(`agents/langgraph_orchestrator.py`, 2,376행) + 인프로세스 asyncio `TaskQueue` 4 워커(`api/tasks.py`). `src/` 루트는 레거시 사본, `services/gateway`(NestJS)·`services/dashboard`(React)는 프록시/UI. TS 852 파일 중 대부분은 `node_modules`/`dist`.
- Phase 1-3 결정론 계약(`docs/VERDICT_SEMANTICS.md` §6, `docs/ADR_INDEX.md`): 결과 캐시 키 = `sha256(media_sha256 | PIPELINE_VERSION | model_versions | config_hash)`, "동일 입력 재분석은 저장된 결과를 비트 단위로 동일하게 반환". 캐시는 메모리 + `logs/result_cache/*.json`(영구) (+Redis 옵션).
- 모델 교체 경로: `PUT /ai/ollama/config` → `OllamaModelManager.save_config()` + `reload_models()`(`models_cache.clear()` + YAML 재로드). 관리자 UI 설정 페이지에서 호출.

### 2.2 G0 후보표 (`formal/CANDIDATES.md`)

| # | 후보 | 위치 | Blast | Conc. | 순위 |
|---|---|---|---|---|---|
| C1 | **결과 캐시 라벨 vs. 모델 버전 교체** (스냅샷은 첫 await 전, 노드는 호출 시점 config 읽음, 교체는 같은 루프에서 끼어듦) | `langgraph_orchestrator.py:2195-2312`, `ollama_client.py:125-183, 294-311`, `server.py:1565-1611` | H | H | **1 (선택)** |
| C2 | TaskQueue 작업 상태기계 + `cleanup_old_tasks` 역참조 | `api/tasks.py` | M | M | 2 |
| C3 | Celery 작업 `FAILED` 기록 후 `retry` → `FAILED→DONE` 역전이, 감사로그 중복 | `api/celery_tasks.py:108-125` | M | M | 3 (F3) |
| C4 | `result_cache.put` 비원자 디스크 쓰기 (실패 시 미스로 안전 폴백) | `core/result_cache.py:50-62` | L | L | 4 (F4) |
| C5 | 지연 초기화 싱글톤 이중 생성(상태 없음) | `ollama_client.py:411-422` | L | L | 5 |
| C6 | 실시간 모니터 모델 선택 전역 dict | `server.py:3785-3800` | L | L | 6 |

C1은 표준 §11 TruthLens 행의 지정 concern("추론 워커 풀·캐시 무효화", 핵심 속성 "모델 버전 교체 중 혼합 판정 결과 없음")과 정확히 일치하여 선택했다.

---

## 3. Finding

### 3.1 F1 — 결과 캐시가 교체 전 `model_versions` 라벨로 다른/혼합 모델의 판정을 저장 (FIXED, high)

#### 위반 속성
**P1 `CacheLabelFaithful`** (동결): `\A v \in Versions : cache[v] = None \/ cache[v] = {v}` — 라벨 v로 저장된 캐시 항목은 전부 v 모델이 생성한 결과.
출처: `docs/VERDICT_SEMANTICS.md:75`, `docs/ADR_INDEX.md:38,94`, `core/versioning.py:4`, `core/result_cache.py:4-5`.

#### 최소 트레이스 (TLC, `MC_bug.cfg`, BugFixEnabled=FALSE, 5 step)

| # | Action | 코드 | 변경 |
|---|---|---|---|
| 0 | `Init` | — | `active=v1`, `gen=0`, `cache=(v1:>None, v2:>None)` |
| 1 | `StartMiss(w1)` | `langgraph_orchestrator.py:2195-2206` — `_mv=model_versions()`, `cache_key`, `result_cache.get` → MISS | `pc[w1]=infer`, `snap[w1]=v1` |
| 2 | `Swap` | `server.py:1609-1611` → `ollama_client.py:294-311` — `save_config`+`reload_models` | `active=v2`, `gen=1` |
| 3 | `Infer(w1)` [VLM 노드] | `langgraph_orchestrator.py:564-571` → `vlm_analyzer.py:43-44` → `ollama_client.py:161-183` `get_vlm()` (호출 시점 config) | `used[w1]={v2}` |
| 4 | `Infer(w1)` [LLM 노드] | `ollama_client.py:125-140` `get_primary_llm()` | `pc[w1]=put` |
| 5 | `PutCached(w1)` ⚠ | `langgraph_orchestrator.py:2267-2312` — `_out["model_versions"]=_mv`(=v1), `result_cache.put(cache_key(v1), _out)` | **`cache[v1]={v2}`**, `returned[w1]={v2}` |

도메인 서술: 워커가 미디어 M의 캐시 키를 v1 라벨로 만든 직후 관리자가 모델을 v2로 바꾼다. 두 노드는 모두 v2로 추론하고 판정은 v2의 것이다. `detect()`는 그 결과를 "model_versions=v1"로 라벨링해 영구 캐시와 감사체인에 기록한다. 관리자가 v1로 되돌린 뒤 M을 다시 분석하면 캐시 HIT로 v2의 판정이 v1의 판정인 양 반환된다. 두 노드 사이에서 교체가 일어나면 한 결과 안에서 VLM은 v1, LLM은 v2 — 혼합 판정이다.

#### 코드 매핑 (`formal/result-cache-model-swap/CORRESPONDENCE.md`)
- 스냅샷: `services/ai-core/src/agents/langgraph_orchestrator.py:2196` `_mv = _model_versions()` → `:2283` `"model_versions": _mv` → `:2311` `_result_cache.put(cache_key, _out)`
- 호출 시점 모델 읽기: `services/ai-core/src/core/ollama_client.py:161-183` (`get_vlm`), `:125-140` (`get_primary_llm`) — `self.config.get(...)` ; `detectors/visual/vlm_analyzer.py:43-44`
- 교체: `services/ai-core/src/api/server.py:1565-1611` `update_ollama_config` → `ollama_client.py:294-304` `save_config`, `:306-311` `reload_models` (`models_cache.clear()`)
- 전제 A1: 관리자 엔드포인트와 `TaskQueue` 워커가 같은 asyncio 루프(`server.py:195-200`) — 교체 블록은 워커 기준 원자적이지만 임의의 두 `await` 사이에 끼어든다.

#### 재현 테스트 (수정 전 코드, 결정적)
`services/ai-core/tests/test_result_cache_model_swap.py` — 실 `TruthLensDeepfakeDetector.detect()`, 실 `core.result_cache`, 실 `core.versioning.model_versions()`, 실 `OllamaModelManager`(임시 YAML). LangGraph 그래프만 2-노드 fake로 대체(각 노드가 공유 매니저에서 **호출 시점** 모델을 읽음), 노드 사이의 `await`를 `asyncio.Event` 게이트로 열어 그 지점에 `save_config+reload_models`를 주입. 모델·네트워크 미사용, 미디어 디코딩은 범위 밖으로 stub.

`evidence/test_before.log` 발췌:
```
FAILED test_F1_cache_label_faithful_under_mid_run_model_swap
E   AssertionError: CacheLabelFaithful violated: cache[255862ac7cce] is labelled
    {'llm_primary': 'gemma3:latest', 'vlm_primary': 'gemma3:4b', ...} but was produced by
    [{... 'vlm_primary': 'gemma3:4b' ...}, {... 'llm_primary': 'qwen2.5:7b', 'vlm_primary': 'llava:7b' ...}] (verdict=FAKE)

FAILED test_F1_symptom_reverted_config_is_served_the_other_models_verdict
E   AssertionError: poisoned cache: cache_hit=True verdict=FAKE (first run: verdict=FAKE, label=gemma3:4b)
E   assert 'FAKE' == 'REAL'
======================== 2 failed, 6 warnings in 7.21s =========================
```
두 실패 모두 **속성 단언**에서 발생(API/시그니처 오류 아님) → **CONFIRMED**.

#### 수정 (`evidence/patches/F1-result-cache-model-swap.diff`, 3파일 +33/−2)
메커니즘: CacheAside 패턴의 lease/generation 펜스. `reload_models()`가 올리는 `reload_generation`과 `model_versions()` 재스냅샷을 `ainvoke` 뒤에 비교해, 바뀌었으면 캐시에 쓰지 않고 결과에 `model_swap_during_run=true`, `model_versions_at_end`를 붙이며 경고 로그를 남긴다. 교체가 없었던 실행의 동작·출력은 바이트 단위로 동일하다(새 필드 `model_swap_during_run=false` 추가만).

```diff
--- a/services/ai-core/src/core/ollama_client.py
+++ b/services/ai-core/src/core/ollama_client.py
@@ -34,6 +34,10 @@ class OllamaModelManager:
         self.models_cache: Dict[str, Any] = {}
+        # F1 (formal/result-cache-model-swap): fencing token bumped on every reload_models();
+        self.reload_generation: int = 0
@@ -307,6 +311,7 @@ class OllamaModelManager:
         self.models_cache.clear()
         self.config = self._load_config()
+        self.reload_generation += 1

--- a/services/ai-core/src/core/versioning.py
+++ b/services/ai-core/src/core/versioning.py
+def model_generation() -> int:
+    try:
+        from core.ollama_client import get_ollama_manager
+        return int(getattr(get_ollama_manager(), "reload_generation", 0))
+    except Exception:
+        return 0

--- a/services/ai-core/src/agents/langgraph_orchestrator.py
+++ b/services/ai-core/src/agents/langgraph_orchestrator.py
@@ -2194,6 +2194,7 @@
             _mv = _model_versions()
+            _gen0 = _model_generation()  # F1: fencing token for the cache put below
@@ -2307,7 +2308,19 @@
-            if _result_cache.enabled():
+            _mv_end = _model_versions()
+            _swap_during_run = (_mv_end != _mv) or (_model_generation() != _gen0)
+            _out["model_swap_during_run"] = _swap_during_run
+            if _swap_during_run:
+                _out["model_versions_at_end"] = _mv_end
+                logger.warning(f"Model configuration changed during detection {input_sha256[:12]} "
+                               f"({_mv} → {_mv_end}); result NOT cached under {cache_key[:12]}")
+            elif _result_cache.enabled():
                 _result_cache.put(cache_key, _out)
```
§6.6 점검: 기능 제거·무조건 early-return 없음. 동작이 바뀌는 입력 범위 = "실행 중 `reload_models()`가 호출된 분석"만. 공개 API 시그니처 변경 없음(응답 dict에 필드 2개 추가).

#### 수정 후 증거
- `evidence/test_after.log`: `2 passed in 5.56s`
- `evidence/test_regression_related.log`: `test_module_result.py` + `test_api.py` + `test_rev3_api_routing.py` → **88 passed**
- 모델 재검사 `evidence/tlc_fixed.log`: `MC.cfg` exit 0, 15,856 distinct states, depth 23 (P1·P2·TypeOK)
- mutation `evidence/mutation.log`: `BugFixEnabled=FALSE` → exit 12 `CacheLabelFaithful` 재위반 (속성이 실제로 버그를 가드함)
- 커버리지 `evidence/tlc_fixed_coverage.log`: 7개 action 모두 발화 (StartHit 593 · StartMiss 1,191 · Infer 6,410 · PutCached 540 · PutSkipped 1,721 · Restart 3,684 · Swap 1,715 distinct states)
- ruff(CI 규칙 `E,W,F --ignore E501`): 변경·신규 파일 통과(orchestrator의 E402 등은 HEAD에도 있던 기존 항목)

### 3.2 F2 — §11 엄격 문구("혼합 판정 없음")는 최소 수정으로 충족되지 않음 (CONFIRMED, medium, HITL)
**P2s `NoMixedVerdictStrict`**: `pc[w]="done" => returned[w] = {snap[w]}`. `MC_strict.cfg`(fix ON) → exit 12. 트레이스: `Swap → StartMiss(w1) → Swap → Infer → Infer → PutSkipped(w1)` → `returned[w1]={v2}`, `snap[w1]=v1`, `flagged=TRUE`. 즉 교체가 감지된 실행은 **캐시되지 않고 플래그되지만 결과는 반환**된다(혼합일 수 있음). P2 `NoUnflaggedMixedVerdict`(플래그 허용)는 성립.
해결에는 설계 결정이 필요하다: (a) 새 구성으로 1회 재실행(지연 2배), (b) `409`/재시도 응답, (c) `human_review_required=true` + `review_reason="model swap during run"`으로 HITL 큐 이송(`docs/VERDICT_SEMANTICS.md` §4 의미 확장). 표준 §5 G7 "비자명/공개 API/다중 설계" → **수정하지 않고 보고**.

### 3.3 F3 — Celery `analyze_media_task` `FAILED→DONE` 역전이 (SUSPECTED, low, 부수 관찰)
`api/celery_tasks.py:108-125`: 예외 시 DB `status=FAILED` 기록 후 `raise self.retry(exc)` (`max_retries=2`) → 재시도 성공 시 `DONE`으로 덮어쓰고 `ANALYSIS_COMPLETE` 감사행이 추가된다. PostgreSQL/Celery가 필요해 모델링·재현하지 않음. 기록만.

### 3.4 F4 — `result_cache.put` 비원자 디스크 쓰기 (SUSPECTED, low, 부수 관찰)
`core/result_cache.py:57-62` `write_text`는 원자적이지 않아 동시 reader가 잘린 파일을 읽을 수 있다. reader가 JSON 오류를 잡아 `None`(캐시 미스)로 폴백하므로 영향은 "캐시 HIT 손실"이며 잘못된 판정은 아니다. `os.replace()` 기반 원자 쓰기 권고. 기록만.

---

## 4. 검증된 것과 경계

| ID | 속성 | 종류 | 출처 | 동결 | 결과 (fix ON) | 결과 (fix OFF) |
|---|---|---|---|---|---|---|
| P1 | `CacheLabelFaithful` | invariant | VERDICT_SEMANTICS.md:75, ADR_INDEX.md:38,94 | ✅ | **holds** | violated (5 step) |
| P2 | `NoUnflaggedMixedVerdict` | invariant | 표준 §11, VERDICT_SEMANTICS.md §7 | ✅ | **holds** | — |
| P2s | `NoMixedVerdictStrict` | invariant | 표준 §11 문구 그대로 | ✅ | **violated** (F2) | violated |
| C1 | `TypeOK` | invariant | 모델 | — | holds | holds |
| S1 | `SanityNoMidRunSwap` | sanity (must fail) | — | — | violated ✓ | — |
| S2 | `SanityNoHit` | sanity (must fail) | — | — | violated ✓ | — |

경계: `Workers=2`(실코드 4), `Versions=2`, `MaxSwaps=2`, `NumCalls=2`(실코드 노드 수 ≥ 6, 병렬 노드 포함). PASS의 의미는 **이 경계 내 반례 없음**이다. 워커·버전·호출 수를 늘려도 펜스 논리는 변하지 않으나(세대 비교는 수에 독립), 무한 보장은 Lean 승격(W7) 대상이다.

---

## 5. 신뢰 기반과 버그를 숨길 수 있는 추상화

신뢰 기반: ① TLC 2026.10.28(tla2tools v1.8.0, Java 21) ② `Properties.tla`의 속성 문장 ③ `CORRESPONDENCE.md`의 모델↔코드 대응(사람 검토 필요).

| 추상화 | 숨길 수 있는 것 |
|---|---|
| `model_versions` 7-슬롯 dict → 라벨 1개; 모든 교체는 dict 전체 변경 | 슬롯 단위 부분 교체 — 실코드는 dict 비교이므로 역시 감지되지만, 모델은 "어느 슬롯이 어느 노드에 쓰였는지"를 구분하지 않음 |
| 판정 = 사용 모델버전 집합 | 두 버전이 우연히 같은 verdict를 내는 경우(라벨만 틀리고 verdict는 같음) — P1은 그래도 위반으로 본다(감사 정확성) |
| 캐시 = 원자 레지스터 (메모리+디스크+Redis 통합) | 비원자 디스크 쓰기(F4), Redis 병행 저장소 간 불일치 |
| 단일 미디어 | 미디어 간 상호작용 없음(키 독립) — 숨기는 것 없음 |
| `Swap`을 `Infer` 사이에만 배치 | 모델 핸들은 await 전에 읽히므로 동치. 다만 스레드 기반 배치(`run_in_executor`)로 노드를 돌리면 더 세밀한 교차 가능 — 모델이 보존적(A1) |
| 전제 A2: 모든 노드가 `get_ollama_manager()` 공유 싱글톤 사용 | 자체 모델 핸들을 고정하는 노드가 있으면 그 노드는 교체에 영향받지 않음(위반이 줄어드는 방향) |
| `force_reanalyze` 미모델 | 조회만 우회하고 `put`은 수행 → 경로 동일 |

---

## 6. 재실행 명령어

```bash
cd /home/ubuntu-02/ai_project/TruthLens

# Three-Config 게이트 (MC=0, MC_bug=12, MC_sanity=12, MC_sanity_hit=12, MC_strict=12 단언)
TLC_WORKERS=4 ./formal/run_all.sh

# 개별 TLC
cd formal/result-cache-model-swap/tla
java -cp ~/.cache/proof-skills/tla2tools.jar tlc2.TLC -workers 4 -config MC.cfg     Properties.tla   # exit 0
java -cp ~/.cache/proof-skills/tla2tools.jar tlc2.TLC -workers 4 -config MC_bug.cfg Properties.tla   # exit 12
java -cp ~/.cache/proof-skills/tla2tools.jar tlc2.TLC -workers 4 -config MC.cfg -coverage 1 Properties.tla
cd -

# 재현 테스트 (수정 후: 2 passed)
venv/bin/python -m pytest services/ai-core/tests/test_result_cache_model_swap.py -v

# 수정 전 실패 재관찰
git stash push -- services/ai-core/src/core/ollama_client.py services/ai-core/src/core/versioning.py services/ai-core/src/agents/langgraph_orchestrator.py
venv/bin/python -m pytest services/ai-core/tests/test_result_cache_model_swap.py -v   # 2 failed
git stash pop

# 관련 회귀
venv/bin/python -m pytest services/ai-core/tests/test_module_result.py services/ai-core/tests/test_api.py services/ai-core/tests/test_rev3_api_routing.py -q
```

---

## 7. HITL 승인 이력

| 게이트 | 항목 | 상태 |
|---|---|---|
| G2 | `Properties.tla` 동결(P1, P2, P2s) | **pending Brian review** — 약화·CONSTRAINT·fairness 추가 없음 |
| G7 | F1 수정(세대 펜스, 캐시 미기록 + 플래그) | 자동(최소 변경, 공개 API 불변) — 사후 감사 요청 |
| G7 | F2 엄격 처리(재실행 / 409 / HITL 큐) | **pending Brian review** — 설계 결정 |
| G8 | F3·F4 부수 관찰 | 기록만, 미수정 |

---

## 8. 후속 제안

- **W5 CI 가드**: `.github/workflows/ci.yml` `ai-core-test` job에 `./formal/run_all.sh`(tla2tools 캐시 필요)와 `tests/test_result_cache_model_swap.py`를 추가. `CORRESPONDENCE.md` 등록 파일(`langgraph_orchestrator.py`, `ollama_client.py`, `server.py`) 변경 PR에 W6 드리프트 리뷰 필수화.
- **W4 단순화**: 펜스가 있으면 `reload_models()`의 `models_cache.clear()`가 정확성에 필요한지(메모리 목적만인지) 증명 기반으로 검토. `_mv_end != _mv` 비교는 세대 비교에 의해 중복이므로 제거 후보(현재는 세대 속성이 없는 구버전 매니저 호환용으로 유지).
- **W7 Lean 승격**: `CacheLabelFaithful`을 임의의 Workers/Versions/NumCalls에 대해 귀납 불변식으로 증명(Lean 4 설치 후). 트레이스 검증(실 서버 로그 ndjson → `Spec.tla` 재생)도 권고.
- **F2 설계**: (c) `human_review_required` + `review_reason` 이송이 기존 `docs/VERDICT_SEMANTICS.md` §4 의미와 가장 잘 맞음. 채택 시 `Properties.tla`의 P2s를 "플래그된 결과는 HITL 큐로"로 재정식화해 재검사.
- **F3/F4**: Celery 경로 상태 단조성(`FAILED` 이후 `DONE` 금지 또는 `RETRYING` 상태 도입), `result_cache` 원자 쓰기(`tmp + os.replace`).

---

## 9. Definition of Done (§15)

| 항목 | 상태 |
|---|---|
| SCOPE.md: 단일 concern, 포함/추상화/제외, 경계 명시 | ✅ |
| Properties: 출처 인용, 프로토콜 속성 동결 + HITL 승인 기록 | ✅ 동결·출처 / ⏳ 승인 pending |
| CORRESPONDENCE.md: 모든 action ↔ file:line | ✅ (+ `\* src:` 주석, 트레이스 표에 자동 반영) |
| MC.cfg PASS / MC_bug.cfg FAIL / MC_sanity.cfg FAIL (로그 저장) | ✅ (+ MC_sanity_hit, MC_strict, coverage) |
| 반례 → 결정적 재현, 수정 전 실패 로그 저장, 속성 단언에서 실패 | ✅ `test_before.log` |
| 수정 후 모델·테스트 통과, mutation check | ✅ `test_after.log`, `tlc_fixed.log`, `mutation.log` |
| (Lean) sorry 0, 표준 공리만 | — 해당 없음(Lean 미설치, L3 미주장) |
| 패치 감사 기록, 무력화 수정 아님 확인 | ✅ `patches/F1-result-cache-model-swap.diff` |
| findings.json (wdlab 블록), 판정 어휘 준수 | ✅ |
| Artifact 보고서 발행 + reports/ 사본 | ✅ docx + `formal/reports/2026-10-29-result-cache-model-swap.md` (Artifact URL 발행은 상위 세션 재량) |
| W5 CI 가드 등록 여부 결정, W4 후속 제안 | ⏳ 제안만(§8) |

---

## 10. 변경 파일과 commit

수정 커밋: `fcf5de37845a227604ae70d7355990f098c868ea` (branch `main`, `git push origin HEAD`) — `formal/result-cache-model-swap/evidence/git_commit.log`

| 구분 | 경로 |
|---|---|
| 소스 수정 | `services/ai-core/src/core/ollama_client.py` (+5), `services/ai-core/src/core/versioning.py` (+13), `services/ai-core/src/agents/langgraph_orchestrator.py` (+17/−2) |
| 재현 테스트 | `services/ai-core/tests/test_result_cache_model_swap.py` (신규) |
| 형식 검증 | `formal/README.md`, `formal/CANDIDATES.md`, `formal/TOOLCHAIN.lock`, `formal/run_all.sh`, `formal/findings.json`, `formal/result-cache-model-swap/{SCOPE.md, CORRESPONDENCE.md, tla/*, evidence/*}`, `formal/reports/2026-10-29-result-cache-model-swap.md` |
| 문서 | `README.md` (상단 "형식 검증 — Oct.29, 2026" 섹션, 배지·날짜) |
| 미접촉 | 사용자 사전 변경분 6개(`config/agents_config.yaml`, `logs/*.json` 3, `services/logs/adag_results.json`, `services/dashboard/.runall.vite.config.mjs`) |

---

## 추록 — 2026-11-26

이 보고서(2026-10-29)의 "F2 미해결(HITL)", "F3·F4 suspected" 기술은 더 이상 현재 상태가 아니다.
2026-11-26 에 F2(재실행 후 판정 보류), F3(Celery 상태 단조화·멱등), F4(원자적 캐시 쓰기)를 수정했다.
현재 상태·증거·동결 속성 수정 내역은 `formal/README.md` "2026-11-26 갱신"과 `formal/findings.json` 을 따른다.
