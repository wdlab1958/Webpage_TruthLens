"""
Rev 3.0 API Routing Test

Frontend → Backend 모든 API 엔드포인트 라우팅 검증
"""

import pytest
from fastapi.testclient import TestClient
import sys
import os

# Add source to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault("INFERENCE_ENGINE", "ollama")

from api.server import app

client = TestClient(app)


# ============================================================================
# 1. Health & Core Endpoints
# ============================================================================

class TestCoreEndpoints:
    def test_health(self):
        r = client.get("/health")
        assert r.status_code == 200
        assert "status" in r.json()

    def test_metrics(self):
        r = client.get("/metrics")
        assert r.status_code == 200


# ============================================================================
# 2. Rev 3.0 Phase 2 — DM Detection
# ============================================================================

class TestDMDetection:
    def test_dm_results_list(self):
        r = client.get("/ai/detection/dm")
        assert r.status_code == 200
        data = r.json()
        assert "results" in data
        assert "total" in data

    def test_dm_detail(self):
        # 2026-11-26: the fixed synthetic detail (dire 0.78 / sedid 0.72 / heatmap) was removed —
        # the panel abstains explicitly instead of returning any score.
        r = client.get("/ai/detection/dm/test-job-123")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "MODEL_NOT_INSTALLED" and data["abstain"] is True
        assert data["job_id"] == "test-job-123"
        for fabricated in ("dire", "sedid", "diffusion_fake", "heatmap"):
            assert fabricated not in data


# ============================================================================
# 3. Rev 3.0 Phase 4 — Audio Forensics
# ============================================================================

class TestAudioForensics:
    def test_audio_results_list(self):
        r = client.get("/ai/detection/audio-forensics")
        assert r.status_code == 200
        data = r.json()
        assert "results" in data

    def test_audio_detail(self):
        r = client.get("/ai/detection/audio-forensics/test-job-456")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "MODEL_NOT_INSTALLED" and data["message"] == "모델 미설치 — 판정 불가"
        for fabricated in ("ssl_scores", "e2e_scores", "vocoder"):
            assert fabricated not in data


# ============================================================================
# 4. Rev 3.0 Phase 6 — XAI Deep Dive
# ============================================================================

class TestXAI:
    def test_xai_deep_dive(self):
        r = client.get("/ai/xai/deep-dive")
        assert r.status_code == 200
        data = r.json()
        # v4.4.3+: 분석 단위 리스트 구조 {"analyses": [...], "total": n}
        assert "analyses" in data and "total" in data
        if data["analyses"]:
            entry = data["analyses"][0]
            assert "bayesian" in entry or "shap_values" in entry

    def test_xai_shap(self):
        r = client.get("/ai/xai/shap/test-job")
        assert r.status_code == 200
        assert "shap_values" in r.json()

    def test_xai_gradcam(self):
        r = client.get("/ai/xai/grad-cam/test-job")
        assert r.status_code == 200

    def test_xai_bayesian(self):
        # 2026-11-26: no made-up posterior (0.5 / 0.1 / [0.3, 0.7]) for an unknown job
        r = client.get("/ai/xai/bayesian/test-job")
        assert r.status_code == 200
        data = r.json()
        assert data["available"] is False and data["bayesian"] == []
        assert "posterior_mean" not in data


# ============================================================================
# 5. Rev 3.0 Phase 7 — Realtime Monitor
# ============================================================================

class TestRealtimeMonitor:
    def test_realtime_status(self):
        r = client.get("/ai/realtime/status")
        assert r.status_code == 200
        data = r.json()
        # v4.4.3+: 상태 필드는 status 하위에 중첩
        status = data.get("status", data)
        assert "connected" in status
        assert "fps" in status
        assert "latency_ms" in status

    def test_realtime_start(self):
        r = client.post("/ai/realtime/start", json={})
        assert r.status_code == 200
        assert r.json()["status"] == "started"

    def test_realtime_stop(self):
        r = client.post("/ai/realtime/stop")
        assert r.status_code == 200
        assert r.json()["status"] == "stopped"

    def test_realtime_timeline(self):
        r = client.get("/ai/realtime/timeline")
        assert r.status_code == 200
        assert "timeline" in r.json()

    def test_realtime_alerts(self):
        r = client.get("/ai/realtime/alerts")
        assert r.status_code == 200
        assert "alerts" in r.json()


