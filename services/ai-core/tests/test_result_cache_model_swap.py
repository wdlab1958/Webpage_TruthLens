"""
F1 reproduction — result cache poisoned by a model-version swap during a running detection.

formal/result-cache-model-swap (WDLAB-STD-VERIFY-001 W1, 2026-10-29)

TLC counterexample (formal/result-cache-model-swap/tla/MC_bug.cfg, BugFixEnabled = FALSE):

    StartMiss(w1)   detect() snapshots _mv = model_versions() = v1 and computes cache_key(v1)
    Swap            PUT /ai/ollama/config -> save_config() + reload_models()  (active = v2)
    Infer(w1)       visual_analysis_node fetches the VLM from the manager -> v2
    Infer(w1)       verdict/LLM node fetches the LLM from the manager      -> v2
    PutCached(w1)   result_cache.put(cache_key(v1), result produced by v2)   => CacheLabelFaithful violated

The real code is driven as-is: real TruthLensDeepfakeDetector.detect(), real core.result_cache,
real core.versioning.model_versions(), real OllamaModelManager on a temporary YAML.  Only the
LangGraph graph is replaced by a two-"node" fake that reads the model from the shared manager at
call time (exactly what the real nodes do) and yields at the modeled await boundary, where the
admin swap is injected deterministically with asyncio.Event gates.  No model is loaded and no
network is used.  Media validation (magic bytes / decode) is out of the concern's scope and is
stubbed.
"""
import asyncio
import os
import sys

import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

OLD = {"llm": "gemma3:latest", "vlm": "gemma3:4b"}
NEW = {"llm": "qwen2.5:7b", "vlm": "llava:7b"}


def _models_yaml(path, slots):
    cfg = {
        "ollama": {"host": "http://127.0.0.1:1", "timeout": 1},
        "llm": {
            "primary": {"model": slots["llm"], "context_length": 4096, "temperature": 0.0},
            "korean": {"model": "qwen2.5:7b", "context_length": 4096, "temperature": 0.0},
            "fast": {"model": slots["llm"], "context_length": 4096, "temperature": 0.0},
        },
        "vlm": {
            "primary": {"model": slots["vlm"], "context_length": 4096, "temperature": 0.0},
            "high_precision": {"model": slots["vlm"], "context_length": 8192, "temperature": 0.0},
            "fast": {"model": slots["vlm"], "context_length": 2048, "temperature": 0.0},
        },
        "embedding": {"text": {"model": "nomic-embed-text"}},
    }
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _admin_put_config(om, slots):
    """Mirror of PUT /ai/ollama/config (services/ai-core/src/api/server.py:1565-1611):
    build the partial config, save_config(), reload_models() — one synchronous block."""
    new_cfg = {"llm": {k: dict(v) for k, v in om.config.get("llm", {}).items()},
               "vlm": {k: dict(v) for k, v in om.config.get("vlm", {}).items()}}
    for role in ("primary", "fast"):
        new_cfg["llm"].setdefault(role, {})["model"] = slots["llm"]
    for role in new_cfg["vlm"]:
        new_cfg["vlm"][role]["model"] = slots["vlm"]
    om.save_config(new_cfg)
    om.reload_models()


class FakeWorkflow:
    """Two inference 'nodes' separated by one await.

    Node 1 mirrors visual_analysis_node -> VLMAnalyzer -> get_ollama_manager().get_vlm()
    (langgraph_orchestrator.py:564-571, ollama_client.py:161-183): the model is read from the
    shared manager at call time.  Node 2 mirrors the LLM-using nodes (ollama_client.py:125-140).
    The verdict is a pure function of the model that node 2 used, so a verdict produced by the
    NEW model is observable as "FAKE" while the OLD model always yields "REAL".
    """

    def __init__(self, gate_mid: asyncio.Event, reached_mid: asyncio.Event):
        self.gate_mid = gate_mid
        self.reached_mid = reached_mid

    async def ainvoke(self, state, config):
        from core import versioning
        assert state is not None, "HITL auto-resume path must not trigger in this test"
        mv_node1 = versioning.model_versions()      # Infer #1 (VLM node)
        self.reached_mid.set()
        await self.gate_mid.wait()                  # <- await boundary: admin swap lands here
        mv_node2 = versioning.model_versions()      # Infer #2 (LLM node)
        verdict = "FAKE" if mv_node2.get("llm_primary") == NEW["llm"] else "REAL"
        p_fake = 0.9 if verdict == "FAKE" else 0.1
        return {
            "verdict": verdict,
            "verdict_v2": "MANIPULATED" if verdict == "FAKE" else "AUTHENTIC",
            "p_fake": p_fake, "uncertainty": 0.2, "confidence": 0.8,
            "insufficient_evidence": False, "human_review_required": False, "review_reason": "",
            "module_results": {
                "visual": {"status": "OK", "p_fake": p_fake, "model_versions_used": mv_node1},
                "verdict": {"status": "OK", "p_fake": p_fake, "model_versions_used": mv_node2},
            },
            "fusion_scores": {"final": p_fake},
            "evidence": [], "explanation": "fake pipeline", "errors": [],
            "visual_result": {"method": "vlm"}, "media_path": state["media_path"],
        }


