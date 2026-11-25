---------------------------- MODULE Properties ----------------------------
(* FROZEN protocol-level properties for concern result-cache-model-swap.     *)
(* Harvested 2026-10-29 (G2).  HITL: "G2: pending Brian review".             *)
(* Do not weaken; any change must be reported as a model change (§6.3).      *)
EXTENDS Spec

\* P1 — cache label faithfulness.
\* Source: docs/VERDICT_SEMANTICS.md:75 ("결과 캐시: 키 = sha256(media_sha256 | PIPELINE_VERSION |
\*   model_versions | config_hash). 동일 입력 재분석은 저장된 결과를 비트 단위로 동일하게 반환"),
\*   docs/ADR_INDEX.md:38 (ADR 결정론), docs/ADR_INDEX.md:94 ("모델명·버전은 model_versions 로 캐시 키에 들어간다"),
\*   services/ai-core/src/core/versioning.py:4, services/ai-core/src/core/result_cache.py:4-5.
\* Meaning: a result stored under model_versions label v must have been produced
\*   entirely by models of version v — otherwise a later request configured with v
\*   is served a verdict computed by a different (or mixed) model and labelled v.
CacheLabelFaithful ==
    \A v \in Versions : cache[v] = None \/ cache[v] = {v}

\* P2 — no unflagged mixed verdict (Unified Standard §11, TruthLens row:
\*   "모델 버전 교체 중 혼합 판정 결과 없음"; docs/VERDICT_SEMANTICS.md §7 audit chain
\*   records model_versions + cache_hit per result).
\* Meaning: a result handed to a client is either produced solely by the version it
\*   is labelled with, or it is explicitly flagged (model_swap_during_run = true).
NoUnflaggedMixedVerdict ==
    \A w \in Workers : pc[w] = "done" => (flagged[w] \/ returned[w] = {snap[w]})

\* P2-strict — the §11 wording taken literally: NO mixed verdict is ever returned,
\*   flagged or not.  The minimal F1 fix (skip-cache + flag) does NOT satisfy this
\*   (MC_strict.cfg, StrictFixEnabled = FALSE, expected FAIL = F2 reproduction).
\*   MODEL CHANGE 2026-11-26 (F2 fix, reported in formal/README.md + findings.json):
\*   the fix discards a swapped run and either re-runs it or returns an explicit
\*   abstention.  An abstention hands NO model-produced verdict to the client
\*   (returned = {}), so the property now reads "a returned verdict was produced solely
\*   by the version it is labelled with, or nothing was returned (abstained)".
\*   The original conjunct `returned[w] = {snap[w]}` is unchanged for every non-abstained
\*   result; AbstainCarriesNoVerdict pins what an abstention may contain.
NoMixedVerdictStrict ==
    \A w \in Workers : pc[w] = "done" =>
        (returned[w] = {snap[w]} \/ (abstained[w] /\ returned[w] = {}))

\* P3 — an abstention carries no model output and is always flagged; a non-abstained
\*   result under the F2 fix is never flagged (flag ≙ model_swap_during_run).
AbstainCarriesNoVerdict ==
    \A w \in Workers : (pc[w] = "done" /\ abstained[w]) => (returned[w] = {} /\ flagged[w])

\* Sanity (must FAIL): the bug window — a worker reaches its cache-put step after a
\*   swap happened mid-run — is reachable in the model.
SanityNoMidRunSwap ==
    ~(\E w \in Workers : pc[w] = "put" /\ gen # snapGen[w])

\* Sanity 2 (must FAIL): a cache HIT is reachable (the cache is actually consulted).
SanityNoHit ==
    \A w \in Workers : ~hit[w]

\* Sanity 3 (must FAIL with StrictFixEnabled): the abstention path is reachable
\*   (so RerunMiss/RerunHit/Abstain are not vacuous).
SanityNoAbstain ==
    \A w \in Workers : ~abstained[w]

\* Sanity 4 (must FAIL with StrictFixEnabled): a re-run that completes normally
\*   (cached, returned, unflagged) is reachable.
SanityNoSuccessfulRerun ==
    \A w \in Workers : ~(pc[w] = "done" /\ attempt[w] > 0 /\ ~abstained[w] /\ ~hit[w])
=============================================================================
