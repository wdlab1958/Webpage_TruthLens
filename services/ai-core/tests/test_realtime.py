"""실시간 모니터(realtime/) — IAD 신호 · 챌린지-응답 · 세션 · 라우터 단위 테스트."""
import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from realtime.iad import InjectionAttackDetector
from realtime.liveness import CHALLENGES, ChallengeSession, face_geometry
from realtime.session import BeautyBaseline, RealtimeSession


def _noisy_frames(n, seed=0, motion=True):
    """물리 센서 흉내: 매 프레임 독립 노이즈 + 이동하는 패턴."""
    rng = np.random.default_rng(seed)
    base = np.zeros((480, 640, 3), np.uint8)
    cv2.rectangle(base, (100, 100), (300, 300), (120, 160, 200), -1)
    out = []
    for i in range(n):
        f = np.roll(base, i * 7 if motion else 0, axis=1).astype(np.int16)
        f += rng.normal(0, 4, f.shape).astype(np.int16)
        out.append(np.clip(f, 0, 255).astype(np.uint8))
    return out


def _feed(det, frames, jitter_ms=3.0, seed=0):
    rng = np.random.default_rng(seed)
    t = 0.0
    for f in frames:
        t += 1 / 30 + rng.normal(0, jitter_ms) / 1000
        det.add_capture_timestamp(t)
        det.feed_frame(f)


def test_static_image_injection_flagged():
    d = InjectionAttackDetector()
    frame = _noisy_frames(1)[0]
    _feed(d, [frame] * 40)
    r = d.report()
    assert r["status"] == "suspicious"
    assert "duplicate_frames" in r["strong_flags"]


def test_noisy_moving_source_not_flagged_by_strong_signals():
    d = InjectionAttackDetector()
    _feed(d, _noisy_frames(40))
    r = d.report()
    assert r["strong_flags"] == []
    assert r["status"] in ("clear", "watch")


def test_virtual_camera_label():
    d = InjectionAttackDetector()
    d.set_client_meta({"device_label": "OBS Virtual Camera"})
    assert d.report()["signals"]["virtual_device"]["flagged"] is True
    d.set_client_meta({"device_label": "HD Pro Webcam C920 (046d:082d)"})
    assert d.report()["signals"]["virtual_device"]["flagged"] is False


def test_perfect_timing_flagged_jittered_not():
    d = InjectionAttackDetector()
    d.add_frame_intervals([33.333] * 60)
    assert d.report()["signals"]["timing_regularity"]["flagged"] is True
    d2 = InjectionAttackDetector()
    d2.add_frame_intervals(list(33.3 + np.random.default_rng(1).normal(0, 2, 60)))
    assert d2.report()["signals"]["timing_regularity"]["flagged"] is False


def test_insufficient_before_min_frames():
    d = InjectionAttackDetector()
    _feed(d, _noisy_frames(3))
    assert d.report()["status"] == "insufficient"


def _lms(yaw=0.0, mouth=0.02):
    """face_geometry 가 읽는 인덱스만 채운 가짜 랜드마크(468)."""
    pts = [{"x": 0.5, "y": 0.5, "z": 0.0} for _ in range(468)]
    pts[33] = {"x": 0.4, "y": 0.4, "z": 0}
    pts[263] = {"x": 0.6, "y": 0.4, "z": 0}
    pts[1] = {"x": 0.5 + yaw * 0.2, "y": 0.5, "z": 0}
    pts[13] = {"x": 0.5, "y": 0.6, "z": 0}
    pts[14] = {"x": 0.5, "y": 0.6 + mouth * 0.2, "z": 0}
    pts[61] = {"x": 0.45, "y": 0.6, "z": 0}
    pts[291] = {"x": 0.55, "y": 0.6, "z": 0}
    return pts


def test_face_geometry_yaw_sign():
    assert face_geometry(_lms(yaw=0.3))["yaw"] > 0.25
    assert face_geometry(_lms(yaw=-0.3))["yaw"] < -0.25


def test_challenge_static_face_fails_and_compliance_passes():
    ch = ChallengeSession(steps=1)
    ch.sequence = ["turn_left"]
    t = 0.0
    for _ in range(5):
        ch.feed(_lms(), now=t)
        t += 0.1
    for _ in range(80):  # 8초간 정면 고정 → 시간 초과 실패
        ch.feed(_lms(), now=t)
        t += 0.1
    assert ch.state()["verdict"] == "fail"

    ch2 = ChallengeSession(steps=1)
    ch2.sequence = ["turn_left"]
    t = 0.0
    for _ in range(5):
        ch2.feed(_lms(), now=t)
        t += 0.1
    ch2.feed(_lms(yaw=0.3), now=t + 0.5)
    st = ch2.state()
    assert st["verdict"] == "pass" and st["results"][0]["response_ms"] == 600  # 기준선 완료(t=0.4)부터 측정


def test_challenge_sequence_random_and_no_adjacent_left_right():
    for _ in range(50):
        seq = ChallengeSession(steps=4).sequence
        assert len(set(seq)) == len(seq) and set(seq) <= set(CHALLENGES)
        for a, b in zip(seq, seq[1:]):
            assert {a, b} != {"turn_left", "turn_right"}


def test_beauty_baseline_drop():
    bb = BeautyBaseline()
    for _ in range(8):
        assert bb.assess({"status": "measured", "face_texture_ratio": 1.0})["suspected"] is None
    assert bb.assess({"status": "measured", "face_texture_ratio": 0.95})["suspected"] is False
    assert bb.assess({"status": "measured", "face_texture_ratio": 0.5})["suspected"] is True


def test_session_no_model_produces_no_score():
    s = RealtimeSession(mode="test")
    r = s.process_frame(_noisy_frames(1)[0])
    assert r["window"]["verdict"] == "no_model" and r["window"]["mean_score"] is None
    assert r["frame_model"] is None
    assert s.latency_stats()["samples"] == 1


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUTHLENS_REALTIME_LOG_DIR", str(tmp_path))
    import realtime.session as rs
    monkeypatch.setattr(rs, "LOG_DIR", tmp_path)
    from api.realtime_routes import router
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_router_flow(client):
    assert client.get("/ai/realtime/status").json()["status"]["connected"] is False
    sid = client.post("/ai/realtime/start", json={"client_meta": {"device_label": "ManyCam Virtual Webcam",
                                                                   "eval_label": "attack:vcam"}}).json()["session_id"]
    ok, buf = cv2.imencode(".jpg", _noisy_frames(1)[0])
    r = client.post("/ai/realtime/analyze-frame", files={"file": ("f.jpg", buf.tobytes(), "image/jpeg")},
                    data={"session_id": sid, "frame_intervals": "[33.3, 33.4, 33.2]"}).json()
    assert r["score"] is None and r["label"] == "no_model"
    assert r["iad"]["signals"]["virtual_device"]["flagged"] is True
    assert client.post("/ai/realtime/challenge", json={"session_id": sid}).json()["challenge"]["phase"] == "baseline"
    st = client.get("/ai/realtime/status").json()
    assert st["status"]["stream_id"] == sid and st["status"]["latency"]["samples"] == 1
    assert client.post("/ai/realtime/select-model", json={"model_id": "not-installed"}).status_code == 404
    out = client.post("/ai/realtime/stop", json={"session_id": sid}).json()
    assert out["summary"]["eval_label"] == "attack:vcam"
    assert client.post("/ai/realtime/analyze-frame", files={"file": ("f.jpg", buf.tobytes(), "image/jpeg")},
                       data={"session_id": sid}).status_code == 400
