------------------------------- MODULE Spec -------------------------------
(* TruthLens — concern: result-cache-model-swap                                *)
(*                                                                            *)
(* TruthLensDeepfakeDetector.detect() snapshots model_versions() for the      *)
(* deterministic result-cache key BEFORE `await self.workflow.ainvoke(...)`.   *)
(* Every LangGraph node then fetches its LLM/VLM from the shared               *)
(* OllamaModelManager singleton AT CALL TIME (get_vlm()/get_primary_llm()      *)
(* read self.config).  The admin endpoint PUT /ai/ollama/config runs           *)
(* save_config()+reload_models() on the same asyncio loop, so it can fire      *)
(* between any two awaits of a running detection.  After ainvoke returns the   *)
(* result is written to the cache under the OLD label (model_versions=_mv).    *)
(*                                                                            *)
(* Modeling rule: one action = one await-free block of the asyncio event loop. *)
(* Pattern copied from proof-skills CacheAside (lease/generation fence).       *)
(* BugFixEnabled = TRUE models the fix: re-read the reload generation and the  *)
(* model-version snapshot after ainvoke; if either changed, do not cache and   *)
(* flag the result (model_swap_during_run = true).                            *)
(* StrictFixEnabled = TRUE models the F2 fix (2026-11-26): a swapped run is    *)
(* DISCARDED instead of returned; the pipeline is re-run under a fresh         *)
(* snapshot at most MaxReruns times, after which detect() returns an explicit  *)
(* abstention that carries no model output.                                   *)
EXTENDS Integers, FiniteSets

CONSTANTS
    Workers,        \* TaskQueue workers (api/tasks.py: max_workers=4, model 2)
    Versions,       \* model-version labels (e.g. gemma3:4b vs llava:7b), model 2
    None,           \* model value: "no snapshot" / "no cache entry"
    MaxSwaps,       \* bound on PUT /ai/ollama/config calls
    NumCalls,       \* inference calls per detection (VLM node + LLM node), model 2
    BugFixEnabled,  \* fix toggle F1 (generation fence at cache put)
    StrictFixEnabled, \* fix toggle F2 (discard + re-run / abstain instead of returning a flagged mixed result)
    MaxReruns       \* F2: re-runs per detection (TRUTHLENS_MODEL_SWAP_MAX_RERUNS, code default 2, model 1)

ASSUME None \notin Versions
ASSUME MaxSwaps \in Nat /\ NumCalls \in Nat /\ NumCalls >= 1
ASSUME MaxReruns \in Nat
ASSUME StrictFixEnabled => BugFixEnabled   \* F2 builds on the F1 fence

VARIABLES
    active,    \* OllamaModelManager.config → model slot currently configured
    gen,       \* reload generation (fix: OllamaModelManager.reload_generation)
    swaps,     \* swaps performed so far (bound only)
    pc,        \* per-worker program counter
    snap,      \* per-worker _mv snapshot = cache-key label (detect L2254)
    snapGen,   \* per-worker generation at snapshot (fix)
    used,      \* per-worker set of versions actually used by inference calls
    calls,     \* per-worker inference calls performed in this run
    cache,     \* result cache: label -> set of producing versions, or None
    returned,  \* per-worker set of versions that produced the result handed to the client
    hit,       \* per-worker: result came from the cache
    flagged,   \* per-worker: result carries model_swap_during_run = TRUE (fix)
    attempt,   \* per-worker: re-runs performed for the current detection (F2)
    abstained  \* per-worker: detect() returned the explicit abstention (F2)

vars == <<active, gen, swaps, pc, snap, snapGen, used, calls, cache, returned, hit, flagged, attempt, abstained>>

PCs == {"idle", "infer", "put", "done"}

TypeOK ==
    /\ active \in Versions
    /\ gen \in 0..MaxSwaps
    /\ swaps \in 0..MaxSwaps
    /\ pc \in [Workers -> PCs]
    /\ snap \in [Workers -> Versions \cup {None}]
    /\ snapGen \in [Workers -> 0..MaxSwaps]
    /\ used \in [Workers -> SUBSET Versions]
    /\ calls \in [Workers -> 0..NumCalls]
    /\ cache \in [Versions -> (SUBSET Versions) \cup {None}]
    /\ returned \in [Workers -> SUBSET Versions]
    /\ hit \in [Workers -> BOOLEAN]
    /\ flagged \in [Workers -> BOOLEAN]
    /\ attempt \in [Workers -> 0..MaxReruns]
    /\ abstained \in [Workers -> BOOLEAN]

