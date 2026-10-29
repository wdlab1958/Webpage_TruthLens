"""FIX-01 / FIX-02 (2026-10-29): ADAG harness fail-closed evaluation and agent input contracts."""
import asyncio
import json
import os
import sys

import cv2
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from agents.adag_harness.harness_runner import (  # noqa: E402
    TruthLensHarness, summarize_results, normalize_result, run_status_from_agents, not_evaluable,
)
from agents.adag_harness.base_agent import AttackPayload, resolve_media_type  # noqa: E402
from agents.adag_harness.evaluator import EvaluatorSuite  # noqa: E402
from agents.adag_harness import agents as adag_agents  # noqa: E402


def _run(agent_name, success, der=None, evasion=False, error=None, status="done"):
    ar = {"agent_name": agent_name, "run_id": "r", "success": success,
          "original_path": "/x.mp4", "adversarial_path": "/x_adv.mp4" if success else None,
          "attack_duration_sec": 0.1, "quality_metrics": {}, "error": error, "metadata": {}}
    ev = {}
    if der is not None:  # legacy-style evaluation attached regardless of success (the bug)
        ev = {"agent_name": agent_name, "evasion_success": evasion, "evasion_rate_pct": der,
              "original_verdict": "UNCERTAIN", "adversarial_verdict": "UNCERTAIN"}
    return {"run_id": "r", "status": status, "mode": "single", "agent_results": [ar],
            "original_detection": {"verdict": "UNCERTAIN"}, "adversarial_detection": {"verdict": "UNCERTAIN"},
            "evaluation": ev, "created_at": "2026-10-29T00:00:00"}


# ── FIX-01 pure rules ──────────────────────────────────────────

def test_status_from_agents():
    assert run_status_from_agents([]) == "failed"
    assert run_status_from_agents([{"success": False}]) == "failed"
    assert run_status_from_agents([{"success": True, "adversarial_path": "/a"}]) == "done"
    assert run_status_from_agents([{"success": True, "adversarial_path": "/a"}, {"success": False}]) == "partial"
    # success flag without an artifact is not a success
    assert run_status_from_agents([{"success": True, "adversarial_path": None}]) == "failed"


def test_failed_run_has_no_evasion_fields():
    legacy = _run("BiologicalSignalInjector", success=False, der=16.67, error="No frames loaded")
    n = normalize_result(legacy)
    assert n["status"] == "failed"
    assert n["adversarial_detection"] is None
    assert n["evaluation"]["evaluable"] is False
    assert "evasion_rate_pct" not in n["evaluation"] and "evasion_success" not in n["evaluation"]
    assert n["evaluation"]["reason"] == "No frames loaded"
    assert n["failed_agents"][0]["agent_name"] == "BiologicalSignalInjector"
    assert "evasion_rate_pct" in legacy["evaluation"]  # original untouched


def test_summary_zero_evaluable_is_null_not_zero():
    s = summarize_results([_run("A", False, der=16.67, error="x"), _run("B", False, der=20.0, error="y")])
    assert s["total_tests"] == 2 and s["evaluable_tests"] == 0 and s["failed_tests"] == 2
    assert s["evasion_rate_pct"] is None and s["mean_der_pct"] is None
    assert s["most_vulnerable"] is None and s["evasion_count"] == 0


def test_summary_rate_uses_evaluable_denominator():
    rows = [_run("A", True, der=50.0, evasion=True), _run("A", True, der=1.0, evasion=False),
            _run("B", True, der=0.0, evasion=False), _run("C", False, der=99.0, evasion=True, error="boom")]
    s = summarize_results(rows)
    assert s["evaluable_tests"] == 3 and s["failed_tests"] == 1
    assert s["evasion_count"] == 1
    assert s["evasion_rate_pct"] == pytest.approx(33.33, abs=0.01)
    assert s["most_vulnerable"] == "A"
    assert s["per_agent"]["A"] == {"evaluable": 2, "evasions": 1, "evasion_rate_pct": 50.0}
    assert s["mean_der_pct"] == pytest.approx((50.0 + 1.0 + 0.0) / 3, abs=0.01)


