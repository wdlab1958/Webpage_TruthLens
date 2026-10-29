"""FIX-04 (2026-10-29, ADR-022): test organizations are tagged at write time and hidden by default."""
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


@pytest.fixture(scope="module")
def client():
    from api.server import app
    return TestClient(app)


def test_pytest_uses_temp_admin_db():
    from api import server
    assert "truthlens-pytest-admin-" in str(server._ADMIN_DB_PATH)
    assert str(server._ADMIN_DB_PATH).endswith("admin_db.json")
    assert "logs/admin_db.json" not in str(server._ADMIN_DB_PATH).replace("\\", "/") or \
        "truthlens-pytest-admin-" in str(server._ADMIN_DB_PATH)


def test_is_test_org_patterns():
    from api.server import _is_test_org
    assert _is_test_org("Test Org 123")
    assert _is_test_org("Acme", "Unit test org")
    assert _is_test_org("Test Org abc", "Integration test organization")
    assert not _is_test_org("WDLAB@2023-2026")
    assert not _is_test_org("Default Organization", "Default dev organization")
    assert not _is_test_org("Contest Media Inc")


def test_create_test_org_is_tagged_and_hidden(client):
    r = client.post("/organizations", json={"name": "Test Org fix04", "description": "Unit test org"})
    assert r.status_code == 200
    org = r.json()
    assert org["is_test"] is True
    default_ids = {o["id"] for o in client.get("/organizations").json()}
    assert org["id"] not in default_ids
    all_ids = {o["id"] for o in client.get("/organizations?include_test=true").json()}
    assert org["id"] in all_ids
    # /organizations/me never returns a test org
    me = client.get("/organizations/me").json()
    assert not me.get("is_test")
    client.delete(f"/organizations/{org['id']}")


def test_default_list_has_no_test_orgs(client):
    for o in client.get("/organizations").json():
        assert not o.get("is_test"), o["name"]


def test_explicit_flag_wins(client):
    r = client.post("/organizations", json={"name": "Real Customer Ltd", "is_test": True})
    assert r.json()["is_test"] is True
    client.delete(f"/organizations/{r.json()['id']}")