Init ==
    /\ active \in Versions
    /\ gen = 0
    /\ swaps = 0
    /\ pc = [w \in Workers |-> "idle"]
    /\ snap = [w \in Workers |-> None]
    /\ snapGen = [w \in Workers |-> 0]
    /\ used = [w \in Workers |-> {}]
    /\ calls = [w \in Workers |-> 0]
    /\ cache = [v \in Versions |-> None]
    /\ returned = [w \in Workers |-> {}]
    /\ hit = [w \in Workers |-> FALSE]
    /\ flagged = [w \in Workers |-> FALSE]
    /\ attempt = [w \in Workers |-> 0]
    /\ abstained = [w \in Workers |-> FALSE]

----------------------------------------------------------------------------
(* Worker actions — TruthLensDeepfakeDetector.detect()                        *)

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2250-2265
\* sha256_file → _model_versions() → _config_hash() → result_cache_key → result_cache.get
\* (all synchronous; cache HIT returns the stored result labelled with the current versions)
StartHit(w) ==
    /\ pc[w] = "idle" /\ cache[active] # None
    /\ snap' = [snap EXCEPT ![w] = active]
    /\ snapGen' = [snapGen EXCEPT ![w] = gen]
    /\ used' = [used EXCEPT ![w] = {}]
    /\ calls' = [calls EXCEPT ![w] = 0]
    /\ returned' = [returned EXCEPT ![w] = cache[active]]
    /\ hit' = [hit EXCEPT ![w] = TRUE]
    /\ flagged' = [flagged EXCEPT ![w] = FALSE]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ attempt' = [attempt EXCEPT ![w] = 0]
    /\ abstained' = [abstained EXCEPT ![w] = FALSE]
    /\ UNCHANGED <<active, gen, swaps, cache>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2250-2265
\* same block, cache MISS: _mv is frozen here and reused verbatim at put time (L2342, L2380)
StartMiss(w) ==
    /\ pc[w] = "idle" /\ cache[active] = None
    /\ snap' = [snap EXCEPT ![w] = active]
    /\ snapGen' = [snapGen EXCEPT ![w] = gen]
    /\ used' = [used EXCEPT ![w] = {}]
    /\ calls' = [calls EXCEPT ![w] = 0]
    /\ hit' = [hit EXCEPT ![w] = FALSE]
    /\ flagged' = [flagged EXCEPT ![w] = FALSE]
    /\ pc' = [pc EXCEPT ![w] = "infer"]
    /\ attempt' = [attempt EXCEPT ![w] = 0]
    /\ abstained' = [abstained EXCEPT ![w] = FALSE]
    /\ UNCHANGED <<active, gen, swaps, cache, returned>>

\* src: services/ai-core/src/core/ollama_client.py:169-191 (get_vlm reads self.config at call time)
\* src: services/ai-core/src/core/ollama_client.py:133-149 (get_primary_llm, same shape)
\* src: services/ai-core/src/agents/langgraph_orchestrator.py:564-571 (visual_analysis_node → VLMAnalyzer → get_vlm → awaited HTTP call)
\* One Infer = one node's "fetch model handle, await the inference RPC" block.
Infer(w) ==
    /\ pc[w] = "infer" /\ calls[w] < NumCalls
    /\ used' = [used EXCEPT ![w] = used[w] \cup {active}]
    /\ calls' = [calls EXCEPT ![w] = calls[w] + 1]
    /\ pc' = [pc EXCEPT ![w] = (IF calls[w] + 1 = NumCalls THEN "put" ELSE "infer")]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, cache, returned, hit, flagged, attempt, abstained>>

\* Fix predicate: the reload generation moved since the snapshot
\* (code also compares model_versions() dicts; the generation subsumes A→B→A swaps).
SwapDetected(w) == gen # snapGen[w]

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2329-2381
\* build _out with "model_versions": _mv (the OLD snapshot) and result_cache.put(cache_key, _out)
PutCached(w) ==
    /\ pc[w] = "put"
    /\ ~(BugFixEnabled /\ SwapDetected(w))
    /\ cache' = [cache EXCEPT ![snap[w]] = used[w]]
    /\ returned' = [returned EXCEPT ![w] = used[w]]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, hit, flagged, attempt, abstained>>

