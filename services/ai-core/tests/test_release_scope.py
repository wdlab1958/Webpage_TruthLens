"""
T4 (2026-11-26) — features outside the sellable release are disabled by default (501), not dead buttons.

The rest of the suite runs with TRUTHLENS_ENABLE_EXPERIMENTAL=1 (conftest) to keep exercising the legacy
screens; this module asserts the DEFAULT configuration, i.e. the flag unset.
"""
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api.server import app  # noqa: E402
from core import release_scope as rs  # noqa: E402

client = TestClient(app)

EXCLUDED_GETS = [
    "/ai/detection/dm", "/ai/detection/vit-analysis", "/ai/detection/three-class",
    "/ai/xai/deep-dive", "/ai/xai/grad-cam/j1", "/ai/realtime/status", "/ai/realtime/models",
    "/ai/distillation/status", "/ai/distillation/models", "/ai/adag/status", "/ai/adag/results",
    "/ai/defense/status", "/ai/tgd/status", "/ai/tgd/registry", "/ai/agents/comparison",
    "/ai/multi-agent/dspy/status",
]
EXCLUDED_POSTS = ["/ai/mc-fusion/simulate", "/ai/mc-fusion/apply", "/ai/distillation/start", "/ai/adag/run",
                  "/ai/realtime/start", "/ai/agents/benchmark", "/ai/multi-agent/dspy/optimize"]
INCLUDED_GETS = ["/ai/detect/history", "/ai/detect/analytics", "/ai/usage/stats", "/models", "/queue/stats",
                 "/ai/ollama/config", "/ai/agents/config", "/ai/pipeline/config", "/ai/fingerprint-db",
                 "/ai/threat-intel/matrix", "/ai/forensic-report/data", "/audit/verify-chain",
                 "/health", "/health/models", "/release/scope", "/users/me", "/ai/multi-agent/frameworks"]


@pytest.fixture
def default_config(monkeypatch):
    monkeypatch.delenv("TRUTHLENS_ENABLE_EXPERIMENTAL", raising=False)


@pytest.mark.parametrize("path", EXCLUDED_GETS)
def test_excluded_get_is_501_by_default(path, default_config):
    r = client.get(path)
    assert r.status_code == 501, f"{path} → {r.status_code}"
    d = r.json()
    assert d["status"] == "FEATURE_NOT_IN_RELEASE" and d["error"] == "NotInRelease"
    assert d["feature"] and d["reason"] and d["docs"] == "docs/RELEASE_SCOPE.md"


@pytest.mark.parametrize("path", EXCLUDED_POSTS)
def test_excluded_post_is_501_by_default_and_has_no_side_effect(path, default_config):
    from api import server
    from realtime.session import sessions as rt_sessions
    snap = lambda: (len(server._distillation_history), dict(rt_sessions._s), rt_sessions._latest)  # noqa: E731
    before = snap()
    r = client.post(path, json={})
    assert r.status_code == 501 and r.json()["status"] == "FEATURE_NOT_IN_RELEASE"
    assert snap() == before


@pytest.mark.parametrize("path", INCLUDED_GETS)
def test_release_features_are_not_blocked(path, default_config):
    r = client.get(path)
    assert r.status_code != 501, f"{path} is part of the release but answered 501"
    assert "x-truthlens-experimental" not in r.headers


def test_authentication_still_comes_first(default_config):
    anon = TestClient(app)
    anon.headers.pop("Authorization", None)
    assert anon.get("/ai/distillation/status").status_code == 401     # not 501: no feature probing without login


def test_experimental_flag_opens_and_labels(monkeypatch):
    monkeypatch.setenv("TRUTHLENS_ENABLE_EXPERIMENTAL", "1")
    r = client.get("/ai/distillation/status")
    assert r.status_code == 200 and r.headers["x-truthlens-experimental"] == "true"
    # detection panels (2026-12-13): real analysis tools, opened only by the experimental flag
    r = client.get("/ai/detection/vit-analysis")
    assert r.status_code == 200 and r.headers["x-truthlens-experimental"] == "true"
    assert r.json()["state"] in ("MODEL_NOT_INSTALLED", "SCORE_ONLY", "READY")


