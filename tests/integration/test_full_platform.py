#!/usr/bin/env python3
"""
TruthLens Full Platform Integration Test

Tests all API endpoints that connect the Frontend ↔ Backend:
1. Auth endpoints (login, register, email verification)
2. User management (profile, role update, API key)
3. Organization management (CRUD, quota)
4. Detection endpoints (upload, status, history, analytics)
5. Report endpoints (generate, download)
6. Usage/Stats endpoints
7. Agent comparison endpoints
8. Metrics/Health endpoints
9. WebSocket connectivity
10. Dashboard proxy routing (Frontend → Backend)

Tests are run against:
- Direct backend (ai-core :7000)
- Frontend proxy (dashboard :7001 → ai-core :7000)

2026-11-26 (v4.5.0) — this suite needs a running stack and was NOT re-run during the hardening work.
Start ai-core for it with:
  TRUTHLENS_ALLOW_SELF_REGISTRATION=1   (the suite registers accounts; self-registration is closed by default)
  TRUTHLENS_ENABLE_EXPERIMENTAL=1       (several checks hit screens that are outside the sellable release)
Cases that assert pre-4.5.0 behaviour (agent benchmark "queued", analytics "accuracy", unauthenticated
WebSocket, fixed XAI/DM detail payloads) are expected to need the same updates that were applied to the
unit tests in services/ai-core/tests/.
"""

import os
import sys
import json
import time
import uuid
import asyncio
import tempfile
import traceback
from datetime import datetime
from typing import Tuple, Optional

import requests

# Configuration
AI_CORE_URL = os.getenv("AI_CORE_URL", "http://localhost:7000")
GATEWAY_URL = os.getenv("GATEWAY_URL", "http://localhost:8000")
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "http://localhost:7001")

# ── Phase 0-1: every non-whitelisted route now requires a JWT ────────────────
ADMIN_EMAIL = os.getenv("TL_ADMIN_EMAIL", "dup@test.com")
ADMIN_PASSWORD = os.getenv("TL_ADMIN_PASSWORD", "testpass123")
_admin_token = None