\* src: formal/result-cache-model-swap/evidence/patches/F1-result-cache-model-swap.diff:1-80 (the 2026-10-29 minimal fix; superseded in the code by F2)
\* F1-only behaviour (StrictFixEnabled = FALSE): swap detected after ainvoke → skip result_cache.put,
\* set model_swap_during_run = true, but STILL RETURN the possibly-mixed result.  Kept as the F2 bug model.
PutSkipped(w) ==
    /\ pc[w] = "put"
    /\ BugFixEnabled /\ ~StrictFixEnabled /\ SwapDetected(w)
    /\ returned' = [returned EXCEPT ![w] = used[w]]
    /\ flagged' = [flagged EXCEPT ![w] = TRUE]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, cache, hit, attempt, abstained>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2382-2392 (F2: discard `_out`, loop back)
\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2253-2265 (loop head: fresh _mv/_gen0 snapshot + result_cache.get)
\* F2: the swapped run is discarded (nothing returned, nothing cached) and the loop head runs again in the
\* same await-free block: fresh snapshot, cache MISS → run the pipeline again.
RerunMiss(w) ==
    /\ pc[w] = "put"
    /\ StrictFixEnabled /\ SwapDetected(w) /\ attempt[w] < MaxReruns
    /\ cache[active] = None
    /\ attempt' = [attempt EXCEPT ![w] = attempt[w] + 1]
    /\ snap' = [snap EXCEPT ![w] = active]
    /\ snapGen' = [snapGen EXCEPT ![w] = gen]
    /\ used' = [used EXCEPT ![w] = {}]
    /\ calls' = [calls EXCEPT ![w] = 0]
    /\ pc' = [pc EXCEPT ![w] = "infer"]
    /\ UNCHANGED <<active, gen, swaps, cache, returned, hit, flagged, abstained>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2253-2265 (loop head, cache HIT under the fresh label)
RerunHit(w) ==
    /\ pc[w] = "put"
    /\ StrictFixEnabled /\ SwapDetected(w) /\ attempt[w] < MaxReruns
    /\ cache[active] # None
    /\ attempt' = [attempt EXCEPT ![w] = attempt[w] + 1]
    /\ snap' = [snap EXCEPT ![w] = active]
    /\ snapGen' = [snapGen EXCEPT ![w] = gen]
    /\ used' = [used EXCEPT ![w] = {}]
    /\ calls' = [calls EXCEPT ![w] = 0]
    /\ returned' = [returned EXCEPT ![w] = cache[active]]
    /\ hit' = [hit EXCEPT ![w] = TRUE]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, cache, flagged, abstained>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2083-2125 (_model_swap_abstain_result: no module output, never cached)
\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2389-2391 (re-runs exhausted → abstain)
Abstain(w) ==
    /\ pc[w] = "put"
    /\ StrictFixEnabled /\ SwapDetected(w) /\ attempt[w] = MaxReruns
    /\ returned' = [returned EXCEPT ![w] = {}]
    /\ flagged' = [flagged EXCEPT ![w] = TRUE]
    /\ abstained' = [abstained EXCEPT ![w] = TRUE]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, cache, hit, attempt>>

\* src: services/ai-core/src/api/tasks.py:206-236 (TaskQueue._worker loop picks the next request)
\* The same worker slot serves a later request for the same media (enables a later cache HIT).
Restart(w) ==
    /\ pc[w] = "done"
    /\ pc' = [pc EXCEPT ![w] = "idle"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, cache, returned, hit, flagged, attempt, abstained>>

----------------------------------------------------------------------------
(* Environment action — admin model swap                                     *)

\* src: services/ai-core/src/api/server.py:1740-1786 (PUT /ai/ollama/config → om.save_config(new_cfg); om.reload_models())
\* src: services/ai-core/src/core/ollama_client.py:302-321 (config.update + yaml dump; models_cache.clear(); config reload)
\* Synchronous block on the same event loop: atomic w.r.t. workers, but may land between any two of their awaits.
Swap ==
    /\ swaps < MaxSwaps
    /\ \E v \in Versions \ {active} : active' = v
    /\ gen' = gen + 1
    /\ swaps' = swaps + 1
    /\ UNCHANGED <<pc, snap, snapGen, used, calls, cache, returned, hit, flagged, attempt, abstained>>

----------------------------------------------------------------------------
Next ==
    \/ Swap
    \/ \E w \in Workers :
        \/ StartHit(w) \/ StartMiss(w) \/ Infer(w) \/ PutCached(w) \/ PutSkipped(w)
        \/ RerunMiss(w) \/ RerunHit(w) \/ Abstain(w) \/ Restart(w)

Spec == Init /\ [][Next]_vars

\* Readable traces (ALIAS)
Alias == [ active |-> active, gen |-> gen, pc |-> pc, snap |-> snap, used |-> used,
           cache |-> cache, returned |-> returned, flagged |-> flagged,
           attempt |-> attempt, abstained |-> abstained ]
=============================================================================
