# formal/ — TruthLens 형식 검증 (WDLAB-STD-VERIFY-001 v1.0)

| 항목 | 값 |
|---|---|
| 적용 표준 | WDLAB Unified Proof-Skills Standard v1.0 (2026-10-29), W1 Bug hunt |
| concern | `result-cache-model-swap` — 분석 진행 중 모델 구성 교체 시 결정론 결과 캐시 오염 |
| 판정 | **FIXED** (F1), 달성 레벨 **L2** (TLA+/TLC BOUNDED-PASS) |
| 경계 | `Workers=2, Versions=2, MaxSwaps=2, NumCalls=2` → 15,856 distinct states, depth 23 |
| 신뢰 기반 | TLC 2026.10.28 (tla2tools v1.8.0) · 추상화: 모델버전 dict→라벨 1개, 캐시=원자 레지스터, 판정=사용 모델버전의 함수 (`result-cache-model-swap/SCOPE.md` "Abstracted") |
| 검사 commit | `9b7c37959e5d9565beb90aada692ea9fab21863b` |

## 무엇을 모델링했나
`TruthLensDeepfakeDetector.detect()`는 결정론 캐시 키용 `model_versions()`를 첫 `await` 이전에 스냅샷하고, LangGraph 노드들은 공유 `OllamaModelManager`에서 **호출 시점**의 모델을 가져온다. 관리자 `PUT /ai/ollama/config`(`save_config`+`reload_models`)가 같은 이벤트 루프에서 그 사이에 끼어들면, 교체 후(또는 혼합) 모델이 만든 판정이 **교체 전 라벨**로 캐시·감사기록된다. 한 번 저장되면 설정을 되돌린 뒤의 모든 동일 미디어 요청이 그 판정을 캐시 HIT로 받는다.

수정(F1): `reload_models()`가 올리는 `reload_generation` 펜스와 `model_versions()` 재스냅샷을 `ainvoke` 뒤에 비교해, 바뀌었으면 캐시에 쓰지 않고 `model_swap_during_run=true`로 플래그한다 (`evidence/patches/F1-result-cache-model-swap.diff`, 3파일 +33/−2).

## 디렉터리
```
formal/
  CANDIDATES.md                 G0 후보 6건과 순위
  findings.json                 기계 판독 결과 (F1 fixed, F2 confirmed/HITL, F3·F4 suspected 부수 관찰)
  TOOLCHAIN.lock                도구 버전 고정
  run_all.sh                    Three-Config 게이트 (기대 종료코드 단언)
  result-cache-model-swap/
    SCOPE.md  CORRESPONDENCE.md 범위·추상화·속성표 / 모델↔file:line 대응표
    tla/Spec.tla                시스템 모델 (fix toggle BugFixEnabled, 모든 action에 \* src: 주석)
    tla/Properties.tla          동결 속성 P1 CacheLabelFaithful, P2 NoUnflaggedMixedVerdict, P2s strict, sanity
    tla/MC.cfg                  fix ON  → PASS
    tla/MC_bug.cfg              fix OFF → FAIL(12)  = 버그 재현 / mutation
    tla/MC_sanity.cfg           도달성   → FAIL(12)
    tla/MC_sanity_hit.cfg       캐시 HIT 도달성 → FAIL(12)
    tla/MC_strict.cfg           §11 엄격 문구, fix ON에서도 FAIL(12) — 최소 수정의 한계 문서화 (F2, HITL)
    evidence/                   tlc_{fixed,bug,sanity,sanity_hit,strict}.log, tlc_fixed_coverage.log, mutation.log,
                                trace_*.md, test_before.log, test_after.log, test_regression_related.log, run_all.log,
                                patches/F1-result-cache-model-swap.diff, git_commit.log
  reports/2026-10-29-result-cache-model-swap.md   보고서 사본
```

## 실행
```bash
# TLC (tla2tools.jar at ~/.cache/proof-skills, Java 21) — 5개 config 기대값 단언
TLC_WORKERS=4 ./formal/run_all.sh

# 재현 테스트 (모델/네트워크 미사용; asyncio.Event 게이트로 결정적)
venv/bin/python -m pytest services/ai-core/tests/test_result_cache_model_swap.py -v
```

## 한계·주의
- PASS는 "위 경계 내 반례 없음"이며 코드 정확성 증명이 아니다. 숨길 수 있는 추상화는 `SCOPE.md`에 명시.
- F2: 교체가 감지된 실행은 캐시되지 않고 플래그되지만 **결과 자체는 반환**된다(혼합일 수 있음). 재실행/중단/HITL 큐 중 선택은 설계 결정이라 미적용(`findings.json` next_steps).
- G2 속성 동결과 G7(F2) 설계는 Brian 검토 대기(`hitl_approvals`).
- Lean 4 미설치 → L3 미주장. W7 승격은 후속 제안.