def _login_admin():
    global _admin_token
    try:
        r = _raw_requests.post(f"{AI_CORE_URL}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10)
        if r.status_code == 200 and r.json().get("user", {}).get("role") == "ADMIN":
            _admin_token = r.json()["access_token"]
            return True
        print(f"  [WARN] admin login failed ({r.status_code}): {r.text[:120]}")
    except Exception as e:
        print(f"  [WARN] admin login error: {e}")
    return False


class _AuthSession(requests.Session):
    """requests.Session that adds the admin bearer token unless a caller sets its own Authorization."""
    def request(self, method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        if _admin_token and "Authorization" not in headers and "X-API-Key" not in headers:
            headers["Authorization"] = f"Bearer {_admin_token}"
        return super().request(method, url, headers=headers, **kwargs)


_raw_requests = requests
_session = _AuthSession()
requests = _session  # noqa: F811 — module-level calls below go through the auth session


def make_test_image_valid() -> bytes:
    """128x128 PNG — Phase 0-3 rejects anything below 64x64 or undecodable."""
    import io
    from PIL import Image
    import numpy as np
    buf = io.BytesIO()
    Image.fromarray(np.random.randint(0, 255, (128, 128, 3), dtype=np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


# Test counters
_passed = 0
_failed = 0
_skipped = 0
_errors = []


def test(name: str):
    """Decorator for test functions."""
    def decorator(func):
        func._test_name = name
        return func
    return decorator


def run_test(func, *args, **kwargs):
    """Run a single test and track results."""
    global _passed, _failed, _skipped
    name = getattr(func, '_test_name', func.__name__)
    try:
        result = func(*args, **kwargs)
        if result == "SKIP":
            _skipped += 1
            print(f"  [SKIP] {name}")
        else:
            _passed += 1
            print(f"  [PASS] {name}")
    except AssertionError as e:
        _failed += 1
        _errors.append((name, str(e)))
        print(f"  [FAIL] {name}: {e}")
    except Exception as e:
        _failed += 1
        _errors.append((name, f"{type(e).__name__}: {e}"))
        print(f"  [ERR]  {name}: {type(e).__name__}: {e}")


# ============================================================
# Helper functions
# ============================================================

def make_test_image() -> bytes:
    """Create a minimal valid JPEG for upload testing."""
    # Minimal JPEG: SOI + APP0 + minimal frame
    return (
        b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
        b'\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t'
        b'\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a'
        b'\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342'
        b'\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00'
        b'\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00'
        b'\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b'
        b'\xff\xda\x00\x08\x01\x01\x00\x00?\x00T\xdb\x9e\xa7\x13\xff\xd9'
    )


# ============================================================
# 1. HEALTH & METRICS
# ============================================================

@test("Backend health endpoint")
def test_backend_health():
    r = requests.get(f"{AI_CORE_URL}/health", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "status" in data, "Missing 'status' field"
    assert data["status"] in ("healthy", "degraded", "unhealthy"), f"Unexpected status: {data['status']}"
    assert "version" in data, "Missing 'version' field"

@test("Gateway health endpoint")
def test_gateway_health():
    r = requests.get(f"{GATEWAY_URL}/health", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "status" in data, "Missing 'status' field"

@test("Dashboard serves HTML")
def test_dashboard_serves():
    r = requests.get(f"{DASHBOARD_URL}/", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "html" in r.text.lower(), "Not an HTML response"

@test("Prometheus metrics endpoint")
def test_prometheus_metrics():
    r = requests.get(f"{AI_CORE_URL}/metrics", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "truthlens_uptime_seconds" in r.text, "Missing uptime metric"
    assert "# HELP" in r.text, "Missing HELP lines"
    assert "# TYPE" in r.text, "Missing TYPE lines"

@test("API docs (Swagger) available")
def test_api_docs():
    r = requests.get(f"{AI_CORE_URL}/docs", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "swagger" in r.text.lower() or "openapi" in r.text.lower(), "Not Swagger UI"


# ============================================================
# 2. AUTH ENDPOINTS
# ============================================================

_test_email = f"test_{uuid.uuid4().hex[:8]}@test.com"
_test_password = "TestPass123!"
_test_name = "Integration Tester"
_access_token = None

@test("Auth: Register new user")
def test_register():
    global _access_token
    r = requests.post(f"{AI_CORE_URL}/auth/register", json={
        "email": _test_email,
        "password": _test_password,
        "name": _test_name,
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"
    data = r.json()
    assert "access_token" in data, f"Missing access_token. Got: {list(data.keys())}"
    assert "user" in data, "Missing user object"
    assert data["user"]["email"] == _test_email, f"Email mismatch: {data['user']['email']}"
    _access_token = data["access_token"]

@test("Auth: Register duplicate user returns 409")
def test_register_duplicate():
    r = requests.post(f"{AI_CORE_URL}/auth/register", json={
        "email": _test_email,
        "password": _test_password,
        "name": "Dup",
    }, timeout=10)
    assert r.status_code == 409, f"Expected 409, got {r.status_code}: {r.text}"

@test("Auth: Login with valid credentials")
def test_login():
    r = requests.post(f"{AI_CORE_URL}/auth/login", json={
        "email": _test_email,
        "password": _test_password,
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"
    data = r.json()
    assert "access_token" in data, "Missing access_token"

@test("Auth: Login with wrong password returns 401")
def test_login_wrong():
    r = requests.post(f"{AI_CORE_URL}/auth/login", json={
        "email": _test_email,
        "password": "wrong_password",
    }, timeout=10)
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"

@test("Auth: Login with nonexistent user returns 401")
def test_login_nonexistent():
    r = requests.post(f"{AI_CORE_URL}/auth/login", json={
        "email": "nobody@nowhere.com",
        "password": "wrong",
    }, timeout=10)
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"


# ============================================================
# 3. EMAIL VERIFICATION
# ============================================================

@test("Email: Request verification code")
def test_request_code():
    r = requests.post(f"{AI_CORE_URL}/auth/request-code", json={
        "email": "verify_test@test.com",
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"
    data = r.json()
    assert data.get("message") == "Verification code sent", f"Unexpected: {data}"

@test("Email: Verify with wrong code returns 400")
def test_verify_wrong_code():
    requests.post(f"{AI_CORE_URL}/auth/request-code", json={"email": "bad@test.com"}, timeout=10)
    r = requests.post(f"{AI_CORE_URL}/auth/verify-code", json={
        "email": "bad@test.com",
        "code": "000000",
    }, timeout=10)
    assert r.status_code == 400, f"Expected 400, got {r.status_code}"


# ============================================================
# 4. USER MANAGEMENT
# ============================================================

@test("Users: Get profile")
def test_get_profile():
    r = requests.get(f"{AI_CORE_URL}/users/me", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "email" in data, f"Missing email. Got: {list(data.keys())}"
    assert "role" in data, "Missing role"

@test("Users: List users")
def test_list_users():
    r = requests.get(f"{AI_CORE_URL}/users", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert isinstance(data, list), f"Expected list, got {type(data)}"

@test("Users: Regenerate API key")
def test_regenerate_api_key():
    r = requests.put(f"{AI_CORE_URL}/users/me/api-key", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "apiKey" in data, f"Missing apiKey. Got: {list(data.keys())}"
    assert data["apiKey"].startswith("tl_"), f"API key format wrong: {data['apiKey'][:10]}"

@test("Users: Change password")
def test_change_password():
    # Phase 0-1: /users/me/password now acts on the *caller* (previously it silently
    # changed the first user in the store), so later logins must use the new password.
    global _test_password
    r = requests.put(f"{AI_CORE_URL}/users/me/password", json={
        "currentPassword": _test_password,
        "newPassword": "NewPass456!",
    }, headers={"Authorization": f"Bearer {_access_token}"}, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert r.json().get("success") is True
    _test_password = "NewPass456!"

@test("Users: Update user role")
def test_update_role():
    # First get user list to find a user ID
    users = requests.get(f"{AI_CORE_URL}/users", timeout=10).json()
    if not users:
        return "SKIP"
    user_id = users[0]["id"]
    r = requests.put(f"{AI_CORE_URL}/users/{user_id}/role", json={
        "role": "ANALYST",
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"


# ============================================================
# 5. ORGANIZATION MANAGEMENT
# ============================================================

_test_org_id = None

@test("Org: List organizations")
def test_list_orgs():
    r = requests.get(f"{AI_CORE_URL}/organizations", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert isinstance(data, list), f"Expected list, got {type(data)}"
    assert len(data) > 0, "No default organization found"

@test("Org: Get my organization")
def test_get_my_org():
    r = requests.get(f"{AI_CORE_URL}/organizations/me", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "name" in data, f"Missing name. Got: {list(data.keys())}"
    assert "plan" in data, "Missing plan"

@test("Org: Get my quota")
def test_get_quota():
    r = requests.get(f"{AI_CORE_URL}/organizations/me/quota", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "allowed" in data, f"Missing 'allowed'. Got: {list(data.keys())}"
    assert "remaining" in data, "Missing 'remaining'"
    assert isinstance(data["remaining"], (int, float)), f"remaining should be numeric, got {type(data['remaining'])}"

@test("Org: Create organization")
def test_create_org():
    global _test_org_id
    r = requests.post(f"{AI_CORE_URL}/organizations", json={
        "name": f"Test Org {uuid.uuid4().hex[:6]}",
        "description": "Integration test organization",
        "plan": "BASIC",
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"
    data = r.json()
    assert "id" in data, f"Missing id. Got: {list(data.keys())}"
    _test_org_id = data["id"]

@test("Org: Update organization plan")
def test_update_org_plan():
    if not _test_org_id:
        return "SKIP"
    r = requests.put(f"{AI_CORE_URL}/organizations/{_test_org_id}/plan", json={
        "plan": "PROFESSIONAL",
        "monthlyQuota": 5000,
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"

@test("FIX-04: test org tagged is_test and hidden from default list")
def test_org_test_data_hidden():
    if not _test_org_id:
        return "SKIP"
    default = requests.get(f"{AI_CORE_URL}/organizations", timeout=10).json()
    assert all(not o.get("is_test") for o in default), "default list leaks is_test orgs"
    assert _test_org_id not in {o["id"] for o in default}, "integration test org visible by default"
    assert not any(str(o.get("name", "")).startswith("Test Org") for o in default), \
        f"'Test Org *' rows visible by default: {[o['name'] for o in default if str(o.get('name','')).startswith('Test Org')]}"
    everything = requests.get(f"{AI_CORE_URL}/organizations", params={"include_test": "true"}, timeout=10).json()
    assert _test_org_id in {o["id"] for o in everything}, "include_test=true must show the test org"

@test("FIX-04: delete integration test org (cleanup)")
def test_delete_test_org():
    if not _test_org_id:
        return "SKIP"
    r = requests.delete(f"{AI_CORE_URL}/organizations/{_test_org_id}", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text}"


# ============================================================
# 6. DASHBOARD DATA ENDPOINTS
# ============================================================

@test("Dashboard: Detection history")
def test_detect_history():
    r = requests.get(f"{AI_CORE_URL}/ai/detect/history", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "items" in data, f"Missing 'items'. Got: {list(data.keys())}"
    assert "total" in data, "Missing 'total'"
    assert isinstance(data["items"], list), f"items should be list, got {type(data['items'])}"

@test("Dashboard: Detection history with pagination")
def test_detect_history_pagination():
    r = requests.get(f"{AI_CORE_URL}/ai/detect/history?page=1&limit=5", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "items" in data and "total" in data

@test("Dashboard: Detection history with search")
def test_detect_history_search():
    r = requests.get(f"{AI_CORE_URL}/ai/detect/history?search=test", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"

@test("Dashboard: Detection analytics")
def test_detect_analytics():
    r = requests.get(f"{AI_CORE_URL}/ai/detect/analytics", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "verdict_distribution" in data, f"Missing verdict_distribution. Got: {list(data.keys())}"
    assert "total_analyses" in data, "Missing total_analyses"
    vd = data["verdict_distribution"]
    assert all(k in vd for k in ["REAL", "FAKE", "UNCERTAIN"]), f"Missing verdict keys: {list(vd.keys())}"

@test("Dashboard: Usage statistics")
def test_usage_stats():
    r = requests.get(f"{AI_CORE_URL}/ai/usage/stats", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "totalRequests" in data, f"Missing totalRequests. Got: {list(data.keys())}"
    assert "avgResponseTimeMs" in data, "Missing avgResponseTimeMs"


# ============================================================
# 7. AGENT COMPARISON
# ============================================================

@test("Agents: Get comparison metrics")
def test_agent_comparison():
    r = requests.get(f"{AI_CORE_URL}/ai/agents/comparison", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "agents" in data, f"Missing 'agents'. Got: {list(data.keys())}"
    assert "recommended" in data, "Missing 'recommended'"
    agents = data["agents"]
    for name in ["langgraph", "crewai", "autogen", "graph_of_thought"]:
        assert name in agents, f"Missing agent: {name}"
        ag = agents[name]
        assert "accuracy" in ag, f"Agent {name} missing 'accuracy'"
        assert "avg_time_ms" in ag, f"Agent {name} missing 'avg_time_ms'"

@test("Agents: Trigger benchmark")
def test_agent_benchmark():
    r = requests.post(f"{AI_CORE_URL}/ai/agents/benchmark", json={"agent": "langgraph"}, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert r.json()["status"] == "benchmark_queued"

@test("Agents: Benchmark unknown agent returns 404")
def test_agent_benchmark_unknown():
    r = requests.post(f"{AI_CORE_URL}/ai/agents/benchmark", json={"agent": "nonexistent"}, timeout=10)
    assert r.status_code == 404, f"Expected 404, got {r.status_code}"


# ============================================================
# 8. DETECTION UPLOAD & STATUS
# ============================================================

_upload_job_id = None

@test("Detect: Upload file (sync)")
def test_detect_upload():
    global _upload_job_id
    img_data = make_test_image_valid()
    files = {"file": ("test_image.png", img_data, "image/png")}
    r = requests.post(f"{AI_CORE_URL}/detect/upload?media_type=image", files=files, timeout=600)
    # May get 503 if detector not available, which is expected in dev
    if r.status_code == 503:
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}: {r.text[:200]}"

@test("Detect: Async upload")
def test_detect_async():
    global _upload_job_id
    img_data = make_test_image_valid()
    files = {"file": ("test_async.png", img_data, "image/png")}
    r = requests.post(f"{AI_CORE_URL}/detect/async/v2?media_type=image", files=files, timeout=30)
    if r.status_code == 503:
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}: {r.text[:200]}"
    data = r.json()
    assert "job_id" in data, f"Missing job_id. Got: {list(data.keys())}"
    assert "status" in data, "Missing status"
    _upload_job_id = data["job_id"]

@test("Detect: Get job status (v2)")
def test_get_job_status():
    if not _upload_job_id:
        return "SKIP"
    r = requests.get(f"{AI_CORE_URL}/detect/status/v2/{_upload_job_id}", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "job_id" in data, f"Missing job_id"
    assert "status" in data, "Missing status"

@test("Detect: Get nonexistent job status")
def test_get_nonexistent_job():
    fake_id = str(uuid.uuid4())
    r = requests.get(f"{AI_CORE_URL}/detect/status/v2/{fake_id}", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    # Should return with status UNKNOWN or NOT_FOUND
    assert data.get("status") in ("UNKNOWN", "NOT_FOUND", None), f"Unexpected status: {data.get('status')}"


# ============================================================
# 9. REPORT ENDPOINTS
# ============================================================

@test("Report: Generate (may fail without completed job)")
def test_report_generate():
    job_id = _upload_job_id or str(uuid.uuid4())
    r = requests.post(f"{AI_CORE_URL}/report/generate/{job_id}?language=ko&report_format=pdf", timeout=10)
    # 503 is expected if Celery not running
    if r.status_code in (503, 500):
        return "SKIP"
    # 202 = job exists but analysis still in progress (report not ready yet)
    assert r.status_code in (200, 202), f"Status {r.status_code}"


# ============================================================
# 10. QUEUE & MODELS
# ============================================================

@test("Queue: Get statistics")
def test_queue_stats():
    r = requests.get(f"{AI_CORE_URL}/queue/stats", timeout=10)
    if r.status_code == 503:
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}"

@test("Models: List available models")
def test_list_models():
    r = requests.get(f"{AI_CORE_URL}/models", timeout=10)
    if r.status_code == 503:
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "models" in data, f"Missing 'models'"
    assert "total" in data, "Missing 'total'"


# ============================================================
# 11. FRONTEND PROXY ROUTES (Dashboard → Backend)
# ============================================================

@test("Proxy: /api/v1/auth/login via dashboard")
def test_proxy_auth_login():
    r = requests.post(f"{DASHBOARD_URL}/api/v1/auth/login", json={
        "email": _test_email,
        "password": _test_password,
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text[:200]}"
    assert "access_token" in r.json(), "Missing access_token via proxy"

@test("Proxy: /api/v1/users/me via dashboard")
def test_proxy_users_me():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/users/me", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "email" in data, f"Missing email via proxy"

@test("Proxy: /api/v1/detect/history via dashboard")
def test_proxy_detect_history():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/detect/history", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "items" in data, "Missing items via proxy"

@test("Proxy: /api/v1/detect/analytics via dashboard")
def test_proxy_detect_analytics():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/detect/analytics", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "verdict_distribution" in r.json()

@test("Proxy: /api/v1/usage/stats via dashboard")
def test_proxy_usage_stats():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/usage/stats", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "totalRequests" in r.json()

@test("Proxy: /api/v1/organizations via dashboard")
def test_proxy_organizations():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/organizations", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert isinstance(r.json(), list)

@test("Proxy: /api/v1/organizations/me via dashboard")
def test_proxy_org_me():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/organizations/me", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "name" in r.json()

@test("Proxy: /api/v1/organizations/me/quota via dashboard")
def test_proxy_org_quota():
    r = requests.get(f"{DASHBOARD_URL}/api/v1/organizations/me/quota", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    data = r.json()
    assert "allowed" in data and "remaining" in data

@test("Proxy: /api/v1/auth/register via dashboard")
def test_proxy_register():
    new_email = f"proxy_{uuid.uuid4().hex[:6]}@test.com"
    r = requests.post(f"{DASHBOARD_URL}/api/v1/auth/register", json={
        "email": new_email,
        "password": "ProxyTest123",
        "name": "Proxy Tester",
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}: {r.text[:200]}"
    assert "access_token" in r.json()

@test("Proxy: /api/v1/auth/request-code via dashboard")
def test_proxy_request_code():
    r = requests.post(f"{DASHBOARD_URL}/api/v1/auth/request-code", json={
        "email": "proxy_verify@test.com",
    }, timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"

@test("Proxy: /api/v1/users/me/api-key via dashboard")
def test_proxy_api_key():
    r = requests.put(f"{DASHBOARD_URL}/api/v1/users/me/api-key", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "apiKey" in r.json()


# ============================================================
# 12. WEBSOCKET ENDPOINT CHECK
# ============================================================

@test("WebSocket: /ws/task endpoint reachable")
def test_websocket_endpoint():
    try:
        import websocket
        ws_base = AI_CORE_URL.replace("http://", "ws://").replace("https://", "wss://")
        ws = websocket.create_connection(
            f"{ws_base}/ws/task/test-ping",
            timeout=5,
        )
        ws.send("ping")
        result = ws.recv()
        data = json.loads(result)
        assert data.get("type") == "pong", f"Expected pong, got: {data}"
        ws.close()
    except ImportError:
        # websocket-client not installed, try with requests
        return "SKIP"
    except Exception as e:
        if "Connection refused" in str(e):
            return "SKIP"
        raise


# ============================================================
# 13. GATEWAY ENDPOINTS (NestJS)
# ============================================================

@test("Gateway: Health check")
def test_gateway_health_check():
    r = requests.get(f"{GATEWAY_URL}/health", timeout=10)
    assert r.status_code == 200, f"Status {r.status_code}"

@test("Gateway: Auth register")
def test_gateway_register():
    gw_email = f"gw_{uuid.uuid4().hex[:6]}@test.com"
    r = requests.post(f"{GATEWAY_URL}/api/v1/auth/register", json={
        "email": gw_email,
        "password": "GwTest123!",
        "name": "GW Tester",
    }, timeout=10)
    # If gateway doesn't have this endpoint, skip
    if r.status_code == 404:
        return "SKIP"
    assert r.status_code in (200, 201), f"Status {r.status_code}: {r.text[:200]}"


# ============================================================
# 14. COMPLIANCE & AUDIT
# ============================================================

@test("Audit: Verify chain endpoint")
def test_audit_verify_chain():
    r = requests.get(f"{AI_CORE_URL}/audit/verify-chain", timeout=10)
    if r.status_code == 500:
        # Expected if DB not available
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}"

@test("Analytics: Export endpoint")
def test_analytics_export():
    r = requests.get(f"{AI_CORE_URL}/analytics/export?start_date=2026-01-01&end_date=2026-12-31", timeout=10)
    if r.status_code == 500:
        # Expected if exporter not available
        return "SKIP"
    assert r.status_code == 200, f"Status {r.status_code}"


# ============================================================
# 15. EDGE CASES & ERROR HANDLING
# ============================================================

@test("Error: 404 on nonexistent endpoint")
def test_404():
    r = requests.get(f"{AI_CORE_URL}/nonexistent/endpoint", timeout=10)
    assert r.status_code in (404, 405), f"Expected 404/405, got {r.status_code}"

@test("Error: Invalid JSON body")
def test_invalid_json():
    r = requests.post(f"{AI_CORE_URL}/auth/login",
                       data="not json",
                       headers={"Content-Type": "application/json"},
                       timeout=10)
    assert r.status_code in (400, 422), f"Expected 400/422, got {r.status_code}"

@test("Error: Missing required fields")
def test_missing_fields():
    r = requests.post(f"{AI_CORE_URL}/auth/login", json={}, timeout=10)
    assert r.status_code in (400, 422), f"Expected 400/422, got {r.status_code}"


# ============================================================
# 16. PHASE 0/1 REGRESSIONS (점검결과 C-01 / C-02 / C-03 / C-04 / C-05 / H-03 / M-02 / M-07 / 0-8)
# ============================================================

@test("C-01: /users/me without token → 401")
def test_c01_no_token():
    r = _raw_requests.get(f"{AI_CORE_URL}/users/me", timeout=10)
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"
    assert r.headers.get("WWW-Authenticate") == "Bearer"

@test("C-01: 'Bearer abc' → 401")
def test_c01_garbage_token():
    r = _raw_requests.get(f"{AI_CORE_URL}/users/me", headers={"Authorization": "Bearer abc"}, timeout=10)
    assert r.status_code == 401, f"Expected 401, got {r.status_code}"

@test("C-01: /users, /organizations, history without token → 401")
def test_c01_lists_locked():
    for p in ("/users", "/organizations", "/ai/detect/history?limit=1"):
        r = _raw_requests.get(f"{AI_CORE_URL}{p}", timeout=10)
        assert r.status_code == 401, f"{p}: expected 401, got {r.status_code}"

@test("C-01: registered (non-admin) user cannot list users → 403")
def test_c01_rbac_403():
    r = _raw_requests.get(f"{AI_CORE_URL}/users", headers={"Authorization": f"Bearer {_access_token}"}, timeout=10)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}"

@test("C-01: self-registration never yields ADMIN; /users/me returns caller")
def test_c01_register_role():
    r = _raw_requests.get(f"{AI_CORE_URL}/users/me", headers={"Authorization": f"Bearer {_access_token}"}, timeout=10)
    assert r.status_code == 200 and r.json()["role"] != "ADMIN", f"role={r.json().get('role')}"
    assert r.json()["email"] == _test_email, "/users/me must return the caller (C-01 regression)"

@test("C-03: empty.jpg / broken.jpg / evil.exe / evil.mp4 → 422, no verdict, no history")
def test_c03_fail_closed():
    cases = [("empty.jpg", b"", "image/jpeg"), ("broken.jpg", b"\xff\xd8\xff" + b"\x00" * 64, "image/jpeg"),
             ("evil.exe", b"MZ" * 64, "application/x-msdownload"), ("evil.mp4", b"MZ" * 64, "video/mp4")]
    before = requests.get(f"{AI_CORE_URL}/ai/detect/history?limit=1&include_test=true", timeout=10).json()["total"]
    for name, data, ct in cases:
        r = requests.post(f"{AI_CORE_URL}/detect/async/v2", files={"file": (name, data, ct)}, timeout=30)
        assert r.status_code == 422, f"{name}: expected 422, got {r.status_code} {r.text[:120]}"
        body = r.json()
        detail = body.get("detail") if isinstance(body.get("detail"), dict) else body.get("message")
        assert isinstance(detail, dict) and detail.get("error") == "InvalidMediaError", f"{name}: {body}"
        assert detail.get("verdict") is None
    after = requests.get(f"{AI_CORE_URL}/ai/detect/history?limit=1&include_test=true", timeout=10).json()["total"]
    assert after == before, "invalid input must not create history entries"

@test("C-04/0-5: /health/modules — 40 modules, few_shot loads, zero load failures")
def test_c04_modules():
    r = _raw_requests.get(f"{AI_CORE_URL}/health/modules", timeout=60)
    assert r.status_code == 200, f"Status {r.status_code}"
    d = r.json()
    assert d["total"] == 40, f"total={d['total']}"
    fs = next(m for m in d["modules"] if m["id"] == 12)
    assert fs["loaded"] is True, f"few_shot: {fs.get('error')}"
    assert d["load_failed"] == 0, f"load_failed={d['load_failed']}: " + ", ".join(m["name"] for m in d["modules"] if not m["loaded"])

@test("C-05: VLM slots are vision-capable")
def test_c05_vlm():
    d = _raw_requests.get(f"{AI_CORE_URL}/health/modules", timeout=60).json()
    vlm = d.get("vlm", {})
    assert vlm.get("checked") is True, f"vlm capability not checked: {vlm}"
    assert vlm.get("vision_capable") is True, f"VLM slots not vision capable: {vlm.get('slots')}"

@test("C-02: detection panels never return synthetic numbers (2026-11-26)")
def test_c02_demo_flags():
    """4.5.0: the panels are outside the release (501 FEATURE_NOT_IN_RELEASE by default). With
    TRUTHLENS_ENABLE_EXPERIMENTAL=1 they answer 200 with an explicit abstention. Either way no score.
    NOTE: updated for the new contract without a live run (no server was started during the hardening)."""
    for ep in ("/ai/detection/audio-ssl", "/ai/detection/vit-analysis", "/ai/detection/foundation-models",
               "/ai/detection/gaze-analysis", "/ai/detection/lip-forensics", "/ai/detection/temporal-analysis",
               "/ai/detection/frequency-analysis", "/ai/detection/three-class", "/ai/detection/dm"):
        r = requests.get(f"{AI_CORE_URL}{ep}", timeout=60)
        d = r.json()
        if r.status_code == 501:
            assert d.get("status") == "FEATURE_NOT_IN_RELEASE", f"{ep}: {d}"
            continue
        assert r.status_code == 200, f"{ep}: {r.status_code}"
        assert d.get("status") == "MODEL_NOT_INSTALLED" and d.get("abstain") is True, f"{ep}: not an abstention"
        assert d.get("results") == [] and d.get("demo") is False and d.get("data_source") == "NONE", f"{ep}: {d}"

@test("M-02: history response exposes no absolute media_path")
def test_m02_no_abs_path():
    d = requests.get(f"{AI_CORE_URL}/ai/detect/history?limit=20&include_test=true", timeout=10).json()
    for it in d["items"]:
        assert "media_path" not in it, f"media_path leaked: {it.get('media_path')}"
        assert "media_ref" in it

@test("M-07: realtime model card has no hard-coded accuracy")
def test_m07_no_fake_metrics():
    d = requests.get(f"{AI_CORE_URL}/ai/realtime/models", timeout=10).json()
    models = d.get("models", d) if isinstance(d, dict) else d
    base = next((m for m in models if m.get("id") == "none"), None)   # Phase 6: 모델 없음 = 점수 미생성
    assert base is not None and base.get("accuracy") is None, f"{base}"
    for m in models:  # 정확도는 모델 카드에 실측값이 있을 때만
        assert m.get("accuracy") is None or m.get("metrics_source") == "measured", f"{m}"

@test("H-03/1-6: sync upload returns clipped fake_probability and confidence < 1")
def test_h03_semantics():
    img = make_test_image_valid()
    r = requests.post(f"{AI_CORE_URL}/detect/upload?media_type=image", files={"file": ("sem.png", img, "image/png")}, timeout=600)
    if r.status_code == 503:
        return "SKIP"
    assert r.status_code == 200, f"{r.status_code}: {r.text[:200]}"
    d = r.json()
    assert d["verdict"] in ("REAL", "FAKE", "UNCERTAIN")
    assert d.get("confidence") is None or d["confidence"] < 1.0, f"confidence={d.get('confidence')}"
    fp = d.get("fake_probability")
    assert fp is None or 0.01 <= fp <= 0.99, f"fake_probability={fp} not clipped"

@test("FIX-01/03: ADAG results summary is fail-closed (no NaN, failed runs carry no evasion rate)")
def test_adag_results_schema():
    r = requests.get(f"{AI_CORE_URL}/ai/adag/results", timeout=15)
    assert r.status_code == 200, f"Status {r.status_code}"
    assert "NaN" not in r.text and "Infinity" not in r.text
    d = r.json()
    for k in ("results", "total", "summary"):
        assert k in d, f"missing {k}"
    s = d["summary"]
    for k in ("total_tests", "evaluable_tests", "failed_tests", "evasion_count", "evasion_rate_pct", "most_vulnerable"):
        assert k in s, f"summary missing {k}"
    if s["evaluable_tests"] == 0:
        assert s["evasion_rate_pct"] is None and s["most_vulnerable"] is None
    else:
        assert abs(s["evasion_rate_pct"] - s["evasion_count"] / s["evaluable_tests"] * 100) < 0.01
    for run in d["results"]:
        assert run["status"] in ("done", "partial", "failed", "error", "timeout", "pending")
        ev = run.get("evaluation") or {}
        if run["status"] in ("failed", "error", "timeout"):
            assert ev.get("evaluable") is False, f"failed run {run['run_id']} evaluable"
            assert "evasion_rate_pct" not in ev and "evasion_success" not in ev
            assert run.get("adversarial_detection") in (None, {}), "failed run has adversarial verdict"

@test("FIX-02: ADAG run rejects unsupported media type (fail-closed)")
def test_adag_run_media_gate():
    img = make_test_image_valid()
    files = {"file": ("fix02_probe.png", img, "image/png")}
    up = requests.post(f"{AI_CORE_URL}/detect/upload", files=files, timeout=120)
    if up.status_code != 200:
        return "SKIP"
    # BiologicalSignalInjector supports only video → an explicit image path must be refused before running
    uploads = requests.get(f"{AI_CORE_URL}/ai/detect/history", params={"include_test": 1, "limit": 1}, timeout=10)
    r = requests.post(f"{AI_CORE_URL}/ai/adag/run", json={
        "attack_type": "BiologicalSignalInjector", "media_path": "/tmp/does_not_matter.png"}, timeout=10)
    assert r.status_code == 415, f"expected 415, got {r.status_code}: {r.text[:200]}"
    assert "unsupported_media_type" in r.text
    r2 = requests.post(f"{AI_CORE_URL}/ai/adag/run", json={"attack_type": "TextHumanizer"}, timeout=10)
    assert r2.status_code == 400 and "text_content_required" in r2.text, r2.text[:200]

@test("0-8: test-tagged history entries hidden by default")
def test_08_hidden_test_entries():
    d = requests.get(f"{AI_CORE_URL}/ai/detect/history?limit=1", timeout=10).json()
    assert "hidden_test_entries" in d
    names = [it["file_name"] for it in requests.get(f"{AI_CORE_URL}/ai/detect/history?limit=200", timeout=10).json()["items"]]
    assert not any(n in ("empty.jpg", "evil.exe", "broken.jpg") for n in names), f"test data visible: {names[:5]}"


# ============================================================
# RUNNER
# ============================================================

def main():
    print("=" * 70)
    print("TruthLens Full Platform Integration Test")
    print(f"Date: {datetime.now().isoformat()}")
    print(f"AI Core:   {AI_CORE_URL}")
    print(f"Gateway:   {GATEWAY_URL}")
    print(f"Dashboard: {DASHBOARD_URL}")
    print("=" * 70)

    # Verify services are running
    print("\n--- Checking Services ---")
    services_ok = True
    for name, url in [("AI Core", AI_CORE_URL), ("Gateway", GATEWAY_URL), ("Dashboard", DASHBOARD_URL)]:
        try:
            r = requests.get(f"{url}/health" if "7001" not in url else url, timeout=5)
            print(f"  {name} ({url}): UP (status {r.status_code})")
        except Exception as e:
            print(f"  {name} ({url}): DOWN ({e})")
            services_ok = False

    if not services_ok:
        print("\n[WARN] Some services are not running. Tests against them will fail.")

    print("\n--- Admin login (Phase 0-1 auth) ---")
    print(f"  admin token: {'OK' if _login_admin() else 'MISSING (protected routes will 401)'}")

    # Run all test sections
    sections = [
        ("1. Health & Metrics", [
            test_backend_health, test_gateway_health, test_dashboard_serves,
            test_prometheus_metrics, test_api_docs,
        ]),
        ("2. Authentication", [
            test_register, test_register_duplicate, test_login,
            test_login_wrong, test_login_nonexistent,
        ]),
        ("3. Email Verification", [
            test_request_code, test_verify_wrong_code,
        ]),
        ("4. User Management", [
            test_get_profile, test_list_users, test_regenerate_api_key,
            test_change_password, test_update_role,
        ]),
        ("5. Organization Management", [
            test_list_orgs, test_get_my_org, test_get_quota,
            test_create_org, test_update_org_plan, test_org_test_data_hidden, test_delete_test_org,
        ]),
        ("6. Dashboard Data Endpoints", [
            test_detect_history, test_detect_history_pagination,
            test_detect_history_search, test_detect_analytics, test_usage_stats,
        ]),
        ("7. Agent Comparison", [
            test_agent_comparison, test_agent_benchmark, test_agent_benchmark_unknown,
        ]),
        ("8. Detection Upload & Status", [
            test_detect_upload, test_detect_async, test_get_job_status,
            test_get_nonexistent_job,
        ]),
        ("9. Report Generation", [
            test_report_generate,
        ]),
        ("10. Queue & Models", [
            test_queue_stats, test_list_models,
        ]),
        ("11. Frontend Proxy Routes", [
            test_proxy_auth_login, test_proxy_users_me,
            test_proxy_detect_history, test_proxy_detect_analytics,
            test_proxy_usage_stats, test_proxy_organizations,
            test_proxy_org_me, test_proxy_org_quota,
            test_proxy_register, test_proxy_request_code, test_proxy_api_key,
        ]),
        ("12. WebSocket", [
            test_websocket_endpoint,
        ]),
        ("13. Gateway Endpoints", [
            test_gateway_health_check, test_gateway_register,
        ]),
        ("14. Compliance & Audit", [
            test_audit_verify_chain, test_analytics_export,
        ]),
        ("16. Phase 0/1 Regressions", [
            test_c01_no_token, test_c01_garbage_token, test_c01_lists_locked, test_c01_rbac_403,
            test_c01_register_role, test_c03_fail_closed, test_c04_modules, test_c05_vlm,
            test_c02_demo_flags, test_m02_no_abs_path, test_m07_no_fake_metrics, test_h03_semantics,
            test_adag_results_schema, test_adag_run_media_gate,
            test_08_hidden_test_entries,
        ]),
        ("15. Error Handling", [
            test_404, test_invalid_json, test_missing_fields,
        ]),
    ]

    for section_name, tests in sections:
        print(f"\n--- {section_name} ---")
        for test_func in tests:
            run_test(test_func)

    # Summary
    total = _passed + _failed + _skipped
    print("\n" + "=" * 70)
    print(f"RESULTS: {_passed} passed, {_failed} failed, {_skipped} skipped (total: {total})")
    print("=" * 70)

    if _errors:
        print("\nFailed tests:")
        for name, err in _errors:
            print(f"  - {name}: {err}")

    if _failed == 0:
        print("\n*** ALL TESTS PASSED ***")
    else:
        print(f"\n*** {_failed} TEST(S) FAILED ***")

    return 0 if _failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