# ============================================================================
# 6. Threat Intelligence
# ============================================================================

class TestThreatIntel:
    def test_threat_matrix(self):
        r = client.get("/ai/threat-intel/matrix")
        assert r.status_code == 200
        data = r.json()
        assert "tools" in data
        assert "summary" in data
        assert len(data["tools"]) > 0
        assert data["summary"]["total_tools"] == 52

    def test_threat_tool_detail(self):
        r = client.get("/ai/threat-intel/tools/deepfacelab")
        assert r.status_code == 200
        assert "tool_id" in r.json()

    def test_threat_coverage(self):
        r = client.get("/ai/threat-intel/coverage")
        assert r.status_code == 200
        data = r.json()
        assert "total" in data
        assert "covered" in data


# ============================================================================
# 7. Forensic Report
# ============================================================================

class TestForensicReport:
    def test_report_data(self):
        r = client.get("/ai/forensic-report/data")
        assert r.status_code == 200
        data = r.json()
        assert "templates" in data
        assert "recent_analyses" in data or "analyses" in data
        assert "hash_chain" in data
        assert len(data["templates"]) >= 3

    def test_report_export(self):
        r = client.post("/ai/forensic-report/export",
                         json={"template_id": "standard", "analysis_id": "test-123"})
        # G-56 수정 후: 존재하지 않는 분석은 가짜 PDF 대신 404 반환이 정상
        assert r.status_code in (200, 404)

    def test_verify_hash_chain(self):
        r = client.get("/ai/forensic-report/verify/test-job")
        assert r.status_code == 200
        assert r.json()["chain_intact"] is True


# ============================================================================
# 8. Fingerprint DB
# ============================================================================

class TestFingerprintDB:
    def test_fingerprint_list(self):
        r = client.get("/ai/fingerprint-db")
        assert r.status_code == 200
        data = r.json()
        assert "fingerprints" in data
        assert "matches" in data
        assert "summary" in data


# ============================================================================
# 9. Three-Class Classifier
# ============================================================================

class TestThreeClass:
    def test_three_class_results(self):
        r = client.get("/ai/detection/three-class")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "MODEL_NOT_INSTALLED" and data["results"] == []
        assert "classes" not in data and data["summary"] is None

    def test_three_class_detail(self):
        r = client.get("/ai/detection/three-class/test-job")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "MODEL_NOT_INSTALLED"
        assert "class_probabilities" not in data and "predicted_class" not in data


# ============================================================================
# 10. Defense System
# ============================================================================

class TestDefense:
    def test_defense_status(self):
        r = client.get("/ai/defense/status")
        assert r.status_code == 200
        data = r.json()
        assert "active" in data
        # v4.4.3+: supported_models 는 status 하위에 중첩
        assert "supported_models" in data or "supported_models" in data.get("status", {})


# ============================================================================
# 11. Model Distillation
# ============================================================================

class TestDistillation:
    def test_distillation_status(self):
        r = client.get("/ai/distillation/status")
        assert r.status_code == 200
        data = r.json()
        # v4.4.3+: is_running/distilled_models/capabilities 구조
        assert "is_running" in data or "status" in data
        assert "distilled_models" in data or "available_teachers" in data

    def test_distillation_models(self):
        r = client.get("/ai/distillation/models")
        assert r.status_code == 200
        assert "models" in r.json()


# ============================================================================
# 12. Existing v2 Endpoints Still Work
# ============================================================================

