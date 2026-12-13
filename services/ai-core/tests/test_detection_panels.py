"""
2026-12-13 — 개별 탐지 패널 14종 (detectors/panels, api/panel_routes)

계약
  * 점수·측정값은 실제로 올린 파일을 분석한 결과에서만 나온다 (분석 이력 등 다른 데이터에서 만들지 않음).
  * model 패널: 모델이 없으면 MODEL_NOT_INSTALLED + 분석 503. 판정은 모델 카드가 허용할 때만.
  * signal 패널: 확률·판정을 만들지 않는다.
  * 업로드 파일은 분석 후 남지 않는다.
무거운 모델은 단위 테스트에서 올리지 않는다 (신호 패널과 판정 규칙만 실제로 실행).
"""
import io
import os
import sys

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from api import panel_routes  # noqa: E402
from api.server import app  # noqa: E402
from detectors.panels import models, runner  # noqa: E402

client = TestClient(app)
ALL = sorted(runner.PANELS)


@pytest.fixture
def results_dir(tmp_path, monkeypatch):
    d = tmp_path / "panel_results"
    monkeypatch.setenv("TRUTHLENS_PANEL_RESULTS_DIR", str(d))
    return d


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    d = tmp_path / "uploads"
    d.mkdir()
    monkeypatch.setitem(panel_routes._cfg, "upload_dir", d)
    return d


def _png(seed=0, size=256) -> bytes:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    img = (127 + 60 * np.sin(xx / 9.0) + 40 * np.cos(yy / 13.0) + rng.normal(0, 8, (size, size))).clip(0, 255)
    buf = io.BytesIO()
    Image.fromarray(np.stack([img] * 3, -1).astype(np.uint8)).save(buf, "PNG")
    return buf.getvalue()


def test_fourteen_panels_are_registered():
    assert len(runner.PANELS) == 14
    from core.module_registry import DEMO_PANELS
    assert {p.rsplit("/", 1)[1] for p in DEMO_PANELS} == set(runner.PANELS)
    kinds = {p: c["kind"] for p, c in runner.PANELS.items()}
    assert {p for p, k in kinds.items() if k == "model"} == {"dm", "vit-analysis", "foundation-models", "audio-ssl"}
    assert kinds["three-class"] == "composite"


def test_every_model_is_pinned_and_commercially_licensed():
    for mid, s in models.SPECS.items():
        assert len(s["revision"]) == 40, mid
        assert "NC" not in s["license"].upper().replace("NON", "NC"), f"{mid}: non-commercial license"


@pytest.mark.parametrize("panel", ALL)
def test_list_without_analysis_has_no_results(panel, results_dir):
    r = client.get(f"/ai/detection/{panel}")
    assert r.status_code == 200
    d = r.json()
    assert d["results"] == [] and d["total"] == 0
    assert d["in_verdict_fusion"] is False
    expected = "MEASUREMENT_ONLY" if runner.PANELS[panel]["kind"] == "signal" else None
    if expected:
        assert d["state"] == expected
    else:
        assert d["state"] in ("MODEL_NOT_INSTALLED", "SCORE_ONLY", "READY")


def test_unknown_panel_and_unknown_result_are_404(results_dir):
    assert client.get("/ai/detection/no-such-panel").status_code == 404
    assert client.get("/ai/detection/dm/job-1").status_code == 404


def test_model_panel_without_model_abstains_and_writes_nothing(results_dir, upload_dir, monkeypatch):
    monkeypatch.setattr(models, "installed", lambda mid: False)
    d = client.get("/ai/detection/vit-analysis").json()
    assert d["state"] == "MODEL_NOT_INSTALLED" and d["abstain"] is True and d["status"] == "MODEL_NOT_INSTALLED"
    r = client.post("/ai/detection/vit-analysis/analyze", files={"file": ("a.png", _png(), "image/png")})
    assert r.status_code == 503 and "모델 미설치" in r.json()["message"]
    assert list(upload_dir.iterdir()) == []
    assert not (results_dir / "vit-analysis.json").exists()


