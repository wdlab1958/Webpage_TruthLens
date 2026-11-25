# formal/ — TruthLens 형식 검증 (WDLAB-STD-VERIFY-001 v1.0)

| 항목 | 값 |
|---|---|
| 적용 표준 | WDLAB Unified Proof-Skills Standard v1.0 (2026-10-29), W1 Bug hunt |
| concern | `result-cache-model-swap` — 분석 진행 중 모델 구성 교체 시 결정론 결과 캐시 오염 |
| 판정 | **FIXED** (F1 2026-10-29 · **F2·F3·F4 2026-11-26**), 달성 레벨 **L2** (TLA+/TLC BOUNDED-PASS) |
| 경계 | `Workers=2, Versions=2, MaxSwaps=2, NumCalls=2, MaxReruns=1` → **9,240 distinct states, depth 23** (F1+F2 모델, 2026-11-26). F1 만 적용한 모델(`MC_f1only.cfg`)은 2026-10-29 와 동일하게 15,856 distinct states |
| 신뢰 기반 | TLC 2026.10.28 (tla2tools v1.8.0; 2026-11-26 실행은 OpenJDK 21.0.13.1) · 추상화: 모델버전 dict→라벨 1개, 캐시=원자 레지스터, 판정=사용 모델버전의 함수 (`result-cache-model-swap/SCOPE.md` "Abstracted") |
| 검사 commit | `9b7c37959e5d9565beb90aada692ea9fab21863b` (F1) · F2~F4 는 2026-11-26 작업 트리(미커밋, HEAD `cf5041c` 위) |

## 무엇을 모델링했나
`TruthLensDeepfakeDetector.detect()`는 결정론 캐시 키용 `model_versions()`를 첫 `await` 이전에 스냅샷하고, LangGraph 노드들은 공유 `OllamaModelManager`에서 **호출 시점**의 모델을 가져온다. 관리자 `PUT /ai/ollama/config`(`save_config`+`reload_models`)가 같은 이벤트 루프에서 그 사이에 끼어들면, 교체 후(또는 혼합) 모델이 만든 판정이 **교체 전 라벨**로 캐시·감사기록된다. 한 번 저장되면 설정을 되돌린 뒤의 모든 동일 미디어 요청이 그 판정을 캐시 HIT로 받는다.

수정(F1): `reload_models()`가 올리는 `reload_generation` 펜스와 `model_versions()` 재스냅샷을 `ainvoke` 뒤에 비교해, 바뀌었으면 캐시에 쓰지 않고 `model_swap_during_run=true`로 플래그한다 (`evidence/patches/F1-result-cache-model-swap.diff`, 3파일 +33/−2).

## 2026-11-26 갱신 — F2·F3·F4 수정

| 발견 | 2026-10-29 상태 | 2026-11-26 상태 | 수정 | 근거 |
|---|---|---|---|---|
| **F2** 교체가 끼어든 실행이 플래그만 달고 반환됨(혼합 판정) | confirmed (HITL 보류) | **fixed** | `detect()` 가 교체 감지 시 결과를 **폐기**하고 새 스냅샷으로 재실행(`TRUTHLENS_MODEL_SWAP_MAX_RERUNS`, 기본 2회), 계속 교체되면 모델 출력이 전혀 없는 **명시적 판정 보류**(`abstained=true`, `abstain_reason=MODEL_SWAP_DURING_RUN`)를 반환. 캐시에는 쓰지 않음 | `MC.cfg` PASS(엄격 속성 포함) · `MC_strict.cfg`(F1 만 적용) FAIL(12) · pytest `test_F2_*` 수정 전 3 FAIL → 수정 후 PASS |
| **F3** Celery 재시도 `FAILED→DONE`, 재전달 시 감사·결과 행 중복 | suspected | **fixed** (재현됨) | 작업 상태 단조화(재시도 가능 실패는 PROCESSING 유지, 최종 실패만 FAILED), 작업 단위 멱등(종결 상태 재분석·덮어쓰기 금지, `ANALYSIS_COMPLETE` 1회) | pytest `test_celery_retry_idempotency.py` 수정 전 3 FAIL → 수정 후 3 PASS. **한계: Celery·DB 를 인메모리 fake 로 대체한 재현 — 실제 브로커/PostgreSQL 대상 실행은 아님** |
| **F4** 결과 캐시 비원자 디스크 쓰기 | suspected | **fixed** (재현됨) | 임시 파일 + fsync + `os.replace` | pytest `test_result_cache_atomic_write.py` 수정 전 2 FAIL → 수정 후 PASS |

