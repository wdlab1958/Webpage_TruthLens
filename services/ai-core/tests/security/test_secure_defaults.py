"""
C3 / T8 — secure-by-default regression tests (2026-11-26).

What must hold on the DEFAULT configuration (no opt-in environment variable set):
  * every non-public HTTP route rejects unauthenticated requests (tests/security/test_authz_matrix.py
    enumerates all routes; here the invariants around it are pinned);
  * WebSocket endpoints reject unauthenticated connections (they were open before);
  * there is no auth opt-out switch, no seed credential, no default signing secret;
  * a weak/default JWT secret makes the server refuse to start;
  * the first ADMIN can only be created with the one-time bootstrap token; later self-registration is closed;
  * no wildcard CORS;
  * user-supplied URLs cannot reach private/loopback/link-local addresses (SSRF), also via redirects.
"""
import asyncio
import os
import re
import sys
import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from api import server  # noqa: E402
from api.server import app  # noqa: E402
from core import auth, url_guard  # noqa: E402
from tests.conftest import token_for  # noqa: E402

anon = TestClient(app)
anon.headers.pop("Authorization", None)


# ───────────────────────── authentication is always on ─────────────────────────
def test_no_auth_opt_out_switch_exists_in_code():
    """Auth cannot be disabled by configuration: no AUTH_DISABLED-style flag is read anywhere."""
    src = os.path.join(os.path.dirname(__file__), '..', '..', 'src')
    pat = re.compile(r"(DISABLE_AUTH|AUTH_DISABLED|NO_AUTH|SKIP_AUTH|AUTH_OPTIONAL|TRUTHLENS_AUTH\s*=)", re.I)
    hits = []
    for root, _, files in os.walk(src):
        for f in files:
            if f.endswith(".py"):
                text = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
                if pat.search(text):
                    hits.append(f)
    assert hits == []


@pytest.mark.parametrize("method,path", [
    ("POST", "/detect/upload"), ("POST", "/detect/url"), ("GET", "/ai/detect/history"),
    ("GET", "/users"), ("GET", "/release/scope"), ("GET", "/admin/retention"),
    ("POST", "/admin/retention/purge"), ("GET", "/models"), ("POST", "/ai/forensic-report/export"),
    ("DELETE", "/ai/detect/history"), ("PUT", "/ai/ollama/config"),
])
def test_default_config_rejects_unauthenticated(method, path):
    r = anon.request(method, path)
    assert r.status_code == 401, f"{method} {path} → {r.status_code}"
    assert r.json()["code"] == "missing_credentials"


def test_public_surface_is_exactly_the_documented_whitelist():
    assert auth.PUBLIC_EXACT == {
        "/", "/health", "/health/modules", "/health/models", "/metrics",
        "/auth/login", "/auth/register", "/auth/request-code", "/auth/verify-code",
        "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect",
    }
    assert auth.PUBLIC_PREFIXES == ("/static/",)


def test_new_admin_endpoints_need_admin_role():
    for role, expected in (("VIEWER", 403), ("ANALYST", 403), ("ADMIN", 200)):
        r = anon.get("/admin/retention", headers={"Authorization": f"Bearer {token_for(role)}"})
        assert r.status_code == expected, role
    r = anon.post("/admin/retention/purge", headers={"Authorization": f"Bearer {token_for('ANALYST')}"})
    assert r.status_code == 403


# ───────────────────────── WebSockets ─────────────────────────
@pytest.mark.parametrize("path", ["/ws/task/some-task", "/ws/stream/some-session"])
def test_websocket_rejects_unauthenticated(path):
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect(path):
            pass
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect(path + "?token=not-a-jwt"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect(path, headers={"X-API-Key": "tl_" + "0" * 32}):
            pass


def test_websocket_accepts_valid_token_via_query_or_header():
    tok = token_for("VIEWER")
    with anon.websocket_connect(f"/ws/task/t-1?token={tok}") as ws:
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}
    with anon.websocket_connect("/ws/task/t-2", headers={"Authorization": f"Bearer {tok}"}) as ws:
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}


def test_websocket_result_messages_carry_usage_notice():
    tok = token_for("VIEWER")
    with anon.websocket_connect(f"/ws/task/t-3?token={tok}") as ws:
        asyncio.run(server.ws_manager.send_task_result("t-3", {"status": "DONE", "verdict": "FAKE"}))
        msg = ws.receive_json()
        assert msg["type"] == "result" and msg["usage_notice"]["sole_evidence"] is False


