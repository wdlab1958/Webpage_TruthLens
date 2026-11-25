# Scope: result-cache-model-swap

- Project / Module: TruthLens / `services/ai-core/src` (`agents/langgraph_orchestrator.py::TruthLensDeepfakeDetector.detect`, `core/result_cache.py`, `core/versioning.py`, `core/ollama_client.py::OllamaModelManager`, `api/server.py::update_ollama_config`)
- Verification Level Target: **L2** (TLA+/TLC bounded model check) — 표준 §11 TruthLens 행 "L1 → L2"
- Concern (한 문장): 분석 1건이 진행되는 동안 관리자가 LLM/VLM 모델 구성을 교체(`PUT /ai/ollama/config`)하면, 교체 전 `model_versions` 라벨로 계산된 결정론 캐시 키에 교체 후(또는 혼합) 모델이 만든 판정이 저장·반환된다.
- Rank: blast radius **H** × concurrency **H** (`formal/CANDIDATES.md` C1)
- Checked commit: `9b7c37959e5d9565beb90aada692ea9fab21863b`

## In scope
- `detect()`의 캐시 키 스냅샷(`_mv = model_versions()`, `_cfg`, `result_cache.get`) — 첫 `await` 이전의 동기 블록 1개
- LangGraph 노드들이 `get_ollama_manager().get_vlm()/get_primary_llm()`로 **호출 시점의** `config`를 읽고 추론 RPC를 `await`하는 블록 (노드당 1개; 모델에서는 `NumCalls=2`로 VLM 노드 + LLM 노드)
- `ainvoke` 복귀 후 `_out` 구성(`model_versions=_mv`)과 `result_cache.put` — 동기 블록 1개
- 관리자 교체: `save_config()+reload_models()` — 같은 asyncio 루프의 동기 블록 1개(워커 기준 원자적, 임의의 두 await 사이에 끼어듦)
- 캐시 HIT 경로(동일 미디어 재요청) — 오염 전파 관찰용
- 워커 수 2(실코드 4), 모델 버전 2, 교체 횟수 ≤ 2

## Abstracted (버그를 숨길 수 있는 추상화 명시)
- **모델 버전 = 라벨 1개**: 실코드의 `model_versions()`는 7개 슬롯 dict이지만, 교체는 dict 전체를 바꾸는 하나의 사건으로 축약. 슬롯별 부분 교체(예: VLM만)도 dict 불일치로 동일하게 감지되므로 보존적.
- **판정 값 추상화**: 결과 내용은 "어떤 버전 집합이 생성했는가"(`used`)로만 표현. 두 버전이 우연히 같은 verdict를 내는 경우는 모델에서 구분하지 않음 → 모델의 위반은 실코드에서 *라벨 불일치*이며 verdict 차이는 재현 테스트가 보임.
- **`config_hash`의 `models_yaml_sha`**: 실코드에서 YAML 재기록으로 `config_hash`도 바뀌지만, 스냅샷은 `_mv`와 같은 블록에서 찍히므로 모델의 `snap`에 흡수.
- **캐시 저장소**: 메모리+디스크(+Redis 옵션)를 단일 원자 레지스터 `cache[label]`로 추상화. 비원자 디스크 쓰기(CANDIDATES C4)는 범위 밖.
- **단일 미디어**: 모든 요청이 같은 `media_sha256`. 서로 다른 미디어는 키가 독립이라 상호작용 없음.
- **`force_reanalyze`**: 캐시 조회만 우회하고 `put`은 그대로 수행하므로 버그 경로를 바꾸지 않음 → 미모델.
- **노드 수/병렬 노드**: 실코드는 `parallel_analysis_node`에서 여러 노드가 `asyncio.gather`로 동시에 돌지만 각각 await 경계가 있으므로 `Infer` 반복으로 충분.

## Out of scope
- 미디어 검증/디코딩(`_validate_file`, `media_validator`), 프레임 선택, 융합 수식, VerdictV2 임계값
- Celery 경로(`api/celery_tasks.py`), PostgreSQL/Redis/MinIO 실연결, 게이트웨이(NestJS) 프록시
- vLLM 엔진 전환(`INFERENCE_ENGINE`) — `inference_engine` 키도 `model_versions`에 포함되어 동일 메커니즘으로 감지되나 별도 모델링하지 않음
- 캐시 디스크 파일의 비원자 쓰기(C4), 싱글톤 이중 생성(C5)