증거: `result-cache-model-swap/evidence/{run_all_20261126.log, tlc_MC_20261126.log, tlc_MC_f1only_20261126.log, tlc_MC_strict_20261126.log, tlc_MC_sanity_abstain_20261126.log, tlc_MC_sanity_rerun_20261126.log, test_before_F2_F3_F4_20261126.log, test_after_F2_F3_F4_20261126.log}`.

### 모델 변경 보고 (§6.3) — 동결 속성 수정 1건, 추가 1건

* `NoMixedVerdictStrict` (동결) 에 **판정 보류 허용 절**을 추가했다:
  `pc[w]="done" => (returned[w] = {snap[w]} \/ (abstained[w] /\ returned[w] = {}))`.
  원래 절 `returned[w] = {snap[w]}` 은 판정 보류가 아닌 모든 결과에 그대로 적용된다. 판정 보류는 모델이 만든 내용을 하나도 반환하지 않으므로
  "혼합 판정 결과 없음"의 문언을 약화하지 않는다고 판단했으나, **동결 속성의 문면을 바꾼 것이므로 G2 검토 대상**이다.
* 새 불변식 `AbstainCarriesNoVerdict`: 판정 보류는 `returned = {}` 이고 플래그가 서 있다.
* 새 상수 `StrictFixEnabled`(F2 토글), `MaxReruns`; 새 변수 `attempt`, `abstained`; 새 action `RerunMiss`, `RerunHit`, `Abstain`.
  `PutSkipped` 는 F1 만 적용한 모델(`StrictFixEnabled=FALSE`)에서만 켜지며 F2 의 버그 재현/뮤테이션 역할을 한다.
* config: `MC.cfg`(F1+F2, 4개 불변식 + TypeOK) · `MC_f1only.cfg`(신규, 2026-10-29 결과의 회귀 가드) · `MC_strict.cfg`(의미 변경: F1 만 적용 → 엄격 속성 위반 기대) ·
  `MC_sanity_abstain.cfg`, `MC_sanity_rerun.cfg`(신규 도달성). `run_all.sh` 는 8개 config 의 기대 종료코드를 단언한다.
* 하지 않은 것: 확장 모델의 `-coverage` 통계 재수집, 신규 config 의 `trace_*.md` 작성, Lean 승격.

## 디렉터리
```
formal/
  CANDIDATES.md                 G0 후보 6건과 순위
  findings.json                 기계 판독 결과 (F1~F4 fixed — F2·F3·F4 는 2026-11-26)
  TOOLCHAIN.lock                도구 버전 고정
  run_all.sh                    Three-Config 게이트 (기대 종료코드 단언)
  result-cache-model-swap/
    SCOPE.md  CORRESPONDENCE.md 범위·추상화·속성표 / 모델↔file:line 대응표
    tla/Spec.tla                시스템 모델 (fix toggle BugFixEnabled, 모든 action에 \* src: 주석)
    tla/Properties.tla          동결 속성 P1 CacheLabelFaithful, P2 NoUnflaggedMixedVerdict, P2s strict, sanity
    tla/MC.cfg                  F1+F2 fix ON → PASS (P1, P2, P2-strict, P3)
    tla/MC_f1only.cfg           F1 fix 만 → PASS (P1, P2) — 2026-10-29 결과 회귀 가드
    tla/MC_bug.cfg              fix OFF → FAIL(12)  = 버그 재현 / mutation
    tla/MC_sanity.cfg           도달성   → FAIL(12)
    tla/MC_sanity_hit.cfg       캐시 HIT 도달성 → FAIL(12)
    tla/MC_strict.cfg           §11 엄격 문구, F1 fix 만 적용 시 FAIL(12) — F2 버그 재현 / F2 수정의 뮤테이션
    tla/MC_sanity_abstain.cfg   판정 보류 도달성 → FAIL(12)
    tla/MC_sanity_rerun.cfg     정상 완료되는 재실행 도달성 → FAIL(12)
    evidence/                   tlc_{fixed,bug,sanity,sanity_hit,strict}.log, tlc_fixed_coverage.log, mutation.log,
                                trace_*.md, test_before.log, test_after.log, test_regression_related.log, run_all.log,
                                patches/F1-result-cache-model-swap.diff, git_commit.log
  reports/2026-10-29-result-cache-model-swap.md   보고서 사본
```

## 실행
```bash
# TLC (tla2tools.jar at ~/.cache/proof-skills, Java 21) — 8개 config 기대값 단언
TLC_WORKERS=4 ./formal/run_all.sh

# 재현 테스트 (모델/네트워크 미사용; asyncio.Event 게이트로 결정적) — F1·F2, F3, F4
cd services/ai-core && ../../venv/bin/python -m pytest tests/test_result_cache_model_swap.py tests/test_celery_retry_idempotency.py tests/test_result_cache_atomic_write.py -v
```

