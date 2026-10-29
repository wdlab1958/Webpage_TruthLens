"""
Shared pytest configuration.

Phase 0-1 made every non-whitelisted route require a JWT. Existing API tests were
written against the open dev server, so this conftest injects an in-process ADMIN
principal into every TestClient (Authorization: Bearer <signed JWT>). Tests that
exercise 401/403 behaviour explicitly override or drop the header.
"""
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault("INFERENCE_ENGINE", "ollama")
os.environ.setdefault("TRUTHLENS_RESULT_CACHE", "0")

# FIX-04 / ADR-022: unit tests must never write into the dev admin store (logs/admin_db.json).
# Copy it to a per-session temp file and point the server at the copy before api.server is imported.
import shutil  # noqa: E402
import tempfile  # noqa: E402

_REAL_ADMIN_DB = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'logs', 'admin_db.json')
_TMP_ADMIN_DIR = tempfile.mkdtemp(prefix="truthlens-pytest-admin-")
_TMP_ADMIN_DB = os.path.join(_TMP_ADMIN_DIR, "admin_db.json")
if os.path.exists(_REAL_ADMIN_DB):
    shutil.copy2(_REAL_ADMIN_DB, _TMP_ADMIN_DB)
os.environ["TRUTHLENS_ADMIN_DB_PATH"] = _TMP_ADMIN_DB

TEST_ADMIN_ID = "00000000-0000-4000-8000-00000000adm1"
TEST_ANALYST_ID = "00000000-0000-4000-8000-00000000ana1"
TEST_VIEWER_ID = "00000000-0000-4000-8000-00000000vie1"


def _ensure_test_users():
    """Insert deterministic ADMIN/ANALYST/VIEWER users into the in-memory store (not persisted)."""
    from api import server
    from core import auth
    users = {
        TEST_ADMIN_ID: ("ADMIN", "pytest-admin@truthlens.test"),
        TEST_ANALYST_ID: ("ANALYST", "pytest-analyst@truthlens.test"),
        TEST_VIEWER_ID: ("VIEWER", "pytest-viewer@truthlens.test"),
    }
    for uid, (role, email) in users.items():
        if uid not in server._dev_users:
            server._dev_users[uid] = {
                "id": uid, "email": email, "name": f"pytest {role.lower()}",
                "password": auth.hash_password("pytest-password-123"),
                "role": role, "isActive": True, "createdAt": "2026-01-01T00:00:00",
                "_pytest": True,
            }
    return server


def token_for(role: str = "ADMIN") -> str:
    server = _ensure_test_users()
    from core import auth
    uid = {"ADMIN": TEST_ADMIN_ID, "ANALYST": TEST_ANALYST_ID, "VIEWER": TEST_VIEWER_ID}[role]
    return auth.create_access_token(server._dev_users[uid])


def _patch_testclient_default_auth():
    """Every TestClient gets an ADMIN bearer token by default.

    Applied at conftest import time (collection) because several test modules build a
    module-level ``client = TestClient(app)`` before any fixture runs.
    """
    from fastapi.testclient import TestClient
    if getattr(TestClient, "_truthlens_auth_patched", False):
        return
    original_init = TestClient.__init__

    def patched_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        try:
            self.headers["Authorization"] = f"Bearer {token_for('ADMIN')}"
        except Exception:
            pass

    TestClient.__init__ = patched_init
    TestClient._truthlens_auth_patched = True


_patch_testclient_default_auth()


@pytest.fixture(scope="session", autouse=True)
def _cleanup_pytest_users():
    """The session worked on a temp copy of the admin DB; remove it at session end (FIX-04)."""
    yield
    try:
        from api import server
        assert str(server._ADMIN_DB_PATH) == _TMP_ADMIN_DB, "pytest must not touch the dev admin DB"
    except Exception:
        pass
    shutil.rmtree(_TMP_ADMIN_DIR, ignore_errors=True)
