"""
T3 (2026-11-26) — no fabricated scores: when a detector model is not installed the API abstains.

Before this change every `/ai/detection/*` panel returned numbers derived from hash(file name / job id)
(marked demo:true in "badge" mode — the default), the XAI endpoints returned a synthetic Grad-CAM grid
and random "posterior" spreads, analytics relabelled confidence statistics as accuracy/F1, and the
agent comparison / distillation screens carried invented accuracies.
"""
import json
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api import server  # noqa: E402
from api.server import app  # noqa: E402
from core import model_inventory as inv  # noqa: E402
from core import module_registry as reg  # noqa: E402

client = TestClient(app)

PANEL_ENDPOINTS = [
    "/ai/detection/dm", "/ai/detection/dm/job-1",
    "/ai/detection/audio-forensics", "/ai/detection/audio-forensics/job-1",
    "/ai/detection/three-class", "/ai/detection/three-class/job-1",
    "/ai/detection/vit-analysis", "/ai/detection/blending-analysis", "/ai/detection/frequency-analysis",
    "/ai/detection/foundation-models", "/ai/detection/temporal-analysis", "/ai/detection/lip-forensics",
    "/ai/detection/micro-expression", "/ai/detection/gaze-analysis", "/ai/detection/head-pose",
    "/ai/detection/audio-ssl", "/ai/detection/vocoder-id",
]