# ───────────────────────── secrets ─────────────────────────
@pytest.mark.parametrize("weak", ["changeme", "secret", "truthlens-jwt-secret-change-me", "short",
                                  "a" * 40, "please-change-me-" + "x" * 30, "wdlab_admin_change_me"])
def test_weak_or_default_jwt_secret_refuses_to_start(monkeypatch, weak):
    monkeypatch.setattr(auth, "_SECRET_CACHE", None)
    monkeypatch.setenv("TRUTHLENS_JWT_SECRET", weak)
    with pytest.raises(auth.InsecureSecretError):
        auth.get_jwt_secret()


def test_lifespan_fails_fast_on_weak_secret(monkeypatch):
    monkeypatch.setattr(auth, "_SECRET_CACHE", None)
    monkeypatch.setenv("TRUTHLENS_JWT_SECRET", "changeme")

    async def boot():
        async with server.lifespan(app):
            pass
    with pytest.raises(auth.InsecureSecretError):
        asyncio.run(boot())


def test_missing_secret_is_generated_randomly_not_defaulted(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "_SECRET_CACHE", None)
    monkeypatch.delenv("TRUTHLENS_JWT_SECRET", raising=False)
    monkeypatch.setenv("TRUTHLENS_HOME", str(tmp_path))
    s1 = auth.get_jwt_secret()
    f = tmp_path / "logs" / ".jwt_secret"
    assert f.exists() and (f.stat().st_mode & 0o777) == 0o600
    assert len(s1) >= 48 and s1 == f.read_text(encoding="utf-8").strip()
    auth.assert_strong_secret(s1, "generated")
    monkeypatch.setattr(auth, "_SECRET_CACHE", None)
    assert auth.get_jwt_secret() == s1          # persisted, not regenerated
    monkeypatch.setattr(auth, "_SECRET_CACHE", None)
    f.unlink()
    assert auth.get_jwt_secret() != s1          # a fresh install gets a different secret


def test_no_default_tracing_key_or_db_password_in_source():
    src = os.path.join(os.path.dirname(__file__), '..', '..', 'src')
    server_src = open(os.path.join(src, "api", "server.py"), encoding="utf-8").read()
    assert '"wdlab_admin_change_me"' not in server_src
    db_src = open(os.path.join(src, "core", "database.py"), encoding="utf-8").read()
    assert ":changeme@" not in db_src
    minio_src = open(os.path.join(src, "core", "minio_client.py"), encoding="utf-8").read()
    assert not re.search(r'getenv\("MINIO_ROOT_(USER|PASSWORD)",\s*"[^"]+"\)', minio_src)
    from core import minio_client, database
    assert minio_client.MINIO_CONFIGURED is False and database.DATABASE_CONFIGURED is False
    assert minio_client.get_storage_client().is_real_backend() is False     # no default credential is tried
    assert asyncio.run(database.init_db()) is False


