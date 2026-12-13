"""
Phase 0-2: 인증/인가 회귀 매트릭스

모든 등록 경로 × {무토큰, 위조토큰, 만료토큰, 하위권한} 에 대해 401/403 을 기대한다.
Exit Gate 0: 인증 매트릭스 100% 통과.
"""
import os
import sys
import time

import jwt
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from api.server import app  # noqa: E402
from core import auth  # noqa: E402
from tests.conftest import token_for  # noqa: E402

client = TestClient(app)
client.headers.pop("Authorization", None)  # this module controls auth explicitly

METHODS = ("GET", "POST", "PUT", "DELETE", "PATCH")


def _concrete(path: str) -> str:
    """Replace path params with dummy values."""
    import re
    return re.sub(r"\{[^}]+\}", "test-id", path)


def _protected_routes():
    out = []
    for r in app.routes:
        path = getattr(r, "path", None)
        methods = getattr(r, "methods", None)
        if not path or not methods:
            continue
        if auth.is_public_path(path):
            continue
        for m in methods:
            if m in METHODS:
                out.append((m, path))
    return sorted(set(out))


PROTECTED = _protected_routes()
# 2026-12-13: 18 per-panel /ai/detection routes were consolidated into 4 parameterised ones (api/panel_routes.py)
assert len(PROTECTED) >= 130, f"route discovery returned only {len(PROTECTED)} routes"


