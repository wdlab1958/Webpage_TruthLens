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
EXTENDS Integers, FiniteSets

CONSTANTS
    Workers,        \* TaskQueue workers (api/tasks.py: max_workers=4, model 2)
    Versions,       \* model-version labels (e.g. gemma3:4b vs llava:7b), model 2
    None,           \* model value: "no snapshot" / "no cache entry"
    MaxSwaps,       \* bound on PUT /ai/ollama/config calls
    NumCalls,       \* inference calls per detection (VLM node + LLM node), model 2
    BugFixEnabled   \* fix toggle (generation fence at cache put)

ASSUME None \notin Versions
ASSUME MaxSwaps \in Nat /\ NumCalls \in Nat /\ NumCalls >= 1

VARIABLES
    active,    \* OllamaModelManager.config → model slot currently configured
    gen,       \* reload generation (fix: OllamaModelManager.reload_generation)
    swaps,     \* swaps performed so far (bound only)
    pc,        \* per-worker program counter
    snap,      \* per-worker _mv snapshot = cache-key label (detect L2196)
    snapGen,   \* per-worker generation at snapshot (fix)
    used,      \* per-worker set of versions actually used by inference calls
    calls,     \* per-worker inference calls performed in this run
    cache,     \* result cache: label -> set of producing versions, or None
    returned,  \* per-worker set of versions that produced the result handed to the client
    hit,       \* per-worker: result came from the cache
    flagged    \* per-worker: result carries model_swap_during_run = TRUE (fix)

vars == <<active, gen, swaps, pc, snap, snapGen, used, calls, cache, returned, hit, flagged>>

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

----------------------------------------------------------------------------
(* Worker actions — TruthLensDeepfakeDetector.detect()                        *)

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2195-2206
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
    /\ UNCHANGED <<active, gen, swaps, cache>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2195-2206
\* same block, cache MISS: _mv is frozen here and reused verbatim at put time (L2283, L2311)
StartMiss(w) ==
    /\ pc[w] = "idle" /\ cache[active] = None
    /\ snap' = [snap EXCEPT ![w] = active]
    /\ snapGen' = [snapGen EXCEPT ![w] = gen]
    /\ used' = [used EXCEPT ![w] = {}]
    /\ calls' = [calls EXCEPT ![w] = 0]
    /\ hit' = [hit EXCEPT ![w] = FALSE]
    /\ flagged' = [flagged EXCEPT ![w] = FALSE]
    /\ pc' = [pc EXCEPT ![w] = "infer"]
    /\ UNCHANGED <<active, gen, swaps, cache, returned>>

\* src: services/ai-core/src/core/ollama_client.py:161-183 (get_vlm reads self.config at call time)
\* src: services/ai-core/src/core/ollama_client.py:125-140 (get_primary_llm, same shape)
\* src: services/ai-core/src/agents/langgraph_orchestrator.py:564-571 (visual_analysis_node → VLMAnalyzer → get_vlm → awaited HTTP call)
\* One Infer = one node's "fetch model handle, await the inference RPC" block.
Infer(w) ==
    /\ pc[w] = "infer" /\ calls[w] < NumCalls
    /\ used' = [used EXCEPT ![w] = used[w] \cup {active}]
    /\ calls' = [calls EXCEPT ![w] = calls[w] + 1]
    /\ pc' = [pc EXCEPT ![w] = (IF calls[w] + 1 = NumCalls THEN "put" ELSE "infer")]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, cache, returned, hit, flagged>>

\* Fix predicate: the reload generation moved since the snapshot
\* (code also compares model_versions() dicts; the generation subsumes A→B→A swaps).
SwapDetected(w) == gen # snapGen[w]

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2267-2312
\* build _out with "model_versions": _mv (the OLD snapshot) and result_cache.put(cache_key, _out)
PutCached(w) ==
    /\ pc[w] = "put"
    /\ ~(BugFixEnabled /\ SwapDetected(w))
    /\ cache' = [cache EXCEPT ![snap[w]] = used[w]]
    /\ returned' = [returned EXCEPT ![w] = used[w]]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, hit, flagged>>

\* src: services/ai-core/src/agents/langgraph_orchestrator.py:2310-2311 (fix branch)
\* fix: swap detected after ainvoke → skip result_cache.put, set model_swap_during_run = true
PutSkipped(w) ==
    /\ pc[w] = "put"
    /\ BugFixEnabled /\ SwapDetected(w)
    /\ returned' = [returned EXCEPT ![w] = used[w]]
    /\ flagged' = [flagged EXCEPT ![w] = TRUE]
    /\ pc' = [pc EXCEPT ![w] = "done"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, cache, hit>>

\* src: services/ai-core/src/api/tasks.py:206-236 (TaskQueue._worker loop picks the next request)
\* The same worker slot serves a later request for the same media (enables a later cache HIT).
Restart(w) ==
    /\ pc[w] = "done"
    /\ pc' = [pc EXCEPT ![w] = "idle"]
    /\ UNCHANGED <<active, gen, swaps, snap, snapGen, used, calls, cache, returned, hit, flagged>>

----------------------------------------------------------------------------
(* Environment action — admin model swap                                     *)

\* src: services/ai-core/src/api/server.py:1565-1611 (PUT /ai/ollama/config → om.save_config(new_cfg); om.reload_models())
\* src: services/ai-core/src/core/ollama_client.py:294-311 (config.update + yaml dump; models_cache.clear(); config reload)
\* Synchronous block on the same event loop: atomic w.r.t. workers, but may land between any two of their awaits.
Swap ==
    /\ swaps < MaxSwaps
    /\ \E v \in Versions \ {active} : active' = v
    /\ gen' = gen + 1
    /\ swaps' = swaps + 1
    /\ UNCHANGED <<pc, snap, snapGen, used, calls, cache, returned, hit, flagged>>

----------------------------------------------------------------------------
Next ==
    \/ Swap
    \/ \E w \in Workers :
        StartHit(w) \/ StartMiss(w) \/ Infer(w) \/ PutCached(w) \/ PutSkipped(w) \/ Restart(w)

Spec == Init /\ [][Next]_vars

\* Readable traces (ALIAS)
Alias == [ active |-> active, gen |-> gen, pc |-> pc, snap |-> snap, used |-> used,
           cache |-> cache, returned |-> returned, flagged |-> flagged ]
=============================================================================