def test_summary_reproduces_observed_bug_dataset_correctly():
    """11 runs, 10 failed, 1 success with evasion → old code said 19.61 %, new code says 100 % of 1 evaluable."""
    rows = [_run("BiologicalSignalInjector", False, der=16.67, error="No frames loaded") for _ in range(10)]
    rows.append(_run("BiologicalSignalInjector", True, der=48.9, evasion=True))
    s = summarize_results(rows)
    assert s == {**s, "total_tests": 11, "evaluable_tests": 1, "failed_tests": 10,
                 "evasion_count": 1, "evasion_rate_pct": 100.0}


def test_not_evaluable_reason_preserved_for_successful_attack():
    """Attack succeeded but SUT could not score it (e.g. .txt rejected by /detect) → keep the recorded reason."""
    row = _run("TextHumanizer", success=True)
    row["evaluation"] = {"evaluable": False, "reason": "SUT detection error: EXTENSION_NOT_ALLOWED", "agent_name": "TextHumanizer"}
    n = normalize_result(row)
    assert n["status"] == "done"
    assert n["evaluation"]["evaluable"] is False
    assert n["evaluation"]["reason"] == "SUT detection error: EXTENSION_NOT_ALLOWED"
    s = summarize_results([row])
    assert s["evaluable_tests"] == 0 and s["failed_tests"] == 0 and s["evasion_rate_pct"] is None


def test_error_status_preserved_and_not_evaluable():
    n = normalize_result({"run_id": "e", "status": "error", "error": "Agent 'X' not found",
                          "agent_results": [], "evaluation": {}})
    assert n["status"] == "error" and n["evaluation"]["evaluable"] is False
    assert n["evaluation"]["reason"] == "Agent 'X' not found"


def test_evaluator_marks_evaluable_and_composite_empty():
    ev = EvaluatorSuite()
    out = ev.evaluate("A", {}, 0.1, {"verdict": "FAKE", "confidence": 0.9},
                      {"verdict": "REAL", "confidence": 0.4}, 1.0, 1.0)
    assert out["evaluable"] is True and out["evasion_success"] is True
    comp = ev.evaluate_composite([])
    assert comp["evaluable"] is False and "evasion_rate_pct" not in comp
    comp2 = ev.evaluate_composite([out])
    assert comp2["evaluable"] is True and comp2["evasion_success"] is True


# ── FIX-02 media gate + agent contracts ─────────────────────────