def _numbers(obj, path=""):
    """Every numeric leaf (bools excluded) in a JSON document, with its path."""
    out = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.append((path, obj))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out += _numbers(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _numbers(v, f"{path}[{i}]")
    return out


@pytest.fixture
def history_with_entries(monkeypatch):
    """The removed code derived its fake scores from history entries — make sure some exist."""
    entries = [{"id": f"job-{i}", "job_id": f"job-{i}", "file_name": f"clip{i}.mp4", "verdict": v,
                "confidence": 0.9, "created_at": "2026-11-20T10:00:00",
                "modality_scores": {"visual": 0.8, "audio": 0.7, "biological": 0.6}}
               for i, v in enumerate(["FAKE", "REAL", "UNCERTAIN", "FAKE"], start=1)]
    monkeypatch.setattr(server, "_analysis_history", entries)
    monkeypatch.setattr(server, "_load_history", lambda: list(entries))
    return entries


@pytest.mark.parametrize("mode", [None, "badge", "abstain", "garbage"])
@pytest.mark.parametrize("path", PANEL_ENDPOINTS)
def test_panels_abstain_and_carry_no_score(path, mode, monkeypatch, history_with_entries):
    if mode is None:
        monkeypatch.delenv("TRUTHLENS_DEMO_PANELS", raising=False)
    else:
        monkeypatch.setenv("TRUTHLENS_DEMO_PANELS", mode)     # "badge" used to enable synthetic numbers
    r = client.get(path)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "MODEL_NOT_INSTALLED" and d["abstain"] is True and d["verdict"] is None
    assert d["message"] == "모델 미설치 — 판정 불가"
    assert d["results"] == [] and d["total"] == 0 and d["summary"] is None
    assert d["demo"] is False and d["implemented"] is False and d["data_source"] == "NONE"
    # the only numbers allowed in the body are identifiers / counters — never a score
    allowed = ("total", "module_ids", "modules")
    leaked = [(p, v) for p, v in _numbers(d) if not any(a in p for a in allowed)]
    assert leaked == [], f"{path} leaked numeric values: {leaked[:5]}"
    text = json.dumps(d, ensure_ascii=False)
    for key in ("_score", "probab", "heatmap", "fingerprint_vector", "class_probabilities", "confidence"):
        assert key not in text, f"{path} still exposes '{key}'"


def test_panels_off_mode_is_501_with_the_same_abstention(monkeypatch):
    monkeypatch.setenv("TRUTHLENS_DEMO_PANELS", "off")
    r = client.get("/ai/detection/vit-analysis")
    assert r.status_code == 501
    assert r.json()["message"]["status"] == "MODEL_NOT_INSTALLED"


def test_vocoder_upload_analysis_does_not_run_an_untrained_classifier(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "UPLOAD_DIR", tmp_path)
    r = client.post("/ai/detection/vocoder-id/analyze", files={"file": ("a.wav", b"RIFF....WAVEfmt ", "audio/wav")})
    assert r.status_code == 200 and r.json()["status"] == "MODEL_NOT_INSTALLED"
    assert list(tmp_path.iterdir()) == [], "nothing may be written for an abstained request"


def test_synthetic_score_code_is_gone_from_the_server_source():
    src = open(os.path.join(os.path.dirname(__file__), '..', 'src', 'api', 'server.py'), encoding="utf-8").read()
    assert "hash(" not in src.replace("_hash(", "").replace("hashlib", ""), "hash()-derived values remain"
    assert "random.Random(" not in src
    for marker in ('"dire": {"score": 0.78', '"posterior_std": 0.1', '"accuracy": 0.93', '"accuracy": 0.88'):
        assert marker not in src


# ───────────────────────── inventory ─────────────────────────
def test_health_models_is_public_and_lists_every_detector():
    anon = TestClient(app)
    anon.headers.pop("Authorization", None)
    r = anon.get("/health/models")
    assert r.status_code == 200
    d = r.json()
    assert d["total"] == len(reg.MODULES) == len(d["detectors"]) == 40
    assert d["abstain_message"] == "모델 미설치 — 판정 불가"
    assert set(d["counts"]) <= {"READY", "NOT_INSTALLED", "NOT_WIRED", "LOAD_FAILED"}
    by_id = {x["id"]: x for x in d["detectors"]}
    # detectors whose trained checkpoint does not exist anywhere can never be READY
    for mid in (1, 2, 5, 6, 10, 16, 17, 37, 40):
        assert by_id[mid]["status"] == "NOT_INSTALLED" and by_id[mid]["verdict_capable"] is False
        assert by_id[mid]["missing"], by_id[mid]
    # every panel-backed module is not verdict capable (that is why its panel abstains)
    for path, meta in reg.DEMO_PANELS.items():
        for mid in meta["module_ids"]:
            assert path in by_id[mid]["panels"]
    assert d["verdict_capable"] == [x["id"] for x in d["detectors"]
                                    if x["status"] == "READY" and x["id"] not in inv.PROVENANCE_ONLY_MODULES]
    assert all(by_id[i]["wired_into_verdict"] and by_id[i]["used_in_verdict"] for i in d["verdict_capable"])
    # C2PA / SynthID run in the pipeline but never feed the verdict
    for mid in (34, 35):
        assert by_id[mid]["verdict_capable"] is False and by_id[mid]["used_in_verdict"] is False


def test_inventory_status_follows_artifacts_not_configuration(tmp_path, monkeypatch):
    ckpt = tmp_path / "three_class.pt"
    monkeypatch.setenv("THREECLASS_CKPT", str(ckpt))
    d14 = {x["id"]: x for x in inv.build_inventory()["detectors"]}[14]
    assert d14["status"] == "NOT_INSTALLED" and d14["missing"] == ["3-Class 분류기"]
    ckpt.write_bytes(b"weights")
    d14 = {x["id"]: x for x in inv.build_inventory()["detectors"]}[14]
    # checkpoint present but the module is not wired into the verdict path → still no verdict from it
    assert d14["status"] == "NOT_WIRED" and d14["verdict_capable"] is False and d14["missing"] == []


def test_inventory_ollama_slot_requires_the_model_to_be_installed():
    cfg = {"vlm": {"primary": "gemma3:4b"}}
    get = lambda **kw: {x["id"]: x for x in inv.build_inventory(configured_models=cfg, **kw)["detectors"]}[9]
    assert get(ollama_models=["gemma3:4b", "qwen2.5:7b"])["status"] == "READY"
    missing = get(ollama_models=["qwen2.5:7b"])
    assert missing["status"] == "NOT_INSTALLED" and missing["message"] == "모델 미설치 — 판정 불가"
    unknown = get(ollama_models=None)          # Ollama could not be queried → reported as unverified
    assert unknown["unverified"] == ["vlm.primary"]
    unset = {x["id"]: x for x in inv.build_inventory(configured_models={"vlm": {}}, ollama_models=[])["detectors"]}[9]
    assert unset["status"] == "NOT_INSTALLED"


def test_import_failure_is_reported_as_load_failed():
    st = {"modules": [{"id": 9, "loaded": False, "error": "ImportError: x"}]}
    d9 = {x["id"]: x for x in inv.build_inventory(self_test=st)["detectors"]}[9]
    assert d9["status"] == "LOAD_FAILED" and d9["verdict_capable"] is False


def test_provenance_modules_are_flagged_degraded_not_verified():
    by_id = {x["id"]: x for x in inv.build_inventory()["detectors"]}
    assert by_id[35]["degraded"] is True and "SynthID" in by_id[35]["degraded_missing"][0]


# ───────────────────────── other invented numbers ─────────────────────────
def test_xai_has_no_synthetic_heatmap_or_spread():
    out = server._build_xai_analysis("job-x", {"verdict": "FAKE", "confidence": 0.9, "file_name": "a.mp4",
                                               "fusion_scores": {"visual": 0.8, "audio": 0.3}})
    assert out["gradcam_regions"] == [] and out["gradcam_available"] is False
    assert [b["mean"] for b in out["bayesian"]] == [0.8, 0.3]
    assert all(b["std"] is None and b["ci_lower"] is None and b["ci_upper"] is None for b in out["bayesian"])
    # deterministic: nothing depends on hash(job_id) any more
    assert server._build_xai_analysis("other-job", {"verdict": "FAKE", "confidence": 0.9, "file_name": "a.mp4",
                                                    "fusion_scores": {"visual": 0.8, "audio": 0.3}}
                                      )["bayesian"] == out["bayesian"]
    g = client.get("/ai/xai/grad-cam/anything").json()
    assert g["available"] is False and g["regions"] == []


def test_xai_history_fallback_invents_no_fusion_scores(monkeypatch):
    monkeypatch.setattr(server, "_analysis_history", [{"id": "h1", "job_id": "h1", "verdict": "FAKE",
                                                       "confidence": 0.7, "file_name": "x.mp4"}])
    monkeypatch.setattr(server, "task_queue", None)
    d = client.get("/ai/xai/deep-dive").json()
    assert d["total"] == 1
    a = d["analyses"][0]
    assert a["shap_features"] == [] and a["bayesian"] == [] and a["module_contributions"] == []


def test_analytics_does_not_call_confidence_statistics_accuracy(history_with_entries):
    d = client.get("/ai/detect/analytics").json()
    assert d["accuracy"] is None and d["accuracy_status"] == "UNMEASURED"
    assert d["mean_confidence"] == pytest.approx(0.9)
    assert d["abstention_rate"] == 0.25
    row = d["model_performance"][0]
    assert not {"accuracy", "f1_score", "precision"} & set(row)
    assert row["decided_rate"] == 0.75 and row["abstention_rate"] == 0.25


def test_realtime_and_distillation_models_carry_no_invented_accuracy():
    d = client.get("/ai/distillation/status").json()
    assert d["teachers"] and all(t["accuracy"] is None and t["latency_ms"] is None for t in d["teachers"])
    rep = client.post("/ai/distillation/start", json={}).json()["report"]["results"]
    assert rep["teacher_accuracy"] is None and rep["student_accuracy"] is None and rep["accuracy_retention"] is None
    models = client.get("/ai/realtime/models").json()["models"]
    assert all(m.get("accuracy") is None for m in models)
    server._distillation_history.clear()


def test_mc_fusion_simulation_is_labelled_synthetic():
    d = client.post("/ai/mc-fusion/simulate", json={"n_samples": 60, "mc_runs": 5}).json()
    assert d["data_source"] == "SYNTHETIC_SIMULATION" and d["dataset_info"]["source"] == "SYNTHETIC"
    assert "실제 탐지 정확도가 아니며" in d["notice"]
