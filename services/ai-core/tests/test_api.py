"""Unit tests for API server endpoints (dev mode)."""
import os
import sys
import uuid
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    """Create test client - may fail if heavy dependencies not available."""
    try:
        from api.server import app
        return TestClient(app)
    except Exception:
        pytest.skip("Server dependencies not fully available")


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert "status" in data

    def test_health_has_version(self, client):
        res = client.get("/health")
        data = res.json()
        assert "version" in data


@pytest.mark.usefixtures("open_registration")
class TestAuthEndpoints:
    def test_register(self, client):
        # Use a unique email per run: /auth/register persists users to
        # logs/admin_db.json, so a fixed email returns 409 on re-runs.
        email = f"test_unit_{uuid.uuid4().hex[:8]}@test.com"
        res = client.post("/auth/register", json={
            "email": email,
            "password": "testpass123",
            "name": "Unit Tester",
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["email"] == email

    def test_register_duplicate(self, client):
        email = "dup@test.com"
        client.post("/auth/register", json={
            "email": email, "password": "testpass123", "name": "Dup",
        })
        res = client.post("/auth/register", json={
            "email": email, "password": "testpass123", "name": "Dup2",
        })
        assert res.status_code == 409

    def test_login(self, client):
        email = "login_test@test.com"
        client.post("/auth/register", json={
            "email": email, "password": "loginpass1", "name": "Login Test",
        })
        res = client.post("/auth/login", json={
            "email": email, "password": "loginpass1",
        })
        assert res.status_code == 200
        assert "access_token" in res.json()

    def test_login_wrong_password(self, client):
        res = client.post("/auth/login", json={
            "email": "nonexistent@test.com", "password": "wrong",
        })
        assert res.status_code == 401


class TestOrganizationEndpoints:
    def test_list_organizations(self, client):
        res = client.get("/organizations")
        assert res.status_code == 200
        assert isinstance(res.json(), list)

    def test_get_my_org(self, client):
        res = client.get("/organizations/me")
        assert res.status_code == 200

    def test_get_quota(self, client):
        res = client.get("/organizations/me/quota")
        assert res.status_code == 200
        data = res.json()
        assert "allowed" in data
        assert "remaining" in data

    def test_create_organization(self, client):
        res = client.post("/organizations", json={
            "name": f"Test Org {id(client)}",
            "description": "Unit test org",
        })
        assert res.status_code == 200
        assert "id" in res.json()


class TestMetricsEndpoint:
    def test_metrics_returns_prometheus_format(self, client):
        res = client.get("/metrics")
        assert res.status_code == 200
        assert "truthlens_uptime_seconds" in res.text
        assert "# HELP" in res.text


class TestEmailVerification:
    def test_request_code(self, client):
        res = client.post("/auth/request-code", json={"email": "verify@test.com"})
        assert res.status_code == 200
        assert res.json()["message"] == "Verification code sent"

    def test_verify_wrong_code(self, client):
        client.post("/auth/request-code", json={"email": "bad@test.com"})
        res = client.post("/auth/verify-code", json={
            "email": "bad@test.com", "code": "000000",
        })
        assert res.status_code == 400


class TestDashboardDataEndpoints:
    def test_detect_history(self, client):
        res = client.get("/ai/detect/history")
        assert res.status_code == 200
        data = res.json()
        assert "items" in data
        assert "total" in data

    def test_detect_analytics(self, client):
        res = client.get("/ai/detect/analytics")
        assert res.status_code == 200
        data = res.json()
        assert "verdict_distribution" in data

    def test_usage_stats(self, client):
        res = client.get("/ai/usage/stats")
        assert res.status_code == 200
        data = res.json()
        assert "totalRequests" in data


class TestAgentComparisonEndpoints:
    def test_agent_comparison(self, client):
        res = client.get("/ai/agents/comparison")
        assert res.status_code == 200
        data = res.json()
        assert "agents" in data
        assert "recommended" in data
        assert "langgraph" in data["agents"]
        assert "accuracy" in data["agents"]["langgraph"]

    def test_agent_benchmark(self, client):
        # 2026-11-26: there is no benchmark runner — the endpoint no longer pretends a run was queued
        res = client.post("/ai/agents/benchmark", json={"agent": "langgraph"})
        assert res.status_code == 501
        assert res.json()["message"]["status"] == "NOT_IMPLEMENTED"

    def test_agent_comparison_has_no_invented_numbers(self, client):
        data = client.get("/ai/agents/comparison").json()
        assert data["status"] == "UNMEASURED" and data["recommended"] is None
        assert all(a["accuracy"] is None and a["total_runs"] == 0 for a in data["agents"].values())


class TestMCFusionSimulation:
    """MC Fusion weight optimization simulation tests."""

    def test_simulate_default_config(self, client):
        """Test simulation with default config returns valid results."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 50,
            "step": 0.1,
            "mc_runs": 100,
            "noise_std": 0.05,
        })
        assert res.status_code == 200
        data = res.json()
        assert "methods" in data
        assert "decision" in data
        assert "convergence" in data
        assert "dataset_info" in data

    def test_simulate_methods_present(self, client):
        """All 4 optimization methods should return results."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        methods = data["methods"]
        assert isinstance(methods, list)
        assert len(methods) == 4
        method_names = {m["method"] for m in methods}
        assert "grid_search" in method_names
        assert "monte_carlo" in method_names
        assert "optuna" in method_names
        assert "diff_evolution" in method_names

    def test_simulate_weights_sum_to_one(self, client):
        """Each method's optimal weights should sum to ~1.0."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        for m in data["methods"]:
            total = m["w_visual"] + m["w_audio"] + m["w_biological"]
            assert abs(total - 1.0) < 0.05, f"{m['method']} weights sum={total}"

    def test_simulate_decision_engine(self, client):
        """Decision engine should recommend weights and a strategy."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        de = data["decision"]
        assert "strategy" in de
        assert "recommended_weights" in de
        assert "reason" in de
        rw = de["recommended_weights"]
        total = rw["w_visual"] + rw["w_audio"] + rw["w_biological"]
        assert abs(total - 1.0) < 0.05

    def test_simulate_convergence(self, client):
        """Convergence check should return level and max_range."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        conv = data["convergence"]
        assert "level" in conv
        assert "max_range" in conv
        assert conv["level"] in ("HIGH", "MEDIUM", "LOW")

    def test_simulate_reliability_scores(self, client):
        """Each method should have a reliability score and grade."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        for m in data["methods"]:
            assert "reliability_score" in m, f"{m['method']} missing reliability_score"
            assert "reliability_grade" in m, f"{m['method']} missing reliability_grade"
            assert "score_breakdown" in m, f"{m['method']} missing score_breakdown"

    def test_simulate_dataset_info(self, client):
        """Dataset info should contain sample counts."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 50,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        di = data["dataset_info"]
        assert "total" in di
        assert di["total"] == 50

    def test_simulate_vs_default(self, client):
        """Response should include comparison with default weights."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30,
            "step": 0.2,
            "mc_runs": 50,
            "noise_std": 0.05,
        })
        data = res.json()
        assert "vs_default" in data
        vd = data["vs_default"]
        assert "current" in vd
        assert "current_mc_f1" in vd

    def test_simulate_single_method(self, client):
        """Simulation with only one method enabled."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30, "step": 0.2, "mc_runs": 50, "noise_std": 0.05,
            "enabled_methods": ["monte_carlo"],
        })
        assert res.status_code == 200
        data = res.json()
        assert len(data["methods"]) == 1
        assert data["methods"][0]["method"] == "monte_carlo"
        assert data["decision"]["strategy"] == "SINGLE_METHOD"

    def test_simulate_two_methods(self, client):
        """Simulation with two methods enabled."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30, "step": 0.2, "mc_runs": 50, "noise_std": 0.05,
            "enabled_methods": ["grid_search", "diff_evolution"],
        })
        assert res.status_code == 200
        data = res.json()
        method_names = {m["method"] for m in data["methods"]}
        assert "grid_search" in method_names
        assert "diff_evolution" in method_names
        assert "optuna" not in method_names
        assert "monte_carlo" not in method_names

    def test_simulate_empty_methods_rejected(self, client):
        """Empty enabled_methods should be rejected."""
        res = client.post("/ai/mc-fusion/simulate", json={
            "n_samples": 30, "step": 0.2, "mc_runs": 50, "noise_std": 0.05,
            "enabled_methods": [],
        })
        assert res.status_code == 400

    def test_apply_weights(self, client):
        """Apply endpoint should accept valid weights."""
        res = client.post("/ai/mc-fusion/apply", json={
            "weights": {"visual": 0.4, "audio": 0.3, "biological": 0.3},
        })
        assert res.status_code == 200
        data = res.json()
        # 2026-11-26: saved to (a temp copy of) agents_config.yaml, honestly reported as not effective
        assert data["status"] == "saved" and data["effective"] is False
        assert data["weights"]["visual"] == 0.4

    def test_apply_invalid_weights(self, client):
        """Apply should reject weights that don't sum to ~1.0."""
        res = client.post("/ai/mc-fusion/apply", json={
            "weights": {"visual": 0.5, "audio": 0.5, "biological": 0.5},
        })
        assert res.status_code == 400