def test_tokens_signed_with_another_secret_are_rejected():
    import jwt as pyjwt
    import time
    forged = pyjwt.encode({"sub": "00000000-0000-4000-8000-00000000adm1", "role": "ADMIN", "iss": auth.JWT_ISSUER,
                           "iat": int(time.time()), "exp": int(time.time()) + 600},
                          "truthlens-jwt-secret-change-me", algorithm="HS256")
    r = anon.get("/users", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401 and r.json()["code"] == "token_invalid"


# ───────────────────────── first admin / registration ─────────────────────────
@pytest.fixture
def empty_user_store(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "_dev_users", {})
    monkeypatch.setattr(server, "_save_admin_db", lambda: None)
    monkeypatch.setenv("TRUTHLENS_HOME", str(tmp_path))
    monkeypatch.delenv("TRUTHLENS_BOOTSTRAP_TOKEN", raising=False)
    monkeypatch.delenv("TRUTHLENS_ALLOW_SELF_REGISTRATION", raising=False)
    return tmp_path


def _register(email, **extra):
    headers = extra.pop("headers", {})
    return anon.post("/auth/register", json={"email": email, "password": "StrongPass123", "name": "N", **extra},
                     headers=headers)


def test_first_admin_requires_bootstrap_token(empty_user_store):
    assert not server._has_real_users()
    r = _register("first@corp.test")
    assert r.status_code == 403 and r.json()["message"]["code"] == "bootstrap_token_required"
    assert server._dev_users == {}, "no account may be created without the token"

    tok_file = auth.ensure_bootstrap_token()
    assert tok_file == empty_user_store / "logs" / ".bootstrap_token"
    assert (tok_file.stat().st_mode & 0o777) == 0o600
    token = tok_file.read_text(encoding="utf-8").strip()
    assert len(token) >= 32

    assert _register("first@corp.test", headers={"X-Bootstrap-Token": "wrong-" + "z" * 40}).status_code == 403
    r = _register("first@corp.test", headers={"X-Bootstrap-Token": token})
    assert r.status_code == 200 and r.json()["user"]["role"] == "ADMIN"
    assert not tok_file.exists(), "bootstrap token is single-use"

    # the store is no longer empty: the token no longer helps and self-registration is closed by default
    r = _register("second@corp.test", headers={"X-Bootstrap-Token": token})
    assert r.status_code == 403 and r.json()["message"]["code"] == "self_registration_disabled"
    assert len(server._dev_users) == 1


def test_bootstrap_token_from_env_must_be_strong(empty_user_store, monkeypatch):
    monkeypatch.setenv("TRUTHLENS_BOOTSTRAP_TOKEN", "changeme")
    assert auth.check_bootstrap_token("changeme") is False
    assert _register("first@corp.test", bootstrap_token="changeme").status_code == 403
    strong = "bt-" + uuid.uuid4().hex + uuid.uuid4().hex
    monkeypatch.setenv("TRUTHLENS_BOOTSTRAP_TOKEN", strong)
    r = _register("first@corp.test", bootstrap_token=strong)
    assert r.status_code == 200 and r.json()["user"]["role"] == "ADMIN"


def test_self_registration_closed_by_default_and_never_admin_when_opened(monkeypatch):
    monkeypatch.delenv("TRUTHLENS_ALLOW_SELF_REGISTRATION", raising=False)
    placeholder = "00000000-0000-4000-8000-0000000real2"
    monkeypatch.setitem(server._dev_users, placeholder, {"id": placeholder, "email": "boss@corp.test", "name": "b",
                                                        "password": "x", "role": "ADMIN", "isActive": False})
    monkeypatch.setattr(server, "_save_admin_db", lambda: None)
    email = f"self_{uuid.uuid4().hex[:8]}@corp.test"
    assert _register(email).status_code == 403
    monkeypatch.setenv("TRUTHLENS_ALLOW_SELF_REGISTRATION", "1")
    r = _register(email)
    assert r.status_code == 200 and r.json()["user"]["role"] != "ADMIN"
    server._dev_users.pop(r.json()["user"]["id"], None)


def test_no_seed_accounts_are_created_by_the_server():
    """The server creates no default account: every user either came from the admin store on disk or
    is one of the three in-memory pytest principals."""
    assert not any(u.get("email", "").startswith(("admin@truthlens", "admin@example", "root@"))
                   and not u.get("_pytest") for u in server._dev_users.values()
                   if u.get("password") in ("admin", "admin123", "password", "changeme", "truthlens"))


def test_verification_code_is_single_use_expiring_and_rate_limited(monkeypatch):
    email = f"code_{uuid.uuid4().hex[:6]}@corp.test"
    assert anon.post("/auth/request-code", json={"email": email}).status_code == 200
    rec = server._verification_codes[email]
    assert re.fullmatch(r"\d{6}", rec["code"])
    wrong = "000000" if rec["code"] != "000000" else "111111"
    for _ in range(server._VERIFICATION_MAX_ATTEMPTS):
        assert anon.post("/auth/verify-code", json={"email": email, "code": wrong}).status_code == 400
    # attempts exhausted: even the right code is refused and the record is gone
    assert anon.post("/auth/verify-code", json={"email": email, "code": rec["code"]}).status_code == 429
    assert email not in server._verification_codes
    # expiry
    anon.post("/auth/request-code", json={"email": email})
    server._verification_codes[email]["expires"] = 0
    code = server._verification_codes[email]["code"]
    assert anon.post("/auth/verify-code", json={"email": email, "code": code}).status_code == 400
    # happy path, single use
    anon.post("/auth/request-code", json={"email": email})
    code = server._verification_codes[email]["code"]
    assert anon.post("/auth/verify-code", json={"email": email, "code": code}).json() == {"verified": True}
    assert anon.post("/auth/verify-code", json={"email": email, "code": code}).status_code == 400


# ───────────────────────── CORS ─────────────────────────
def test_cors_default_has_no_wildcard_and_wildcard_is_dropped(monkeypatch):
    assert "*" not in server.ALLOWED_ORIGINS and server.ALLOWED_ORIGINS
    monkeypatch.delenv("TRUTHLENS_DEV_ALLOW_WILDCARD_CORS", raising=False)
    origins, creds = server._parse_cors_origins("*")
    assert origins == [] and creds is True
    origins, creds = server._parse_cors_origins("https://app.corp.test, *")
    assert origins == ["https://app.corp.test"]
    monkeypatch.setenv("TRUTHLENS_DEV_ALLOW_WILDCARD_CORS", "1")
    assert server._parse_cors_origins("*") == (["*"], False)   # explicit dev flag; credentials off


def test_cors_preflight_from_unknown_origin_gets_no_allow_origin():
    r = anon.options("/detect/upload", headers={"Origin": "https://evil.example",
                                                "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
    r = anon.options("/detect/upload", headers={"Origin": "http://localhost:3000",
                                                "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


# ───────────────────────── SSRF ─────────────────────────
PUBLIC = lambda host, port: ["93.184.216.34"]       # noqa: E731  resolver stub (no DNS in unit tests)


@pytest.mark.parametrize("url,code", [
    ("http://127.0.0.1/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://localhost/a.mp4", "URL_PRIVATE_HOST"),
    ("http://169.254.169.254/latest/meta-data/", "URL_PRIVATE_ADDRESS"),
    ("http://10.0.0.5/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://192.168.1.10/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://172.16.3.4/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://100.64.1.1/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://[::1]/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://[::ffff:10.0.0.1]/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://[fd00::1]/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://0.0.0.0/a.mp4", "URL_PRIVATE_ADDRESS"),
    ("http://2130706433/a.mp4", "URL_DNS"),
    ("file:///etc/passwd", "URL_SCHEME"),
    ("gopher://example.com/", "URL_SCHEME"),
    ("ftp://example.com/a.mp4", "URL_SCHEME"),
    ("http://user:pw@example.com/a.mp4", "URL_USERINFO"),
    ("http://example.com:6379/", "URL_PORT"),
    ("http://example.com:11434/api/tags", "URL_PORT"),
    ("http://db.internal/a.mp4", "URL_PRIVATE_HOST"),
    ("", "URL_EMPTY"),
    ("http://exa mple.com/", "URL_MALFORMED"),
])
def test_url_guard_rejects(url, code, monkeypatch):
    monkeypatch.delenv("TRUTHLENS_URL_FETCH_ALLOW_PRIVATE", raising=False)

    def resolver(host, port):
        if host == "2130706433":
            raise OSError("no such host")
        return ["93.184.216.34"]
    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        url_guard.validate_public_url(url, resolver)
    assert ei.value.code == code


def test_url_guard_rejects_public_name_resolving_to_private_address(monkeypatch):
    monkeypatch.delenv("TRUTHLENS_URL_FETCH_ALLOW_PRIVATE", raising=False)
    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        url_guard.validate_public_url("https://cdn.example.com/a.mp4", lambda h, p: ["93.184.216.34", "10.1.2.3"])
    assert ei.value.code == "URL_PRIVATE_ADDRESS"
    url, host, addrs = url_guard.validate_public_url("https://cdn.example.com/a.mp4", PUBLIC)
    assert host == "cdn.example.com" and addrs == ["93.184.216.34"]


def test_url_guard_host_allowlist(monkeypatch):
    monkeypatch.setenv("TRUTHLENS_URL_FETCH_ALLOWED_HOSTS", "media.corp.test,.cdn.corp.test")
    url_guard.validate_public_url("https://media.corp.test/a.mp4", PUBLIC)
    url_guard.validate_public_url("https://x.cdn.corp.test/a.mp4", PUBLIC)
    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        url_guard.validate_public_url("https://evilmedia.corp.test.attacker.example/a.mp4", PUBLIC)
    assert ei.value.code == "URL_HOST_NOT_ALLOWLISTED"


def test_video_platform_detection_uses_hostname_not_substring():
    assert url_guard.is_video_platform_url("https://www.youtube.com/watch?v=abc")
    assert url_guard.is_video_platform_url("https://youtu.be/abc")
    # the old regex searched the whole URL: these reached yt-dlp
    assert not url_guard.is_video_platform_url("http://10.0.0.1/?next=youtube.com")
    assert not url_guard.is_video_platform_url("http://youtube.com.attacker.example/x")
    assert not url_guard.is_video_platform_url("http://attacker.example/youtube.com/watch")


def test_safe_download_revalidates_redirects_and_caps_size(tmp_path, monkeypatch):
    import httpx
    monkeypatch.delenv("TRUTHLENS_URL_FETCH_ALLOW_PRIVATE", raising=False)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path == "/redirect-internal":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})
        if request.url.path == "/redirect-ok":
            return httpx.Response(301, headers={"location": "/file.mp4"})
        if request.url.path == "/big":
            return httpx.Response(200, content=b"x" * 5000)
        if request.url.path == "/loop":
            return httpx.Response(302, headers={"location": "/loop"})
        return httpx.Response(200, content=b"MEDIA-BYTES")

    transport = httpx.MockTransport(handler)
    dest = tmp_path / "out.bin"

    n, final = asyncio.run(url_guard.safe_download("https://cdn.example.com/redirect-ok", dest, 1000,
                                                   resolver=PUBLIC, transport=transport))
    assert n == 11 and dest.read_bytes() == b"MEDIA-BYTES" and final.endswith("/file.mp4")

    seen.clear()
    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        asyncio.run(url_guard.safe_download("https://cdn.example.com/redirect-internal", tmp_path / "x.bin", 1000,
                                            resolver=PUBLIC, transport=transport))
    assert ei.value.code == "URL_PRIVATE_ADDRESS"
    assert not any("169.254.169.254" in u for u in seen), "the internal redirect target must never be requested"
    assert not (tmp_path / "x.bin").exists()

    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        asyncio.run(url_guard.safe_download("https://cdn.example.com/big", tmp_path / "big.bin", 1000,
                                            resolver=PUBLIC, transport=transport))
    assert ei.value.code == "URL_TOO_LARGE" and not (tmp_path / "big.bin").exists()

    with pytest.raises(url_guard.UnsafeUrlError) as ei:
        asyncio.run(url_guard.safe_download("https://cdn.example.com/loop", tmp_path / "l.bin", 1000,
                                            resolver=PUBLIC, transport=transport))
    assert ei.value.code == "URL_REDIRECT"


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/health", "http://169.254.169.254/latest/meta-data/",
                                 "file:///etc/passwd", "http://localhost:11434/api/tags",
                                 "http://192.168.0.1/?x=youtube.com"])
def test_detect_url_endpoint_rejects_internal_targets(url, monkeypatch):
    monkeypatch.delenv("TRUTHLENS_URL_FETCH_ALLOW_PRIVATE", raising=False)
    monkeypatch.setattr(server, "task_queue", object())      # the endpoint only checks that a queue exists
    before = dict(server._url_job_task_map)
    r = anon.post("/detect/url", json={"url": url}, headers={"Authorization": f"Bearer {token_for('ANALYST')}"})
    assert r.status_code == 400, r.text
    assert r.json()["message"]["error"] == "UnsafeUrl"
    assert server._url_job_task_map == before, "no job may be created for a rejected URL"


# ───────────────────────── legacy unauthenticated entry points ─────────────────────────
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))


