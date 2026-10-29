"""Phase 2: evaluation harness metrics + regression gate."""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from evalharness.metrics import auc, eer, tpr_at_fpr, ece, summarize, p95  # noqa: E402
from evalharness.runner import gate  # noqa: E402
from evalharness.datasets import read_manifest, write_manifest, Sample, build_manifest_from_dir  # noqa: E402


def test_auc_perfect_and_random():
    y = [0, 0, 1, 1]
    assert auc(y, [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert auc(y, [0.9, 0.8, 0.2, 0.1]) == 0.0
    assert auc([1, 1], [0.5, 0.6]) is None  # single class


def test_auc_matches_sklearn_when_available():
    sk = pytest.importorskip("sklearn.metrics")
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 200)
    s = np.clip(rng.normal(0.5 + 0.3 * y, 0.25), 0, 1)
    assert abs(auc(y, s) - sk.roc_auc_score(y, s)) < 1e-9


def test_eer_and_tpr_at_fpr():
    y = [0] * 50 + [1] * 50
    s = [0.1] * 49 + [0.9] + [0.9] * 50  # one real scored like fakes
    assert eer(y, s) == pytest.approx(0.01, abs=0.011)
    assert tpr_at_fpr(y, s, 0.05) == 1.0
    assert tpr_at_fpr(y, s, 0.001) == 0.0  # the one FP blocks the 0.1% operating point


def test_ece_perfect_calibration_is_zero():
    y = [0, 1] * 50
    s = [0.0, 1.0] * 50
    assert ece(y, s) == 0.0
    assert ece([1] * 10, [0.2] * 10) == pytest.approx(0.8)


def test_summarize_keys():
    out = summarize([0, 1, 0, 1], [0.2, 0.7, 0.4, 0.9], [100, 200, 300, 400], [False, True, False, False], [0.9, 0.5])
    for k in ("auc", "eer", "tpr_at_fpr_1pct", "tpr_at_fpr_0_1pct", "ece", "p95_latency_ms", "inconclusive_rate", "mean_coverage"):
        assert k in out
    assert out["inconclusive_rate"] == 0.25 and out["n"] == 4
    assert p95([]) is None


def test_gate_pass_and_fail():
    base = {"pipeline_version": "a", "overall": {"auc": 0.90, "eer": 0.10, "tpr_at_fpr_1pct": 0.6, "ece": 0.05}}
    good = {"pipeline_version": "b", "overall": {"auc": 0.91, "eer": 0.09, "tpr_at_fpr_1pct": 0.62, "ece": 0.04}}
    bad = {"pipeline_version": "c", "overall": {"auc": 0.85, "eer": 0.10, "tpr_at_fpr_1pct": 0.6, "ece": 0.05}}
    assert gate(base, good)["passed"] is True
    res = gate(base, bad)
    assert res["passed"] is False and [c for c in res["checks"] if c["metric"] == "auc"][0]["status"] == "FAIL"
    assert gate(base, {"overall": {}})["passed"] is True  # all SKIP → not a regression


def test_manifest_roundtrip(tmp_path):
    (tmp_path / "real").mkdir(); (tmp_path / "fake").mkdir()
    (tmp_path / "real" / "a.mp4").write_bytes(b"x"); (tmp_path / "fake" / "b.wav").write_bytes(b"x")
    (tmp_path / "other.txt").write_bytes(b"x")
    samples = build_manifest_from_dir(str(tmp_path), source="unit")
    assert {(s.label, s.modality) for s in samples} == {(0, "video"), (1, "audio")}
    mf = tmp_path / "m.jsonl"
    assert write_manifest(samples, str(mf)) == 2
    back = read_manifest(str(mf))
    assert [s.label for s in back] == [s.label for s in samples]
