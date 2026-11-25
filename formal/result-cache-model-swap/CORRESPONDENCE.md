# Correspondence: result-cache-model-swap

Spec commit: `9b7c37959e5d9565beb90aada692ea9fab21863b` (W1) + working-tree changes of 2026-11-26 (F2 fix; F3/F4 fixes outside the model). Paths are repo-root relative. Line numbers were **re-pinned on 2026-11-26** to the working tree that contains the F2 re-run/abstain loop (`services/ai-core/src/agents/langgraph_orchestrator.py:2250-2392`), the hardened `services/ai-core/src/api/server.py` and the CWD-independent config lookup in `services/ai-core/src/core/ollama_client.py`. Previous pin: 2026-11-16 (W6 drift check).

## Map

| Model element | Code | Kind | Abstraction | Notes |
|---|---|---|---|---|
| `active` | `services/ai-core/src/core/ollama_client.py:220-235` `OllamaModelManager.get_model_info()` ← `self.config` | variable | 7-slot dict → one label in `Versions` | shared singleton `get_ollama_manager()` (`services/ai-core/src/core/ollama_client.py:420-430`) |
| `gen` | `services/ai-core/src/core/ollama_client.py:314-321` `reload_models()` (`self.reload_generation += 1`) | variable | fencing token (F1) | |
| `swaps` | — | variable | bound only (`MaxSwaps`) | |
| `pc[w]` | `services/ai-core/src/api/tasks.py:205-240` `TaskQueue._worker` / `_process_task` → `detector.detect()` | variable | idle / infer / put / done | 4 workers in code (`services/ai-core/src/api/server.py:243`), 2 in model |
| `snap[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2254` `_mv = _model_versions()` — **re-taken at every loop iteration** (F2) | variable | cache-key label of the run that is returned | reused at `:2342` (`"model_versions": _mv`) and `:2380` (`put(cache_key, …)`) |
| `snapGen[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2255` `_gen0 = _model_generation()` | variable | F1 fence | |
| `used[w]` | result content: `module_results` / `details` produced by nodes | variable | set of versions that produced the result | reset when a run is discarded (F2); the repro records `model_versions_used` per node |
| `calls[w]` | number of nodes that fetched a model so far | variable | `NumCalls = 2` (VLM node, LLM node) | |
| `cache` | `services/ai-core/src/core/result_cache.py:39-86` `_MEM` + `logs/result_cache/<key>.json` | variable | atomic register label → producing versions | disk write is atomic since 2026-11-26 (F4: temp file + `os.replace`, `services/ai-core/src/core/result_cache.py:67-78`) |
| `returned[w]`, `hit[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2258-2265` (`cached["cache_hit"] = True; return cached`), `:2381` (`return _out`), `:2390` (abstention) | variable | what the client sees | `returned = {}` for an abstention |
| `flagged[w]` | `model_swap_during_run` — `False` on every returned run (`services/ai-core/src/agents/langgraph_orchestrator.py:2377`), `True` only on the abstention (`services/ai-core/src/agents/langgraph_orchestrator.py:2110`) | variable | | with F1 only it was `True` on a returned mixed result |
| `attempt[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2252` `_swap_attempt`, incremented at `:2392` | variable | re-runs of the current detection | bound `MaxReruns` ≙ `_model_swap_max_reruns()` (`services/ai-core/src/agents/langgraph_orchestrator.py:2074-2080`, env `TRUTHLENS_MODEL_SWAP_MAX_RERUNS`, code default 2, model 1) |
| `abstained[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2083-2125` `_model_swap_abstain_result()` (`"abstained": True`) | variable | F2 | |
| `StartHit(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2250-2265` | action | `sha256_file`, `_model_versions()`, `_config_hash()`, `result_cache_key`, `result_cache.get` — all synchronous, no `await` | one atomic block (first loop iteration) |
| `StartMiss(w)` | same block, `cached is None` branch | action | | |
| `Infer(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:564-571` (`visual_analysis_node` → `VLMAnalyzer(model_type="primary")` → `services/ai-core/src/detectors/visual/vlm_analyzer.py:43-44` `get_ollama_manager().get_vlm()` → awaited HTTP) ; `services/ai-core/src/core/ollama_client.py:169-191` `get_vlm`, `:133-149` `get_primary_llm` read `self.config` at call time | action | one node = fetch model handle + awaited RPC | `models_cache` is cleared by `reload_models`, so even cached handles are re-created from the new config |
| `PutCached(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2329-2381` build `_out` (`model_versions: _mv`) → no swap detected → `result_cache.put(cache_key, _out)` → `return _out` | action | synchronous after `await self.workflow.ainvoke` returns | |
| `PutSkipped(w)` | `formal/result-cache-model-swap/evidence/patches/F1-result-cache-model-swap.diff` (the 2026-10-29 minimal fix) | action | **F1-only model** (`StrictFixEnabled = FALSE`): skip `put`, set flag, still return | no longer present in the code — kept as the F2 bug/mutation model |
| `RerunMiss(w)` / `RerunHit(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2382-2392` (discard `_out`, `_swap_attempt += 1`) then the loop head `services/ai-core/src/agents/langgraph_orchestrator.py:2253-2265` (fresh `_mv`/`_gen0`, cache get) | action | F2: synchronous block — swap check, discard, re-snapshot and cache lookup happen without an `await` in between | a cache HIT under the new label ends the detection |
| `Abstain(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2389-2391` → `_model_swap_abstain_result()` `services/ai-core/src/agents/langgraph_orchestrator.py:2083-2125` | action | F2: re-runs exhausted | carries no `module_results` / `evidence` / score; never cached |
| `Swap` | `services/ai-core/src/api/server.py:1740-1786` `update_ollama_config` → `om.save_config(new_cfg)` (`services/ai-core/src/core/ollama_client.py:302-312`) → `om.reload_models()` (`:314-321`) | action (environment) | synchronous block on the same event loop; `agents_config.yaml` rewrite afterwards ignored | also reachable via `apply_profile()` (`services/ai-core/src/core/ollama_client.py:323-342`) |
| `Restart(w)` | `services/ai-core/src/api/tasks.py:205-240` worker loop takes the next request | action | same media re-requested | |
| `CacheLabelFaithful` | `docs/VERDICT_SEMANTICS.md:75`, `docs/ADR_INDEX.md:38,94` | invariant (frozen) | protocol level | |
| `NoUnflaggedMixedVerdict` | Unified Standard §11 (TruthLens row), `docs/VERDICT_SEMANTICS.md` §7 | invariant (frozen) | protocol level | |
| `NoMixedVerdictStrict` | Unified Standard §11 wording | invariant (frozen; **amended 2026-11-26**: abstention disjunct added) | holds with F1+F2 (`MC.cfg`), violated with F1 only (`MC_strict.cfg`) | model change reported in `formal/README.md` |
| `AbstainCarriesNoVerdict` | `services/ai-core/src/agents/langgraph_orchestrator.py:2083-2125` | invariant (new 2026-11-26) | an abstention returns nothing produced by a model and is flagged | |
| `SanityNoMidRunSwap`, `SanityNoHit`, `SanityNoAbstain`, `SanityNoSuccessfulRerun` | — | sanity | must fail | |