@pytest.mark.parametrize("rel", ["services/ai-core/src/api/ui_gradio.py", "src/ui_gradio.py", "src/api_server.py",
                                 "src/unified_server.py"])
def test_legacy_unauthenticated_entry_points_are_gated_and_local_only(rel):
    """The Gradio UI and the root `src/` legacy servers have no authentication. They must not start
    without the explicit dev flag and must never bind to all interfaces."""
    src = open(os.path.join(REPO_ROOT, rel), encoding="utf-8").read()
    assert "TRUTHLENS_DEV_ENABLE_LEGACY_UI" in src
    main_part = src[src.rindex('if __name__ == "__main__":'):] if rel != "services/ai-core/src/api/ui_gradio.py" \
        and rel != "src/ui_gradio.py" else src[src.rindex("    demo.launch("):]
    assert '"0.0.0.0"' not in main_part


def test_legacy_gradio_guard_exits_without_flag(monkeypatch):
    import ast
    src = open(os.path.join(REPO_ROOT, "services/ai-core/src/api/ui_gradio.py"), encoding="utf-8").read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "_require_legacy_dev_flag")
    ns = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "guard", "exec"), ns)
    monkeypatch.delenv("TRUTHLENS_DEV_ENABLE_LEGACY_UI", raising=False)
    with pytest.raises(SystemExit) as ei:
        ns["_require_legacy_dev_flag"]("Gradio UI")
    assert ei.value.code == 2
    monkeypatch.setenv("TRUTHLENS_DEV_ENABLE_LEGACY_UI", "1")
    ns["_require_legacy_dev_flag"]("Gradio UI")     # opt-in: returns (after a loud warning on stderr)
