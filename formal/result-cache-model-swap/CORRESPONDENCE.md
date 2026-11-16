# Correspondence: result-cache-model-swap

Spec commit: `9b7c37959e5d9565beb90aada692ea9fab21863b` (W1). Paths are repo-root relative; line numbers were re-pinned on 2026-11-16 (W6 drift check, `formal/tools/correspondence_check.py`) to the **patched** tree (`fcf5de3`+): the F1 patch added lines 2197 and 2311-2324 of `services/ai-core/src/agents/langgraph_orchestrator.py`, 39-40/314 of `services/ai-core/src/core/ollama_client.py`, 81-91 of `services/ai-core/src/core/versioning.py`.

## Map

| Model element | Code | Kind | Abstraction | Notes |
|---|---|---|---|---|
| `active` | `services/ai-core/src/core/ollama_client.py:216-231` `OllamaModelManager.get_model_info()` ← `self.config` | variable | 7-slot dict → one label in `Versions` | shared singleton `get_ollama_manager()` (`services/ai-core/src/core/ollama_client.py:416-427`) |
| `gen` | `services/ai-core/src/core/ollama_client.py:310-317` `reload_models()` (patch: `self.reload_generation += 1`) | variable | fencing token; absent before the patch (fix OFF ≙ never read) | |
| `swaps` | — | variable | bound only (`MaxSwaps`) | |
| `pc[w]` | `services/ai-core/src/api/tasks.py:206-236` `TaskQueue._worker` / `_process_task` → `detector.detect()` | variable | idle / infer / put / done | 4 workers in code (`services/ai-core/src/api/server.py:199`), 2 in model |
| `snap[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2196` `_mv = _model_versions()` | variable | cache-key label | reused verbatim at `:2283` (`"model_versions": _mv`) and `:2311` (`put(cache_key, …)`) |
| `snapGen[w]` | patch `services/ai-core/src/agents/langgraph_orchestrator.py:2197` `_gen0 = _model_generation()` | variable | fix only | |
| `used[w]` | result content: `module_results` / `details` produced by nodes | variable | set of versions that produced the stored result | the repro records `model_versions_used` per node |
| `calls[w]` | number of nodes that fetched a model so far | variable | `NumCalls = 2` (VLM node, LLM node) | |
| `cache` | `services/ai-core/src/core/result_cache.py:34-62` `_MEM` + `logs/result_cache/<key>.json` | variable | atomic register label → producing versions | disk write non-atomic (out of scope, C4) |
| `returned[w]`, `hit[w]` | `services/ai-core/src/agents/langgraph_orchestrator.py:2200-2206` (`cached["cache_hit"] = True; return cached`) and `:2312` (`return _out`) | variable | what the client sees | |
| `flagged[w]` | patch `services/ai-core/src/agents/langgraph_orchestrator.py:2318` `_out["model_swap_during_run"]` | variable | fix only | |
| `StartHit(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2195-2206` | action | `sha256_file`, `_model_versions()`, `_config_hash()`, `result_cache_key`, `result_cache.get` — all synchronous, no `await` | one atomic block |
| `StartMiss(w)` | same block, `cached is None` branch | action | | |
| `Infer(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:564-571` (`visual_analysis_node` → `VLMAnalyzer(model_type="primary")` → `services/ai-core/src/detectors/visual/vlm_analyzer.py:43-44` `get_ollama_manager().get_vlm()` → awaited HTTP) ; `services/ai-core/src/core/ollama_client.py:165-187` `get_vlm`, `:129-145` `get_primary_llm` read `self.config` at call time | action | one node = fetch model handle + awaited RPC | `models_cache` is cleared by `reload_models`, so even cached handles are re-created from the new config |
| `PutCached(w)` | `services/ai-core/src/agents/langgraph_orchestrator.py:2267-2312` build `_out` (`model_versions: _mv`) → `result_cache.put(cache_key, _out)` | action | synchronous after `await self.workflow.ainvoke` returns | |
| `PutSkipped(w)` | patch `services/ai-core/src/agents/langgraph_orchestrator.py:2311-2324` (`_swap_during_run` → skip `put`, set flag, warn) | action | fix only | |
| `Swap` | `services/ai-core/src/api/server.py:1565-1611` `update_ollama_config` → `om.save_config(new_cfg)` (`services/ai-core/src/core/ollama_client.py:298-308`) → `om.reload_models()` (`:310-317`) | action (environment) | synchronous block on the same event loop; `agents_config.yaml` rewrite afterwards ignored | also reachable via `apply_profile()` (`services/ai-core/src/core/ollama_client.py:319-338`) |
| `Restart(w)` | `services/ai-core/src/api/tasks.py:206-236` worker loop takes the next request | action | same media re-requested | |
| `CacheLabelFaithful` | `docs/VERDICT_SEMANTICS.md:75`, `docs/ADR_INDEX.md:38,94` | invariant (frozen) | protocol level | |
| `NoUnflaggedMixedVerdict` | Unified Standard §11 (TruthLens row), `docs/VERDICT_SEMANTICS.md` §7 | invariant (frozen) | protocol level | |
| `NoMixedVerdictStrict` | Unified Standard §11 wording | invariant (frozen) | fails with the minimal fix — documented | |
| `SanityNoMidRunSwap`, `SanityNoHit` | — | sanity | must fail | |

## Assumptions

- A1: `PUT /ai/ollama/config` and the TaskQueue workers run on the **same** asyncio event loop (`services/ai-core/src/api/server.py:195-200` starts workers with `asyncio.create_task`), so `save_config()+reload_models()` is atomic with respect to a worker but can land at any `await`. A thread-based deployment would make `Swap` interleave *inside* `Infer`, which is strictly worse — the model is conservative.
- A2: Every node obtains its model through the shared `get_ollama_manager()` singleton (`services/ai-core/src/detectors/visual/vlm_analyzer.py:43`, `services/ai-core/src/agents/langgraph_orchestrator.py:564`); no node pins a model handle for the whole run.
- A3: `result_cache` behaves as a single atomic key→value register (memory and disk are written together, `services/ai-core/src/core/result_cache.py:50-62`).
- A4: The verdict is a function of the model versions actually used (the determinism contract, `docs/VERDICT_SEMANTICS.md` §6). If two versions produced bit-identical results the label mismatch would be harmless in practice but still violates P1.
- A5: `_model_versions()` cannot raise between the two snapshots in a way that returns `{}` only once (it catches all exceptions and returns `{}`; both snapshots would then be `{}` and the generation counter still fences).

## Granularity

One action = one await-free block of the asyncio event loop. Places where the model merges steps the code performs separately:
- `StartMiss`/`StartHit` merge `sha256_file` (blocking file read), two hash computations and `result_cache.get` — all synchronous, nothing can interleave.
- `Infer` merges "read `self.config`", "construct `ChatOllama`", and the awaited RPC. The RPC await is where `Swap` can land; the model places `Swap` *between* `Infer`s, which is equivalent because the model handle is read before the await.
- `PutCached` merges `convert_to_serializable(...)` and `result_cache.put` — synchronous.
- `Swap` merges the YAML write, `models_cache.clear()`, `_load_config()` — synchronous.