def test_scope_document(default_config, monkeypatch):
    d = client.get("/release/scope").json()
    assert d["experimental_enabled"] is False
    feats = {f["id"]: f for f in d["features"]}
    assert feats["media_analysis"]["in_release"] and feats["media_analysis"]["enabled"]
    for fid in ("detection_panels", "xai_deep_dive", "realtime_monitor", "model_distillation", "mc_fusion",
                "adag_redteam", "proactive_defense", "tgd_attribution", "agent_benchmark",
                "provenance_verification", "i18n_full"):
        assert feats[fid]["in_release"] is False and feats[fid]["enabled"] is False and feats[fid]["reason"]
    for page in ("/vit-analysis", "/xai-deep-dive", "/realtime-monitor", "/model-distillation", "/mc-simulation",
                 "/adag-redteam", "/proactive-defense", "/tgd-attribution", "/three-class"):
        assert page in d["hidden_pages"]
    for page in ("/", "/history", "/forensic-report", "/llm-settings"):
        assert page not in d["hidden_pages"]
    monkeypatch.setenv("TRUTHLENS_ENABLE_EXPERIMENTAL", "1")
    d2 = client.get("/release/scope").json()
    assert d2["experimental_enabled"] is True and d2["hidden_pages"] == []
    assert d2["excluded_pages"] == d["excluded_pages"]


def test_every_registered_route_belongs_to_a_declared_feature():
    """A new endpoint must be assigned to a release feature (in or out) — nothing ships unclassified."""
    unclassified = sorted({getattr(r, "path", "") for r in app.routes
                           if getattr(r, "path", "") and rs.feature_for_path(r.path) is None} - {"/"})
    assert unclassified == [], unclassified


def test_prefix_matching_is_exact():
    assert rs.feature_for_path("/ai/agents/config")["id"] == "model_settings"
    assert rs.feature_for_path("/ai/agents/comparison")["id"] == "agent_benchmark"
    assert rs.feature_for_path("/ai/multi-agent/dspy/status")["id"] == "agent_benchmark"
    assert rs.feature_for_path("/ai/multi-agent/config")["id"] == "model_settings"
    assert rs.feature_for_path("/ai/detectionX") is None
    assert rs.feature_for_path("/nope") is None


# ───────────────────────── provenance modules say what they did not verify ─────────────────────────
def test_synthid_result_is_labelled_heuristic_not_verified(tmp_path):
    import numpy as np
    cv2 = pytest.importorskip("cv2")
    from detectors.synthid_detector import SynthIDDetector
    img = tmp_path / "x.png"
    cv2.imwrite(str(img), (np.random.default_rng(0).random((64, 64, 3)) * 255).astype("uint8"))
    det = SynthIDDetector()
    for res in (det.detect(str(img)), det.detect(str(tmp_path / "missing.png"))):
        assert res["verification"] == "HEURISTIC_NOT_SYNTHID" and res["is_synthid_verified"] is False
        assert res["used_in_verdict"] is False and "SynthID 검증 결과가 아닙니다" in res["verification_note"]
    assert "SynthID 검증 아님" in det.generate_report(det.detect(str(img)))


def test_c2pa_result_never_claims_a_verified_signature(tmp_path):
    from detectors.c2pa_analyzer import C2PAAnalyzer
    f = tmp_path / "with_marker.jpg"
    f.write_bytes(b"\xff\xd8\xff\xe0" + b"junk c2pa jumb manifest bytes" * 4 + b"\xff\xd9")
    an = C2PAAnalyzer()
    res = an.analyze(str(f))
    assert res["signature_cryptographically_verified"] is False and res["used_in_verdict"] is False
    assert res["verification"] in ("NOT_VERIFIED", "MANIFEST_READ_TRUST_LIST_NOT_VERIFIED")
    if not an.c2pa_available:
        assert res["verification"] == "NOT_VERIFIED"
        assert res["is_valid"] is False and res["signature_chain_valid"] is False
    assert "검증 수준" in an.generate_report(res)