## Assumptions

- A1: `PUT /ai/ollama/config` and the TaskQueue workers run on the **same** asyncio event loop (`services/ai-core/src/api/server.py:239-248` starts workers with `asyncio.create_task`), so `save_config()+reload_models()` is atomic with respect to a worker but can land at any `await`. A thread-based deployment would make `Swap` interleave *inside* `Infer`, which is strictly worse — the model is conservative.
- A2: Every node obtains its model through the shared `get_ollama_manager()` singleton (`services/ai-core/src/detectors/visual/vlm_analyzer.py:43`, `services/ai-core/src/agents/langgraph_orchestrator.py:564-571`); no node pins a model handle for the whole run.
- A3: `result_cache` behaves as a single atomic key→value register (memory and disk are written together, `services/ai-core/src/core/result_cache.py:57-86`; the disk write is atomic since 2026-11-26).
- A4: The verdict is a function of the model versions actually used (the determinism contract, `docs/VERDICT_SEMANTICS.md` §6). If two versions produced bit-identical results the label mismatch would be harmless in practice but still violates P1.
- A5: `_model_versions()` cannot raise between the two snapshots in a way that returns `{}` only once (it catches all exceptions and returns `{}`; both snapshots would then be `{}` and the generation counter still fences).

## Granularity

One action = one await-free block of the asyncio event loop. Places where the model merges steps the code performs separately:
- `StartMiss`/`StartHit` merge `sha256_file` (blocking file read), two hash computations and `result_cache.get` — all synchronous, nothing can interleave.
- `Infer` merges "read `self.config`", "construct `ChatOllama`", and the awaited RPC. The RPC await is where `Swap` can land; the model places `Swap` *between* `Infer`s, which is equivalent because the model handle is read before the await.
- `PutCached` merges `convert_to_serializable(...)` and `result_cache.put` — synchronous.
- `Swap` merges the YAML write, `models_cache.clear()`, `_load_config()` — synchronous.
- `RerunMiss`/`RerunHit`/`Abstain` (2026-11-26) merge the post-run swap check, the discard of `_out`, the increment of the attempt counter and — for the re-runs — the next loop head (snapshot + cache get). All of it is synchronous code between two `await self.workflow.ainvoke(...)` calls.
- A6 (2026-11-26): the model bounds `MaxReruns = 1` while the code default is 2; a larger bound only adds re-run iterations of the same shape (the abstention path is reached with `MaxSwaps ≥ MaxReruns + 1`).