## Tool choice & rationale
- **TLA+/TLC**: 관심사가 asyncio 이벤트 루프의 await 경계 인터리빙(캐시 채우기 vs. 구성 교체)이며, 표준 §7 "async/await 인터리빙 — 캐시 채우기 vs 무효화 경합 → TLA+"에 해당. proof-skills `CacheAside` 패턴(lease/generation 펜스)을 복사해 시작.
- Lean 4는 미설치(L3 미주장). 승격(W7)은 후속 제안으로만 기록.
- 재현: pytest + `asyncio.Event` 게이트(결정적), 실 `detect()`/`result_cache`/`OllamaModelManager`(임시 YAML) 사용, 그래프만 fake. 모델/네트워크 미사용.

## Bounds
`Workers={w1,w2}`, `Versions={v1,v2}`, `MaxSwaps=2`, `NumCalls=2`.
- MC.cfg (fix ON): 34,734 states generated, **15,856 distinct**, depth **23**, PASS
- MC_bug.cfg (fix OFF): `CacheLabelFaithful` 위반, 최소 트레이스 5 step (Init 제외)
- MC_sanity.cfg / MC_sanity_hit.cfg: 도달성 위반(정상), MC_strict.cfg: fix ON에서도 위반(최소 수정의 한계를 문서화)

## Properties (G2 수확·동결)

| ID | Property | Level | Source | Frozen |
|---|---|---|---|---|
| P1 | `CacheLabelFaithful` — `model_versions` 라벨 v로 저장된 캐시 항목은 전부 v 모델이 생성한 결과 | protocol (invariant) | `docs/VERDICT_SEMANTICS.md:75` (캐시 키 계약 "동일 입력 재분석은 저장된 결과를 비트 단위로 동일하게 반환"), `docs/ADR_INDEX.md:38,94`, `core/versioning.py:4`, `core/result_cache.py:4-5` | ✅ `tla/Properties.tla` |
| P2 | `NoUnflaggedMixedVerdict` — 클라이언트에 반환된 결과는 라벨 버전만으로 생성됐거나 `model_swap_during_run=true`로 명시 플래그됨 | protocol (invariant) | 표준 §11 TruthLens 행 "모델 버전 교체 중 혼합 판정 결과 없음", `docs/VERDICT_SEMANTICS.md` §7(감사체인에 `model_versions`, `cache_hit` 기록) | ✅ |
| P2s | `NoMixedVerdictStrict` — 플래그 여부와 무관하게 혼합 결과 반환 금지 | protocol (invariant) | 표준 §11 문구 그대로 | ✅ (fix ON에서도 **위반** — 재실행/중단 설계가 필요, HITL) |
| S1 | `SanityNoMidRunSwap` — 교체 후 put 단계 도달 불가 (**반드시 실패**) | sanity | — | — |
| S2 | `SanityNoHit` — 캐시 HIT 도달 불가 (**반드시 실패**) | sanity | — | — |
| C1 | `TypeOK` | code | 모델 자체 | — |

`hitl_approvals: ["G2: pending Brian review"]` — 동결 승인은 받지 못했으며 약화·CONSTRAINT·fairness 추가 없음.

## 2026-11-26 갱신 (F2 수정 반영)

- **In scope 추가**: `detect()` 의 재실행 루프 — 교체 감지 시 결과 폐기, 새 스냅샷 + 캐시 조회, 재실행 한도(`MaxReruns`), 명시적 판정 보류.
- **Abstracted 추가**: `MaxReruns=1`(실코드 기본 2). 판정 보류의 내용은 "모델 산출물 없음"(`returned = {}`)으로만 표현.
- **Out of scope 변경**: 캐시 디스크 파일의 비원자 쓰기(C4)는 코드에서 수정됨(모델 밖, pytest 로 검증). Celery 경로(C3)도 코드에서 수정됨(모델 밖).
- **Bounds**: `MC.cfg`(F1+F2) 20,314 states generated, **9,240 distinct**, depth 23, PASS · `MC_f1only.cfg` 34,734 / 15,856 / 23, PASS ·
  `MC_strict.cfg`(F1 만) `NoMixedVerdictStrict` 위반 · `MC_sanity_abstain.cfg`, `MC_sanity_rerun.cfg` 도달성 위반(정상).
- **Properties**: P2s `NoMixedVerdictStrict` 는 판정 보류 허용 절을 추가해 **fix ON 에서 성립**(문면 수정 — `formal/README.md` "모델 변경 보고").
  P3 `AbstainCarriesNoVerdict` 신규. S3 `SanityNoAbstain`, S4 `SanityNoSuccessfulRerun` 신규(반드시 실패).
- `hitl_approvals`: G2 재검토 필요(동결 속성 수정). G7(F2)은 2026-11-26 소유자 지시로 "재실행 후 판정 보류"로 확정.