@pytest.fixture
def swap_env(tmp_path, monkeypatch):
    from core import result_cache, ollama_client
    from agents.langgraph_orchestrator import TruthLensDeepfakeDetector

    monkeypatch.setenv("TRUTHLENS_RESULT_CACHE_DIR", str(tmp_path / "result_cache"))
    monkeypatch.setattr(result_cache, "_ENABLED", True)
    result_cache._MEM.clear()

    yaml_path = tmp_path / "ollama_models.yaml"
    _models_yaml(yaml_path, OLD)
    om = ollama_client.OllamaModelManager(str(yaml_path))
    monkeypatch.setattr(ollama_client, "_ollama_manager", om)

    media = tmp_path / "clip.mp4"
    media.write_bytes(b"\x00" * 64)
    # media decoding is outside the modeled concern (SCOPE.md: Out of scope)
    monkeypatch.setattr(TruthLensDeepfakeDetector, "_validate_file", lambda self, p: None)

    detector = TruthLensDeepfakeDetector(human_review=False)
    return {"om": om, "media": str(media), "detector": detector, "result_cache": result_cache}


def _run_detection_with_mid_run_swap(env, swap_to):
    """Drive the TLC trace: StartMiss -> Swap -> Infer -> Infer -> Put.  Returns (label_at_start, result)."""
    from core import versioning
    det, om = env["detector"], env["om"]

    async def main():
        gate, reached = asyncio.Event(), asyncio.Event()
        det.workflow = FakeWorkflow(gate, reached)

        async def admin_swap():
            await reached.wait()                 # node 1 has run with the OLD model
            _admin_put_config(om, swap_to)       # Swap (atomic w.r.t. the event loop)
            gate.set()                           # let node 2 run with the NEW model

        label_before = versioning.model_versions()
        res, _ = await asyncio.gather(det.detect(env["media"]), admin_swap())
        return label_before, res

    return asyncio.run(main())


def _used_versions(result):
    return [m["model_versions_used"] for m in result["module_results"].values()
            if isinstance(m, dict) and "model_versions_used" in m]


def test_F1_cache_label_faithful_under_mid_run_model_swap(swap_env):
    """P1 CacheLabelFaithful + P2 NoUnflaggedMixedVerdict (formal/result-cache-model-swap/tla/Properties.tla)."""
    label_old, res = _run_detection_with_mid_run_swap(swap_env, NEW)
    assert res["cache_hit"] is False
    assert label_old["vlm_primary"] == OLD["vlm"]
    # F2 (2026-11-26): the swapped run is discarded and re-run, so the returned result is labelled
    # with the snapshot of the run that actually produced it (see the F2 tests below).

    # P1 — whatever is stored under cache_key(label_old) must have been produced solely by label_old.
    cached = swap_env["result_cache"].get(res["cache_key"])
    if cached is not None:
        used = _used_versions(cached)
        assert used and all(u == cached["model_versions"] for u in used), (
            f"CacheLabelFaithful violated: cache[{res['cache_key'][:12]}] is labelled "
            f"{cached['model_versions']} but was produced by {used} (verdict={cached['verdict']})")

    # P2 — a mixed result handed to the client must be explicitly flagged.
    used = _used_versions(res)
    mixed = any(u != res["model_versions"] for u in used)
    assert (not mixed) or res.get("model_swap_during_run") is True, (
        f"NoUnflaggedMixedVerdict violated: result labelled {res['model_versions']} was produced by {used} "
        f"and carries no model_swap_during_run flag")


def test_F1_symptom_reverted_config_is_served_the_other_models_verdict(swap_env):
    """Client-visible symptom of the same trace: after the admin reverts to the OLD models, a
    re-analysis of the same media (cache HIT on the OLD label) must return the OLD models' verdict."""
    _, first = _run_detection_with_mid_run_swap(swap_env, NEW)
    _admin_put_config(swap_env["om"], OLD)        # admin reverts: configured models are OLD again

    async def second_run():
        gate, reached = asyncio.Event(), asyncio.Event()
        gate.set()                                # no swap this time
        swap_env["detector"].workflow = FakeWorkflow(gate, reached)
        return await swap_env["detector"].detect(swap_env["media"])

    second = asyncio.run(second_run())
    assert second["model_versions"]["vlm_primary"] == OLD["vlm"]
    # With the OLD models the pipeline deterministically yields REAL (FakeWorkflow); a cache HIT
    # that returns FAKE is the poisoned entry written by the first (swapped) run.
    assert second["verdict"] == "REAL", (
        f"poisoned cache: cache_hit={second.get('cache_hit')} verdict={second['verdict']} "
        f"(first run: verdict={first['verdict']}, label={first['model_versions']['vlm_primary']})")


