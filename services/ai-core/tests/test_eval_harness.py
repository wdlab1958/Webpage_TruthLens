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


# ──────────────────────────────────────────────────────────────────────
# 2026-11-26 (T2): labelled-manifest evaluation with a stubbed detector — confusion matrix,
# accuracy/precision/recall/F1, AUROC, abstention rate, per-modality breakdown, dataset hash, Markdown.
# ──────────────────────────────────────────────────────────────────────
from evalharness.metrics import confusion, normalize_verdict  # noqa: E402
from evalharness.runner import evaluate, render_markdown  # noqa: E402
from evalharness.datasets import parse_label  # noqa: E402


class StubDetector:
    """Stands in for TruthLensDeepfakeDetector: verdict is looked up by file name, no model is loaded."""

    TABLE = {
        # name: (verdict, verdict_v2, p_fake, insufficient_evidence, abstained)
        "f1.mp4": ("FAKE", "MANIPULATED", 0.95, False, False),
        "f2.mp4": ("FAKE", "LIKELY_MANIPULATED", 0.70, False, False),
        "f3.mp4": ("REAL", "LIKELY_AUTHENTIC", 0.30, False, False),       # miss
        "f4.wav": ("UNCERTAIN", "INCONCLUSIVE", 0.55, True, False),       # abstained fake
        "r1.mp4": ("REAL", "AUTHENTIC", 0.05, False, False),
        "r2.jpg": ("REAL", "LIKELY_AUTHENTIC", 0.20, False, False),
        "r3.jpg": ("FAKE", "LIKELY_MANIPULATED", 0.65, False, False),     # false alarm
        "r4.wav": ("UNCERTAIN", "INCONCLUSIVE", 0.5, True, True),         # explicit abstention (no score)
    }

    def __init__(self):
        self.calls = []

    async def detect(self, path, media_type="auto", options=None):
        name = os.path.basename(path)
        self.calls.append((name, media_type, dict(options or {})))
        if name == "boom.mp4":
            raise RuntimeError("decoder exploded")
        v, v2, p, insufficient, abstained = self.TABLE[name]
        return {"verdict": v, "verdict_v2": v2, "p_fake": p, "confidence": 0.8,
                "insufficient_evidence": insufficient, "abstained": abstained,
                "fusion_scores": {"final": p, "_coverage": 0.6},
                "module_results": {"visual": {"status": "OK"}, "audio": {"status": "SKIPPED"}}}


def _make_dataset(tmp_path, extra_rows=()):
    rows = [("f1.mp4", "fake", "video"), ("f2.mp4", "1", "video"), ("f3.mp4", "fake", "video"),
            ("f4.wav", "fake", "audio"), ("r1.mp4", "real", "video"), ("r2.jpg", "0", "image"),
            ("r3.jpg", "real", "image"), ("r4.wav", "real", "audio")] + list(extra_rows)
    media = tmp_path / "media"
    media.mkdir()
    for name, _, _ in rows:
        if name != "missing.mp4":
            (media / name).write_bytes(f"content of {name}".encode())
    mf = tmp_path / "manifest.csv"
    mf.write_text("path,label,modality\n# comment line\n" +
                  "".join(f"media/{n},{l},{m}\n" for n, l, m in rows), encoding="utf-8")
    return mf


def test_normalize_verdict_and_labels():
    assert normalize_verdict("FAKE") == "FAKE" and normalize_verdict("LIKELY_MANIPULATED") == "FAKE"
    assert normalize_verdict("REAL") == "REAL" and normalize_verdict("authentic") == "REAL"
    assert normalize_verdict("UNCERTAIN") == "ABSTAIN" and normalize_verdict("INCONCLUSIVE") == "ABSTAIN"
    assert normalize_verdict("FAKE", abstained=True) == "ABSTAIN"
    assert normalize_verdict("", error=True) == "ERROR" and normalize_verdict("garbage") == "ABSTAIN"
    assert parse_label("fake") == 1 and parse_label("REAL") == 0 and parse_label(1) == 1
    with pytest.raises(ValueError):
        parse_label("maybe")


def test_confusion_metrics_by_hand():
    #            fake→FAKE x2, fake→REAL x1, fake→ABSTAIN x1 ; real→REAL x2, real→FAKE x1, real→ABSTAIN x1
    c = confusion([1, 1, 1, 1, 0, 0, 0, 0],
                  ["FAKE", "FAKE", "REAL", "ABSTAIN", "REAL", "REAL", "FAKE", "ABSTAIN"])
    assert (c["tp"], c["fn"], c["fp"], c["tn"]) == (2, 1, 1, 2)
    assert c["n_decided"] == 6 and c["n_abstained"] == 2 and c["n_errors"] == 0
    assert c["accuracy_overall"] == 0.5                      # 4 correct / 8
    assert c["accuracy_decided"] == pytest.approx(0.6667)    # 4 correct / 6 decided
    assert c["precision"] == pytest.approx(0.6667)           # 2 / 3
    assert c["recall"] == 0.5 and c["recall_decided"] == pytest.approx(0.6667)
    assert c["f1"] == pytest.approx(0.5714)
    assert c["abstention_rate"] == 0.25
    empty = confusion([], [])
    assert empty["accuracy_overall"] is None and empty["precision"] is None and empty["f1"] is None


