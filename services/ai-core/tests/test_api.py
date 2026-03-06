"""Unit tests for API server endpoints (dev mode)."""
import os
import sys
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


class TestAuthEndpoints:
    def test_register(self, client):
        res = client.post("/auth/register", json={
            "email": "test_unit@test.com",
            "password": "testpass123",
            "name": "Unit Tester",
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["email"] == "test_unit@test.com"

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
        res = client.post("/ai/agents/benchmark", json={"agent": "langgraph"})
        assert res.status_code == 200
        assert res.json()["status"] == "benchmark_queued"
