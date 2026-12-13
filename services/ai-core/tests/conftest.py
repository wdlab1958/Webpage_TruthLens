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
# agents_config.yaml is rewritten by config endpoints (PUT /ai/*/config, POST /ai/mc-fusion/apply):
# tests work on a temp copy, never on the live config/agents_config.yaml.
_REAL_AGENTS_CFG = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'config', 'agents_config.yaml')
_TMP_AGENTS_CFG = os.path.join(_TMP_ADMIN_DIR, "agents_config.yaml")
if os.path.exists(_REAL_AGENTS_CFG):
    shutil.copy2(_REAL_AGENTS_CFG, _TMP_AGENTS_CFG)
os.environ["TRUTHLENS_AGENTS_CONFIG_PATH"] = _TMP_AGENTS_CFG
os.environ["TRUTHLENS_ADMIN_DB_PATH"] = _TMP_ADMIN_DB

# 2026-11-26: unit tests must not read or write ANY live data directory (uploads, reports, history,
# result cache, JWT/bootstrap secrets). Everything below points into the per-session temp dir.
_REAL_HISTORY = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'logs', 'analysis_history.json')
_TMP_HISTORY = os.path.join(_TMP_ADMIN_DIR, "analysis_history.json")
if os.path.exists(_REAL_HISTORY):
    shutil.copy2(_REAL_HISTORY, _TMP_HISTORY)
os.environ["TRUTHLENS_HISTORY_PATH"] = _TMP_HISTORY
os.environ["UPLOAD_DIR"] = os.path.join(_TMP_ADMIN_DIR, "uploads")
os.environ["PDF_REPORT_DIR"] = os.path.join(_TMP_ADMIN_DIR, "pdf-reports")
os.environ["LOCAL_STORAGE_PATH"] = os.path.join(_TMP_ADMIN_DIR, "storage")
os.environ["TRUTHLENS_PANEL_RESULTS_DIR"] = os.path.join(_TMP_ADMIN_DIR, "panel_results")  # detection panels
os.environ["TRUTHLENS_ADAG_DATA_DIR"] = os.path.join(_TMP_ADMIN_DIR, "adag")   # traces / results / attack outputs
for _k in ("MINIO_ROOT_USER", "MINIO_ROOT_PASSWORD", "DATABASE_URL"):
    os.environ.pop(_k, None)   # never talk to a live object store / database from unit tests
os.environ.setdefault("TRUTHLENS_RESULT_CACHE_DIR", os.path.join(_TMP_ADMIN_DIR, "result_cache"))
os.environ["TRUTHLENS_JWT_SECRET"] = "pytest-only-" + uuid.uuid4().hex + uuid.uuid4().hex
os.environ.pop("TRUTHLENS_BOOTSTRAP_TOKEN", None)
os.environ.pop("TRUTHLENS_ALLOW_SELF_REGISTRATION", None)
os.environ.pop("WDLAB_API_KEY_ADMIN", None)
# Legacy routing tests exercise screens that are excluded from the sellable release; they run with the
# explicit experimental flag. The DEFAULT (flag off → 501) is asserted in tests/test_release_scope.py.
os.environ["TRUTHLENS_ENABLE_EXPERIMENTAL"] = "1"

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


@pytest.fixture
def open_registration(monkeypatch):
    """Self-registration is CLOSED by default (2026-11-26). Tests that exercise the registration flow
    opt in explicitly and make sure the store is past the first-admin bootstrap stage."""
    server = _ensure_test_users()
    monkeypatch.setenv("TRUTHLENS_ALLOW_SELF_REGISTRATION", "1")
    placeholder = "00000000-0000-4000-8000-0000000real1"
    added = False
    if not server._has_real_users():
        server._dev_users[placeholder] = {"id": placeholder, "email": "existing-admin@truthlens.test",
                                          "name": "existing admin", "password": "x", "role": "ADMIN",
                                          "isActive": False, "createdAt": "2026-01-01T00:00:00"}
        added = True
    yield
    if added:
        server._dev_users.pop(placeholder, None)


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