def test_evaluate_with_stub_detector_writes_json_and_markdown(tmp_path):
    mf = _make_dataset(tmp_path, extra_rows=[("boom.mp4", "fake", "video"), ("missing.mp4", "real", "video")])
    det = StubDetector()
    out = tmp_path / "out" / "run.json"
    rep = evaluate(str(mf), str(out), detector=det)

    assert rep["n_samples"] == 10 and rep["n_errors"] == 2
    assert [c[0] for c in det.calls].count("missing.mp4") == 0, "missing files are not sent to the detector"
    o = rep["overall"]
    assert (o["tp"], o["fn"], o["fp"], o["tn"]) == (2, 1, 1, 2)
    assert o["n_abstained"] == 2 and o["n_errors"] == 2 and o["n"] == 10
    assert o["accuracy_overall"] == 0.4                      # 4 / 10 (abstain + error = not correct)
    assert o["accuracy_decided"] == pytest.approx(0.6667)
    assert o["abstention_rate"] == 0.2 and o["error_rate"] == 0.2
    assert o["matrix"]["fake"] == {"FAKE": 2, "REAL": 1, "ABSTAIN": 1, "ERROR": 1}
    assert o["matrix"]["real"] == {"FAKE": 1, "REAL": 2, "ABSTAIN": 1, "ERROR": 1}
    # AUROC over the 7 samples that have a score (explicit abstention r4.wav has none)
    assert o["n_scored"] == 7
    assert o["auroc"] == pytest.approx(auc([1, 1, 1, 1, 0, 0, 0], [0.95, 0.70, 0.30, 0.55, 0.05, 0.20, 0.65]), abs=1e-4)
    assert o["auroc"] == pytest.approx(10 / 12, abs=1e-4)      # 10 of 12 fake/real pairs correctly ordered
    # per-modality breakdown
    assert set(rep["by_modality"]) == {"video", "image", "audio"}
    assert rep["by_modality"]["audio"]["abstention_rate"] == 1.0
    assert rep["by_modality"]["audio"]["accuracy_decided"] is None      # nothing decided → null, not 0
    assert rep["by_modality"]["image"]["accuracy_overall"] == 0.5
    # provenance
    assert len(rep["dataset_sha256"]) == 64 and len(rep["manifest_sha256"]) == 64
    assert "pipeline_version" in rep and "model_versions" in rep and "product_version" in rep
    s0 = rep["samples"][0]
    assert len(s0["file_sha256"]) == 64 and s0["prediction"] == "FAKE"
    # files on disk
    disk = json.loads(out.read_text(encoding="utf-8"))
    assert disk["overall"]["tp"] == 2 and disk["dataset_sha256"] == rep["dataset_sha256"]
    md = (tmp_path / "out" / "run.md").read_text(encoding="utf-8")
    assert "판정 보류율" in md and rep["dataset_sha256"] in md and "표본 수: **10**" in md
    assert "| fake | 2 | 1 | 1 | 1 |" in md and "모달리티: audio" in md


def test_dataset_hash_tracks_content_and_labels_not_location(tmp_path):
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    mf_a = _make_dataset(tmp_path / "a")
    mf_b = _make_dataset(tmp_path / "b")
    h_a = evaluate(str(mf_a), detector=StubDetector())["dataset_sha256"]
    assert evaluate(str(mf_b), detector=StubDetector())["dataset_sha256"] == h_a      # same data elsewhere
    (tmp_path / "b" / "media" / "r1.mp4").write_bytes(b"different bytes")
    assert evaluate(str(mf_b), detector=StubDetector())["dataset_sha256"] != h_a      # content changed
    mf_a.write_text(mf_a.read_text(encoding="utf-8").replace("media/r1.mp4,real", "media/r1.mp4,fake"),
                    encoding="utf-8")
    assert evaluate(str(mf_a), detector=StubDetector())["dataset_sha256"] != h_a      # label changed


def test_single_class_dataset_reports_null_not_invented_metrics(tmp_path):
    media = tmp_path / "media"; media.mkdir()
    (media / "f1.mp4").write_bytes(b"x")
    mf = tmp_path / "m.jsonl"
    mf.write_text(json.dumps({"path": "media/f1.mp4", "label": 1, "modality": "video"}) + "\n", encoding="utf-8")
    rep = evaluate(str(mf), detector=StubDetector())
    o = rep["overall"]
    assert o["auroc"] is None and o["specificity"] is None       # no real samples → undefined
    assert o["recall"] == 1.0 and o["accuracy_overall"] == 1.0 and o["n"] == 1
    assert "—" in render_markdown(rep)


def test_bad_manifest_is_rejected(tmp_path):
    mf = tmp_path / "bad.csv"
    mf.write_text("path,label,modality\nx.mp4,perhaps,video\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_manifest(str(mf))
    mf.write_text("file,klass\nx.mp4,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_manifest(str(mf))