## CI (W5/W6) — 2026-11-16 등록
- 워크플로: `.github/workflows/formal.yml` (name `formal-verification`, 기존 `ci.yml`과 독립). 정책 **fail-closed** — 어느 job이든 실패하면 머지 차단.
- 트리거: `formal/**` 및 CORRESPONDENCE.md 대상 소스(`services/ai-core/src/agents/langgraph_orchestrator.py`, `core/{ollama_client,result_cache,versioning}.py`, `api/{server,tasks}.py`, `detectors/visual/vlm_analyzer.py`, `docs/VERDICT_SEMANTICS.md`, `docs/ADR_INDEX.md`) 변경 PR / `main` push, nightly `17 18 * * *` UTC(03:17 KST), 수동 `workflow_dispatch`.
- job `three-config-gate` (≤30분, `TLC_WORKERS=2`): `formal/ci/setup_tla.sh`로 TOOLCHAIN.lock의 tla2tools v1.8.0 + CommunityModules를 `$PROOF_SKILLS_TOOLS`(workspace 캐시)에 받고 `formal/run_all.sh`가 8개 config 기대 종료코드(MC=0, MC_f1only=0, MC_bug/MC_strict/MC_sanity/MC_sanity_hit/MC_sanity_abstain/MC_sanity_rerun=12)를 단언 (2026-11-26 이전: 5개). 하나라도 어긋나면 FAIL — 동결 속성 P1/P2가 깨졌거나(MC), 버그 재현·도달성이 사라졌거나(sanity/bug가 PASS로 바뀜) 둘 다 회귀로 본다. `.tlc-out/**/tlc.log`·`evidence/*.log`를 artifact로 14일 보관.
- job `drift-check` (W6, ≤10분): `python3 formal/tools/correspondence_check.py formal/ --root .` — Spec.tla `\* src:` 태그와 CORRESPONDENCE.md의 `file:line` 셀이 저장소 루트 기준으로 실제 파일·줄 범위에 해당하는지 검사(0 broken 필요). PR에서는 `--since origin/<base>`로 **대응표가 가리키는 소스가 바뀐 파일 목록**을 추가 출력 → 리뷰어는 모델/대응표 갱신 여부를 확인한다. 포인터를 지워서 통과시키지 말 것.
- 로컬 재실행(CI와 동일):
  ```bash
  export PROOF_SKILLS_TOOLS=$(mktemp -d) && bash formal/ci/setup_tla.sh \
    && TLC_WORKERS=2 FORMAL_SKIP_TESTS=1 bash formal/run_all.sh          # exit 0 기대
  /usr/bin/python3 formal/tools/correspondence_check.py formal/ --root .   # "… 0 broken" 기대
  ```
  최근 로컬 시뮬레이션: `result-cache-model-swap/evidence/ci_sim_run_all.log`, `evidence/ci_drift_check.log` (2026-11-16, 35 pointers / 7 files / 0 broken).
- 도구 사본: `formal/ci/setup_tla.sh`, `formal/tools/{tlc.sh,parse_tlc_trace.py,correspondence_check.py}` — proof-skills v0.1.1 (MIT).
- 주의: v1.8.0 GitHub 릴리스는 rolling pre-release라 실제 TLC 빌드(예: 2026.11.15)가 TOOLCHAIN.lock의 2026.10.28과 다를 수 있다; 상태 수·종료코드가 기대값과 같으면 게이트는 유효하고, 실제 빌드는 CI 로그 첫 줄에 기록된다.

## 한계·주의
- PASS는 "위 경계 내 반례 없음"이며 코드 정확성 증명이 아니다. 숨길 수 있는 추상화는 `SCOPE.md`에 명시.
- F2 (2026-11-26 수정): 교체가 감지된 실행은 더 이상 반환되지 않는다 — 폐기 후 재실행, 재실행 한도 초과 시 명시적 판정 보류. 재실행으로 지연이 최대 3배가 될 수 있다.
- F3 의 재현은 fake 기반이다(실 브로커/DB 미사용). CI 워크플로(`.github/workflows/formal.yml`)는 `run_all.sh` 만 호출하므로 수정 없이 8개 config 를 실행하지만, **GitHub Actions 에서 실제로 돌려 본 것은 아니다**(로컬 실행만).
- G2 속성 동결(2026-11-26 의 `NoMixedVerdictStrict` 수정 포함)은 Brian 검토 대기(`hitl_approvals`). G7(F2) 설계는 2026-11-26 소유자 하드닝 지시에 따라 "재실행 후 판정 보류"로 확정·구현.
- Lean 4 미설치 → L3 미주장. W7 승격은 후속 제안.
