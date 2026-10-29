"""Phase 1-1/1-2/1-6: ModuleResult schema, renormalization, verdict semantics."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from core.module_result import (  # noqa: E402
    normalize_module_result, renormalize_weights, fuse, decide, verdict_v2_from_p,
    evidence_from_ok_modules, clip_prob, STATUS_OK, STATUS_INSUFFICIENT, STATUS_FAILED, STATUS_SKIPPED,
    V2_TO_LEGACY, VERDICTS_V2,
)
from core.versioning import result_cache_key, config_hash, PIPELINE_VERSION  # noqa: E402


def test_skipped_missing_failed():
    assert normalize_module_result("visual", {}).status == STATUS_SKIPPED
    assert normalize_module_result("visual", None).status == STATUS_SKIPPED
    assert normalize_module_result("visual", {"skipped": True, "reason": "No frames"}).reason == "No frames"
    assert normalize_module_result("visual", {"_unanalyzed": True, "fake_probability": 0.5}).status == STATUS_FAILED
    assert normalize_module_result("visual", {"error": "boom"}).status == STATUS_FAILED
    assert normalize_module_result("visual", {"status": "FAILED", "fake_probability": 0.5}).status == STATUS_FAILED


def test_ok_clips_probability():
    r = normalize_module_result("audio", {"fake_probability": 1.0})
    assert r.status == STATUS_OK and r.p_fake == 0.99
    r = normalize_module_result("audio", {"fake_probability": 0.0})
    assert r.p_fake == 0.01
    r = normalize_module_result("audio", {"fake_probability": float("nan")})
    assert r.p_fake == 0.5


def test_biological_sentinel_is_insufficient():
    """H-04: rPPG SNR -100 dB + blink sample too small must not be evidence."""
    raw = {"fake_probability": 0.35, "rppg": {"snr": -100.0, "is_valid": False},
           "eye_blink": {"insufficient": True, "blink_count": 2}}
    r = normalize_module_result("biological", raw)
    assert r.status == STATUS_INSUFFICIENT and r.p_fake is None
    raw_ok = {"fake_probability": 0.35, "rppg": {"snr": 3.2, "is_valid": True},
              "eye_blink": {"insufficient": False, "blink_count": 12}}
    assert normalize_module_result("biological", raw_ok).status == STATUS_OK


def test_explicit_insufficient_status_wins():
    r = normalize_module_result("cross_modal", {"status": "INSUFFICIENT", "overall_score": 0.6, "fake_probability": 0.6})
    assert r.status == STATUS_INSUFFICIENT


def test_renormalize_sums_to_one_and_coverage():
    rs = {
        "visual": normalize_module_result("visual", {"fake_probability": 0.8}),
        "audio": normalize_module_result("audio", {"skipped": True}),
        "biological": normalize_module_result("biological", {"fake_probability": 0.2, "rppg": {"snr": 2.0}, "eye_blink": {"blink_count": 9}}),
    }
    w, cov = renormalize_weights(rs)
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert set(w) == {"visual", "biological"}
    assert abs(cov - (0.25 + 0.30) / 1.0) < 1e-9


def test_fuse_flags_insufficient_when_coverage_low():
    rs = {"ocr_text": normalize_module_result("ocr_text", {"fake_probability": 0.9})}
    f = fuse(rs)
    assert f["insufficient_evidence"] is True and f["coverage"] == 0.05
    d = decide(f["p_fake"], f["coverage"], f["dispersion"], f["insufficient_evidence"])
    assert d["verdict_v2"] == "INCONCLUSIVE" and d["verdict"] == "UNCERTAIN"


def test_fuse_no_ok_modules():
    f = fuse({"visual": normalize_module_result("visual", {})})
    assert f["n_ok"] == 0 and f["insufficient_evidence"]


@pytest.mark.parametrize("p,expected", [
    (0.05, "AUTHENTIC"), (0.15, "AUTHENTIC"), (0.30, "LIKELY_AUTHENTIC"), (0.38, "LIKELY_AUTHENTIC"),
    (0.50, "INCONCLUSIVE"), (0.62, "LIKELY_MANIPULATED"), (0.80, "LIKELY_MANIPULATED"),
    (0.85, "MANIPULATED"), (0.99, "MANIPULATED"),
])
def test_verdict_thresholds(p, expected):
    assert verdict_v2_from_p(p) == expected
    assert V2_TO_LEGACY[expected] in ("REAL", "FAKE", "UNCERTAIN")


def test_confidence_never_one_and_separate_from_p_fake():
    """H-03: confidence is 1-uncertainty, never 1.0, and does not equal p_fake."""
    d = decide(0.99, coverage=1.0, dispersion=0.0)
    assert d["confidence"] <= 0.99 and d["p_fake"] == 0.99
    d2 = decide(0.40, coverage=0.2, dispersion=0.3)
    assert d2["verdict"] == "UNCERTAIN"
    assert d2["confidence"] < 0.6  # low coverage + disagreement → low confidence
    assert d2["confidence"] != d2["p_fake"]


def test_evidence_only_from_ok_modules():
    rs = {
        "visual": normalize_module_result("visual", {"fake_probability": 0.7, "evidence": [{"finding": "warped jaw", "severity": "HIGH"}]}),
        "biological": normalize_module_result("biological", {"fake_probability": 0.35, "rppg": {"snr": -100}, "eye_blink": {"insufficient": True},
                                                             "evidence": [{"finding": "SNR -100 dB", "severity": "HIGH"}]}),
    }
    ev = evidence_from_ok_modules(rs)
    assert len(ev) == 1 and ev[0]["type"] == "visual" and ev[0]["evidence_id"] == "visual:0"


def test_clip_prob():
    assert clip_prob(5) == 0.99 and clip_prob(-1) == 0.01 and clip_prob("x") == 0.5


def test_cache_key_depends_on_inputs():
    k1 = result_cache_key("a" * 64, {"vlm_primary": "gemma3:4b"}, "cfg")
    k2 = result_cache_key("a" * 64, {"vlm_primary": "gemma3:4b"}, "cfg")
    k3 = result_cache_key("b" * 64, {"vlm_primary": "gemma3:4b"}, "cfg")
    k4 = result_cache_key("a" * 64, {"vlm_primary": "llama3.2-vision"}, "cfg")
    assert k1 == k2 and k1 != k3 and k1 != k4
    assert len(config_hash()) == 64 and PIPELINE_VERSION


def test_result_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUTHLENS_RESULT_CACHE_DIR", str(tmp_path))
    from core import result_cache
    monkeypatch.setattr(result_cache, "_ENABLED", True)
    result_cache.put("k" * 64, {"verdict": "REAL", "p_fake": 0.2, "nested": {"a": [1, 2]}})
    got = result_cache.get("k" * 64)
    assert got == {"verdict": "REAL", "p_fake": 0.2, "nested": {"a": [1, 2]}}
    got["verdict"] = "FAKE"
    assert result_cache.get("k" * 64)["verdict"] == "REAL"  # deep copy