def test_signal_panel_measures_and_never_judges(results_dir, upload_dir):
    r = client.post("/ai/detection/frequency-analysis/analyze", files={"file": ("pattern.png", _png(), "image/png")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["score"] is None and d["verdict"] is None and d["kind"] == "signal"
    m = d["measurements"]
    assert set(m) == {"spectral_slope", "high_freq_ratio", "periodic_peaks"}
    assert all("unit" in v and "desc" in v for v in m.values())
    assert 0 <= m["high_freq_ratio"]["value"] <= 1
    assert d["chart"]["series"]["log10_power"]
    assert list(upload_dir.iterdir()) == [], "upload must be deleted after analysis"
    lst = client.get("/ai/detection/frequency-analysis").json()
    assert lst["total"] == 1 and lst["results"][0]["id"] == d["id"]
    assert client.get(f"/ai/detection/frequency-analysis/{d['id']}").json()["filename"] == "pattern.png"


def test_wrong_media_type_is_422(results_dir, upload_dir):
    r = client.post("/ai/detection/head-pose/analyze", files={"file": ("p.png", _png(), "image/png")})
    assert r.status_code == 422
    assert list(upload_dir.iterdir()) == []


def test_invalid_media_is_rejected_before_analysis(results_dir, upload_dir):
    r = client.post("/ai/detection/vocoder-id/analyze", files={"file": ("a.wav", b"RIFF....WAVEfmt ", "audio/wav")})
    assert r.status_code == 422
    assert list(upload_dir.iterdir()) == []


def test_analyze_requires_analyst_and_reading_is_viewer():
    from core import auth
    assert auth.required_role("POST", "/ai/detection/dm/analyze") == "ANALYST"
    assert auth.required_role("POST", "/ai/detection/vocoder-id/analyze") == "ANALYST"
    assert auth.required_role("GET", "/ai/detection/dm") == "VIEWER"
    assert auth.is_allowed("VIEWER", "POST", "/ai/detection/dm/analyze")[0] is False


def test_decide_follows_the_model_card():
    assert runner.decide(0.99, None)["verdict"] is None
    assert runner.decide(0.99, {"verdict_enabled": False, "verdict_disabled_reason": "x"})["verdict"] is None
    c = {"verdict_enabled": True, "thresholds": {"fake_at": 0.8, "real_at": 0.2}}
    assert runner.decide(0.85, c)["verdict"] == "FAKE"
    assert runner.decide(0.1, c)["verdict"] == "REAL"
    assert runner.decide(0.5, c)["verdict"] == "UNCERTAIN"
    assert runner.decide(None, c)["verdict"] is None


def test_three_class_probabilities_sum_to_one_and_do_not_judge_without_card():
    out = runner.decide_three(0.3, 0.6, None)
    assert out["verdict"] is None
    assert abs(sum(out["probs"].values()) - 1) < 1e-3


def test_results_are_scoped_to_their_owner(results_dir):
    rec = {"id": "r1", "panel": "dm", "owner_id": "u1", "filename": "x.png"}
    runner._store("dm", rec)
    assert runner.get_result("dm", "r1", {"id": "u2", "role": "ANALYST"}) is None
    assert runner.get_result("dm", "r1", {"id": "u1", "role": "VIEWER"})["id"] == "r1"
    assert runner.get_result("dm", "r1", {"id": "a", "role": "ADMIN"})["id"] == "r1"
    assert runner.delete_owner_results("u1") == 1


def test_retention_purges_old_panel_results(results_dir):
    runner._store("dm", {"id": "old", "created_at": "2020-01-01T00:00:00+0900"})
    runner._store("dm", {"id": "new", "created_at": "2099-01-01T00:00:00+0900"})
    assert runner.purge_older_than(30) == 1
    assert [r["id"] for r in runner._load("dm")] == ["new"]