def test_resolve_media_type_fail_closed():
    assert resolve_media_type(AttackPayload(media_path="/a/b.jpg")) == "image"
    assert resolve_media_type(AttackPayload(media_path="/a/b.mp4")) == "video"
    assert resolve_media_type(AttackPayload(media_path="", text_content="hi")) == "text"
    assert resolve_media_type(AttackPayload(media_path="/a/b.exe")) == "unknown"
    assert resolve_media_type(AttackPayload(media_path="/a/b.exe", media_type="video")) == "video"


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("adag_media")
    rng = np.random.default_rng(0)
    img = (rng.integers(0, 255, (96, 96, 3), dtype=np.uint8))
    img_path = d / "sample.png"
    cv2.imwrite(str(img_path), img)
    vid_path = d / "sample.mp4"
    w = cv2.VideoWriter(str(vid_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (96, 96))
    for i in range(12):
        f = np.clip(img.astype(int) + i, 0, 255).astype(np.uint8)
        w.write(f)
    w.release()
    txt_path = d / "sample.txt"
    txt_path.write_text("This is a generated paragraph. It has several sentences. Each one is short and regular.",
                        encoding="utf-8")
    return {"image": str(img_path), "video": str(vid_path), "text": str(txt_path), "dir": d}


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    h = TruthLensHarness(results_file=tmp_path_factory.mktemp("adag_res") / "adag_results.json")

    class _FakeDetector:
        async def detect(self, media_path, media_type="auto"):
            return {"verdict": "FAKE", "confidence": 0.9, "media_path": media_path}

    h.set_detector(_FakeDetector())
    return h


def test_media_gate_blocks_image_for_video_agent(harness, media):
    r = asyncio.run(harness.run_single("BiologicalSignalInjector", AttackPayload(media_path=media["image"])))
    assert r.status == "failed"
    assert r.agent_results[0].error.startswith("unsupported_media_type")
    assert r.agent_results[0].metadata["reason"] == "unsupported_media_type"
    assert r.adversarial_detection is None and r.evaluation["evaluable"] is False
    assert "evasion_rate_pct" not in r.evaluation
    # persisted + summary reflects the failure, not a verdict
    out = harness.get_results()
    assert out["results"][0]["status"] == "failed"
    assert out["summary"]["failed_tests"] >= 1


def test_text_humanizer_returns_str_contract(harness, media):
    r = asyncio.run(harness.run_single("TextHumanizer", AttackPayload(media_path="", text_content=open(media["text"]).read())))
    assert r.status == "done", r.agent_results[0].error
    ar = r.agent_results[0]
    assert ar.success and ar.adversarial_path.endswith("_th.txt")
    assert r.evaluation["evaluable"] is True and "evasion_success" in r.evaluation
    assert ar.quality_metrics.get("text_preservation_rate") is not None


def test_gfd_image_contract(harness, media):
    r = asyncio.run(harness.run_single("GANFingerprintDisruptor", AttackPayload(media_path=media["image"])))
    assert r.status == "done", r.agent_results[0].error
    q = r.agent_results[0].quality_metrics
    assert set(q) >= {"ssim", "psnr", "frames_compared"} and 0.0 <= q["ssim"] <= 1.0
    assert q["ssim"] != 0.95  # measured, not the old hard-coded constant


def test_temporal_manipulator_list_contract(harness, media):
    r = asyncio.run(harness.run_single("TemporalManipulator", AttackPayload(media_path=media["video"])))
    assert r.status == "done", r.agent_results[0].error
    assert r.agent_results[0].adversarial_path.endswith("_tm.mp4")
    assert os.path.getsize(r.agent_results[0].adversarial_path) > 0


def test_bsi_ndarray_contract(harness, media):
    r = asyncio.run(harness.run_single("BiologicalSignalInjector", AttackPayload(media_path=media["video"])))
    # synthetic noise has no face → injector may be a no-op, but the ndarray contract must hold (no astype error)
    assert r.status == "done", r.agent_results[0].error
    assert r.agent_results[0].metadata["frames"] == 12


def test_composite_partial_status(harness, media):
    r = asyncio.run(harness.run_composite(["TextHumanizer", "GANFingerprintDisruptor"],
                                          AttackPayload(media_path=media["image"])))
    # TextHumanizer cannot take an image → failed step; GFD succeeds → partial
    assert r.status == "partial"
    names = {a.agent_name: a.success for a in r.agent_results}
    assert names["TextHumanizer"] is False and names["GANFingerprintDisruptor"] is True
    assert r.evaluation["evaluable"] is True


def test_results_file_contains_no_nan(harness):
    raw = harness._results_file.read_text(encoding="utf-8")
    assert "NaN" not in raw and "Infinity" not in raw
    json.loads(raw)


def test_persist_sanitizes_legacy_infinity(tmp_path):
    """A results file that already holds Infinity (written before the fix) must not block new persists."""
    f = tmp_path / "adag_results.json"
    f.write_text('[{"run_id": "old", "status": "done", "agent_results": [], "evaluation": {}, '
                 '"original_detection": {"spectral_flatness": Infinity}}]', encoding="utf-8")
    h = TruthLensHarness(results_file=f)
    h._persist_result(__import__("agents.adag_harness.base_agent", fromlist=["HarnessResult"]).HarnessResult(
        run_id="new", status="failed", mode="single", agent_results=[], original_detection={},
        adversarial_detection=None, evaluation=not_evaluable("x"), duration_sec=0.0))
    raw = f.read_text(encoding="utf-8")
    assert "Infinity" not in raw
    data = json.loads(raw)
    assert [d["run_id"] for d in data] == ["new", "old"]
    assert data[1]["original_detection"]["spectral_flatness"] is None