def _req(method, path, token=None, api_key=None):
    headers = {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    if api_key is not None:
        headers["X-API-Key"] = api_key
    return client.request(method, _concrete(path), headers=headers)


# ──────────────────────────────────────────────────────────────────────
# 1) No token → 401 on every protected route
# ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("method,path", PROTECTED)
def test_no_token_is_401(method, path):
    r = _req(method, path)
    assert r.status_code == 401, f"{method} {path} → {r.status_code} (expected 401)"
    assert r.headers.get("www-authenticate") == "Bearer"


# ──────────────────────────────────────────────────────────────────────
# 2) Forged token (wrong secret) → 401
# ──────────────────────────────────────────────────────────────────────
FORGED = jwt.encode({"sub": "x", "role": "ADMIN", "iss": auth.JWT_ISSUER,
                     "iat": int(time.time()), "exp": int(time.time()) + 3600},
                    "not-the-real-secret", algorithm="HS256")


@pytest.mark.parametrize("method,path", PROTECTED)
def test_forged_token_is_401(method, path):
    r = _req(method, path, token=FORGED)
    assert r.status_code == 401, f"{method} {path} → {r.status_code} (expected 401)"
    assert r.json().get("code") == "token_invalid"


# ──────────────────────────────────────────────────────────────────────
# 3) Expired token → 401
# ──────────────────────────────────────────────────────────────────────
def _expired_admin_token():
    from tests.conftest import _ensure_test_users, TEST_ADMIN_ID
    server = _ensure_test_users()
    return auth.create_access_token(server._dev_users[TEST_ADMIN_ID], expires_min=-5)


@pytest.mark.parametrize("method,path", PROTECTED)
def test_expired_token_is_401(method, path):
    r = _req(method, path, token=_expired_admin_token())
    assert r.status_code == 401, f"{method} {path} → {r.status_code} (expected 401)"
    assert r.json().get("code") == "token_expired"


# ──────────────────────────────────────────────────────────────────────
# 4) Lower role than required → 403 (for every route whose min role > VIEWER)
# ──────────────────────────────────────────────────────────────────────
ELEVATED = [(m, p) for m, p in PROTECTED if auth.required_role(m, _concrete(p)) != "VIEWER"]
assert ELEVATED, "no elevated routes discovered"


@pytest.mark.parametrize("method,path", ELEVATED)
def test_viewer_cannot_use_elevated_routes(method, path):
    r = _req(method, path, token=token_for("VIEWER"))
    assert r.status_code == 403, f"{method} {path} → {r.status_code} (expected 403 for VIEWER)"
    assert r.json().get("required_role") in ("ANALYST", "ADMIN")


ADMIN_ONLY = [(m, p) for m, p in PROTECTED if auth.required_role(m, _concrete(p)) == "ADMIN"]


@pytest.mark.parametrize("method,path", ADMIN_ONLY)
def test_analyst_cannot_use_admin_routes(method, path):
    r = _req(method, path, token=token_for("ANALYST"))
    assert r.status_code == 403, f"{method} {path} → {r.status_code} (expected 403 for ANALYST)"


# ──────────────────────────────────────────────────────────────────────
# 5) Positive controls: a valid token is accepted (never 401/403)
# ──────────────────────────────────────────────────────────────────────
def test_admin_token_accepted_users_list():
    r = _req("GET", "/users", token=token_for("ADMIN"))
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert all("password" not in u for u in r.json())


def test_viewer_token_accepted_on_profile():
    r = _req("GET", "/users/me", token=token_for("VIEWER"))
    assert r.status_code == 200
    assert r.json()["role"] == "VIEWER"
    assert r.json()["email"] == "pytest-viewer@truthlens.test"


def test_users_me_returns_caller_not_first_user():
    """C-01 regression: /users/me used to return the first stored user regardless of caller."""
    a = _req("GET", "/users/me", token=token_for("ANALYST")).json()
    v = _req("GET", "/users/me", token=token_for("VIEWER")).json()
    assert a["id"] != v["id"]


def test_public_paths_without_token():
    for p in ("/health", "/health/modules", "/metrics", "/docs", "/openapi.json"):
        r = client.get(p)
        assert r.status_code == 200, f"{p} → {r.status_code}"


def test_arbitrary_bearer_value_rejected():
    r = _req("GET", "/users/me", token="abc")
    assert r.status_code == 401


def test_api_key_header_authenticates():
    from tests.conftest import _ensure_test_users, TEST_ANALYST_ID
    server = _ensure_test_users()
    server._dev_api_keys[TEST_ANALYST_ID] = {"key": "tl_pytest_key", "created_at": "2026-01-01T00:00:00",
                                             "expires_at": "2099-01-01T00:00:00"}
    r = _req("GET", "/users/me", api_key="tl_pytest_key")
    assert r.status_code == 200 and r.json()["role"] == "ANALYST"
    r = _req("GET", "/users", api_key="tl_pytest_key")
    assert r.status_code == 403
    del server._dev_api_keys[TEST_ANALYST_ID]


@pytest.mark.usefixtures("open_registration")
def test_register_never_grants_admin():
    import uuid
    r = client.post("/auth/register", json={"email": f"reg_{uuid.uuid4().hex[:6]}@t.test",
                                            "password": "StrongPass123", "name": "R"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] != "ADMIN"
    assert r.json()["token_type"] == "bearer"
    # token is a real JWT with the configured issuer
    claims = jwt.decode(r.json()["access_token"], auth.get_jwt_secret(), algorithms=["HS256"], issuer=auth.JWT_ISSUER)
    assert claims["role"] == r.json()["user"]["role"]
    # cleanup (not persisted beyond this run)
    from api import server
    uid = r.json()["user"]["id"]
    server._dev_users.pop(uid, None)
    server._save_admin_db()


def test_permission_matrix_document():
    r = _req("GET", "/auth/permissions", token=token_for("VIEWER"))
    assert r.status_code == 200
    body = r.json()
    assert body["default_write_role"] == "ADMIN"
    assert any(rule["min_role"] == "ADMIN" for rule in body["rules"])


def test_coverage_summary():
    """Exit Gate 0 KPI: 인증 커버리지 = 보호 대상 엔드포인트 중 401/403 정상 비율 (목표 100%)."""
    ok = 0
    for m, p in PROTECTED:
        if _req(m, p).status_code == 401:
            ok += 1
    assert ok == len(PROTECTED), f"auth coverage {ok}/{len(PROTECTED)}"