class TestExistingEndpoints:
    def test_auth_login(self):
        r = client.post("/auth/login", json={"email": "admin@test.com", "password": "admin123"})
        assert r.status_code in (200, 401, 422)

    def test_pipeline_config(self):
        r = client.get("/ai/pipeline/config")
        assert r.status_code == 200

    def test_agents_config(self):
        r = client.get("/ai/agents/config")
        assert r.status_code == 200

    def test_ollama_status(self):
        r = client.get("/ai/ollama/status")
        assert r.status_code in (200, 503)

    def test_inference_status(self):
        r = client.get("/ai/inference/status")
        assert r.status_code == 200

    def test_adag_status(self):
        r = client.get("/ai/adag/status")
        assert r.status_code == 200

    def test_detect_history(self):
        r = client.get("/ai/detect/history")
        assert r.status_code == 200


# ============================================================================
# 13. Frontend → Backend Proxy Path Mapping
# ============================================================================

class TestProxyPathMapping:
    """Verify that frontend API calls map to valid backend paths"""

    FRONTEND_TO_BACKEND = {
        # Existing v2
        "/ai/detect/history": 200,
        "/ai/detect/analytics": 200,
        "/ai/pipeline/config": 200,
        "/ai/agents/config": 200,
        "/ai/agents/comparison": 200,
        "/ai/inference/status": 200,
        "/ai/inference/engine": 200,
        "/ai/adag/status": 200,
        "/ai/adag/results": 200,
        # Rev 3.0 Phase 2: DM Detection
        "/ai/detection/dm": 200,
        "/ai/detection/dm/test-job": 200,
        # Rev 3.0 Phase 4: Audio Forensics
        "/ai/detection/audio-forensics": 200,
        "/ai/detection/audio-forensics/test-job": 200,
        # Rev 3.0 Phase 5: Three-Class
        "/ai/detection/three-class": 200,
        "/ai/detection/three-class/test-job": 200,  # 2026-11-26: 명시적 판정 보류(MODEL_NOT_INSTALLED) 본문
        # Rev 3.0 Phase 6: XAI
        "/ai/xai/deep-dive": 200,
        "/ai/xai/shap/test-job": 200,
        "/ai/xai/grad-cam/test-job": 200,
        "/ai/xai/bayesian/test-job": 200,
        # Rev 3.0 Phase 6: Forensic Report
        "/ai/forensic-report/data": 200,
        "/ai/forensic-report/verify/test-job": 200,
        # Rev 3.0 Phase 6: Fingerprint DB
        "/ai/fingerprint-db": 200,
        # Rev 3.0 Phase 7: Realtime
        "/ai/realtime/status": 200,
        "/ai/realtime/timeline": 200,
        "/ai/realtime/alerts": 200,
        # Threat Intel
        "/ai/threat-intel/matrix": 200,
        "/ai/threat-intel/coverage": 200,
        "/ai/threat-intel/tools/deepfacelab": 200,
        # Defense
        "/ai/defense/status": 200,
        # Distillation
        "/ai/distillation/status": 200,
        "/ai/distillation/models": 200,
    }

    def test_all_get_endpoints(self):
        """모든 GET 엔드포인트가 올바른 HTTP 상태를 반환하는지 확인"""
        failures = []
        for path, expected_status in self.FRONTEND_TO_BACKEND.items():
            r = client.get(path)
            if r.status_code != expected_status:
                failures.append(f"{path}: expected {expected_status}, got {r.status_code}")

        if failures:
            pytest.fail(f"Endpoint routing failures:\n" + "\n".join(failures))

    def test_post_endpoints(self):
        """POST 엔드포인트 라우팅 확인"""
        posts = {
            "/ai/realtime/start": ({}, 200),
            "/ai/realtime/stop": (None, 200),
            "/ai/forensic-report/export": ({"template_id": "standard", "analysis_id": "test"}, 404),  # 미존재 분석은 404 (G-56)
            "/ai/distillation/start": ({}, 200),
        }
        failures = []
        for path, (body, expected) in posts.items():
            r = client.post(path, json=body)
            if r.status_code != expected:
                failures.append(f"POST {path}: expected {expected}, got {r.status_code}")

        if failures:
            pytest.fail(f"POST endpoint failures:\n" + "\n".join(failures))