# ─────────────────────────────────────────────────────────────────────────────
# F2 — strict §11 property NoMixedVerdictStrict (Properties.tla), fixed 2026-11-26.
# Before the fix a swapped run was flagged + not cached but STILL RETURNED (mixed verdict
# labelled with the pre-swap snapshot). Now detect() discards it and re-runs under a fresh
# snapshot (bounded by TRUTHLENS_MODEL_SWAP_MAX_RERUNS); if swaps persist it abstains.
# ─────────────────────────────────────────────────────────────────────────────
def test_F2_swapped_run_is_never_returned_strict(swap_env):
    """TLC trace of MC_strict_bug.cfg: StartMiss → Swap → Infer → Infer → PutSkipped returned {v2}
    under label v1. Strict: every model that contributed to the returned result == its label."""
    label_old, res = _run_detection_with_mid_run_swap(swap_env, NEW)
    used = _used_versions(res)
    assert used, "a real (re-run) result must be returned when the configuration is stable again"
    assert all(u == res["model_versions"] for u in used), (
        f"NoMixedVerdictStrict violated: result labelled {res['model_versions']} was produced by {used}")
    assert res["model_versions"] != label_old and res["model_versions"]["vlm_primary"] == NEW["vlm"]
    assert res["model_swap_during_run"] is False
    assert res["model_swap_reruns"] == 1
    assert not res.get("abstained")
    # the re-run is cached under the label of the models that produced it — and only there
    cached = swap_env["result_cache"].get(res["cache_key"])
    assert cached is not None and cached["model_versions"] == res["model_versions"]
    assert all(u == cached["model_versions"] for u in _used_versions(cached))


class AlwaysSwappingWorkflow:
    """Every pipeline run is overlapped by an admin swap (alternating OLD/NEW)."""

    def __init__(self, om):
        self.om = om
        self.runs = 0

    async def ainvoke(self, state, config):
        from core import versioning
        mv1 = versioning.model_versions()
        target = NEW if mv1.get("vlm_primary") == OLD["vlm"] else OLD
        await asyncio.sleep(0)
        _admin_put_config(self.om, target)          # swap lands between the two nodes
        mv2 = versioning.model_versions()
        self.runs += 1
        return {
            "verdict": "FAKE", "verdict_v2": "MANIPULATED", "p_fake": 0.9, "uncertainty": 0.1,
            "confidence": 0.9, "insufficient_evidence": False, "human_review_required": False,
            "review_reason": "",
            "module_results": {"visual": {"status": "OK", "p_fake": 0.9, "model_versions_used": mv1},
                               "verdict": {"status": "OK", "p_fake": 0.9, "model_versions_used": mv2}},
            "fusion_scores": {"final": 0.9}, "evidence": [{"type": "x", "description": "mixed"}],
            "explanation": "mixed pipeline", "errors": [], "media_path": state["media_path"],
        }


@pytest.mark.parametrize("max_reruns,expected_runs", [("2", 3), ("0", 1)])
def test_F2_abstains_when_every_run_is_swapped(swap_env, monkeypatch, max_reruns, expected_runs):
    monkeypatch.setenv("TRUTHLENS_MODEL_SWAP_MAX_RERUNS", max_reruns)
    wf = AlwaysSwappingWorkflow(swap_env["om"])
    swap_env["detector"].workflow = wf
    res = asyncio.run(swap_env["detector"].detect(swap_env["media"]))
    assert wf.runs == expected_runs
    # explicit abstention: no verdict, no score, no evidence from any discarded (mixed) run
    assert res["abstained"] is True and res["abstain_reason"] == "MODEL_SWAP_DURING_RUN"
    assert res["verdict"] == "UNCERTAIN" and res["verdict_v2"] == "INCONCLUSIVE"
    assert res["p_fake"] == 0.5 and res["confidence"] == 0.0
    assert res["insufficient_evidence"] is True and res["human_review_required"] is True
    assert res["module_results"] == {} and res["evidence"] == [] and res["fusion_scores"] == {}
    assert res["model_swap_during_run"] is True
    assert res["cache_key"] is None
    # nothing was cached by any of the discarded runs
    assert swap_env["result_cache"].stats()["memory_entries"] == 0
    assert swap_env["result_cache"].stats()["disk_entries"] == 0
