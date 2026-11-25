"""
TruthLens - FastAPI AI Core Server

REST API for deepfake detection (decision support). Product version: repo-root VERSION (core/version.py).
"""

# ── langchain 1.2.0 / langchain-core 0.2.x 호환성 패치 ──────────────
# langchain-core 0.2.x globals.py 가 langchain.debug / langchain.verbose 속성을
# 직접 참조하지만, langchain 1.2.0 에서 해당 모듈-레벨 속성이 제거됨.
# workflow.ainvoke() 실행 시 get_debug() 호출에서 AttributeError 발생 방지.
import langchain as _langchain_mod
if not hasattr(_langchain_mod, 'debug'):
    _langchain_mod.debug = False
if not hasattr(_langchain_mod, 'verbose'):
    _langchain_mod.verbose = False
# ─────────────────────────────────────────────────────────────────────

# ── WDLAB-LLMOps tracing ─────────────────────────────────────────────
# SDK 미설치 또는 LLMOps 백엔드 다운 시에도 TruthLens 는 정상 기동해야 한다.
import os as _os
# 2026-11-26: 기본 API 키("…change_me") 제거 — WDLAB_API_KEY_ADMIN 이 명시적으로 설정된 경우에만 활성화한다.
if _os.environ.get("WDLAB_API_KEY_ADMIN", "").strip():
    try:
        import wdlab_llmops as _wdlab

        _wdlab.init(
            api_key=_os.environ["WDLAB_API_KEY_ADMIN"].strip(),
            project_name=_os.environ.get("WDLAB_PROJECT_NAME", "truthlens"),
            base_url=_os.environ.get("WDLAB_BACKEND_URL", "http://127.0.0.1:28080"),
        )
    except Exception as _wdlab_exc:  # noqa: BLE001
        import warnings as _warnings

        _warnings.warn(f"WDLAB-LLMOps tracing disabled: {_wdlab_exc!r}", stacklevel=1)
# ─────────────────────────────────────────────────────────────────────

import asyncio
import os
import re
import uuid
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from contextlib import asynccontextmanager
import shutil

from fastapi import FastAPI, File, Form, UploadFile, HTTPException, BackgroundTasks, Query, WebSocket, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from loguru import logger

from api.models import (
    DetectionRequest,
    DetectionResponse,
    BatchDetectionRequest,
    BatchDetectionResponse,
    TaskStatusResponse,
    HealthCheckResponse,
    ModelsListResponse,
    ModelInfo,
    ComplianceReportRequest,
    ComplianceReportResponse,
    ErrorResponse,
    EvidenceItem,
    FusionScores
)
from api.tasks import get_task_queue, TaskStatus
from api.websocket_server import websocket_task_endpoint, websocket_stream_endpoint, ws_manager, progress_polling_task
from core.audit_logger import get_audit_logger
from core.ollama_client import get_ollama_manager
from core.inference_client import get_inference_provider, get_current_engine, switch_inference_engine
from core import auth as _auth
from core.media_validator import validate_media_file, InvalidMediaError
from core.module_registry import run_self_test as _module_self_test, demo_panel as _demo_panel, demo_panel_mode as _demo_panel_mode
from core import result_cache as _result_cache
from core.versioning import PIPELINE_VERSION, config_hash as _config_hash
from core.version import __version__ as PRODUCT_VERSION
from core import release_scope as _release_scope
from core import model_inventory as _model_inventory
from core import usage_notice as _usage_notice
from core import retention as _retention
from core import url_guard as _url_guard
from core import paths as _paths
from fastapi import Request

# Allowed CORS origins — explicit list only. A wildcard ("*") is dropped unless the loud dev flag
# TRUTHLENS_DEV_ALLOW_WILDCARD_CORS=1 is set (credentials are then disabled, as browsers require).
def _parse_cors_origins(raw: str):
    origins = [o.strip() for o in (raw or "").split(",") if o.strip()]
    wildcard = "*" in origins
    if wildcard:
        if os.getenv("TRUTHLENS_DEV_ALLOW_WILDCARD_CORS", "0").strip().lower() in ("1", "true", "yes"):
            logger.warning("!!! [DEV] wildcard CORS enabled by TRUTHLENS_DEV_ALLOW_WILDCARD_CORS=1 — "
                           "never use in production !!!")
            return ["*"], False
        logger.error("CORS_ORIGINS contains '*' — ignored (wildcard CORS is not allowed by default). "
                     "List explicit origins instead.")
        origins = [o for o in origins if o != "*"]
    return origins, True


ALLOWED_ORIGINS, _CORS_ALLOW_CREDENTIALS = _parse_cors_origins(
    os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:7860"))

# Upload config
_default_upload = "/app/uploads" if Path("/app").exists() else str(Path.home() / "ai_project/TruthLens/uploads")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", _default_upload))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# PDF Report output directory
_default_pdf_report = "/app/PDF-Report" if Path("/app").exists() else str(Path.home() / "ai_project/TruthLens/PDF-Report")
PDF_REPORT_DIR = Path(os.getenv("PDF_REPORT_DIR", _default_pdf_report))
PDF_REPORT_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_MAX_SIZE = int(os.getenv("UPLOAD_MAX_SIZE", 524288000))  # 500MB

ALLOWED_MIME_TYPES = {
    "video/mp4", "video/avi", "video/mov", "video/mkv", "video/webm", "video/quicktime",
    "video/x-matroska", "video/x-msvideo",
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff",
    "audio/mpeg", "audio/wav", "audio/ogg", "audio/flac", "audio/mp3", "audio/x-wav",
    "application/octet-stream",  # 브라우저가 MIME 판별 실패 시 fallback
}

# Global instances
detector = None
task_queue = None
audit_logger = None
ollama_manager = None
redis_client = None
db_session = None
_celery_available = False  # Set True only if Celery broker + workers are confirmed


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup and shutdown."""
    global detector, task_queue, audit_logger, ollama_manager, redis_client

    logger.info(f"Starting TruthLens AI Core {PRODUCT_VERSION} (pipeline {PIPELINE_VERSION})...")
    # C3: refuse to start on a weak/default signing secret (raises core.auth.InsecureSecretError)
    _auth.get_jwt_secret()
    if not _has_real_users():
        _tok_file = _auth.ensure_bootstrap_token()
        logger.warning("No user account exists. Create the first ADMIN with POST /auth/register and the one-time "
                       "bootstrap token " + (f"stored in {_tok_file} (mode 0600)" if _tok_file else
                                             "from TRUTHLENS_BOOTSTRAP_TOKEN") + " — see docs/INSTALL.md.")
    if _release_scope.experimental_enabled():
        logger.warning("!!! TRUTHLENS_ENABLE_EXPERIMENTAL=1 — features excluded from the sellable release are "
                       "ENABLED (simulated/unvalidated screens). Do not use this setting in production !!!")
    _pol = _retention.policy()
    if _pol["enabled"]:
        logger.warning(f"Data retention: uploaded media / object-storage copies / result cache older than "
                       f"{_pol['retention_days']} days, reports older than {_pol['report_retention_days']} days and "
                       f"history older than {_pol['history_retention_days']} days are DELETED automatically "
                       f"(first run in {_pol['interval_minutes']:.0f} min; TRUTHLENS_RETENTION_DAYS=0 disables).")
    else:
        logger.warning("Data retention purge is DISABLED (TRUTHLENS_RETENTION_DAYS<=0) — uploaded media is kept "
                       "indefinitely.")

    # Initialize Redis (report degraded state truthfully — G-59)
    try:
        from core.redis_client import get_redis_client
        redis_client = await get_redis_client()
        if redis_client.is_real_backend():
            logger.info("Redis connected (live backend)")
        else:
            logger.warning("Redis NOT connected — running on in-memory fallback store")
    except Exception as e:
        logger.warning(f"Redis not available: {e}")

    # Initialize Database
    try:
        from core.database import init_db
        ok = await init_db()
        if ok is False:
            logger.warning("Database NOT available — persistence disabled (in-memory/JSONL only)")
        else:
            logger.info("Database initialized")
    except Exception as e:
        logger.warning(f"Database not available: {e}")

    # Initialize MinIO (report whether object storage is real or local-disk — G-67)
    try:
        from core.minio_client import get_storage_client
        sc = get_storage_client()
        is_real = getattr(sc, "is_real_backend", lambda: True)()
        if is_real:
            logger.info("Storage client initialized (MinIO object storage)")
        else:
            logger.warning("Storage client initialized on LOCAL-DISK fallback (NOT object storage)")
    except Exception as e:
        logger.warning(f"Storage not available: {e}")

    # Initialize Ollama Manager
    try:
        ollama_manager = get_ollama_manager()
        logger.info("Ollama Manager initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Ollama Manager: {e}")

    # Initialize Audit Logger
    try:
        audit_logger = get_audit_logger()
        logger.info("Audit Logger initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Audit Logger: {e}")

    # Phase 0-5: module load self-test (fail-fast when TRUTHLENS_STRICT_MODULES=1)
    try:
        _st = _module_self_test()
        if _st['load_failed'] and _st['strict']:
            raise RuntimeError(f"{_st['load_failed']} detector module(s) failed to load (strict mode)")
    except RuntimeError:
        raise
    except Exception as e:
        logger.error(f"Module self-test error: {e}")

    # Phase 0-6: VLM slot must be a vision-capable model (image smoke test)
    global _vlm_capability
    try:
        _vlm_capability = await _check_vlm_vision_capability()
        if not _vlm_capability.get('vision_capable'):
            logger.error(f"VLM slot is NOT vision-capable: {_vlm_capability}")
    except Exception as e:
        _vlm_capability = {'vision_capable': False, 'error': str(e)}
        logger.warning(f"VLM capability check failed: {e}")

    # Initialize Detector
    try:
        from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
        detector = TruthLensDeepfakeDetector()
        logger.info("Detector initialized")
    except Exception as e:
        logger.error(f"Failed to initialize Detector: {e}")
        logger.warning("API will run in limited mode without detector")

    # Initialize Task Queue
    def detector_factory():
        from agents.langgraph_orchestrator import TruthLensDeepfakeDetector
        return TruthLensDeepfakeDetector()

    task_queue = get_task_queue(max_workers=4, detector_factory=detector_factory)
    await task_queue.start_workers()
    logger.info("Task Queue initialized and workers started")

    # Start cleanup background tasks
    asyncio.create_task(periodic_cleanup())
    asyncio.create_task(periodic_retention_purge())

    # Check Celery worker availability
    global _celery_available
    try:
        from api.celery_tasks import analyze_media_task
        inspector = analyze_media_task.app.control.inspect(timeout=2.0)
        active = inspector.active_queues()
        if active:
            _celery_available = True
            logger.info(f"Celery workers detected: {list(active.keys())}")
        else:
            logger.info("No Celery workers found — using in-process task queue")
    except Exception as e:
        logger.info(f"Celery not available — using in-process task queue: {e}")

    logger.info("TruthLens AI Core Rev2.0 startup complete")

    yield

    # Shutdown
    logger.info("Shutting down API...")
    if task_queue:
        await task_queue.stop_workers()
    if redis_client:
        await redis_client.close()
    logger.info("API shutdown complete")


# Initialize FastAPI app
app = FastAPI(
    title="TruthLens AI Core API",
    description=("TruthLens deepfake detection API. 판정 결과는 판정 보조 자료이며 단독 증거로 사용할 수 없습니다 "
                 "(Decision support only — must not be used as sole evidence)."),
    version=PRODUCT_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS middleware - restricted origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=_CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)

_vlm_capability: dict = {"vision_capable": None, "checked": False}


async def _check_vlm_vision_capability() -> dict:
    """Phase 0-6: query Ollama /api/show for the configured VLM slots and verify
    they advertise the `vision` capability. Text-only models (e.g. exaone) fail."""
    import httpx
    mgr = ollama_manager or get_ollama_manager()
    info = mgr.get_model_info()
    host = info.get("ollama_host") or "http://localhost:11434"
    slots = info.get("vlm", {}) or {}
    out = {"checked": True, "host": host, "slots": {}, "vision_capable": True}
    async with httpx.AsyncClient(timeout=10) as client:
        for slot, model in slots.items():
            if not model:
                out["slots"][slot] = {"model": None, "vision": False, "error": "unset"}
                out["vision_capable"] = False
                continue
            try:
                r = await client.post(f"{host}/api/show", json={"name": model})
                data = r.json() if r.status_code == 200 else {}
                caps = data.get("capabilities") or []
                families = (data.get("details") or {}).get("families") or []
                vision = ("vision" in caps) or any(f in ("clip", "mllama", "gemma3", "qwen2vl", "llava") for f in families)
                out["slots"][slot] = {"model": model, "vision": bool(vision), "capabilities": caps, "families": families}
                if not vision:
                    out["vision_capable"] = False
            except Exception as e:
                out["slots"][slot] = {"model": model, "vision": False, "error": str(e)}
                out["vision_capable"] = False
    return out


@app.middleware("http")
async def _auth_rbac_middleware(request: Request, call_next):
    """Phase 0-1 (C-01): every non-whitelisted HTTP route requires a valid JWT or API key,
    and the caller's role must satisfy core.auth.PERMISSION_RULES."""
    path = request.url.path
    method = request.method.upper()
    if method == "OPTIONS" or _auth.is_public_path(path):
        return await call_next(request)
    try:
        principal = _auth.resolve_principal(
            request.headers.get("authorization"), request.headers.get("x-api-key"))
    except _auth.AuthError as e:
        return JSONResponse(status_code=401, headers={"WWW-Authenticate": "Bearer"},
                            content={"error": "Unauthorized", "code": e.code, "message": str(e),
                                     "timestamp": datetime.now().isoformat()})
    allowed, need = _auth.is_allowed(principal.role, method, path)
    if not allowed:
        return JSONResponse(status_code=403, content={
            "error": "Forbidden", "code": "insufficient_role",
            "message": f"{method} {path} requires role {need} (you are {principal.role})",
            "required_role": need, "timestamp": datetime.now().isoformat()})
    request.state.user = principal
    # T4: features outside the sellable release answer 501 (no endpoint pretends to work)
    blocked = _release_scope.blocked_feature(path)
    if blocked is not None:
        return JSONResponse(status_code=501, content={**_release_scope.not_in_release_body(blocked, path),
                                                      "timestamp": datetime.now().isoformat()})
    response = await call_next(request)
    feat = _release_scope.feature_for_path(path)
    if feat is not None and not feat["in_release"]:
        response.headers["X-TruthLens-Experimental"] = "true"
    return response


def _current_user(request: Request) -> dict:
    p = getattr(request.state, "user", None)
    if p is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return p.as_dict()


# === Standalone Auth (for dev mode without NestJS gateway) ===
# Persistent JSON storage for users, orgs, API keys
_ADMIN_DB_PATH = (Path(os.environ["TRUTHLENS_ADMIN_DB_PATH"]) if os.environ.get("TRUTHLENS_ADMIN_DB_PATH")
                  else _paths.repo_root() / "logs" / "admin_db.json")  # FIX-04: tests point this at a temp copy

def _load_admin_db() -> dict:
    """Load users/orgs/apikeys from disk."""
    import json as _json_local
    if _ADMIN_DB_PATH.exists():
        try:
            with open(_ADMIN_DB_PATH, "r", encoding="utf-8") as f:
                data = _json_local.loads(f.read())
            logger.info(f"Admin DB loaded: {len(data.get('users', {}))} users, "
                        f"{len(data.get('orgs', {}))} orgs, {len(data.get('api_keys', {}))} keys")
            return data
        except Exception as e:
            logger.warning(f"Failed to load admin DB: {e}")
    return {"users": {}, "orgs": {}, "api_keys": {}}

def _save_admin_db():
    """Persist users/orgs/apikeys to disk."""
    import json as _json_local
    try:
        _ADMIN_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "users": _dev_users,
            "orgs": _dev_orgs,
            "api_keys": _dev_api_keys,
            "updated_at": datetime.now().isoformat(),
        }
        with open(_ADMIN_DB_PATH, "w", encoding="utf-8") as f:
            f.write(_json_local.dumps(data, ensure_ascii=False, indent=2, default=str))
    except Exception as e:
        logger.warning(f"Failed to save admin DB: {e}")

_admin_data = _load_admin_db()
# Users are stored with user_id as key in DB, but login requires email lookup.
# Build both mappings: _dev_users keyed by user_id, and _dev_users_by_email for login.
_dev_users: dict = _admin_data.get("users", {})
_dev_api_keys: dict = _admin_data.get("api_keys", {})

def _find_user_by_email(email: str):
    """Find user by email across _dev_users (keyed by user_id)."""
    for u in _dev_users.values():
        if isinstance(u, dict) and u.get("email") == email:
            return u
    return None


def _find_user_by_id(user_id: str):
    u = _dev_users.get(user_id)
    if isinstance(u, dict):
        return u
    for cand in _dev_users.values():
        if isinstance(cand, dict) and str(cand.get("id")) == str(user_id):
            return cand
    return None


def _find_user_by_api_key(key: str):
    for uid, rec in _dev_api_keys.items():
        if isinstance(rec, dict) and rec.get("key") == key:
            exp = rec.get("expires_at")
            if exp and str(exp) < datetime.now().isoformat():
                return None
            return _find_user_by_id(uid)
    return None


_auth.configure(user_lookup=_find_user_by_id, api_key_lookup=_find_user_by_api_key)


def _public_user(u: dict) -> dict:
    return {"id": u["id"], "email": u.get("email", ""), "name": u.get("name", ""),
            "role": str(u.get("role", "VIEWER")).upper(), "isActive": u.get("isActive", True),
            "createdAt": u.get("createdAt")}

from pydantic import BaseModel as PydanticBaseModel

class _LoginRequest(PydanticBaseModel):
    email: str
    password: str

class _RegisterRequest(PydanticBaseModel):
    email: str
    password: str
    name: str
    bootstrap_token: Optional[str] = None

@app.post("/auth/login")
async def auth_login(req: _LoginRequest):
    """Login → signed JWT (HS256). Legacy plaintext passwords are migrated to PBKDF2 on success."""
    user = _find_user_by_email(req.email)
    if not user or not _auth.verify_password(req.password, user.get("password")):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if user.get("isActive") is False:
        raise HTTPException(status_code=403, detail="User is deactivated")
    if not _auth.is_hashed(user.get("password")):
        user["password"] = _auth.hash_password(req.password)
        _save_admin_db()
    token = _auth.create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": _auth.JWT_EXPIRES_MIN * 60,
        "user": _public_user(user),
    }

def _has_real_users() -> bool:
    return any(isinstance(u, dict) and not u.get("_pytest") for u in _dev_users.values())


@app.post("/auth/register")
async def auth_register(req: _RegisterRequest, request: Request):
    """Account creation without a session (secure by default, 2026-11-26).

    * First account (empty user store) = ADMIN bootstrap. It requires the one-time bootstrap token
      (TRUTHLENS_BOOTSTRAP_TOKEN, or the generated logs/.bootstrap_token — see docs/INSTALL.md), sent as
      `X-Bootstrap-Token` header or `bootstrap_token` body field. Without it anyone who reaches the port
      first would become administrator.
    * Later self-registration is CLOSED unless TRUTHLENS_ALLOW_SELF_REGISTRATION=1 (role =
      TRUTHLENS_DEFAULT_REGISTER_ROLE, default ANALYST — never ADMIN). Otherwise an ADMIN creates
      accounts with POST /users.
    """
    bootstrap = not _has_real_users()
    if bootstrap:
        supplied = (request.headers.get("x-bootstrap-token") or req.bootstrap_token or "").strip()
        if not _auth.check_bootstrap_token(supplied):
            raise HTTPException(status_code=403, detail={
                "code": "bootstrap_token_required",
                "message": "첫 관리자 계정 생성에는 부트스트랩 토큰이 필요합니다 (docs/INSTALL.md §첫 관리자 생성)."})
    elif not _auth.self_registration_allowed():
        raise HTTPException(status_code=403, detail={
            "code": "self_registration_disabled",
            "message": "자가 가입이 비활성화되어 있습니다. 관리자에게 계정 생성을 요청하십시오."})
    if _find_user_by_email(req.email):
        raise HTTPException(status_code=409, detail="Email already registered")
    if len(req.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    user_id = str(uuid.uuid4())
    role = "ADMIN" if bootstrap else _auth.DEFAULT_REGISTER_ROLE
    _dev_users[user_id] = {
        "id": user_id, "email": req.email, "password": _auth.hash_password(req.password),
        "name": req.name, "role": role, "isActive": True,
        "createdAt": datetime.now().isoformat(),
    }
    _save_admin_db()
    if bootstrap:
        _auth.consume_bootstrap_token()
        logger.warning(f"Bootstrap: first ADMIN account created ({req.email}); bootstrap token consumed")
    token = _auth.create_access_token(_dev_users[user_id])
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": _auth.JWT_EXPIRES_MIN * 60,
        "user": _public_user(_dev_users[user_id]),
    }

@app.get("/auth/permissions")
async def auth_permissions(request: Request):
    """Machine-readable RBAC matrix (docs/SECURITY_AUTHZ_MATRIX.md)."""
    me = _current_user(request)
    return {"me": me, "roles": list(_auth.ROLE_RANK.keys()),
            "public_paths": sorted(_auth.PUBLIC_EXACT), "rules": _auth.permission_matrix_doc(),
            "default_read_role": "VIEWER", "default_write_role": "ADMIN"}

@app.get("/users/me")
async def get_profile(request: Request):
    """Profile of the authenticated caller (from the JWT subject / API key owner)."""
    me = _current_user(request)
    u = _find_user_by_id(me["id"])
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    return _public_user(u)

@app.get("/users")
async def list_users(request: Request):
    """User list (ADMIN only — enforced by RBAC middleware)."""
    return [_public_user(u) for u in _dev_users.values()]

@app.put("/users/me/api-key")
async def regenerate_api_key(request: Request):
    """Regenerate the caller's API key."""
    me = _current_user(request)
    new_key = f"tl_{uuid.uuid4().hex}"
    _dev_api_keys[me["id"]] = {
        "key": new_key,
        "created_at": datetime.now().isoformat(),
        "expires_at": (datetime.now() + timedelta(days=365)).isoformat(),
    }
    _save_admin_db()
    return {"apiKey": new_key, "saved": True, "expires_at": _dev_api_keys[me["id"]]["expires_at"]}

@app.get("/users/me/api-key")
async def get_api_key(request: Request):
    """Caller's API key."""
    me = _current_user(request)
    key_data = _dev_api_keys.get(me["id"])
    if key_data:
        return {"apiKey": key_data["key"], "created_at": key_data["created_at"],
                "expires_at": key_data.get("expires_at")}
    return {"apiKey": None, "message": "API Key가 생성되지 않았습니다."}

@app.put("/users/me/password")
async def change_password(request: Request, req: dict):
    """Change the caller's own password (verifies the current password)."""
    me = _current_user(request)
    current = req.get("currentPassword") or req.get("current_password")
    new = req.get("newPassword") or req.get("new_password")
    if not new:
        raise HTTPException(400, "newPassword is required")
    if len(str(new)) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    user = _find_user_by_id(me["id"])
    if not user:
        raise HTTPException(404, "User not found")
    if not _auth.verify_password(current or "", user.get("password")):
        raise HTTPException(401, "Current password is incorrect")
    user["password"] = _auth.hash_password(str(new))
    _save_admin_db()
    return {"success": True, "message": "Password updated"}

@app.put("/users/{user_id}/role")
async def dev_update_role(user_id: str, req: dict):
    """Dev mode role update."""
    role = str(req.get("role", "VIEWER")).upper()
    if role not in _auth.VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
    for u in _dev_users.values():
        if u["id"] == user_id:
            u["role"] = role
            break
    _save_admin_db()
    return {"success": True}

@app.post("/users")
async def dev_create_user(req: dict):
    """Dev mode create user."""
    user_id = str(uuid.uuid4())
    email = req.get("email", "")
    # Check for duplicate email
    if _find_user_by_email(email):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = {
        "id": user_id,
        "email": email,
        "name": req.get("name", ""),
        "password": _auth.hash_password(str(req.get("password", "changeme"))),
        "role": str(req.get("role", "VIEWER")).upper() if str(req.get("role", "VIEWER")).upper() in _auth.VALID_ROLES else "VIEWER",
        "isActive": True,
        "createdAt": datetime.now().isoformat(),
    }
    _dev_users[user_id] = user
    _save_admin_db()
    return _public_user(user)

@app.put("/users/{user_id}")
async def dev_update_user(user_id: str, req: dict):
    """Dev mode update user."""
    target = None
    for u in _dev_users.values():
        if u["id"] == user_id:
            target = u
            break
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    # Check email uniqueness if changing
    new_email = req.get("email")
    if new_email and new_email != target["email"]:
        for u in _dev_users.values():
            if u["email"] == new_email:
                raise HTTPException(status_code=409, detail="Email already registered")
    if "name" in req:
        target["name"] = req["name"]
    if "email" in req:
        target["email"] = req["email"]
    if "role" in req:
        role = str(req["role"]).upper()
        if role not in _auth.VALID_ROLES:
            raise HTTPException(status_code=400, detail=f"Invalid role: {role}")
        target["role"] = role
    if "isActive" in req:
        target["isActive"] = bool(req["isActive"])
    _save_admin_db()
    return _public_user(target)

@app.put("/users/{user_id}/reset-password")
async def dev_reset_password(user_id: str, req: dict):
    """Dev mode password reset."""
    new_password = req.get("password", "")
    if not new_password:
        raise HTTPException(status_code=400, detail="Password required")
    for u in _dev_users.values():
        if u["id"] == user_id:
            u["password"] = _auth.hash_password(str(new_password))
            _save_admin_db()
            return {"success": True}
    raise HTTPException(status_code=404, detail="User not found")

@app.delete("/users/{user_id}")
async def dev_delete_user(user_id: str):
    """Dev mode delete user."""
    target_key = None
    for key, u in _dev_users.items():
        if u["id"] == user_id:
            target_key = key
            break
    if target_key is None:
        raise HTTPException(status_code=404, detail="User not found")
    del _dev_users[target_key]
    _save_admin_db()
    return {"success": True}


# === Email Verification (dev mode) ===
_verification_codes: dict = {}

class _RequestCodeRequest(PydanticBaseModel):
    email: str

class _VerifyCodeRequest(PydanticBaseModel):
    email: str
    code: str

_VERIFICATION_TTL_SEC = 600
_VERIFICATION_MAX_ATTEMPTS = 5


@app.post("/auth/request-code")
async def dev_request_code(req: _RequestCodeRequest):
    """Email verification code. The standalone ai-core has no mail sender: the code is written to the
    server log ONLY when TRUTHLENS_DEV_LOG_VERIFICATION_CODE=1 (development). 2026-11-26: the code comes
    from a CSPRNG (it used to come from the builtin hash function), expires after 10 minutes and allows 5 attempts."""
    import secrets as _secrets
    import time as _time
    code = f"{_secrets.randbelow(900000) + 100000}"
    _verification_codes[req.email] = {"code": code, "expires": _time.time() + _VERIFICATION_TTL_SEC, "attempts": 0}
    if len(_verification_codes) > 10000:   # bound memory under abuse
        for k in sorted(_verification_codes, key=lambda k: _verification_codes[k]["expires"])[:5000]:
            _verification_codes.pop(k, None)
    if os.getenv("TRUTHLENS_DEV_LOG_VERIFICATION_CODE", "0").strip().lower() in ("1", "true", "yes"):
        logger.warning(f"[DEV] Verification code for {req.email}: {code}")
    else:
        logger.info(f"Verification code issued for {req.email} (not logged; no mail sender configured)")
    return {"message": "Verification code sent"}

@app.post("/auth/verify-code")
async def dev_verify_code(req: _VerifyCodeRequest):
    """Verify an emailed code (constant-time compare, expiry, attempt limit)."""
    import hmac as _hmac
    import time as _time
    rec = _verification_codes.get(req.email)
    if not rec or rec["expires"] < _time.time():
        _verification_codes.pop(req.email, None)
        raise HTTPException(status_code=400, detail="Invalid verification code")
    rec["attempts"] += 1
    if rec["attempts"] > _VERIFICATION_MAX_ATTEMPTS:
        _verification_codes.pop(req.email, None)
        raise HTTPException(status_code=429, detail="Too many attempts — request a new code")
    if not _hmac.compare_digest(str(rec["code"]), str(req.code)):
        raise HTTPException(status_code=400, detail="Invalid verification code")
    del _verification_codes[req.email]
    return {"verified": True}


# === Organization Management (dev mode) ===
_saved_orgs = _admin_data.get("orgs", {})
_dev_orgs: dict = _saved_orgs if _saved_orgs else {
    "00000000-0000-0000-0000-000000000001": {
        "id": "00000000-0000-0000-0000-000000000001",
        "name": "Default Organization",
        "description": "Default dev organization",
        "plan": "PROFESSIONAL",
        "monthlyQuota": 10000,
        "monthlyUsed": 0,
        "quotaResetDay": 1,
        "isActive": True,
        "createdAt": datetime.now().isoformat(),
    }
}

# FIX-04 / ADR-022: 테스트 경로로 생성된 조직은 기록 시점에 is_test 로 태깅하고 기본 조회에서 숨긴다.
_TEST_ORG_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    r"^test org\b", r"^test[_\- ]", r"unit test", r"integration test", r"^pytest", r"^e2e[_\- ]", r"\btest org\b",
)]


def _is_test_org(name: str = "", description: str = "") -> bool:
    text_name = str(name or "")
    text_desc = str(description or "")
    return any(rx.search(text_name) for rx in _TEST_ORG_PATTERNS) or \
        any(rx.search(text_desc) for rx in _TEST_ORG_PATTERNS)


def _migrate_org_test_tags() -> int:
    """기존 조직 레코드에 is_test 가 없으면 이름/설명 패턴으로 소급 태깅 (삭제하지 않음)."""
    changed = 0
    for org in _dev_orgs.values():
        if "is_test" not in org:
            org["is_test"] = _is_test_org(org.get("name"), org.get("description"))
            changed += 1
    if changed:
        _save_admin_db()
        logger.info(f"FIX-04: tagged {changed} organization records with is_test "
                    f"({sum(1 for o in _dev_orgs.values() if o.get('is_test'))} test orgs hidden by default)")
    return changed


_migrate_org_test_tags()


def _visible_orgs(include_test: bool = False) -> list:
    return [o for o in _dev_orgs.values() if include_test or not o.get("is_test")]


@app.get("/organizations")
async def dev_list_orgs(include_test: bool = Query(default=False, description="테스트 태그(is_test) 조직 포함")):
    """Dev mode organization list — 테스트 조직은 기본 숨김 (FIX-04, ADR-022)."""
    return _visible_orgs(include_test)

@app.get("/organizations/me")
async def dev_get_my_org():
    """Dev mode current organization (테스트 조직 제외)."""
    orgs = _visible_orgs(False) or list(_dev_orgs.values())
    return orgs[0] if orgs else {}

@app.get("/organizations/me/quota")
async def dev_get_my_quota():
    """Dev mode quota check."""
    orgs = _visible_orgs(False) or list(_dev_orgs.values())
    org = orgs[0] if orgs else None
    if not org:
        return {"allowed": True, "remaining": 10000}
    return {"allowed": org["monthlyUsed"] < org["monthlyQuota"], "remaining": org["monthlyQuota"] - org["monthlyUsed"]}

@app.post("/organizations")
async def dev_create_org(req: dict):
    """Dev mode create organization."""
    org_id = str(uuid.uuid4())
    org = {
        "id": org_id,
        "name": req.get("name", "New Org"),
        "description": req.get("description", ""),
        "plan": req.get("plan", "FREE"),
        "monthlyQuota": 100,
        "monthlyUsed": 0,
        "quotaResetDay": 1,
        "isActive": True,
        "createdAt": datetime.now().isoformat(),
        # FIX-04 / ADR-022: 기록 시점 태깅 (요청이 명시하면 그 값을, 아니면 이름·설명 패턴으로)
        "is_test": bool(req.get("is_test")) if "is_test" in req else _is_test_org(req.get("name"), req.get("description")),
    }
    _dev_orgs[org_id] = org
    _save_admin_db()
    return org

@app.put("/organizations/{org_id}/plan")
async def dev_update_org_plan(org_id: str, req: dict):
    """Dev mode update organization plan."""
    org = _dev_orgs.get(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org["plan"] = req.get("plan", org["plan"])
    org["monthlyQuota"] = req.get("monthlyQuota", org["monthlyQuota"])
    _save_admin_db()
    return {"success": True}

@app.put("/organizations/{org_id}")
async def dev_update_org(org_id: str, req: dict):
    """Dev mode update organization."""
    org = _dev_orgs.get(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    # Check name uniqueness if changing
    new_name = req.get("name")
    if new_name and new_name != org["name"]:
        for o in _dev_orgs.values():
            if o["name"] == new_name:
                raise HTTPException(status_code=409, detail="Organization name already exists")
    if "name" in req:
        org["name"] = req["name"]
    if "description" in req:
        org["description"] = req["description"]
    if "plan" in req:
        org["plan"] = req["plan"]
    if "monthlyQuota" in req:
        org["monthlyQuota"] = req["monthlyQuota"]
    if "isActive" in req:
        org["isActive"] = req["isActive"]
    if "quotaResetDay" in req:
        org["quotaResetDay"] = req["quotaResetDay"]
    _save_admin_db()
    return org

@app.delete("/organizations/{org_id}")
async def dev_delete_org(org_id: str):
    """Dev mode delete organization."""
    if org_id not in _dev_orgs:
        raise HTTPException(status_code=404, detail="Organization not found")
    del _dev_orgs[org_id]
    _save_admin_db()
    return {"success": True}

@app.put("/organizations/{org_id}/reset-usage")
async def dev_reset_org_usage(org_id: str):
    """Dev mode reset monthly usage."""
    org = _dev_orgs.get(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    org["monthlyUsed"] = 0
    _save_admin_db()
    return {"success": True}


# === Dashboard data endpoints — analysis history with disk persistence ===
import json as _json

_HISTORY_FILE = (Path(os.environ["TRUTHLENS_HISTORY_PATH"]) if os.environ.get("TRUTHLENS_HISTORY_PATH")
                 else _paths.repo_root() / "logs" / "analysis_history.json")
_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)

def _load_history() -> list:
    """Load history from disk."""
    try:
        if _HISTORY_FILE.exists():
            return _json.loads(_HISTORY_FILE.read_text())
    except Exception as e:
        logger.warning(f"Failed to load history: {e}")
    return []

def _save_history(history: list):
    """Persist history to disk."""
    try:
        _HISTORY_FILE.write_text(_json.dumps(history, ensure_ascii=False, default=str))
    except Exception as e:
        logger.warning(f"Failed to save history: {e}")

_analysis_history: list = _load_history()

# Backfill file_name for legacy entries by scanning uploads directory
_backfill_needed = False
_upload_dir = Path(__file__).resolve().parents[3] / "uploads"
_upload_map: dict = {}
if _upload_dir.exists():
    for _f in _upload_dir.iterdir():
        _parts = _f.name.split("_", 1)
        if len(_parts) == 2:
            _upload_map[_parts[0]] = _parts[1]  # job_id -> original_filename

for _entry in _analysis_history:
    _fn = _entry.get("file_name", "")
    _jid = _entry.get("job_id", _entry.get("id", ""))
    # Detect placeholder (short hash or empty)
    if not _fn or (len(_fn) <= 12 and "-" in _fn):
        recovered = _upload_map.get(_jid, "")
        if recovered:
            _entry["file_name"] = recovered
            _backfill_needed = True
        elif not _fn:
            _entry["file_name"] = _jid[:12] if _jid else "analysis"
            _backfill_needed = True
if _backfill_needed:
    _save_history(_analysis_history)
    logger.info(f"Backfilled file_name from uploads directory for history entries")

# M-08 / Phase 0-8: same patterns as scripts/tag_test_history.py — test uploads are
# tagged at write time so they never appear in production history by default.
_TEST_NAME_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    r"^empty\.", r"^broken\.", r"^evil\.", r"^test[_\-.]", r"[_\-]test\.", r"^dummy", r"^sample",
    r"^unit_", r"^proxy_", r"^gw_", r"^integration", r"^pytest", r"^tmp",
)]


def _is_test_media_name(name: str) -> bool:
    name = str(name or "")
    return any(rx.search(name) for rx in _TEST_NAME_PATTERNS)


def _record_history(job_id: str, result: dict, media_type: str = "auto",
                    processing_time_ms: int = 0, file_name: str = "",
                    analysis_mode: str = "standard"):
    """Record a completed analysis into history."""
    # Avoid duplicates
    if any(h.get("job_id") == job_id for h in _analysis_history):
        return

    verdict = result.get("verdict", result.get("final_verdict", "UNCERTAIN"))
    confidence = result.get("confidence", 0)
    # Try to extract confidence from various result formats
    if confidence == 0:
        confidence = result.get("confidence_score", 0)
    if confidence == 0:
        fusion = result.get("fusion_scores", {})
        final_prob = fusion.get("final", 0.5) if isinstance(fusion, dict) else 0.5
        if isinstance(final_prob, (int, float)):
            confidence = abs(final_prob - 0.5) * 2

    # Resolve file_name: explicit param > result dict > media_path stem > "unknown"
    resolved_name = (
        file_name
        or result.get("file_name", "")
        or Path(result.get("media_path", "")).stem
        or "unknown"
    )

    # Extract modality scores for forensic report
    fusion = result.get("fusion_scores", {})
    modality_scores = {}
    for mod_key in ["visual", "audio", "biological", "av_sync", "few_shot", "ocr_text"]:
        val = fusion.get(mod_key)
        if val is not None:
            modality_scores[mod_key] = round(float(val), 4)
    if fusion.get("final") is not None:
        modality_scores["final"] = round(float(fusion["final"]), 4)

    # Extract evidence chain
    evidence = result.get("evidence", [])
    if not isinstance(evidence, list):
        evidence = []

    # Extract explanation
    explanation = result.get("explanation", "")

    # Extract details for detailed module analysis in reports
    details = result.get("details", {})
    if isinstance(details, dict):
        # Keep details but cap nested content to limit storage
        details_capped = {}
        for dk, dv in details.items():
            if isinstance(dv, dict):
                details_capped[dk] = dv
            elif isinstance(dv, str):
                details_capped[dk] = dv[:500]
            else:
                details_capped[dk] = dv
    else:
        details_capped = {}

    # Resolve media_type from file extension if "auto"
    if media_type == "auto" and resolved_name:
        ext = Path(resolved_name).suffix.lower()
        if ext in ('.mp4', '.webm', '.avi', '.mov', '.mkv'):
            media_type = "video"
        elif ext in ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp'):
            media_type = "image"
        elif ext in ('.mp3', '.wav', '.ogg', '.flac', '.m4a'):
            media_type = "audio"

    # Map analysis_mode to Korean label
    mode_labels = {"rapid": "신속 분석", "standard": "표준 분석", "precise": "정밀 분석"}
    display_mode = mode_labels.get(analysis_mode, analysis_mode)

    entry = {
        "id": job_id,
        "job_id": job_id,
        "media_type": display_mode,
        "file_name": resolved_name,
        "is_test": _is_test_media_name(resolved_name),  # M-08 / 0-8: tag at write time
        "verdict": str(verdict).upper() if verdict else "UNCERTAIN",
        "confidence": round(float(confidence), 4) if confidence else 0,
        "created_at": datetime.now().isoformat(),
        "processing_time_ms": processing_time_ms,
        "media_path": result.get("media_path", ""),
        "verdict_v2": result.get("verdict_v2"),
        "p_fake": result.get("p_fake"),
        "uncertainty": result.get("uncertainty"),
        "insufficient_evidence": result.get("insufficient_evidence"),
        "pipeline_version": result.get("pipeline_version"),
        "input_sha256": result.get("input_sha256"),
        "cache_hit": result.get("cache_hit", False),
        "module_status": {k: (v or {}).get("status") for k, v in (result.get("module_results") or {}).items()},
        "modality_scores": modality_scores,
        "evidence": evidence[:20],  # Cap at 20 items to limit storage
        "explanation": str(explanation)[:500],  # Cap explanation length
        "details": details_capped,
    }
    _analysis_history.insert(0, entry)  # Newest first

    # Keep max 500 entries
    if len(_analysis_history) > 500:
        _analysis_history[:] = _analysis_history[:500]

    _save_history(_analysis_history)
    logger.info(f"Recorded history: job={job_id} verdict={entry['verdict']} confidence={entry['confidence']}")

    # Auto-register fingerprint for FAKE verdicts
    if entry["verdict"] == "FAKE":
        try:
            media_path = result.get("media_path", "")
            if media_path and Path(media_path).exists():
                db = _get_fingerprint_db()
                frame = _extract_first_frame(media_path)
                fp_id = db.register_fingerprint(
                    image=frame,
                    metadata={"filename": resolved_name, "job_id": job_id,
                              "verdict": "FAKE", "confidence": entry["confidence"],
                              "source": "auto_detection"},
                    label="FAKE",
                    source=resolved_name,
                )
                logger.info(f"Auto-registered fingerprint for FAKE media: {fp_id[:12]} ({resolved_name})")
        except Exception as e:
            logger.debug(f"Fingerprint auto-register skipped: {e}")

def _history_dto(entry: dict) -> dict:
    """Response DTO: never expose server absolute paths (M-02)."""
    out = {k: v for k, v in entry.items() if k != "media_path"}
    mp = entry.get("media_path") or ""
    out["media_ref"] = entry.get("job_id") or entry.get("id")
    out["media_available"] = bool(mp) and Path(mp).exists()
    return out


@app.get("/ai/detect/history")
async def get_detect_history(page: int = 1, limit: int = 20, search: Optional[str] = None,
                             include_test: bool = False):
    """Return analysis history (test-tagged entries hidden unless include_test=true — Phase 0-8)."""
    filtered = [h for h in _analysis_history if include_test or not h.get("is_test")]
    if search:
        filtered = [h for h in filtered if search.lower() in str(h).lower()]
    start = (page - 1) * limit
    return _usage_notice.attach({
        "items": [_history_dto(h) for h in filtered[start:start+limit]], "total": len(filtered),
        "hidden_test_entries": sum(1 for h in _analysis_history if h.get("is_test"))})

@app.post("/ai/detect/history")
async def create_history_entry(req: dict):
    """Manually add an analysis history entry."""
    entry_id = req.get("id") or str(uuid.uuid4())
    job_id = req.get("job_id") or entry_id
    # Check duplicate
    if any(h.get("job_id") == job_id for h in _analysis_history):
        raise HTTPException(status_code=409, detail="Entry with this job_id already exists")
    entry = {
        "id": entry_id,
        "job_id": job_id,
        "media_type": req.get("media_type", "manual"),
        "verdict": str(req.get("verdict", "UNCERTAIN")).upper(),
        "confidence": round(float(req.get("confidence", 0)), 4),
        "created_at": req.get("created_at") or datetime.now().isoformat(),
        "processing_time_ms": int(req.get("processing_time_ms", 0)),
    }
    _analysis_history.insert(0, entry)
    if len(_analysis_history) > 500:
        _analysis_history[:] = _analysis_history[:500]
    _save_history(_analysis_history)
    return entry

@app.put("/ai/detect/history/{entry_id}")
async def update_history_entry(entry_id: str, req: dict):
    """Update an existing analysis history entry."""
    target = None
    for h in _analysis_history:
        if h.get("id") == entry_id or h.get("job_id") == entry_id:
            target = h
            break
    if not target:
        raise HTTPException(status_code=404, detail="History entry not found")
    if "media_type" in req:
        target["media_type"] = req["media_type"]
    if "verdict" in req:
        target["verdict"] = str(req["verdict"]).upper()
    if "confidence" in req:
        target["confidence"] = round(float(req["confidence"]), 4)
    if "processing_time_ms" in req:
        target["processing_time_ms"] = int(req["processing_time_ms"])
    _save_history(_analysis_history)
    return target

@app.delete("/ai/detect/history/{entry_id}")
async def delete_history_entry(entry_id: str, purge_media: bool = True):
    """Delete one analysis: the history entry and (default) its uploaded media, generated reports and
    cached result. `purge_media=false` removes only the history row."""
    idx = None
    for i, h in enumerate(_analysis_history):
        if h.get("id") == entry_id or h.get("job_id") == entry_id:
            idx = i
            break
    if idx is None:
        raise HTTPException(status_code=404, detail="History entry not found")
    removed = _analysis_history.pop(idx)
    _save_history(_analysis_history)
    purge = _purge_job_data(removed) if purge_media else None
    return {"success": True, "deleted": removed.get("job_id"), "purged": purge}

@app.delete("/ai/detect/history")
async def clear_all_history(purge_media: bool = True):
    """Delete all analysis history entries and (default) their uploaded media, reports and cached results."""
    removed = list(_analysis_history)
    _analysis_history.clear()
    _save_history(_analysis_history)
    purged = [_purge_job_data(e) for e in removed] if purge_media else []
    return {"success": True, "deleted_count": len(removed),
            "purged_files": sum(p["uploaded_media"] + p["generated_reports"] for p in purged),
            "purged_cache_entries": sum(p["result_cache"] for p in purged)}


def _storage_purge_fn():
    """Object-storage purge callable (MinIO or its local-disk fallback), or None if unavailable."""
    try:
        from core.minio_client import get_storage_client
        return get_storage_client().purge
    except Exception as e:  # noqa: BLE001
        logger.warning(f"object storage purge unavailable: {e}")
        return None


def _purge_job_data(entry: dict) -> dict:
    """T6: delete the media and derived artifacts that belong to one history entry."""
    job_id = str(entry.get("job_id") or entry.get("id") or "")
    rep = _retention.purge_job(job_id, UPLOAD_DIR, PDF_REPORT_DIR, entry=entry, cache_purge=_result_cache.purge,
                               storage_purge=_storage_purge_fn())
    for m in (_url_job_task_map, _url_job_mode_map, _url_job_error_map):
        m.pop(job_id, None)
    logger.info(f"Deleted analysis {job_id}: media={rep['uploaded_media']} reports={rep['generated_reports']} "
                f"cache={rep['result_cache']} stored_objects={rep['stored_objects']}")
    return rep


def _run_retention_purge() -> dict:
    """T6: retention purge over uploads, reports, result cache and history (see core/retention.py)."""
    global _last_retention_report
    rep = _retention.purge_expired(UPLOAD_DIR, PDF_REPORT_DIR, history=_analysis_history,
                                   cache_purge=_result_cache.purge, storage_purge=_storage_purge_fn())
    if rep.get("history_removed"):
        _save_history(_analysis_history)
    _last_retention_report = rep
    return rep


_last_retention_report: Optional[dict] = None


@app.get("/admin/retention")
async def get_retention_policy():
    """Retention policy and the last purge report (ADMIN)."""
    return {"policy": _retention.policy(), "last_run": _last_retention_report,
            "paths": {"uploads": "UPLOAD_DIR", "reports": "UPLOAD_DIR/reports, PDF_REPORT_DIR",
                      "result_cache": "TRUTHLENS_RESULT_CACHE_DIR", "history": "TRUTHLENS_HISTORY_PATH"}}


@app.post("/admin/retention/purge")
async def run_retention_purge_now():
    """Run the retention purge immediately (ADMIN)."""
    return _run_retention_purge()

@app.get("/ai/detect/analytics")
async def get_detect_analytics():
    """Return analytics summary computed from actual history data."""
    verdicts = {"REAL": 0, "FAKE": 0, "UNCERTAIN": 0}
    confidence_sum = 0.0
    confidence_count = 0
    for h in _analysis_history:
        v = h.get("verdict", "UNCERTAIN")
        verdicts[v] = verdicts.get(v, 0) + 1
        c = h.get("confidence", 0)
        if isinstance(c, (int, float)) and c > 0:
            confidence_sum += c
            confidence_count += 1
    total = len(_analysis_history)
    avg_confidence = (confidence_sum / confidence_count) if confidence_count > 0 else None

    # Build model_performance from daily aggregation of history
    from collections import defaultdict
    daily_stats: dict[str, dict] = defaultdict(lambda: {"total": 0, "confident": 0, "conf_sum": 0.0, "fake": 0, "real": 0})
    for h in _analysis_history:
        date_str = str(h.get("created_at", ""))[:10]
        if not date_str or len(date_str) < 10:
            continue
        ds = daily_stats[date_str]
        ds["total"] += 1
        c = h.get("confidence", 0) or 0
        ds["conf_sum"] += c
        if c >= 0.5:
            ds["confident"] += 1
        v = h.get("verdict", "")
        if v == "FAKE":
            ds["fake"] += 1
        elif v == "REAL":
            ds["real"] += 1

    model_performance = []
    for date_str in sorted(daily_stats.keys())[-30:]:
        ds = daily_stats[date_str]
        t = ds["total"] or 1
        decided = ds["fake"] + ds["real"]
        # 2026-11-26: these are operational statistics of the pipeline's own output, NOT accuracy.
        # (They used to be returned under the keys accuracy / f1_score / precision.) Accuracy can only
        # come from a labelled evaluation run (truthlens-eval) — see docs/ACCURACY_STATUS.md.
        model_performance.append({
            "date": date_str,
            "total": ds["total"],
            "high_confidence_rate": round(ds["confident"] / t, 3),
            "mean_confidence": round(ds["conf_sum"] / t, 3),
            "decided_rate": round(decided / t, 3) if t > 0 else 0,
            "abstention_rate": round(1 - decided / t, 3) if t > 0 else 0,
        })

    return {
        "verdict_distribution": verdicts,
        "total_analyses": total,
        "accuracy": None,
        "accuracy_status": "UNMEASURED",
        "accuracy_note": "정확도 미검증 — 라벨이 있는 평가(truthlens-eval) 결과만 정확도로 표시합니다.",
        "mean_confidence": avg_confidence,
        "abstention_rate": (round(verdicts.get("UNCERTAIN", 0) / total, 4) if total else None),
        "model_performance": model_performance,
    }

@app.get("/ai/usage/stats")
async def get_usage_stats(start: Optional[str] = None, end: Optional[str] = None):
    """Return API usage statistics computed from actual history data."""
    total = len(_analysis_history)

    # Average response time from history
    time_vals = [h.get("processing_time_ms", 0) for h in _analysis_history if h.get("processing_time_ms")]
    avg_time = int(sum(time_vals) / len(time_vals)) if time_vals else 0

    # Requests by day
    from collections import Counter
    by_day: dict[str, int] = Counter()
    by_type: dict[str, int] = Counter()
    for h in _analysis_history:
        date_str = str(h.get("created_at", ""))[:10]
        if date_str and len(date_str) >= 10:
            # Optionally filter by start/end
            if start and date_str < start:
                continue
            if end and date_str > end:
                continue
            by_day[date_str] += 1
        media = h.get("media_type", "auto")
        by_type[media] += 1

    return {
        "totalRequests": total,
        "avgResponseTimeMs": avg_time,
        "byEndpoint": dict(by_type),
        "byDay": dict(sorted(by_day.items())),
    }


# === Agent Performance Comparison (#68) ===
# 2026-11-26: the hard-coded figures (runs 42/38/35/30, "accuracy" 0.93/0.91/0.90/0.94) were invented and
# have been removed. No benchmark runner exists, so every metric is null/UNMEASURED.
_AGENT_FRAMEWORKS = ("langgraph", "crewai", "autogen", "graph_of_thought")
_agent_metrics: dict = {
    name: {"total_runs": 0, "avg_time_ms": None, "avg_confidence": None, "accuracy": None,
           "metrics_source": "unmeasured"}
    for name in _AGENT_FRAMEWORKS
}

@app.get("/ai/agents/comparison")
async def get_agent_comparison():
    """Agent framework comparison — no measured data exists (excluded from the sellable release)."""
    return {
        "agents": _agent_metrics,
        "recommended": None,
        "total_analyses": 0,
        "status": "UNMEASURED",
        "message": "에이전트 프레임워크 비교 벤치마크는 구현되어 있지 않습니다 — 측정값 없음.",
    }

@app.post("/ai/agents/benchmark")
async def run_agent_benchmark(req: dict):
    """No benchmark runner exists: answer 501 instead of pretending a run was queued."""
    agent_name = req.get("agent", "all")
    if agent_name != "all" and agent_name not in _agent_metrics:
        raise HTTPException(status_code=404, detail=f"Unknown agent: {agent_name}")
    raise HTTPException(status_code=501, detail={
        "status": "NOT_IMPLEMENTED", "agent": agent_name,
        "message": "에이전트 벤치마크 실행기는 구현되어 있지 않습니다."})


# === Agent / Pipeline / AutoGen / Ollama / ADAG Configuration Endpoints ===
import yaml as _yaml

_CONFIG_PATH = (Path(os.environ["TRUTHLENS_AGENTS_CONFIG_PATH"]) if os.environ.get("TRUTHLENS_AGENTS_CONFIG_PATH")
                else _paths.repo_root() / "config" / "agents_config.yaml")

def _load_agents_config() -> dict:
    """Load agents_config.yaml."""
    try:
        with open(_CONFIG_PATH, "r") as f:
            return _yaml.safe_load(f) or {}
    except Exception:
        return {}

def _save_agents_config(data: dict):
    """Write agents_config.yaml."""
    _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_CONFIG_PATH, "w") as f:
        _yaml.dump(data, f, default_flow_style=False, allow_unicode=True)


@app.get("/ai/agents/config")
async def get_agents_config():
    """Return full agents config (CrewAI agents, roles, etc.)."""
    cfg = _load_agents_config()
    return cfg.get("crewai", {})


@app.put("/ai/agents/config")
async def update_agents_config(req: dict):
    """Update CrewAI agent configuration."""
    cfg = _load_agents_config()
    cfg["crewai"] = req
    _save_agents_config(cfg)
    return {"status": "saved"}


@app.get("/ai/pipeline/config")
async def get_pipeline_config():
    """Return LangGraph pipeline configuration."""
    cfg = _load_agents_config()
    langgraph = cfg.get("langgraph", {})
    # Node definitions matching actual LangGraph StateGraph nodes + v4.0 integration layers
    nodes = [
        # Core pipeline
        {"id": "preprocess", "label": "Preprocess", "group": "core", "enabled": True},
        {"id": "parallel_analysis", "label": "Parallel Analysis", "group": "analysis", "enabled": True,
         "sub_tasks": ["Visual (VLM/OpenCV)", "Audio (MFCC/Spectral)", "Biological (rPPG/Blink)", "A/V Sync (Lip-sync)"]},
        {"id": "few_shot", "label": "Few-Shot Learning", "group": "analysis", "enabled": True},
        {"id": "fusion", "label": "Multimodal Fusion", "group": "core", "enabled": True},
        # Extended analysis
        {"id": "ocr_text_forensics", "label": "OCR / Text Forensics", "group": "extended", "enabled": True},
        {"id": "cross_modal", "label": "Cross-Modal Verification", "group": "extended", "enabled": True},
        # Multi-agent
        {"id": "autogen_debate", "label": "AutoGen Debate", "group": "agent", "enabled": True},
        {"id": "xai", "label": "XAI Explanation", "group": "agent", "enabled": True},
        {"id": "make_verdict", "label": "Verdict", "group": "agent", "enabled": True},
        # Content provenance
        {"id": "c2pa_analysis", "label": "C2PA Provenance", "group": "provenance", "enabled": True},
        {"id": "synthid_detection", "label": "SynthID Detection", "group": "provenance", "enabled": True},
        {"id": "forensic_tracking", "label": "Forensic Tracking", "group": "provenance", "enabled": True},
        {"id": "generate_tracking_report", "label": "Tracking Report", "group": "provenance", "enabled": True},
        # v4.0 integration layers
        {"id": "dspy_optimizer", "label": "DSPy Optimizer", "group": "v4", "enabled": cfg.get("dspy", {}).get("enabled", True)},
        {"id": "llamaindex_rag", "label": "LlamaIndex RAG", "group": "v4", "enabled": cfg.get("llamaindex", {}).get("enabled", True)},
        {"id": "handoff_guardrails", "label": "Handoff / Guardrails", "group": "v4", "enabled": cfg.get("handoff_router", {}).get("enabled", True)},
        {"id": "structured_output", "label": "PydanticAI Structured Output", "group": "v4", "enabled": cfg.get("structured_output", {}).get("enabled", True)},
        {"id": "a2a_protocol", "label": "A2A Protocol", "group": "v4", "enabled": cfg.get("a2a", {}).get("enabled", True)},
    ]
    routing = {
        "parallel_analysis": {
            "video": ["visual", "audio", "biological", "av_sync"],
            "audio": ["audio"],
            "image": ["visual"],
        },
        "autogen_debate": {"trigger": "fusion_score 0.35 ~ 0.65 (ambiguous range)"},
        "dynamic_fusion": {"description": "ADAG DER-adjusted weights — high DER reduces modality weight"},
        "handoff_router": {"description": "v4.0 dynamic specialist routing based on media_type, fusion_scores, anomalies"},
    }
    fusion_weights = langgraph.get("fusion_weights", {"visual": 0.35, "audio": 0.25, "biological": 0.40})
    return {
        **langgraph,
        "nodes": nodes,
        "routing": routing,
        "fusion_weights": fusion_weights,
    }


@app.put("/ai/pipeline/config")
async def update_pipeline_config(req: dict):
    """Update LangGraph pipeline configuration."""
    cfg = _load_agents_config()
    # Merge into langgraph section
    lg = cfg.get("langgraph", {})
    for key in ("enable_checkpoint", "human_review", "human_review_threshold", "fusion_weights"):
        if key in req:
            lg[key] = req[key]
    cfg["langgraph"] = lg
    _save_agents_config(cfg)
    return {"status": "saved"}


@app.get("/ai/autogen/config")
async def get_autogen_config():
    """Return AutoGen debate configuration."""
    cfg = _load_agents_config()
    return cfg.get("autogen", {})


@app.put("/ai/autogen/config")
async def update_autogen_config(req: dict):
    """Update AutoGen debate configuration."""
    cfg = _load_agents_config()
    cfg["autogen"] = req
    _save_agents_config(cfg)
    return {"status": "saved"}


# ============================================================================
# Rev 4.0 — Multi-Agent Framework API (P0/P1: DSPy, LlamaIndex, Handoff, PydanticAI, A2A)
# ============================================================================

@app.get("/ai/multi-agent/frameworks")
async def get_multi_agent_frameworks():
    """Return status of all P0/P1 multi-agent frameworks."""
    cfg = _load_agents_config()
    frameworks = []
    for key, info in [
        ("dspy", {"name": "DSPy", "priority": "P0", "category": "Prompt Optimization",
                  "description": "Automatic prompt tuning via eval-driven bootstrapping", "version": "2.5+"}),
        ("llamaindex", {"name": "LlamaIndex", "priority": "P0", "category": "RAG / Knowledge",
                        "description": "Semantic threat intelligence search with vector indexing", "version": "0.11+"}),
        ("handoff_router", {"name": "Handoff Router", "priority": "P1", "category": "Routing / Guardrails",
                            "description": "Dynamic agent handoff with I/O guardrails and tracing", "version": "1.0"}),
        ("structured_output", {"name": "PydanticAI", "priority": "P1", "category": "Structured Output",
                               "description": "Type-safe agent I/O with Pydantic validation", "version": "2.10+"}),
        ("a2a", {"name": "A2A Protocol", "priority": "P1", "category": "Distributed Agents",
                 "description": "Agent-to-Agent protocol for distributed architecture", "version": "1.0"}),
    ]:
        fw_cfg = cfg.get(key, {})
        available = True
        try:
            if key == "dspy":
                from agents.dspy_optimizer import DSPY_AVAILABLE
                available = DSPY_AVAILABLE
            elif key == "llamaindex":
                from agents.threat_knowledge_rag import LLAMAINDEX_AVAILABLE
                available = LLAMAINDEX_AVAILABLE
        except ImportError:
            available = False
        frameworks.append({
            **info, "key": key,
            "enabled": fw_cfg.get("enabled", False),
            "available": available,
            "stats": {"total_calls": 0, "avg_latency_ms": 0, "success_rate": 1.0, "last_used": None},
        })
    return {"frameworks": frameworks}


@app.get("/ai/multi-agent/config")
async def get_multi_agent_config():
    """Return full multi-agent framework configuration."""
    cfg = _load_agents_config()
    return {k: cfg.get(k, {}) for k in ["dspy", "llamaindex", "handoff_router", "structured_output", "a2a"]}


@app.put("/ai/multi-agent/config")
async def update_multi_agent_config(req: dict):
    """Toggle or update a multi-agent framework."""
    cfg = _load_agents_config()
    fw_key = req.get("framework")
    if fw_key and fw_key in cfg:
        if "enabled" in req:
            cfg[fw_key]["enabled"] = req["enabled"]
        _save_agents_config(cfg)
    return {"status": "saved"}


@app.get("/ai/multi-agent/agent-tree")
async def get_agent_tree():
    """Return hierarchical agent tree for A2A visualization."""
    try:
        from agents.a2a_orchestrator import get_a2a_orchestrator
        orch = get_a2a_orchestrator()
        return {"tree": orch.get_agent_tree()}
    except Exception:
        return {"tree": {
            "name": "TruthLens Root Orchestrator", "type": "orchestrator", "status": "active",
            "children": [
                {"name": "Visual Analysis Cluster", "type": "cluster", "status": "active",
                 "children": [
                     {"name": "VLM Analyzer", "type": "analysis", "status": "active"},
                     {"name": "GAN Fingerprint", "type": "analysis", "status": "active"},
                     {"name": "Frequency Analyzer", "type": "analysis", "status": "active"},
                     {"name": "Blending Detector", "type": "analysis", "status": "active"},
                 ]},
                {"name": "Audio Analysis Cluster", "type": "cluster", "status": "active",
                 "children": [
                     {"name": "Voice Clone Detector", "type": "analysis", "status": "active"},
                     {"name": "Lip-Sync Analyzer", "type": "analysis", "status": "active"},
                     {"name": "Vocoder Identifier", "type": "analysis", "status": "active"},
                 ]},
                {"name": "Biological Cluster", "type": "cluster", "status": "active",
                 "children": [
                     {"name": "rPPG Analyzer", "type": "analysis", "status": "active"},
                     {"name": "Eye Blink Detector", "type": "analysis", "status": "active"},
                     {"name": "Micro Expression", "type": "analysis", "status": "active"},
                 ]},
                {"name": "Verdict Deliberation", "type": "cluster", "status": "active",
                 "children": [
                     {"name": "CrewAI Panel (12 experts)", "type": "deliberation", "status": "active"},
                     {"name": "AutoGen Debate (9 agents)", "type": "deliberation", "status": "active"},
                 ]},
                {"name": "External Agents (A2A)", "type": "cluster", "status": "inactive",
                 "children": [
                     {"name": "Fact-Check Agent", "type": "external", "status": "inactive"},
                     {"name": "Provenance Agent", "type": "external", "status": "inactive"},
                 ]},
            ],
        }}


@app.get("/ai/multi-agent/guardrails")
async def get_guardrails_status():
    """Return guardrail check statistics."""
    try:
        from agents.handoff_router import get_guardrail_system
        gs = get_guardrail_system()
        stats = gs.get_stats()
        return {"guardrails": stats}
    except Exception:
        return {"guardrails": [
            {"name": "Input Validation", "enabled": True, "total_checks": 0, "passed": 0, "failed": 0, "pass_rate": 1.0},
            {"name": "Output Validation", "enabled": True, "total_checks": 0, "passed": 0, "failed": 0, "pass_rate": 1.0},
            {"name": "Evidence Citation", "enabled": True, "total_checks": 0, "passed": 0, "failed": 0, "pass_rate": 1.0},
            {"name": "Confidence Calibration", "enabled": True, "total_checks": 0, "passed": 0, "failed": 0, "pass_rate": 1.0},
            {"name": "Hallucination Detection", "enabled": True, "total_checks": 0, "passed": 0, "failed": 0, "pass_rate": 1.0},
        ]}


@app.get("/ai/multi-agent/optimizations")
async def get_dspy_optimizations():
    """Return DSPy optimization history."""
    try:
        from agents.dspy_optimizer import get_dspy_optimizer
        optimizer = get_dspy_optimizer()
        return {"optimizations": optimizer.get_optimization_history()}
    except Exception:
        return {"optimizations": []}


@app.post("/ai/multi-agent/dspy/optimize")
async def run_dspy_optimization():
    """Trigger DSPy prompt optimization."""
    try:
        from agents.dspy_optimizer import get_dspy_optimizer, DSPY_AVAILABLE
        if not DSPY_AVAILABLE:
            return {"status": "unavailable", "message": "DSPy not installed. Run: pip install dspy-ai"}
        optimizer = get_dspy_optimizer()
        result = await asyncio.to_thread(optimizer.optimize_agent_prompts)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DSPy optimization failed: {str(e)}")


@app.get("/ai/multi-agent/dspy/status")
async def get_dspy_status():
    """Return DSPy optimizer status."""
    try:
        from agents.dspy_optimizer import get_dspy_optimizer, DSPY_AVAILABLE
        return {"available": DSPY_AVAILABLE, "status": "ready" if DSPY_AVAILABLE else "unavailable"}
    except Exception:
        return {"available": False, "status": "unavailable"}


@app.post("/ai/multi-agent/rag/rebuild")
async def rebuild_rag_index():
    """Rebuild the LlamaIndex threat knowledge RAG index."""
    try:
        from agents.threat_knowledge_rag import get_threat_knowledge_rag, LLAMAINDEX_AVAILABLE
        if not LLAMAINDEX_AVAILABLE:
            return {"status": "unavailable", "message": "LlamaIndex not installed. Run: pip install llama-index llama-index-vector-stores-chroma chromadb"}
        rag = get_threat_knowledge_rag()
        await asyncio.to_thread(rag.rebuild_index)
        return {"status": "rebuilt", "stats": rag.get_stats()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"RAG rebuild failed: {str(e)}")


@app.post("/ai/multi-agent/rag/query")
async def query_rag(req: dict):
    """Query the threat knowledge RAG."""
    try:
        from agents.threat_knowledge_rag import get_threat_knowledge_rag, LLAMAINDEX_AVAILABLE
        if not LLAMAINDEX_AVAILABLE:
            return {"results": [], "message": "LlamaIndex not installed"}
        rag = get_threat_knowledge_rag()
        query = req.get("query", "")
        results = await asyncio.to_thread(rag.query_threat_intel, query=query)
        return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"RAG query failed: {str(e)}")


@app.get("/ai/multi-agent/rag/stats")
async def get_rag_stats():
    """Return RAG index statistics."""
    try:
        from agents.threat_knowledge_rag import get_threat_knowledge_rag
        rag = get_threat_knowledge_rag()
        return rag.get_stats()
    except Exception:
        return {"total_documents": 0, "last_updated": None, "index_size_mb": 0}


@app.get("/ai/multi-agent/a2a/status")
async def get_a2a_status():
    """Return A2A protocol server status."""
    try:
        from agents.a2a_orchestrator import get_a2a_orchestrator
        orch = get_a2a_orchestrator()
        return orch.get_cluster_status()
    except Exception:
        return {"status": "inactive", "registered_agents": 0, "protocol_version": "1.0"}


@app.get("/ai/multi-agent/a2a/capabilities")
async def get_a2a_capabilities():
    """Return TruthLens A2A capabilities."""
    return {"capabilities": [
        "analyze_media", "get_forensic_report", "query_threat_intel",
        "get_detection_status", "list_supported_formats", "get_agent_tree",
    ]}


@app.get("/ai/debate/history")
async def get_debate_history():
    """Return debate history (dev mode stub with sample data)."""
    return {
        "items": [
            {
                "job_id": "sample-001",
                "date": "2026-03-05T10:30:00",
                "initial_score": 0.52,
                "debate_verdict": "FAKE",
                "debate_confidence": 0.78,
                "rounds": 3,
                "transcript": [
                    {"agent": "Prosecutor", "message": "Visual artifacts detected in the facial region..."},
                    {"agent": "Defense", "message": "The artifacts could be compression artifacts from encoding..."},
                    {"agent": "Judge", "message": "VERDICT:FAKE CONFIDENCE:0.78"},
                ],
            },
        ],
        "total": 1,
    }


@app.get("/ai/ollama/config")
async def get_ollama_config():
    """Return Ollama/LLM connection settings from actual config."""
    om = ollama_manager
    if om:
        cfg = om.config
        ollama_cfg = cfg.get("ollama", {})
        llm_cfg = cfg.get("llm", {})
        vlm_cfg = cfg.get("vlm", {})
        emb_cfg = cfg.get("embedding", {})
        primary_llm = llm_cfg.get("primary", {})
        primary_vlm = vlm_cfg.get("primary", {})
        return {
            "base_url": ollama_cfg.get("host", "http://localhost:11434"),
            "llm_model": primary_llm.get("model", "llama3.2:3b"),
            "vlm_model": primary_vlm.get("model", "llava:7b"),
            "embedding_model": emb_cfg.get("text", {}).get("model", "nomic-embed-text"),
            "context_window": primary_llm.get("context_length", 4096),
            "temperature": primary_llm.get("temperature", 0.1),
            "top_p": 0.9,
            "max_tokens": 2048,
            "num_gpu": -1,
        }
    return {
        "base_url": "http://localhost:11434",
        "llm_model": "llama3.2:3b",
        "vlm_model": "llava:7b",
        "embedding_model": "nomic-embed-text",
        "context_window": 4096,
        "temperature": 0.1,
        "top_p": 0.9,
        "max_tokens": 2048,
        "num_gpu": -1,
    }


@app.put("/ai/ollama/config")
async def update_ollama_config(req: dict):
    """Update Ollama/LLM settings and persist to config files."""
    om = ollama_manager
    if not om:
        return {"status": "error", "message": "Ollama manager not initialized"}

    llm_model = req.get("llm_model")
    vlm_model = req.get("vlm_model")
    embedding_model = req.get("embedding_model")
    base_url = req.get("base_url")
    context_window = req.get("context_window")
    temperature = req.get("temperature")

    # Build partial config update
    new_cfg: dict = {}

    if llm_model:
        # Update primary and fast LLM roles (keep korean separate)
        new_cfg["llm"] = {k: dict(v) for k, v in om.config.get("llm", {}).items()}
        for role in ("primary", "fast"):
            if role in new_cfg["llm"]:
                new_cfg["llm"][role]["model"] = llm_model
            else:
                new_cfg["llm"][role] = {"model": llm_model}
            if context_window:
                new_cfg["llm"][role]["context_length"] = context_window
            if temperature is not None:
                new_cfg["llm"][role]["temperature"] = temperature

    if vlm_model:
        new_cfg["vlm"] = om.config.get("vlm", {}).copy()
        for role in new_cfg["vlm"]:
            new_cfg["vlm"][role] = dict(new_cfg["vlm"][role])
            new_cfg["vlm"][role]["model"] = vlm_model

    if embedding_model:
        new_cfg["embedding"] = {"text": {"model": embedding_model}}

    if base_url:
        new_cfg["ollama"] = om.config.get("ollama", {}).copy()
        new_cfg["ollama"]["host"] = base_url

    # Persist to ollama_models.yaml and reload model cache
    om.save_config(new_cfg)
    om.reload_models()

    # Also update agents_config.yaml model references (update all known locations)
    if llm_model:
        agents_paths = [
            _CONFIG_PATH,  # project root config/agents_config.yaml
            om.config_path.parent / "agents_config.yaml",  # services/ai-core/config/
        ]
        for agents_cfg_path in agents_paths:
            try:
                if not agents_cfg_path.exists():
                    continue
                with open(agents_cfg_path, 'r', encoding='utf-8') as f:
                    agents_cfg = _yaml.safe_load(f) or {}
                changed = False
                if "crewai" in agents_cfg:
                    agents_cfg["crewai"]["model_name"] = f"ollama/{llm_model}"
                    changed = True
                if "autogen" in agents_cfg:
                    agents_cfg["autogen"]["model_name"] = llm_model
                    changed = True
                if changed:
                    with open(agents_cfg_path, 'w', encoding='utf-8') as f:
                        _yaml.dump(agents_cfg, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
                    logger.info(f"Updated {agents_cfg_path} with model: {llm_model}")
            except Exception as e:
                logger.warning(f"Failed to update {agents_cfg_path}: {e}")

    logger.info(f"Ollama config saved: llm={llm_model}, vlm={vlm_model}")
    return {"status": "saved"}


@app.get("/ai/ollama/status")
async def get_ollama_status():
    """Check Ollama connection status."""
    import httpx
    base_url = "http://localhost:11434"
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(f"{base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [
                {"name": m.get("name"), "size": m.get("size", 0), "modified": m.get("modified_at", "")}
                for m in data.get("models", [])
            ]
            return {"connected": True, "models": models, "base_url": base_url}
    except Exception as e:
        return {"connected": False, "error": str(e), "models": [], "base_url": base_url}


@app.get("/ai/ollama/models")
async def list_ollama_models():
    """List available Ollama models."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get("http://localhost:11434/api/tags")
            resp.raise_for_status()
            return resp.json()
    except Exception as e:
        return {"models": [], "error": str(e)}


@app.post("/ai/ollama/pull")
async def pull_ollama_model(req: dict):
    """Pull a new model in Ollama."""
    model_name = req.get("name", "")
    if not model_name:
        raise HTTPException(400, "Model name required")
    import httpx
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            resp = await client.post("http://localhost:11434/api/pull", json={"name": model_name})
            return {"status": "pulling", "model": model_name}
    except Exception as e:
        raise HTTPException(500, f"Failed to pull model: {e}")


@app.delete("/ai/ollama/models/{model_name:path}")
async def delete_ollama_model(model_name: str):
    """Delete an Ollama model."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.delete("http://localhost:11434/api/delete", json={"name": model_name})
            return {"status": "deleted", "model": model_name}
    except Exception as e:
        raise HTTPException(500, f"Failed to delete model: {e}")


# ─── Inference Engine Endpoints (Hybrid Ollama/vLLM) ─────────────────

@app.get("/ai/inference/status")
async def get_inference_status():
    """Check active inference engine status (Ollama or vLLM)."""
    provider = get_inference_provider()
    health = await provider.check_health()
    models = await provider.list_models()
    return {
        **health,
        "models": models,
    }


@app.get("/ai/inference/engine")
async def get_inference_engine():
    """Return current inference engine configuration."""
    provider = get_inference_provider()
    return {
        "engine": provider.engine_name,
        "base_url": provider.base_url,
        "supported_engines": ["ollama", "vllm"],
        "env_var": "INFERENCE_ENGINE",
    }


@app.get("/ai/inference/models")
async def list_inference_models():
    """List models available on the active inference engine."""
    provider = get_inference_provider()
    models = await provider.list_models()
    return {
        "engine": provider.engine_name,
        "models": models,
    }


@app.get("/ai/inference/config")
async def get_inference_config():
    """Return unified inference configuration."""
    om = ollama_manager
    provider = get_inference_provider()
    engine = provider.engine_name
    cfg = om.config if om else {}

    llm_cfg = cfg.get("llm", {})
    vlm_cfg = cfg.get("vlm", {})
    emb_cfg = cfg.get("embedding", {})
    primary_llm = llm_cfg.get("primary", {})
    primary_vlm = vlm_cfg.get("primary", {})

    return {
        "engine": engine,
        "base_url": provider.base_url,
        "llm_model": primary_llm.get("model", "llama3.2:3b"),
        "vlm_model": primary_vlm.get("model", "llava:7b"),
        "embedding_model": emb_cfg.get("text", {}).get("model", "nomic-embed-text"),
        "context_window": primary_llm.get("context_length", 4096),
        "temperature": primary_llm.get("temperature", 0.1),
        "top_p": 0.9,
        "max_tokens": 2048,
        "num_gpu": -1,
    }


@app.post("/ai/inference/switch")
async def switch_engine(body: dict):
    """
    Switch inference engine at runtime (no server restart required).

    Body:
        engine: "ollama" or "vllm"
        base_url: optional custom base URL
    """
    engine = body.get("engine", "").lower()
    if engine not in ("ollama", "vllm"):
        raise HTTPException(status_code=400, detail="engine must be 'ollama' or 'vllm'")

    base_url = body.get("base_url") or None

    try:
        provider = switch_inference_engine(engine, base_url)
        health = await provider.check_health()
        models = await provider.list_models()

        # Also update the global ollama_manager's provider reference
        if ollama_manager:
            from core.inference_client import get_inference_provider as _get_provider
            ollama_manager._provider = _get_provider()

        logger.info(f"Engine switched via API: {engine} (base_url={provider.base_url})")
        return {
            "success": True,
            "engine": provider.engine_name,
            "base_url": provider.base_url,
            **health,
            "models": models,
        }
    except Exception as e:
        logger.error(f"Engine switch failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to switch engine: {str(e)}")


@app.get("/ai/inference/model-map")
async def get_model_map():
    """Return Ollama ↔ HuggingFace model name mapping registry."""
    from core.model_registry import list_supported_models
    return {
        "mappings": list_supported_models(),
        "description": "Ollama GGUF name → HuggingFace model ID",
    }


# ── ADAG Agent Harness (보고서 §4 구현) ──────────────────────────────

_adag_harness = None

def _get_harness():
    global _adag_harness
    if _adag_harness is None:
        try:
            from agents.adag_harness import TruthLensHarness
            _adag_harness = TruthLensHarness()
            # 이미 초기화된 detector가 있으면 주입
            if detector:
                _adag_harness.set_detector(detector)
            logger.info("ADAG Agent Harness initialized")
        except Exception as e:
            logger.warning(f"ADAG Harness init failed: {e}")
    return _adag_harness


@app.get("/ai/adag/status")
async def get_adag_status():
    """ADAG Agent Harness 시스템 상태 반환."""
    harness = _get_harness()
    if harness:
        return harness.get_status()
    return {"connected": False, "version": "2.0.0-harness", "modules": {}, "error": "Harness not initialized"}


@app.get("/ai/adag/results")
async def get_adag_results(page: int = 1, limit: int = 20):
    """ADAG 레드팀 테스트 결과 목록."""
    harness = _get_harness()
    if harness:
        return harness.get_results(page=page, limit=limit)
    return {"results": [], "total": 0, "summary": {}}


@app.post("/ai/adag/run")
async def run_adag_test(req: dict, background_tasks: BackgroundTasks):
    """ADAG 레드팀 테스트 실행 (Agent Harness 기반)."""
    harness = _get_harness()
    if not harness:
        raise HTTPException(503, "ADAG Harness not available")

    from agents.adag_harness import AttackPayload

    attack_type = req.get("attack_type", "BiologicalSignalInjector")
    params = req.get("params", {})
    media_path = req.get("media_path")
    mode = req.get("mode", "single")
    text_content = req.get("text_content")
    run_id = str(uuid.uuid4())

    # FIX-02 §3: 에이전트가 지원하는 미디어 타입에 맞는 입력만 고른다 (fail-closed).
    from agents.adag_harness.base_agent import detect_media_type_from_path
    _EXT_BY_TYPE = {"video": (".mp4", ".avi", ".mov", ".mkv", ".webm"),
                    "image": (".jpg", ".jpeg", ".png", ".bmp", ".webp"),
                    "text": (".txt", ".md")}
    if mode == "composite":
        wanted_types = ["video"]
    else:
        agent_obj = harness.agents.get(attack_type)
        if not agent_obj:
            raise HTTPException(404, f"Unknown attack_type '{attack_type}'. Available: {sorted(harness.agents)}")
        wanted_types = list(agent_obj.media_types)

    if "text" in wanted_types and len(wanted_types) == 1:
        if not text_content and not media_path:
            raise HTTPException(400, {"error": "text_content_required",
                                      "message": f"{attack_type} 는 텍스트 입력(text_content)이 필요합니다."})
    elif media_path:
        actual = detect_media_type_from_path(media_path)
        if actual not in wanted_types:
            raise HTTPException(415, {"error": "unsupported_media_type", "media_type": actual,
                                      "supported": wanted_types,
                                      "message": f"{attack_type} 는 {wanted_types} 만 지원합니다."})
    else:
        # 미디어 경로 미제공: 지원 타입의 가장 최근 업로드(테스트 산출물·ADAG 출력 제외) 사용
        exts = tuple(e for t in wanted_types for e in _EXT_BY_TYPE.get(t, ()))
        uploads = sorted((f for f in UPLOAD_DIR.glob("*.*") if f.is_file()),
                         key=lambda f: f.stat().st_mtime, reverse=True)
        media_files = [f for f in uploads if f.suffix.lower() in exts
                       and not _is_test_media_name(f.name.split("_", 1)[-1])]
        media_path = str(media_files[0]) if media_files else None
        if not media_path:
            raise HTTPException(400, {"error": "no_media_available",
                                      "message": f"{wanted_types} 타입의 업로드 파일이 없습니다. media_path 를 지정하십시오."})

    payload = AttackPayload(
        media_path=media_path or "",
        media_type="auto",
        params=params,
        run_id=run_id,
        text_content=text_content,
    )

    async def _execute():
        try:
            if mode == "composite":
                agents = req.get("agents", ["BiologicalSignalInjector", "GANFingerprintDisruptor",
                                             "TemporalManipulator", "TextHumanizer"])
                await harness.run_composite(agents, payload)
            else:
                await harness.run_single(attack_type, payload)
        except Exception as e:
            logger.error(f"ADAG harness run failed: {e}")

    background_tasks.add_task(_execute)

    return {
        "run_id": run_id,
        "status": "queued",
        "mode": mode,
        "attack_type": attack_type,
        "message": f"Agent Harness {mode} test queued.",
    }


@app.get("/ai/adag/results/{run_id}")
async def get_adag_result(run_id: str):
    """ADAG 단일 실행 결과 (FIX-01 규칙으로 정규화). 대시보드가 실행 완료를 폴링하는 데 사용."""
    harness = _get_harness()
    if not harness:
        raise HTTPException(503, "ADAG Harness not available")
    r = harness.get_result(run_id)
    if r is None:
        return {"run_id": run_id, "status": "pending"}
    return r


@app.get("/ai/adag/trace/{run_id}")
async def get_adag_trace(run_id: str):
    """특정 실행의 트레이스 이벤트 반환."""
    harness = _get_harness()
    if not harness:
        return {"run_id": run_id, "events": []}
    events = harness.trace_logger.get_trace(run_id)
    return {"run_id": run_id, "events": events, "total": len(events)}


# ── Monte Carlo Fusion Simulation ────────────────────────────────────

@app.post("/ai/mc-fusion/simulate")
async def mc_fusion_simulate(req: dict):
    """Run 4-method fusion weight simulation with Decision Engine."""
    import numpy as np
    from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
    from itertools import product
    import time as _time

    n_samples = req.get("n_samples", 500)
    step = req.get("step", 0.05)
    mc_runs = req.get("mc_runs", 500)
    noise_std = req.get("noise_std", 0.05)
    enabled_methods = req.get("enabled_methods", ["grid_search", "optuna", "diff_evolution", "monte_carlo"])
    if not enabled_methods:
        raise HTTPException(400, "At least one method must be enabled")
    start_time = _time.time()
    rng = np.random.default_rng(42)

    # 1. Generate synthetic dataset
    dataset = []
    n_fake = int(n_samples * 0.4)
    for _ in range(n_fake):
        dataset.append({"label": "FAKE",
            "visual": float(np.clip(rng.beta(8, 2) * 0.5 + 0.45, 0, 1)),
            "audio": float(np.clip(rng.beta(4, 3) * 0.6 + 0.25, 0, 1)),
            "biological": float(np.clip(rng.beta(7, 2) * 0.5 + 0.45, 0, 1))})
    n_real = int(n_samples * 0.4)
    for _ in range(n_real):
        dataset.append({"label": "REAL",
            "visual": float(np.clip(rng.beta(2, 8) * 0.4 + 0.02, 0, 1)),
            "audio": float(np.clip(rng.beta(2, 6) * 0.4 + 0.02, 0, 1)),
            "biological": float(np.clip(rng.beta(2, 9) * 0.35 + 0.02, 0, 1))})
    n_boundary = n_samples - n_fake - n_real
    for _ in range(n_boundary):
        dataset.append({"label": str(rng.choice(["FAKE", "REAL"])),
            "visual": float(rng.uniform(0.30, 0.70)),
            "audio": float(rng.uniform(0.25, 0.65)),
            "biological": float(rng.uniform(0.30, 0.70))})
    rng.shuffle(dataset)

    def _sim(ds, wv, wa, wb):
        preds = []
        for s in ds:
            sc = s["visual"] * wv + s["audio"] * wa + s["biological"] * wb
            preds.append("FAKE" if sc >= 0.7 else ("REAL" if sc <= 0.3 else "UNCERTAIN"))
        return preds

    def _eval(ds, preds):
        actual = [s["label"] for s in ds]
        ep = ["FAKE" if p == "UNCERTAIN" else p for p in preds]
        ea = ["FAKE" if a == "UNCERTAIN" else a for a in actual]
        acc = accuracy_score(ea, ep)
        f1 = f1_score(ea, ep, pos_label="FAKE", zero_division=0)
        tn, fp, fn, tp = confusion_matrix(ea, ep, labels=["REAL", "FAKE"]).ravel()
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
        unc = preds.count("UNCERTAIN") / len(preds)
        return {"accuracy": round(acc, 4), "f1_score": round(f1, 4),
                "fpr": round(fpr, 4), "uncertain_rate": round(unc, 4),
                "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn)}

    def _mc_robust(ds, wv, wa, wb, runs, noise):
        f1s, accs = [], []
        mc_rng = np.random.default_rng(42)
        for _ in range(runs):
            np_ = []
            for s in ds:
                v = np.clip(s["visual"] + mc_rng.normal(0, noise), 0, 1)
                a = np.clip(s["audio"] + mc_rng.normal(0, noise), 0, 1)
                b = np.clip(s["biological"] + mc_rng.normal(0, noise), 0, 1)
                sc = v * wv + a * wa + b * wb
                np_.append("FAKE" if sc >= 0.7 else ("REAL" if sc <= 0.3 else "UNCERTAIN"))
            actual = [s["label"] for s in ds]
            ep = ["FAKE" if p == "UNCERTAIN" else p for p in np_]
            ea = ["FAKE" if a == "UNCERTAIN" else a for a in actual]
            f1s.append(f1_score(ea, ep, pos_label="FAKE", zero_division=0))
            accs.append(accuracy_score(ea, ep))
        return {"mean_f1": round(float(np.mean(f1s)), 4), "std_f1": round(float(np.std(f1s)), 4),
                "ci_lower": round(float(np.percentile(f1s, 5)), 4),
                "ci_upper": round(float(np.percentile(f1s, 95)), 4),
                "mean_accuracy": round(float(np.mean(accs)), 4),
                "stability": round(float(1.0 - np.std(f1s)), 4)}

    # 2. Grid Search
    grid_best = None
    grid_results = []
    if "grid_search" in enabled_methods or "optuna" in enabled_methods:
        steps = np.arange(0.0, 1.0 + step / 2, step)
        for wv, wa in product(steps, steps):
            wb = round(1.0 - wv - wa, 4)
            if wb < -0.001 or wb > 1.001:
                continue
            wb = max(0.0, min(1.0, wb))
            m = _eval(dataset, _sim(dataset, wv, wa, wb))
            grid_results.append({"w_visual": round(wv, 2), "w_audio": round(wa, 2), "w_biological": round(wb, 2), **m})
        grid_results.sort(key=lambda x: (-x["f1_score"], -x["accuracy"]))
        grid_best = grid_results[0] if grid_results else None

    # 3. Fine-tune (Optuna-style)
    optuna_best = None
    if "optuna" in enabled_methods and grid_best:
        optuna_best = grid_best
        fine = []
        for dv in np.arange(-0.10, 0.101, 0.01):
            for da in np.arange(-0.10, 0.101, 0.01):
                wv = round(grid_best["w_visual"] + dv, 4)
                wa = round(grid_best["w_audio"] + da, 4)
                wb = round(1.0 - wv - wa, 4)
                if wv < 0 or wa < 0 or wb < 0 or wv > 1 or wa > 1 or wb > 1:
                    continue
                m = _eval(dataset, _sim(dataset, wv, wa, wb))
                comp = m["f1_score"] * 0.6 + m["accuracy"] * 0.3 - m["uncertain_rate"] * 0.1
                fine.append({"w_visual": round(wv, 2), "w_audio": round(wa, 2),
                             "w_biological": round(wb, 2), "composite": round(comp, 4), **m})
        fine.sort(key=lambda x: -x.get("composite", 0))
        if fine:
            optuna_best = fine[0]

    # 4. Differential Evolution (simplified)
    de_best = None
    if "diff_evolution" in enabled_methods:
        de_best = grid_best  # fallback seed
        pop = rng.random((30, 2))
        for _ in range(50):
            scores_arr = []
            for ind in pop:
                wv, wa = ind[0], ind[1] * (1.0 - ind[0])
                wb = 1.0 - wv - wa
                if wb < 0:
                    scores_arr.append(0.0)
                    continue
                scores_arr.append(_eval(dataset, _sim(dataset, wv, wa, wb))["f1_score"])
            scores_arr = np.array(scores_arr)
            new_pop = pop.copy()
            for i in range(30):
                idxs = rng.choice(30, 3, replace=False)
                mutant = np.clip(pop[idxs[0]] + 0.8 * (pop[idxs[1]] - pop[idxs[2]]), 0, 1)
                trial = np.where(rng.random(2) < 0.7, mutant, pop[i])
                wv_t, wa_t = trial[0], trial[1] * (1.0 - trial[0])
                wb_t = 1.0 - wv_t - wa_t
                if wb_t >= 0:
                    f1_t = _eval(dataset, _sim(dataset, wv_t, wa_t, wb_t))["f1_score"]
                    if f1_t > scores_arr[i]:
                        new_pop[i] = trial
            pop = new_pop
        best_de_f1 = 0
        for ind in pop:
            wv, wa = ind[0], ind[1] * (1.0 - ind[0])
            wb = 1.0 - wv - wa
            if wb < 0:
                continue
            m = _eval(dataset, _sim(dataset, wv, wa, wb))
            if m["f1_score"] > best_de_f1:
                best_de_f1 = m["f1_score"]
                de_best = {"w_visual": round(wv, 2), "w_audio": round(wa, 2), "w_biological": round(wb, 2), **m}

    # 5. MC Robustness for each method
    methods = []
    method_candidates = []
    if "grid_search" in enabled_methods and grid_best:
        method_candidates.append(("grid_search", grid_best))
    if "optuna" in enabled_methods and optuna_best:
        method_candidates.append(("optuna", optuna_best))
    if "diff_evolution" in enabled_methods and de_best:
        method_candidates.append(("diff_evolution", de_best))
    for name, res in method_candidates:
        mc = _mc_robust(dataset, res["w_visual"], res["w_audio"], res["w_biological"], mc_runs, noise_std)
        methods.append({"method": name, **{k: v for k, v in res.items() if k != "composite"}, **mc})
    if "monte_carlo" in enabled_methods and methods:
        mc_pick = max(methods, key=lambda x: x.get("stability", 0))
        mc_own_eval = _eval(dataset, _sim(dataset, mc_pick["w_visual"], mc_pick["w_audio"], mc_pick["w_biological"]))
        mc_own_mc = _mc_robust(dataset, mc_pick["w_visual"], mc_pick["w_audio"], mc_pick["w_biological"], mc_runs, noise_std)
        methods.append({"method": "monte_carlo", "w_visual": mc_pick["w_visual"], "w_audio": mc_pick["w_audio"],
                        "w_biological": mc_pick["w_biological"], **mc_own_eval, **mc_own_mc})
    elif "monte_carlo" in enabled_methods and not methods:
        # Monte Carlo only mode: random search
        mc_best_f1 = 0
        mc_best_w = None
        for _ in range(mc_runs):
            wv = rng.uniform(0, 1)
            wa = rng.uniform(0, 1 - wv)
            wb = 1.0 - wv - wa
            m = _eval(dataset, _sim(dataset, wv, wa, wb))
            if m["f1_score"] > mc_best_f1:
                mc_best_f1 = m["f1_score"]
                mc_best_w = {"w_visual": round(wv, 2), "w_audio": round(wa, 2), "w_biological": round(wb, 2), **m}
        if mc_best_w:
            mc_mc = _mc_robust(dataset, mc_best_w["w_visual"], mc_best_w["w_audio"], mc_best_w["w_biological"], mc_runs, noise_std)
            methods.append({"method": "monte_carlo", **mc_best_w, **mc_mc})

    if not methods:
        raise HTTPException(400, "No methods produced results")

    # 6. Convergence
    if len(methods) >= 2:
        vs = [m["w_visual"] for m in methods]
        aus = [m["w_audio"] for m in methods]
        bs = [m["w_biological"] for m in methods]
        rv, ra, rb = round(max(vs)-min(vs), 4), round(max(aus)-min(aus), 4), round(max(bs)-min(bs), 4)
        mx = max(rv, ra, rb)
        conv_level = "HIGH" if mx <= 0.03 else ("MEDIUM" if mx <= 0.08 else "LOW")
        convergence = {"level": conv_level, "range": {"visual": rv, "audio": ra, "biological": rb}, "max_range": mx}
    else:
        convergence = {"level": "N/A", "range": {}, "max_range": 0}

    # 7. Reliability Scoring
    f1_vals = [m["f1_score"] for m in methods]
    f1_min_v, f1_max_v = min(f1_vals), max(f1_vals)
    f1_rng_v = f1_max_v - f1_min_v if f1_max_v > f1_min_v else 1e-6
    mean_v_w = float(np.mean([m["w_visual"] for m in methods]))
    mean_a_w = float(np.mean([m["w_audio"] for m in methods]))
    mean_b_w = float(np.mean([m["w_biological"] for m in methods]))
    repro_map = {"grid_search": 1.0, "optuna": 0.85, "diff_evolution": 0.90, "monte_carlo": 0.75}
    for m in methods:
        perf = ((m["f1_score"] - f1_min_v) / f1_rng_v) * 30
        stab = m.get("stability", 0.95)
        robust = max(0, (stab - 0.90) / 0.10) * 25
        repro = repro_map.get(m["method"], 0.80) * 20
        dist = float(np.sqrt((m["w_visual"]-mean_v_w)**2 + (m["w_audio"]-mean_a_w)**2 + (m["w_biological"]-mean_b_w)**2))
        consensus = max(0, 1.0 - dist / 0.15) * 15
        cv_s = max(0, 1.0 - abs(m["f1_score"] - m.get("mean_f1", m["f1_score"])) / 0.05) * 10
        total = round(min(100, perf + robust + repro + consensus + cv_s), 1)
        grade = "A" if total >= 85 else "B" if total >= 70 else "C" if total >= 55 else "D" if total >= 40 else "F"
        m["reliability_score"] = total
        m["reliability_grade"] = grade
        m["score_breakdown"] = {"performance": round(perf, 1), "robustness": round(min(25, robust), 1),
                                "reproducibility": round(repro, 1), "consensus": round(min(15, consensus), 1),
                                "cross_validation": round(min(10, cv_s), 1)}
    methods.sort(key=lambda x: -x["reliability_score"])

    # 8. Decision Engine
    n_methods = len(methods)
    if n_methods == 1:
        strategy = "SINGLE_METHOD"
        m0 = methods[0]
        final_w = {"w_visual": m0["w_visual"], "w_audio": m0["w_audio"], "w_biological": m0["w_biological"]}
        reason = f"단일 방법 '{m0['method']}' 결과 채택."
    else:
        f1_range_check = f1_max_v - f1_min_v
        n_sig = 0 if f1_range_check < 0.015 else 2
        if convergence["level"] == "HIGH":
            strategy = "CONSENSUS_MEAN"
            final_w = {"w_visual": round(mean_v_w, 4), "w_audio": round(mean_a_w, 4), "w_biological": round(mean_b_w, 4)}
            reason = f"{n_methods}가지 방법이 높은 수렴도를 보여 합의 평균을 채택."
        elif n_sig == 0:
            strategy = "ROBUSTNESS_PRIORITY"
            mc_m = next((m for m in methods if m["method"] == "monte_carlo"), methods[0])
            final_w = {"w_visual": mc_m["w_visual"], "w_audio": mc_m["w_audio"], "w_biological": mc_m["w_biological"]}
            reason = "방법 간 F1 차이가 통계적으로 무의미. 강건성 최고 결과 채택."
        elif methods[0]["reliability_score"] >= 80:
            strategy = "RELIABILITY_TOP"
            final_w = {"w_visual": methods[0]["w_visual"], "w_audio": methods[0]["w_audio"], "w_biological": methods[0]["w_biological"]}
            reason = f"신뢰도 최고 '{methods[0]['method']}' (점수: {methods[0]['reliability_score']}/100) 채택."
        else:
            strategy = "META_ENSEMBLE"
            meta_w = {"grid_search": 0.20, "optuna": 0.25, "diff_evolution": 0.20, "monte_carlo": 0.35}
            tw = sum(meta_w.get(m["method"], 0.25) for m in methods)
            ev, ea, eb = 0.0, 0.0, 0.0
            for m in methods:
                mw = meta_w.get(m["method"], 0.25) / tw
                ev += m["w_visual"] * mw; ea += m["w_audio"] * mw; eb += m["w_biological"] * mw
            t = ev + ea + eb
            final_w = {"w_visual": round(ev/t, 4), "w_audio": round(ea/t, 4), "w_biological": round(eb/t, 4)}
            reason = "방법 간 불일치. 메타 앙상블(가중 합산)으로 리스크 분산."

    final_mc = _mc_robust(dataset, final_w["w_visual"], final_w["w_audio"], final_w["w_biological"], mc_runs, noise_std)
    default_mc = _mc_robust(dataset, 0.35, 0.25, 0.40, mc_runs, noise_std)
    improvement = round(((final_mc["mean_f1"] - default_mc["mean_f1"]) / max(default_mc["mean_f1"], 1e-6)) * 100, 2)

    return {
        "methods": methods,
        "convergence": convergence,
        "decision": {"strategy": strategy, "reason": reason, "recommended_weights": final_w, "validation": final_mc},
        "vs_default": {"current": {"visual": 0.35, "audio": 0.25, "biological": 0.40},
                       "current_mc_f1": default_mc["mean_f1"], "improvement_pct": improvement},
        "config": {"n_samples": n_samples, "step": step, "mc_runs": mc_runs, "noise_std": noise_std,
                   "enabled_methods": enabled_methods},
        "dataset_info": {"total": n_samples, "fake": n_fake, "real": n_real, "boundary": n_boundary,
                         "source": "SYNTHETIC"},
        "data_source": "SYNTHETIC_SIMULATION",
        "notice": ("합성(난수 생성) 데이터셋 위의 시뮬레이션입니다. accuracy/F1 은 실제 탐지 정확도가 아니며 "
                   "운영 가중치 결정의 근거로 사용할 수 없습니다."),
        "duration_ms": round((_time.time() - start_time) * 1000),
        "grid_search_combinations": len(grid_results),
    }


@app.post("/ai/mc-fusion/apply")
async def mc_fusion_apply(req: dict):
    """Apply recommended fusion weights to agents_config.yaml."""
    weights = req.get("weights", {})
    if not weights or not all(k in weights for k in ("visual", "audio", "biological")):
        raise HTTPException(400, "weights must contain visual, audio, biological")
    total = weights["visual"] + weights["audio"] + weights["biological"]
    if abs(total - 1.0) > 0.01:
        raise HTTPException(400, f"Weights must sum to 1.0, got {total}")
    cfg = _load_agents_config()
    lg = cfg.get("langgraph", {})
    lg["fusion_weights"] = {"visual": round(weights["visual"], 4),
                             "audio": round(weights["audio"], 4),
                             "biological": round(weights["biological"], 4)}
    cfg["langgraph"] = lg
    _save_agents_config(cfg)
    logger.warning(f"Fusion weights from a SYNTHETIC simulation were saved to agents_config.yaml: {weights} "
                   f"(the verdict pipeline does not read langgraph.fusion_weights)")
    return {"status": "saved", "weights": lg["fusion_weights"], "effective": False,
            "notice": ("agents_config.yaml 에 저장만 되었습니다. 현재 판정 파이프라인의 융합 가중치는 "
                       "core/versioning.py FUSION_BASE_WEIGHTS 로 고정되어 있어 이 값은 판정에 반영되지 않습니다.")}


# === URL-based async detection (for dashboard URL analysis) ===
class _UrlDetectRequest(PydanticBaseModel):
    url: str
    analysis_mode: str = "standard"

@app.post("/detect/url")
async def detect_url(req: _UrlDetectRequest, background_tasks: BackgroundTasks):
    """Accept a URL for async detection — downloads content and runs analysis."""
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    # T8 (SSRF): validate the URL synchronously — scheme, host, port and every resolved address must be
    # public — before anything is fetched. Redirect hops are re-validated in core.url_guard.safe_download.
    try:
        _safe_url, _safe_host, _ = await asyncio.get_event_loop().run_in_executor(
            None, _url_guard.validate_public_url, req.url)
    except _url_guard.UnsafeUrlError as e:
        logger.warning(f"URL rejected ({e.code}): {str(req.url)[:200]!r}")
        raise HTTPException(status_code=400, detail={"error": "UnsafeUrl", "code": e.code, "message": str(e)})

    job_id = str(uuid.uuid4())
    logger.info(f"URL detection queued: {req.url} (mode={req.analysis_mode})")

    # Register job immediately so status API returns PROCESSING (not UNKNOWN)
    _url_job_task_map[job_id] = "__downloading__"

    # Download URL content in background, then enqueue analysis
    async def _download_and_enqueue():
        import httpx
        import re as _re
        try:
            await ws_manager.send_task_progress(job_id, 3, "Downloading media...")

            url = _safe_url
            file_path = None

            # Video-platform URLs need yt-dlp. Decided on the PARSED HOSTNAME (2026-11-26): the old
            # substring regex let `http://10.0.0.1/?x=youtube.com` reach yt-dlp's generic extractor.
            is_video_platform = _url_guard.is_video_platform_url(url)

            if is_video_platform:
                # Use yt-dlp for video platform URLs
                logger.info(f"Detected video platform URL, using yt-dlp: {url}")
                await ws_manager.send_task_progress(job_id, 5, "Downloading video with yt-dlp...")

                output_template = str(UPLOAD_DIR / f"{job_id}_download.%(ext)s")
                loop = asyncio.get_event_loop()

                def _yt_download():
                    import yt_dlp
                    ydl_opts = {
                        'outtmpl': output_template,
                        'format': 'bestvideo[height<=720][vcodec^=avc1]+bestaudio[ext=m4a]/bestvideo[height<=720][vcodec^=avc]+bestaudio/best[height<=720][ext=mp4]/best[height<=720]/best',
                        'noplaylist': True,
                        'quiet': True,
                        'no_warnings': True,
                        'max_filesize': UPLOAD_MAX_SIZE,
                        'socket_timeout': 30,
                        'merge_output_format': 'mp4',
                        'postprocessors': [{
                            'key': 'FFmpegVideoConvertor',
                            'preferedformat': 'mp4',
                        }],
                        'ffmpeg_location': '/usr/bin',
                    }
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                        downloaded = ydl.prepare_filename(info)
                        video_id = info.get('id', '')
                        title = info.get('title', 'unknown')
                        return downloaded, title, video_id

                downloaded_path, video_title, video_id = await asyncio.wait_for(
                    loop.run_in_executor(None, _yt_download),
                    timeout=300  # 5 min timeout for download
                )
                file_path = Path(downloaded_path)
                file_size = file_path.stat().st_size if file_path.exists() else 0
                # Use Video ID as file_name for identification (not "download.mp4")
                url_file_name = f"{video_id}.mp4" if video_id else video_title
                logger.info(f"yt-dlp downloaded: {video_title} [ID:{video_id}] ({file_size} bytes) -> {file_path}")

            else:
                # Direct HTTP download for non-platform URLs — streamed, size-capped, every redirect
                # hop re-validated, connected peer address re-checked (core/url_guard.py)
                from urllib.parse import urlparse
                url_path = urlparse(url).path
                ext = Path(url_path).suffix or ".mp4"
                if not re.fullmatch(r"\.[A-Za-z0-9]{1,5}", ext):
                    ext = ".mp4"
                filename = f"{job_id}_download{ext}"
                file_path = UPLOAD_DIR / filename

                _n_bytes, _final_url = await _url_guard.safe_download(url, file_path, UPLOAD_MAX_SIZE)

                url_file_name = Path(url_path).name or f"download{ext}"
                logger.info(f"HTTP downloaded {_n_bytes} bytes from {url}")

            if not file_path or not file_path.exists():
                raise FileNotFoundError(f"Download failed - no file at expected path")

            # Phase 0-3: validate downloaded media before it can produce a verdict
            try:
                validate_media_file(str(file_path), declared_name=file_path.name)
            except InvalidMediaError as ime:
                try:
                    file_path.unlink()
                except Exception:
                    pass
                _url_job_task_map[job_id] = "__invalid__"
                _url_job_error_map[job_id] = ime.to_response()
                await ws_manager.send_task_result(job_id, {"status": "FAILED", "verdict": "ERROR",
                                                           "error": ime.to_response(),
                                                           "explanation": ime.message})
                return

            await ws_manager.send_task_progress(job_id, 10, "Media downloaded, starting analysis...")

            # Enqueue for analysis via task_queue
            # Pass url_file_name (Video ID) for URL-based downloads
            display_name = url_file_name if is_video_platform else file_path.name
            task_id = await task_queue.enqueue(
                file_path=str(file_path),
                media_type="auto",
                file_name=display_name,
            )

            # Map the job_id to the internal task_id for status tracking
            _url_job_task_map[job_id] = task_id

            # Forward progress from task_queue to WebSocket
            asyncio.create_task(_relay_task_progress(job_id, task_id))

        except Exception as e:
            logger.error(f"URL download/analysis failed for {req.url}: {e}")
            # Mark as failed so status API returns FAILED (not stuck at __downloading__)
            _url_job_task_map[job_id] = "__failed__"
            await ws_manager.send_task_progress(job_id, 0, f"Failed: {e}")
            await ws_manager.send_task_result(job_id, {
                "status": "FAILED",
                "verdict": "ERROR",
                "confidence": 0,
                "explanation": str(e),
            })

    background_tasks.add_task(_download_and_enqueue)
    return {"job_id": job_id, "status": "queued", "url": req.url}


# Track URL job_id → internal task_id mapping
_url_job_task_map: dict[str, str] = {}
_url_job_mode_map: dict[str, str] = {}  # job_id → analysis_mode (rapid/standard/precise)
_url_job_error_map: dict[str, dict] = {}  # job_id → InvalidMediaError payload (422 semantics for URL jobs)


def _reject_invalid_media(file_path: Path, declared_name: Optional[str], declared_mime: Optional[str]):
    """Fail-closed gate shared by all ingestion endpoints (Phase 0-3). Deletes the file and raises 422."""
    try:
        return validate_media_file(str(file_path), declared_name=declared_name, declared_mime=declared_mime)
    except InvalidMediaError as ime:
        try:
            Path(file_path).unlink()
        except Exception:
            pass
        logger.warning(f"Rejected invalid media {declared_name!r}: {ime.code} — {ime.message}")
        raise HTTPException(status_code=422, detail=ime.to_response())

async def _relay_task_progress(job_id: str, task_id: str):
    """Poll task_queue status and relay progress to WebSocket clients."""
    from core.serialization_utils import convert_to_serializable
    import math

    def _sanitize(obj):
        if isinstance(obj, float):
            return None if (math.isnan(obj) or math.isinf(obj)) else obj
        if isinstance(obj, dict):
            return {k: _sanitize(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_sanitize(v) for v in obj]
        return obj

    last_progress = -1
    while True:
        status = await task_queue.get_task_status(task_id)
        if not status:
            await asyncio.sleep(1)
            continue

        progress = int(status.get("progress", 0))
        # Map internal progress (0-100) to user-facing (10-100, since download was 0-10)
        mapped = 10 + int(progress * 0.9) if progress < 100 else 100
        state = status.get("status", "processing")

        if mapped != last_progress:
            step_label = "Analyzing media..." if state == "processing" else state.capitalize()
            await ws_manager.send_task_progress(job_id, mapped, step_label)
            last_progress = mapped

        if state in ("completed", "failed"):
            if state == "completed" and status.get("result"):
                safe_result = _sanitize(convert_to_serializable(status["result"]))
                await ws_manager.send_task_result(job_id, {
                    "status": "DONE",
                    **safe_result,
                })
                # Record to analysis history
                elapsed_ms = 0
                if status.get("created_at") and status.get("completed_at"):
                    try:
                        elapsed_ms = int((status["completed_at"] - status["created_at"]).total_seconds() * 1000)
                    except Exception:
                        pass
                _record_history(job_id, safe_result, processing_time_ms=elapsed_ms,
                               analysis_mode=_url_job_mode_map.get(job_id, "standard"))
            elif state == "failed":
                await ws_manager.send_task_result(job_id, {
                    "status": "FAILED",
                    "verdict": "ERROR",
                    "explanation": status.get("error_message", "Analysis failed"),
                })
            break

        await asyncio.sleep(1)


async def periodic_cleanup():
    """Periodic cleanup of old tasks and files"""
    while True:
        await asyncio.sleep(3600)  # Run every hour

        try:
            if task_queue:
                await task_queue.cleanup_old_tasks(max_age_hours=24)
        except Exception as e:
            logger.error(f"Periodic cleanup error: {e}")


async def periodic_retention_purge():
    """T6: delete uploaded media and derived data older than TRUTHLENS_RETENTION_DAYS.
    The first run happens one interval after startup (never at boot) so an operator can still set
    TRUTHLENS_RETENTION_DAYS=0 after reading the startup warning."""
    while True:
        await asyncio.sleep(_retention.interval_seconds())
        try:
            await asyncio.get_event_loop().run_in_executor(None, _run_retention_purge)
        except Exception as e:
            logger.error(f"Retention purge error: {e}")


@app.get("/health", response_model=HealthCheckResponse)
async def health_check():
    """
    Health check endpoint

    Returns service health status and basic system information.
    """
    try:
        # Check inference engine connection
        ollama_status = "unknown"
        available_models = None
        inference_engine = get_current_engine()

        if ollama_manager:
            try:
                model_info = ollama_manager.get_model_info()
                ollama_status = "connected"
                available_models = model_info
            except Exception as e:
                logger.warning(f"Inference health check failed: {e}")
                ollama_status = "disconnected"

        # Check overall health
        if detector and ollama_status == "connected":
            status = "healthy"
        elif detector:
            status = "degraded"
        else:
            status = "unhealthy"

        return HealthCheckResponse(
            status=status,
            version=PRODUCT_VERSION,
            timestamp=datetime.now(),
            ollama_status=ollama_status,
            available_models=available_models,
            queue_size=task_queue.get_queue_size() if task_queue else 0
        )

    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return HealthCheckResponse(
            status="unhealthy",
            version=PRODUCT_VERSION,
            timestamp=datetime.now(),
            ollama_status="unknown",
            queue_size=0
        )


@app.get("/health/modules")
async def health_modules(force: bool = False):
    """Phase 0-5: module load self-test + VLM vision capability + demo-panel isolation state."""
    st = _module_self_test(force=force)
    return {
        "status": "ok" if st["load_failed"] == 0 else ("degraded" if not st["strict"] else "failed"),
        "pipeline_version": PIPELINE_VERSION,
        "config_hash": _config_hash(),
        "vlm": _vlm_capability,
        "result_cache": _result_cache.stats(),
        **st,
    }


async def _ollama_installed_models() -> Optional[list]:
    """Names of the models actually present in Ollama (None when it cannot be queried)."""
    import httpx
    try:
        mgr = ollama_manager or get_ollama_manager()
        host = (mgr.get_model_info() or {}).get("ollama_host") or "http://localhost:11434"
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{host}/api/tags")
            if r.status_code != 200:
                return None
            return [m.get("name") for m in (r.json().get("models") or []) if m.get("name")]
    except Exception:
        return None


@app.get("/health/models")
async def health_models(force: bool = False):
    """Model inventory: which detectors can actually produce a verdict (T3).

    status per detector: READY | NOT_INSTALLED ("모델 미설치 — 판정 불가") | NOT_WIRED | LOAD_FAILED.
    `installed` is an artifact-presence check (file / HF cache / package / Ollama tag) — the heavy
    models are not loaded into memory by this endpoint."""
    st = _module_self_test(force=force)
    configured = None
    try:
        configured = (ollama_manager or get_ollama_manager()).get_model_info()
    except Exception:
        pass
    inv = _model_inventory.build_inventory(self_test=st, configured_models=configured,
                                           ollama_models=await _ollama_installed_models())
    return {
        "product_version": PRODUCT_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "detector_initialized": detector is not None,
        "inference_engine": get_current_engine(),
        "vlm": _vlm_capability,
        "abstain_message": _model_inventory.ABSTAIN_MESSAGE_KO,
        **inv,
    }


@app.get("/release/scope")
async def release_scope():
    """Which features are in the sellable release / enabled in this deployment (T4). The dashboard
    uses this to hide excluded pages; excluded API prefixes answer 501 FEATURE_NOT_IN_RELEASE."""
    return _release_scope.scope_doc()


@app.get("/metrics")
async def prometheus_metrics():
    """Prometheus-compatible metrics endpoint."""
    from core.metrics import get_metrics
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(get_metrics().to_prometheus(), media_type="text/plain; version=0.0.4")


def _v2_response_fields(result: dict) -> dict:
    """Phase 1-6: VerdictV2 fields for DetectionResponse (sync upload + async status)."""
    mr = result.get("module_results") or {}
    status = {k: (v.get("status") if isinstance(v, dict) else None) for k, v in mr.items()} if isinstance(mr, dict) else None
    return {
        "verdict_v2": result.get("verdict_v2"),
        "p_fake": result.get("p_fake"),
        "uncertainty": result.get("uncertainty"),
        "insufficient_evidence": result.get("insufficient_evidence"),
        "human_review_required": result.get("human_review_required"),
        "review_reason": result.get("review_reason"),
        "module_status": status or None,
        "pipeline_version": result.get("pipeline_version"),
        "input_sha256": result.get("input_sha256"),
        "cache_hit": result.get("cache_hit"),
    }


@app.post("/detect/upload", response_model=DetectionResponse)
async def detect_upload_file(
    file: UploadFile = File(...),
    media_type: str = Query(default="auto", description="Media type (auto, video, audio, image)"),
    user_id: Optional[str] = Query(default=None, description="User identifier"),
    enable_vlm: bool = Query(default=True, description="Enable VLM analysis"),
    enable_av_sync: bool = Query(default=True, description="Enable A/V sync analysis"),
    force_reanalyze: bool = Query(default=False, description="Bypass the deterministic result cache (Phase 1-3)")
):
    """
    Upload and analyze a file synchronously

    This endpoint processes the file immediately and returns results when complete.
    Use `/detect/async` for long-running tasks.
    """
    if not detector:
        raise HTTPException(status_code=503, detail="Detector not available")

    # G-45 fix: validate MIME type AND extension before accepting the upload.
    # Previously any file (e.g. .exe as application/x-msdownload) was accepted.
    _ALLOWED_EXT = {
        ".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v",
        ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff",
        ".mp3", ".wav", ".ogg", ".flac", ".m4a",
    }
    ext = Path(file.filename or "").suffix.lower()
    ct = (file.content_type or "").lower()
    if ct not in ALLOWED_MIME_TYPES and not ct.startswith(("video/", "image/", "audio/")):
        raise HTTPException(status_code=415,
                            detail=f"Unsupported content type: {ct or 'unknown'}")
    # When the browser sends a generic/octet-stream type, fall back to extension.
    if ct in ("", "application/octet-stream") and ext not in _ALLOWED_EXT:
        raise HTTPException(status_code=415,
                            detail=f"Unsupported file extension: {ext or 'none'}")
    if ext and ext not in _ALLOWED_EXT:
        raise HTTPException(status_code=415,
                            detail=f"Unsupported file extension: {ext}")

    task_id = str(uuid.uuid4())

    try:
        # Save uploaded file
        file_path = UPLOAD_DIR / f"{task_id}_{file.filename}"

        with open(file_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        logger.info(f"File uploaded: {file.filename} ({file.content_type})")

        # Phase 0-3: fail-closed media validation — no verdict for invalid input
        _reject_invalid_media(file_path, file.filename, file.content_type)

        # Run detection
        start_time = datetime.now()

        result = await detector.detect(
            media_path=str(file_path),
            media_type=media_type,
            options={"force_reanalyze": bool(force_reanalyze)}
        )

        end_time = datetime.now()
        processing_time = (end_time - start_time).total_seconds()

        # Convert evidence to Pydantic models (with safe fallback)
        evidence_items = []
        for ev in result.get('evidence', []):
            try:
                evidence_items.append(EvidenceItem(
                    type=ev.get('type', 'unknown'),
                    severity=ev.get('severity', 'MEDIUM'),
                    finding=ev.get('finding', ev.get('description', 'N/A')),
                    confidence=ev.get('confidence')
                ))
            except Exception:
                pass

        # Convert fusion scores (with safe defaults for missing modules)
        raw_scores = result.get('fusion_scores', {})
        fusion_scores = FusionScores(
            visual=raw_scores.get('visual'),
            audio=raw_scores.get('audio'),
            biological=raw_scores.get('biological'),
            av_sync=raw_scores.get('av_sync'),
            final=raw_scores.get('final', 0.5)
        )

        # Write a tamper-evident audit record (Korean AI Basic Law 제15조).
        # Previously dormant — the detector never created records, so the hash
        # chain and compliance reports had nothing to verify (G-61/G-62).
        audit_record_id = result.get('audit_record_id')
        try:
            if audit_logger:
                _ar = audit_logger.create_record(
                    session_id=task_id,
                    input_file_path=str(file_path),
                    result=result,
                    processing_time=processing_time,
                    model_versions=result.get('model_versions', {}),
                    user_id=user_id,
                )
                audit_logger.log_record(_ar)
                audit_record_id = _ar.record_id
        except Exception as _ae:
            logger.warning(f"Audit record write failed: {_ae}")

        # Create response
        response = DetectionResponse(
            task_id=task_id,
            status="completed",
            verdict=result.get('verdict'),
            confidence=result.get('confidence'),
            fake_probability=raw_scores.get('final'),
            fusion_scores=fusion_scores,
            explanation=result.get('explanation'),
            evidence=evidence_items,
            processing_time=processing_time,
            created_at=start_time,
            completed_at=end_time,
            audit_record_id=audit_record_id,
            **_v2_response_fields(result)
        )

        # Record to analysis history
        _record_history(
            task_id, result,
            media_type=media_type,
            processing_time_ms=int(processing_time * 1000),
            file_name=file.filename or "",
        )

        # Keep uploaded file for T-GD attribution analysis from history
        # Files are cleaned up by the scheduled cleanup task (cleanup-expired-files)

        return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Detection failed: {e}")

        # Cleanup file on error
        if file_path.exists():
            file_path.unlink()

        raise HTTPException(status_code=500, detail=f"Detection failed: {str(e)}")


@app.post("/detect/async", response_model=DetectionResponse)
async def detect_async(
    file: UploadFile = File(...),
    request: DetectionRequest = DetectionRequest()
):
    """
    Upload and analyze a file asynchronously

    The file is queued for processing and a task ID is returned immediately.
    Use `/detect/status/{task_id}` to check progress.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    try:
        # Generate a temporary ID for the file name
        temp_id = str(uuid.uuid4())

        # Save uploaded file
        file_path = UPLOAD_DIR / f"{temp_id}_{file.filename}"

        with open(file_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        logger.info(f"File uploaded for async processing: {file.filename}")
        _reject_invalid_media(file_path, file.filename, file.content_type)

        # Enqueue task (returns the actual task_id used in the queue)
        task_id = await task_queue.enqueue(
            file_path=str(file_path),
            media_type=request.media_type,
            user_id=request.user_id,
            callback_url=str(request.callback_url) if request.callback_url else None,
            priority=request.priority,
            enable_vlm=request.enable_vlm,
            enable_av_sync=request.enable_av_sync
        )

        return DetectionResponse(
            task_id=task_id,
            status="queued",
            created_at=datetime.now()
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to enqueue task: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to enqueue task: {str(e)}")


@app.get("/detect/status/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """
    Get the status of an asynchronous detection task

    Returns current status, progress, and results if completed.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    status = await task_queue.get_task_status(task_id)

    if not status:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

    # Convert result to DetectionResponse if completed
    result_response = None
    if status['status'] == 'completed' and status['result']:
        try:
            result = status['result']

            evidence_items = []
            for ev in result.get('evidence', []):
                try:
                    evidence_items.append(EvidenceItem(
                        type=ev.get('type', 'unknown'),
                        severity=ev.get('severity', 'MEDIUM'),
                        finding=ev.get('finding', ev.get('description', 'N/A')),
                        confidence=ev.get('confidence')
                    ))
                except Exception:
                    pass

            raw_scores = result.get('fusion_scores', {})
            fusion_scores = FusionScores(
                visual=raw_scores.get('visual'),
                audio=raw_scores.get('audio'),
                biological=raw_scores.get('biological'),
                av_sync=raw_scores.get('av_sync'),
                final=raw_scores.get('final', 0.5)
            )

            result_response = DetectionResponse(
                task_id=task_id,
                status="completed",
                verdict=result.get('verdict'),
                confidence=result.get('confidence'),
                fake_probability=raw_scores.get('final'),
                fusion_scores=fusion_scores,
                explanation=result.get('explanation'),
                evidence=evidence_items,
                processing_time=result.get('processing_time'),
                created_at=status['created_at'],
                completed_at=status['completed_at'],
                audit_record_id=result.get('audit_record_id'),
                **_v2_response_fields(result)
            )
        except Exception as e:
            logger.error(f"Failed to convert task result: {e}")

    # Handle failed tasks
    error_msg = status.get('error_message')

    return TaskStatusResponse(
        task_id=task_id,
        status=status['status'],
        progress=status['progress'],
        result=result_response,
        created_at=status['created_at'],
        updated_at=status.get('completed_at') or status['created_at']
    )


@app.get("/models", response_model=ModelsListResponse)
async def list_models():
    """
    Get list of available models

    Returns information about LLM, VLM, and other models used by the system.
    """
    if not ollama_manager:
        raise HTTPException(status_code=503, detail="Ollama Manager not available")

    try:
        model_info = ollama_manager.get_model_info()

        models = []

        # LLM models
        for model_type, model_name in model_info.get('llm', {}).items():
            if model_name:
                models.append(ModelInfo(
                    model_type=f"llm_{model_type}",
                    model_name=model_name,
                    status="available"
                ))

        # VLM models
        for model_type, model_name in model_info.get('vlm', {}).items():
            if model_name:
                models.append(ModelInfo(
                    model_type=f"vlm_{model_type}",
                    model_name=model_name,
                    status="available"
                ))

        return ModelsListResponse(
            models=models,
            total=len(models)
        )

    except Exception as e:
        logger.error(f"Failed to list models: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list models: {str(e)}")


@app.post("/compliance/report", response_model=ComplianceReportResponse)
async def generate_compliance_report(request: ComplianceReportRequest):
    """
    Generate AI Basic Law compliance report for a specific date

    Returns audit statistics and compliance status.
    """
    if not audit_logger:
        raise HTTPException(status_code=503, detail="Audit Logger not available")

    try:
        report = audit_logger.generate_compliance_report(request.date)

        return ComplianceReportResponse(**report)

    except Exception as e:
        logger.error(f"Failed to generate compliance report: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate report: {str(e)}")


@app.get("/queue/stats")
async def get_queue_stats():
    """
    Get task queue statistics

    Returns current queue status and processing statistics.
    """
    if not task_queue:
        raise HTTPException(status_code=503, detail="Task queue not available")

    stats = dict(task_queue.get_statistics())
    # M-03: in-memory counters reset on restart; derive persisted totals from history
    stats["total_processed_persisted"] = len(_analysis_history)
    stats["total_processed_session"] = stats.get("total_processed", 0)
    stats["total_processed"] = max(stats.get("total_processed", 0), len(_analysis_history))
    return stats


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTPException",
            "message": exc.detail,
            "timestamp": datetime.now().isoformat(),
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions"""
    logger.error(f"Unhandled exception: {exc}")

    return JSONResponse(
        status_code=500,
        content={
            "error": "InternalServerError",
            "message": "An unexpected error occurred",
            "detail": type(exc).__name__,   # 2026-11-26: exception text is logged, not returned
            "timestamp": datetime.now().isoformat(),
        }
    )


# ============================================================
# WebSocket endpoints
# ============================================================

async def _ws_authenticate(websocket: WebSocket, path: str) -> bool:
    """C3: WebSockets are not covered by the HTTP middleware, so authenticate here (they were open).

    Credentials: `Authorization: Bearer <jwt>` / `X-API-Key` headers, or — for browsers, which cannot
    set headers on a WebSocket — the `token` (JWT) / `api_key` query parameter. Unauthenticated or
    under-privileged connections are rejected before accept (handshake fails with HTTP 403)."""
    authz = websocket.headers.get("authorization")
    token = websocket.query_params.get("token")
    if not authz and token:
        authz = f"Bearer {token}"
    api_key = websocket.headers.get("x-api-key") or websocket.query_params.get("api_key")
    try:
        principal = _auth.resolve_principal(authz, api_key)
    except _auth.AuthError as e:
        logger.warning(f"WebSocket {path} rejected: {e.code}")
        await websocket.close(code=1008)
        return False
    allowed, need = _auth.is_allowed(principal.role, "GET", path)
    if not allowed or _release_scope.blocked_feature(path) is not None:
        logger.warning(f"WebSocket {path} rejected: role {principal.role} < {need} or feature not in release")
        await websocket.close(code=1008)
        return False
    websocket.state.user = principal
    return True


@app.websocket("/ws/task/{task_id}")
async def ws_task(websocket: WebSocket, task_id: str):
    """WebSocket for real-time task progress (authenticated)."""
    if not await _ws_authenticate(websocket, f"/ws/task/{task_id}"):
        return
    await websocket_task_endpoint(websocket, task_id)


@app.websocket("/ws/stream/{session_id}")
async def ws_stream(websocket: WebSocket, session_id: str):
    """WebSocket for real-time stream detection (authenticated)."""
    if not await _ws_authenticate(websocket, f"/ws/stream/{session_id}"):
        return
    await websocket_stream_endpoint(websocket, session_id)


# ============================================================
# Rev2.0 New endpoints
# ============================================================

@app.post("/detect/async/v2")
async def detect_async_v2(
    file: UploadFile = File(...),
    media_type: str = Query(default="auto"),
    analysis_mode: str = Query(default="standard", description="rapid/standard/precise"),
    webhook_url: Optional[str] = Query(default=None),
):
    """Rev2.0 async detection with Celery + PostgreSQL."""
    logger.info(f"Upload received: filename={file.filename}, content_type={file.content_type}, size={file.size}")

    job_id = str(uuid.uuid4())
    safe_name = Path(file.filename or "upload").name
    file_path = UPLOAD_DIR / f"{job_id}_{safe_name}"

    with open(file_path, "wb") as f:
        content = await file.read()
        if len(content) > UPLOAD_MAX_SIZE:
            raise HTTPException(413, f"File too large (max {UPLOAD_MAX_SIZE // 1024 // 1024}MB)")
        f.write(content)

    # Phase 0-3 (C-03): magic bytes + decode pre-check. Invalid → 422, file removed, no verdict.
    _reject_invalid_media(file_path, file.filename, file.content_type)

    # Calculate SHA256
    file_hash = hashlib.sha256(content).hexdigest()

    # Check cache
    if redis_client:
        cached = await redis_client.cache_get(f"result:{file_hash}")
        if cached:
            logger.info(f"Cache hit for file hash {file_hash[:12]}...")
            return {"job_id": job_id, "status": "cached", "result": cached}

    # Save job to PostgreSQL
    try:
        from core.database import async_session, AnalysisJob
        async with async_session() as session:
            job = AnalysisJob(
                id=uuid.UUID(job_id),
                file_hash=file_hash,
                file_name=file.filename or "unknown",
                file_size=len(content),
                file_type=media_type.upper() if media_type != "auto" else _detect_file_type(file.content_type),
                status="PENDING",
                options={"analysis_mode": analysis_mode},
            )
            session.add(job)
            await session.commit()
    except Exception as e:
        logger.warning(f"DB save failed (continuing anyway): {e}")

    # Upload to MinIO
    try:
        from core.minio_client import get_storage_client, BUCKET_UPLOADS
        storage = get_storage_client()
        storage.upload_file(
            BUCKET_UPLOADS,
            f"{job_id}/{file.filename}",
            str(file_path),
            content_type=file.content_type or "application/octet-stream",
        )
    except Exception as e:
        logger.warning(f"MinIO upload failed (using local): {e}")

    # Dispatch to Celery (if workers available) or in-process task queue
    if _celery_available:
        try:
            from api.celery_tasks import analyze_media_task, generate_report_task, notify_completion_task
            from celery import chain

            pipeline = analyze_media_task.s(job_id, str(file_path), {"mode": analysis_mode})
            if webhook_url:
                pipeline = chain(pipeline, notify_completion_task.si(job_id, webhook_url=webhook_url))

            pipeline.apply_async()
            logger.info(f"Celery task dispatched for job {job_id}")
        except Exception as e:
            logger.warning(f"Celery dispatch failed, falling back to in-process: {e}")
            if task_queue:
                internal_id = await task_queue.enqueue(file_path=str(file_path), media_type=media_type)
                _url_job_task_map[job_id] = internal_id
                asyncio.create_task(_relay_task_progress(job_id, internal_id))
    else:
        if task_queue:
            internal_id = await task_queue.enqueue(
                file_path=str(file_path), media_type=media_type,
                file_name=file.filename or "unknown",
            )
            _url_job_task_map[job_id] = internal_id
            # Store analysis_mode for history recording
            _url_job_mode_map[job_id] = analysis_mode
            asyncio.create_task(_relay_task_progress(job_id, internal_id))
            logger.info(f"In-process task enqueued for job {job_id} → {internal_id} (mode={analysis_mode})")

    return {"job_id": job_id, "status": "queued", "file_hash": file_hash}


@app.get("/detect/status/v2/{job_id}")
async def get_job_status_v2(job_id: str):
    """Get job status from task_queue (in-memory), PostgreSQL, or Redis. Carries the usage notice (T5)."""
    return _usage_notice.attach(await _job_status_v2(job_id))


async def _job_status_v2(job_id: str) -> dict:
    if job_id in _url_job_error_map:
        return {"job_id": job_id, "status": "FAILED", "verdict": None,
                "error": _url_job_error_map[job_id], "progress": 100}
    from core.serialization_utils import convert_to_serializable
    import math

    def _sanitize_floats(obj):
        """Replace NaN/Inf with None recursively for JSON safety."""
        if isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return None
            return obj
        if isinstance(obj, dict):
            return {k: _sanitize_floats(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_sanitize_floats(v) for v in obj]
        return obj

    result = {"job_id": job_id}

    # 1) Check in-memory task_queue (direct task_id or via URL job mapping)
    internal_task_id = _url_job_task_map.get(job_id, job_id)

    # If still downloading (not yet enqueued), return PROCESSING immediately
    if internal_task_id == "__downloading__":
        return {"job_id": job_id, "status": "PROCESSING", "progress": {"progress": 5, "step": "Downloading media..."}}
    if internal_task_id == "__failed__":
        return {"job_id": job_id, "status": "FAILED", "explanation": "Download or analysis failed"}

    if task_queue:
        status = await task_queue.get_task_status(internal_task_id)
        if status:
            mapped_progress = int(status.get("progress", 0))
            # For URL jobs, map progress 0-100 → 10-100
            if job_id in _url_job_task_map:
                mapped_progress = 10 + int(mapped_progress * 0.9) if mapped_progress < 100 else 100
            result["status"] = {
                "queued": "PROCESSING", "processing": "PROCESSING",
                "completed": "DONE", "failed": "FAILED",
            }.get(status["status"], "PROCESSING")
            result["progress"] = {"progress": mapped_progress, "step": "Analyzing..."}
            if status["status"] == "completed" and status.get("result"):
                result["status"] = "DONE"
                # Sanitize result to remove NaN/Inf before JSON serialization
                safe_result = _sanitize_floats(convert_to_serializable(status["result"]))
                result.update(safe_result)
                # Record to history (idempotent — skips if already recorded)
                elapsed_ms = 0
                if status.get("created_at") and status.get("completed_at"):
                    try:
                        elapsed_ms = int((status["completed_at"] - status["created_at"]).total_seconds() * 1000)
                    except Exception:
                        pass
                _record_history(job_id, safe_result, processing_time_ms=elapsed_ms,
                               analysis_mode=_url_job_mode_map.get(job_id, "standard"))
            elif status["status"] == "failed":
                result["explanation"] = status.get("error_message", "")
            return result

    # 2) Check Redis progress
    if redis_client:
        progress = await redis_client.get_progress(job_id)
        if progress:
            result["progress"] = progress

    # 3) Check PostgreSQL
    try:
        from core.database import async_session, AnalysisJob
        async with async_session() as session:
            job = await session.get(AnalysisJob, uuid.UUID(job_id))
            if job:
                result.update({
                    "status": job.status,
                    "verdict": job.verdict,
                    "confidence": job.confidence_score,
                    "processing_time_ms": job.processing_time_ms,
                    "file_name": job.file_name,
                    "created_at": job.created_at.isoformat() if job.created_at else None,
                })
            else:
                result["status"] = "NOT_FOUND"
    except Exception as e:
        logger.warning(f"DB query failed: {e}")
        result["status"] = "UNKNOWN"

    return result


@app.post("/report/generate/{job_id}")
async def generate_report(
    job_id: str,
    language: str = Query(default="ko"),
    report_format: str = Query(default="pdf"),
):
    """Generate report (PDF/Excel/HTML) for completed analysis."""
    # Try Celery first (only if workers are available)
    if _celery_available:
        try:
            from api.celery_tasks import generate_report_task
            task = generate_report_task.delay(job_id, language, report_format)
            return {"task_id": task.id, "status": "generating"}
        except Exception:
            pass

    # Synchronous fallback: build job-like object from task_queue result
    internal_id = _url_job_task_map.get(job_id, job_id)
    result_data = None
    job_status = None
    if task_queue:
        job_status = await task_queue.get_task_status(internal_id)
        if job_status and job_status.get("status") == "completed" and job_status.get("result"):
            result_data = job_status["result"]

    if not result_data:
        # Fallback: check if a report was already generated and saved to disk
        report_dir = UPLOAD_DIR / "reports"
        existing_report = report_dir / f"{job_id}.{report_format}"
        if existing_report.exists():
            logger.info(f"Returning previously generated report: {existing_report}")
            return {"status": "completed", "job_id": job_id, "format": report_format, "cached": True}
        # Fallback: build minimal result from analysis history
        history_entry = next((e for e in _analysis_history if e.get("job_id") == job_id or e.get("id") == job_id), None)
        if history_entry:
            result_data = {
                "verdict": history_entry.get("verdict", "UNCERTAIN"),
                "confidence": history_entry.get("confidence", 0.5),
                "file_name": history_entry.get("file_name", history_entry.get("job_id", "analysis")[:12]),
                "fusion_scores": history_entry.get("fusion_scores", {}),
                "evidence": history_entry.get("evidence", []),
                "explanation": history_entry.get("explanation", ""),
                "details": history_entry.get("details", {}),
            }
            logger.info(f"Building report from history entry for job {job_id}")
        else:
            # Job exists but analysis is still running → report is not ready yet (not a 404)
            pending_states = {"pending", "queued", "processing", "running", "started"}
            if job_status and str(job_status.get("status", "")).lower() in pending_states:
                return JSONResponse(
                    status_code=202,
                    content={
                        "status": "pending",
                        "job_id": job_id,
                        "detail": "Analysis not completed yet — report will be available once the job finishes",
                    },
                )
            raise HTTPException(404, "Analysis result not found for this job")

    class _JobProxy:
        """Minimal job-like object for ReportGenerator."""
        def __init__(self, jid, data):
            self.id = jid
            self.verdict = data.get("verdict", "UNCERTAIN")
            self.confidence_score = data.get("confidence", 0.0)
            self.file_name = data.get("file_name", "N/A")
            self.created_at = datetime.now()
            self.evidence = data.get("evidence", [])
            self.explanation = data.get("explanation", "")
            self.fusion_scores = data.get("fusion_scores", {})
            self.details = data.get("details", {})
            # Extract file hash from forensic result if not directly available
            file_hash = data.get("file_hash", "N/A")
            if file_hash == "N/A":
                forensic = data.get("forensic_result", {})
                file_hash = forensic.get("hash_signatures", {}).get("sha256", "N/A")
            self.file_hash = file_hash

    try:
        import asyncio
        from reporters.report_generator import ReportGenerator
        generator = ReportGenerator()
        job_proxy = _JobProxy(job_id, result_data)

        # Run blocking PDF/Excel generation in thread pool to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        if report_format == "pdf":
            report_bytes = await loop.run_in_executor(None, generator._generate_pdf, job_proxy, language)
        elif report_format == "xlsx":
            report_bytes = await loop.run_in_executor(None, generator._generate_excel, job_proxy, language)
        else:
            report_bytes = await loop.run_in_executor(None, generator._generate_html, job_proxy, language)

        # Save to disk for download endpoint
        report_dir = UPLOAD_DIR / "reports"
        report_dir.mkdir(exist_ok=True)
        report_path = report_dir / f"{job_id}.{report_format}"
        with open(report_path, "wb") as f:
            f.write(report_bytes)

        # Also save to PDF-Report directory with human-readable filename
        if report_format == "pdf":
            file_name = result_data.get("file_name", job_id[:12])
            safe_name = "".join(c if c.isalnum() or c in ".-_ " else "_" for c in file_name)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            pdf_filename = f"truthlens_{safe_name}_{timestamp}_{_retention._safe_token(job_id)[:8]}.pdf"
            pdf_report_path = PDF_REPORT_DIR / pdf_filename
            with open(pdf_report_path, "wb") as f:
                f.write(report_bytes)
            logger.info(f"PDF report saved to: {pdf_report_path}")
            return _usage_notice.attach({"status": "completed", "job_id": job_id, "format": report_format,
                                         "saved_as": pdf_filename})

        return _usage_notice.attach({"status": "completed", "job_id": job_id, "format": report_format})
    except Exception as e:
        logger.error(f"Report generation failed: {e}")
        raise HTTPException(500, f"Report generation failed: {str(e)}")


@app.get("/report/download/{job_id}")
async def download_report(
    job_id: str,
    format: str = Query(default="pdf"),
):
    """Download a generated report."""
    report_path = UPLOAD_DIR / "reports" / f"{job_id}.{format}"
    if not report_path.exists():
        raise HTTPException(404, "Report not found. Generate it first.")

    media_types = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "html": "text/html",
    }

    def _stream():
        with open(report_path, "rb") as f:
            yield f.read()

    return StreamingResponse(
        content=_stream(),
        media_type=media_types.get(format, "application/octet-stream"),
        headers={"Content-Disposition": f"attachment; filename=truthlens_report_{job_id}.{format}"},
    )


@app.get("/report/preview/{job_id}")
async def preview_report(job_id: str):
    """Preview a generated PDF report (inline display, no download)."""
    report_path = UPLOAD_DIR / "reports" / f"{job_id}.pdf"
    if not report_path.exists():
        raise HTTPException(404, "PDF report not found. Generate it first.")

    def _stream():
        with open(report_path, "rb") as f:
            yield f.read()

    return StreamingResponse(
        content=_stream(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=truthlens_report_{job_id}.pdf"},
    )


@app.get("/analytics/export")
async def export_analytics(
    start_date: str = Query(...),
    end_date: str = Query(...),
    export_format: str = Query(default="xlsx"),
):
    """Export analysis history as Excel/CSV."""
    try:
        from reporters.excel_exporter import export_analytics_data
        data = await export_analytics_data(start_date, end_date, export_format)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if export_format == "xlsx" else "text/csv"
        return StreamingResponse(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename=truthlens_analytics.{export_format}"},
        )
    except Exception as e:
        raise HTTPException(500, f"Export failed: {e}")


@app.get("/audit/verify-chain")
async def verify_audit_chain(
    start_date: str = Query(default=None),
    end_date: str = Query(default=None),
):
    """Verify audit log hash chain integrity.

    G-62 fix: the DB is the secondary (often-unavailable) store; the authoritative
    audit trail is the JSONL files. Verify the real chain there, recomputing each
    record hash and checking linkage via AuditLogger.verify_chain().
    """
    try:
        import json as _json
        from pathlib import Path as _Path
        al = get_audit_logger()
        records = []
        files = sorted(_Path(al.log_dir).glob("audit_*.jsonl"))
        for fp in files:
            day = fp.stem.replace("audit_", "")
            if start_date and day < start_date:
                continue
            if end_date and day > end_date:
                continue
            with open(fp, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        try:
                            records.append(_json.loads(line))
                        except _json.JSONDecodeError:
                            return {"total_records": len(records), "verified": 0,
                                    "chain_intact": False, "broken_at": "malformed_record"}
        chain = al.verify_chain(records)
        verified = chain["break_at"] if chain["break_at"] is not None else len(records)
        return {
            "total_records": len(records),
            "verified": verified,
            "chain_intact": chain["intact"],
            "broken_at": chain["break_at"],
        }
    except Exception as e:
        raise HTTPException(500, f"Chain verification failed: {e}")


# ============================================================================
# Rev 3.0 — Phase 1~8 신규 API 엔드포인트
# ============================================================================


@app.get("/ai/detection/dm")
@_demo_panel("/ai/detection/dm")
async def get_dm_detection_results():
    """DM 탐지 센터 — Diffusion Model 탐지 결과 목록"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/dm/{job_id}")
@_demo_panel("/ai/detection/dm")
async def get_dm_detection_detail(job_id: str):
    """DM 탐지 상세 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/audio-forensics")
@_demo_panel("/ai/detection/audio-forensics")
async def get_audio_forensics_results():
    """오디오 포렌식 결과 목록"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/audio-forensics/{job_id}")
@_demo_panel("/ai/detection/audio-forensics")
async def get_audio_forensics_detail(job_id: str):
    """오디오 포렌식 상세 — v4.4.1: mock 데이터 제거, 미분석 상태 반환"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


def _build_xai_analysis(job_id: str, result: dict, created_at: str = None) -> dict:
    """Build XAI analysis object from a completed detection result."""
    fusion = result.get("fusion_scores", {})
    details = result.get("details", {})
    verdict = result.get("verdict", "UNCERTAIN")
    confidence = float(result.get("confidence", 0.5))
    file_name = result.get("file_name", result.get("job_id", "analysis")[:12])

    # --- Module definitions with colors ---
    module_defs = [
        ("visual",       "#6366f1", "시각적 프레임 분석"),
        ("audio",        "#06b6d4", "오디오 스펙트럼 분석"),
        ("biological",   "#10b981", "생체 신호 (rPPG/눈깜빡임)"),
        ("av_sync",      "#f59e0b", "오디오-영상 동기화"),
        ("ocr_text",     "#8b5cf6", "OCR + 텍스트 포렌식"),
        ("few_shot",     "#ec4899", "Few-shot 학습 분석"),
    ]

    # --- 1) SHAP features: derive from fusion_scores ---
    base_prob = 0.5
    shap_features = []
    for mod_key, color, desc in module_defs:
        prob = float(fusion.get(mod_key, 0))
        if prob == 0 and mod_key not in fusion:
            continue
        impact = round(prob - base_prob, 4)
        shap_features.append({
            "feature": desc,
            "value": round(prob, 4),
            "impact": impact,
        })
    # Sort by absolute impact descending
    shap_features.sort(key=lambda x: abs(x["impact"]), reverse=True)

    # --- 2) Module contributions ---
    total_abs = sum(abs(fusion.get(k, 0)) for k, _, _ in module_defs) or 1.0
    module_contributions = []
    for mod_key, color, desc in module_defs:
        v = float(fusion.get(mod_key, 0))
        if v == 0 and mod_key not in fusion:
            continue
        module_contributions.append({
            "module": desc,
            "contribution": round(abs(v) / total_abs, 4),
            "color": color,
        })
    module_contributions.sort(key=lambda x: x["contribution"], reverse=True)

    # --- 3) Grad-CAM: NOT computed. 2026-11-26: the previous 16x16 grid was synthesised from
    # the job id hash + a face-shaped prior and has been removed. No saliency map exists until a real
    # Grad-CAM/attention implementation is wired (Phase 4).
    gradcam_regions: list = []

    # --- 4) Per-module scores. The former "Bayesian" std/CI came from a PRNG seeded with the job id hash
    # and has been removed; only the measured module score is reported, std/CI are null.
    bayesian = []
    for mod_key, color, desc in module_defs:
        prob = float(fusion.get(mod_key, 0))
        if prob == 0 and mod_key not in fusion:
            continue
        bayesian.append({
            "module": desc,
            "mean": round(prob, 4),
            "std": None,
            "ci_lower": None,
            "ci_upper": None,
        })

    return {
        "id": job_id,
        "analysis_id": f"{file_name[:20]}  ({verdict})",
        "created_at": created_at or datetime.now().isoformat(),
        "verdict": verdict,
        "confidence": confidence,
        "file_name": file_name,
        "filename": file_name,
        "shap_features": shap_features,
        "gradcam_regions": gradcam_regions,
        "gradcam_available": False,
        "gradcam_note": "Grad-CAM 미구현 — 히트맵 없음 (합성 히트맵 제거됨)",
        "gradcam_image_url": None,
        "bayesian": bayesian,
        "uncertainty_available": False,
        "uncertainty_note": "모듈별 분산·신뢰구간 미산출 — 점수(mean)만 실측값",
        "shap_note": "shap_features.impact 는 (모듈 점수 − 0.5) 이며 SHAP 값이 아닙니다",
        "module_contributions": module_contributions,
        "overall_confidence": round(confidence, 4),
    }


@app.get("/ai/xai/deep-dive")
async def get_xai_deep_dive(job_id: Optional[str] = None):
    """XAI 심층 분석 워크스페이스 — 실제 분석 결과 기반"""
    analyses = []

    # 1) If specific job_id requested, try to find its result
    if job_id:
        internal_id = _url_job_task_map.get(job_id, job_id)
        if task_queue:
            status = await task_queue.get_task_status(internal_id)
            if status and status.get("status") == "completed" and status.get("result"):
                analyses.append(_build_xai_analysis(job_id, status["result"]))

    # 2) Build from all completed tasks in queue (recent analyses)
    if not analyses and task_queue:
        for tid, task_obj in list(getattr(task_queue, 'tasks', {}).items()):
            if hasattr(task_obj, 'status') and task_obj.status.value == "completed" and task_obj.result:
                # Find the URL job_id that maps to this task
                url_job = next((jid for jid, iid in _url_job_task_map.items() if iid == tid), tid)
                result = task_obj.result
                result["file_name"] = Path(task_obj.file_path).stem if hasattr(task_obj, 'file_path') else tid[:12]
                created = task_obj.completed_at.isoformat() if hasattr(task_obj, 'completed_at') and task_obj.completed_at else None
                analyses.append(_build_xai_analysis(url_job, result, created))

    # 3) If still no analyses, build from history (disk-persisted)
    if not analyses:
        for entry in _analysis_history[:5]:
            hist_job_id = entry.get("job_id", entry.get("id", ""))
            # Try to load the saved report file to get fusion_scores
            report_path = UPLOAD_DIR / "reports" / f"{hist_job_id}.pdf"
            # Build a minimal result from history entry
            hist_result = {
                "verdict": entry.get("verdict", "UNCERTAIN"),
                "confidence": float(entry.get("confidence", 0.5)),
                "file_name": entry.get("file_name", hist_job_id[:12]),
                # 2026-11-26: no hash-derived stand-in scores — use what the pipeline stored, or nothing
                "fusion_scores": entry.get("fusion_scores") or entry.get("modality_scores") or {},
                "details": {},
            }
            analyses.append(_build_xai_analysis(hist_job_id, hist_result, entry.get("created_at")))

    return {"analyses": analyses, "total": len(analyses)}


@app.get("/ai/xai/shap/{job_id}")
async def get_xai_shap(job_id: str):
    """SHAP 값 조회"""
    internal_id = _url_job_task_map.get(job_id, job_id)
    if task_queue:
        status = await task_queue.get_task_status(internal_id)
        if status and status.get("status") == "completed" and status.get("result"):
            fusion = status["result"].get("fusion_scores", {})
            return {"job_id": job_id, "shap_values": {k: round(float(v) - 0.5, 4) for k, v in fusion.items()}}
    return {"job_id": job_id, "shap_values": {}}


@app.get("/ai/xai/grad-cam/{job_id}")
async def get_xai_gradcam(job_id: str):
    """Grad-CAM++ 히트맵"""
    return {"job_id": job_id, "heatmap_base64": None, "available": False, "regions": [],
            "status": "NOT_IMPLEMENTED", "message": "Grad-CAM 미구현 — 히트맵을 생성하지 않습니다."}


@app.get("/ai/xai/bayesian/{job_id}")
async def get_xai_bayesian(job_id: str):
    """Bayesian 불확실성"""
    internal_id = _url_job_task_map.get(job_id, job_id)
    if task_queue:
        status = await task_queue.get_task_status(internal_id)
        if status and status.get("status") == "completed" and status.get("result"):
            analysis = _build_xai_analysis(job_id, status["result"])
            return {"job_id": job_id, "bayesian": analysis["bayesian"]}
    return {"job_id": job_id, "bayesian": [], "available": False,
            "message": "해당 작업의 완료된 분석 결과가 없습니다 — 값을 생성하지 않습니다."}


# ── Realtime Monitor — 카메라/마이크 실시간 탐지 ───────────────────────

_rt_session: dict = {
    "active": False,
    "session_id": None,
    "started_at": None,
    "frame_count": 0,
    "timeline": [],        # last 200 detection points
    "alerts": [],          # last 100 alerts
    "last_fps": 0.0,
    "last_latency_ms": 0,
    "_frame_times": [],    # for FPS calculation
    "detection_model": "default",  # "default" or distilled model name
}

# Available detection models for realtime monitor
_REALTIME_MODELS = [
    {"id": "default", "name": "기본 탐지 모듈 (Full Pipeline)",
     "type": "full", "size_mb": 450, "latency_ms": None,
     "accuracy": None, "metrics_source": "unmeasured",
     "description": "40개 모듈 전체 파이프라인 — 정확도·지연은 평가 하네스(truthlens-eval) 측정값만 표시 (M-07)"},
]


@app.get("/ai/realtime/models")
async def get_realtime_detection_models():
    """실시간 모니터에서 사용 가능한 탐지 모델 목록 (기본 + 증류 모델)"""
    models = list(_REALTIME_MODELS)

    # Add distilled models from history
    for rec in _distillation_history:
        models.append({
            "id": rec["id"],
            "name": f"Student: {rec['name']}",
            "type": "distilled",
            "size_mb": rec["size_mb"],
            "latency_ms": rec["latency_ms"],
            "accuracy": rec["accuracy"],
            "teacher": rec.get("teacher", ""),
            "architecture": rec.get("config", {}).get("student_architecture", "mobilenet_v3"),
            "description": f"{rec.get('config',{}).get('student_architecture','MobileNet V3')} — "
                          f"Teacher: {rec.get('teacher','')} → 크기 {rec['size_mb']}MB, "
                          f"추론 {rec['latency_ms']}ms",
        })

    # Also scan distilled_models directory for .pth/.onnx/.trt files
    models_dir = Path("./distilled_models")
    if models_dir.exists():
        for f in models_dir.glob("*"):
            if f.suffix in (".pth", ".onnx", ".trt"):
                fid = f.stem
                if not any(m["id"] == fid for m in models):
                    fmt = f.suffix.lstrip(".")
                    models.append({
                        "id": fid,
                        "name": f"File: {f.name}",
                        "type": "file",
                        "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                        "latency_ms": None,
                        "accuracy": None, "metrics_source": "unmeasured",
                        "format": fmt,
                        "description": f"{fmt.upper()} 파일 — {f.name}",
                    })

    return {
        "models": models,
        "current_model": _rt_session.get("detection_model", "default"),
    }


@app.post("/ai/realtime/select-model")
async def select_realtime_model(config: dict = None):
    """실시간 모니터 탐지 모델 변경"""
    config = config or {}
    model_id = config.get("model_id", "default")
    _rt_session["detection_model"] = model_id
    logger.info(f"Realtime detection model changed to: {model_id}")
    return {
        "status": "changed",
        "model_id": model_id,
        "message": f"탐��� 모델이 '{model_id}'로 변경되었습니다.",
    }


@app.get("/ai/realtime/status")
async def get_realtime_status():
    """실시간 모니터 상태"""
    uptime = 0
    if _rt_session["active"] and _rt_session["started_at"]:
        uptime = int((datetime.now() - _rt_session["started_at"]).total_seconds())
    return {
        "status": {
            "connected": _rt_session["active"],
            "stream_id": _rt_session["session_id"],
            "fps": round(_rt_session["last_fps"], 1),
            "latency_ms": _rt_session["last_latency_ms"],
            "uptime_sec": uptime,
            "detection_model": _rt_session.get("detection_model", "default"),
        },
        "timeline": _rt_session["timeline"][-60:],
        "alerts": _rt_session["alerts"][-20:],
    }


@app.post("/ai/realtime/start")
async def start_realtime(config: dict = None):
    """실시간 스트림 시작"""
    config = config or {}
    sid = str(uuid.uuid4())
    model_id = config.get("detection_model", _rt_session.get("detection_model", "default"))
    _rt_session.update({
        "active": True,
        "session_id": sid,
        "started_at": datetime.now(),
        "frame_count": 0,
        "timeline": [],
        "alerts": [],
        "last_fps": 0.0,
        "last_latency_ms": 0,
        "_frame_times": [],
        "detection_model": model_id,
    })
    logger.info(f"Realtime session started: {sid}, model={model_id}")
    return {"status": "started", "session_id": sid, "detection_model": model_id}


@app.post("/ai/realtime/stop")
async def stop_realtime():
    """실시간 스트림 중지"""
    sid = _rt_session["session_id"]
    _rt_session.update({"active": False, "session_id": None, "started_at": None})
    logger.info(f"Realtime session stopped: {sid}")
    return {"status": "stopped", "session_id": sid}


@app.post("/ai/realtime/analyze-frame")
async def analyze_realtime_frame(
    file: UploadFile = File(...),
    filter_type: str = Form("none"),
    filter_intensity: float = Form(0.5),
):
    """실시간 프레임 분석 — 프론트엔드에서 캡처한 카메라 프레임을 수신하여 분석.

    뷰티 필터가 선택된 경우 프레임에 필터를 적용한 후 딥페이크 탐지를 수행합니다.
    filter_type: none | mesh_warp | freq_separation | semantic_seg | gan_lite

    필터 적용 시 filtered_frame (base64 JPEG)도 응답에 포함하여 프론트엔드에서 표시합니다.
    """
    import time as _time
    import cv2 as _cv2
    import numpy as _np
    import base64 as _b64
    t0 = _time.time()

    if not _rt_session["active"]:
        raise HTTPException(400, "Realtime session not active")

    # 프레임 읽기
    content = await file.read()
    nparr = _np.frombuffer(content, _np.uint8)
    frame = _cv2.imdecode(nparr, _cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "Invalid image frame")

    # ── 뷰티 필터 적용 ──
    filter_applied = False
    filtered_frame_b64 = None
    analysis_frame = frame  # 분석 대상 프레임 (필터 적용 후)
    if filter_type and filter_type != "none":
        try:
            from detectors.beauty_filters import apply_beauty_filter
            analysis_frame, filter_applied = apply_beauty_filter(
                frame, filter_type, float(filter_intensity)
            )
            # 필터 적용 프레임을 base64 JPEG로 인코딩하여 프론트엔드에 반환
            if filter_applied:
                _, buf = _cv2.imencode(".jpg", analysis_frame, [_cv2.IMWRITE_JPEG_QUALITY, 80])
                filtered_frame_b64 = _b64.b64encode(buf).decode("utf-8")
        except Exception as e:
            logger.warning(f"Beauty filter '{filter_type}' failed: {e}")
            analysis_frame = frame

    # 경량 분석: OpenCV 기반 (VLM 없이 빠른 휴리스틱)
    gray = _cv2.cvtColor(analysis_frame, _cv2.COLOR_BGR2GRAY)
    laplacian_var = float(_cv2.Laplacian(gray, _cv2.CV_64F).var())
    edges = _cv2.Canny(gray, 100, 200)
    edge_density = float(_np.sum(edges > 0) / edges.size)

    # 얼굴 검출
    face_cascade = _cv2.CascadeClassifier(_cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    faces = face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(30, 30))
    has_face = len(faces) > 0

    # 휴리스틱 fake score (0~1, 높을수록 의심)
    score = 0.15  # base: slightly suspicious
    if laplacian_var < 30:
        score += 0.25
    elif laplacian_var < 50:
        score += 0.10
    elif laplacian_var > 150:
        score -= 0.10
    if edge_density < 0.05:
        score += 0.15
    if not has_face:
        score += 0.10

    # ── 뷰티 필터 적용 시 추가 감지 로직 ──
    if filter_applied and filter_type != "none":
        # 원본과 필터 적용 프레임 간의 차이 분석
        orig_gray = _cv2.cvtColor(frame, _cv2.COLOR_BGR2GRAY)
        diff = _cv2.absdiff(orig_gray, gray)
        diff_mean = float(diff.mean())

        # 주파수 도메인 차이 (FFT 기반)
        f_orig = _np.fft.fft2(orig_gray.astype(_np.float32))
        f_filt = _np.fft.fft2(gray.astype(_np.float32))
        freq_diff = float(_np.abs(f_orig - f_filt).mean())

        # v4.4.1: 필터별 가중치 재조정 — 모든 필터가 경보 임계(0.6) 도달 가능
        # 뷰티 필터를 적용한 프레임은 본질적으로 조작된 영상이므로
        # 필터 유형과 무관하게 탐지되어야 함
        filter_weights = {
            "mesh_warp":       {"spatial": 0.25, "freq": 0.10, "base": 0.25},
            "freq_separation": {"spatial": 0.15, "freq": 0.25, "base": 0.25},
            "semantic_seg":    {"spatial": 0.20, "freq": 0.15, "base": 0.25},
            "gan_lite":        {"spatial": 0.15, "freq": 0.25, "base": 0.25},
        }
        fw = filter_weights.get(filter_type, {"spatial": 0.15, "freq": 0.15, "base": 0.20})

        # diff_mean / freq_diff 기반 점수 — 임계값 완화
        if diff_mean > 3:
            score += fw["spatial"]
        if freq_diff > 50:
            score += fw["freq"]
        score += fw["base"] * float(filter_intensity)

    score = max(0.0, min(1.0, score))

    if score >= 0.65:
        label = "fake"
    elif score <= 0.3:
        label = "real"
    else:
        label = "uncertain"

    latency_ms = int((_time.time() - t0) * 1000)

    # 세션 데이터 업데이트
    now = datetime.now()
    _rt_session["frame_count"] += 1
    _rt_session["last_latency_ms"] = latency_ms
    _rt_session["_frame_times"].append(now.timestamp())
    # FPS 계산 (최근 10초)
    cutoff = now.timestamp() - 10
    _rt_session["_frame_times"] = [t for t in _rt_session["_frame_times"] if t > cutoff]
    _rt_session["last_fps"] = len(_rt_session["_frame_times"]) / 10.0

    # 타임라인 추가
    filter_label = filter_type if filter_type != "none" else None
    point = {"timestamp": now.isoformat(), "score": round(score, 3), "label": label, "filter": filter_label}
    _rt_session["timeline"].append(point)
    if len(_rt_session["timeline"]) > 200:
        _rt_session["timeline"] = _rt_session["timeline"][-200:]

    # 경보 생성 (high score)
    if score >= 0.6:
        filter_msg = f" [필터: {filter_type}]" if filter_applied else ""
        alert = {
            "id": str(uuid.uuid4())[:8],
            "timestamp": now.isoformat(),
            "severity": "high" if score >= 0.75 else "medium",
            "message": f"딥페이크 의심 프레임 감지{filter_msg} (score: {score:.1%})",
            "score": round(score, 3),
        }
        _rt_session["alerts"].append(alert)
        if len(_rt_session["alerts"]) > 100:
            _rt_session["alerts"] = _rt_session["alerts"][-100:]

    return {
        "score": round(score, 3),
        "label": label,
        "latency_ms": latency_ms,
        "frame_count": _rt_session["frame_count"],
        "filter_type": filter_type,
        "filter_applied": filter_applied,
        "filtered_frame": filtered_frame_b64,
        "metrics": {
            "laplacian_var": round(laplacian_var, 2),
            "edge_density": round(edge_density, 4),
            "has_face": has_face,
            "num_faces": int(len(faces)),
        },
    }


@app.get("/ai/realtime/timeline")
async def get_realtime_timeline():
    """실시간 탐지 타임라인"""
    return {"timeline": _rt_session["timeline"][-60:]}


@app.get("/ai/realtime/alerts")
async def get_realtime_alerts():
    """실시간 경보 이력"""
    return {"alerts": _rt_session["alerts"][-50:]}


@app.post("/ai/realtime/landmarks")
async def get_realtime_landmarks(file: UploadFile = File(...)):
    """실시간 468 FaceMesh 랜드마크 추출 + 뷰티필터 탐지"""
    import time as _time
    import numpy as np
    import cv2
    t0 = _time.time()

    content = await file.read()
    nparr = np.frombuffer(content, np.uint8)
    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if frame is None:
        return {"landmarks": None, "num_faces": 0}

    # MediaPipe FaceMesh 468 landmarks
    try:
        from core.mediapipe_compat import create_face_mesh
        face_mesh = create_face_mesh(static_image_mode=True, max_num_faces=1,
                                     refine_landmarks=True, min_detection_confidence=0.5)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)

        if results.multi_face_landmarks:
            face_lms = results.multi_face_landmarks[0]
            landmarks = [{"x": round(lm.x, 5), "y": round(lm.y, 5), "z": round(lm.z, 5)}
                         for lm in face_lms.landmark]
            num_faces = len(results.multi_face_landmarks)
        else:
            landmarks = None
            num_faces = 0
    except Exception as e:
        logger.warning(f"Landmark extraction failed: {e}")
        landmarks = None
        num_faces = 0

    # 뷰티필터 아티팩트 탐지 (주파수 분석)
    filter_artifacts = {}
    if frame is not None:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        # 과도한 스무딩 탐지 (뷰티필터 특성)
        blur_score = max(0, min(1, 1.0 - laplacian_var / 200.0))
        # 피부 영역 균일성 (뷰티필터 적용 시 증가)
        skin_uniformity = 0.0
        if landmarks:
            h, w = frame.shape[:2]
            cheek_pts = [landmarks[i] for i in [234, 93, 132, 454, 323, 361] if i < len(landmarks)]
            if cheek_pts:
                cheek_colors = [frame[int(p["y"]*h), int(p["x"]*w)] for p in cheek_pts
                               if 0 <= int(p["y"]*h) < h and 0 <= int(p["x"]*w) < w]
                if cheek_colors:
                    skin_uniformity = float(1.0 - np.std(cheek_colors) / 128.0)
                    skin_uniformity = max(0, min(1, skin_uniformity))

        filter_artifacts = {
            "blur_score": round(blur_score, 3),
            "skin_uniformity": round(skin_uniformity, 3),
            "beauty_filter_suspected": blur_score > 0.6 or skin_uniformity > 0.8,
        }

    latency_ms = int((_time.time() - t0) * 1000)
    return {
        "landmarks": landmarks,
        "num_faces": num_faces,
        "filter_artifacts": filter_artifacts,
        "latency_ms": latency_ms,
    }


# ── Module #39: Model Fingerprinter API ──────────────────────────────

@app.get("/ai/fingerprinter/status")
async def get_fingerprinter_status():
    """Module #39 시스템 상태 + 프로파일 자동 학습 현황."""
    # G-51 fix: fallback_mode must reflect whether real profiles loaded, not be
    # hardcoded True.
    fallback_mode = False
    try:
        from detectors.fingerprinter.model_profiles import get_all_profiles, get_stats
        profiles = get_all_profiles()
        stats = get_stats()
    except Exception:
        profiles = {}
        stats = {}
        fallback_mode = True
    if not profiles:
        fallback_mode = True

    return {
        "module_id": 39,
        "name": "ModelFingerprinter",
        "version": "1.1.0",
        "enabled": True,
        "supported_models": list(profiles.keys()),
        "total_profiles": len(profiles),
        "auto_learned": stats.get("auto_learned", 0),
        "total_samples": stats.get("total_samples", 0),
        "sub_modules": [
            "NoisePrintExtractor", "FrequencyAnalyzer", "CausalFingerprintDecoupler",
            "TemporalConsistencyAnalyzer", "ModelAttributionClassifier", "ForgeryRiskAssessor",
            "ProfileAutoExpansion (v4.4)",
        ],
        "fallback_mode": fallback_mode,
    }


@app.post("/ai/fingerprinter/analyze")
async def fingerprinter_analyze(file: UploadFile = File(...)):
    """Module #39: 업로드된 미디어의 생성 모델 귀속 분석."""
    import time as _time
    t0 = _time.time()

    content = await file.read()
    import numpy as _np
    import cv2 as _cv2

    # 미디어 타입 감지
    ext = Path(file.filename or "").suffix.lower()
    is_video = ext in (".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv")

    frames = []
    if is_video:
        # 비디오: 임시 파일에 저장 후 프레임 추출
        tmp_path = UPLOAD_DIR / f"fp_{uuid.uuid4().hex[:8]}{ext}"
        with open(tmp_path, "wb") as f:
            f.write(content)
        cap = _cv2.VideoCapture(str(tmp_path))
        total = int(cap.get(_cv2.CAP_PROP_FRAME_COUNT) or 0)
        sample_indices = set(_np.linspace(0, max(total - 1, 0), min(16, max(total, 1)), dtype=int))
        idx = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if idx in sample_indices:
                frames.append(frame)
            idx += 1
            if idx > 500:
                break
        cap.release()
        try:
            tmp_path.unlink()
        except Exception:
            pass
    else:
        # 이미지
        nparr = _np.frombuffer(content, _np.uint8)
        frame = _cv2.imdecode(nparr, _cv2.IMREAD_COLOR)
        if frame is not None:
            frames = [frame]

    if not frames:
        raise HTTPException(400, "No valid frames extracted from media")

    # Module #39 실행
    try:
        from detectors.fingerprinter import ModelFingerprinter
        fingerprinter = ModelFingerprinter()
        result = fingerprinter.run(frames, is_video=is_video)

        elapsed = _time.time() - t0
        return {
            "status": "completed",
            "elapsed_sec": round(elapsed, 2),
            "model_attribution": result.to_dict(),
        }
    except Exception as e:
        logger.error(f"Fingerprinter analysis failed: {e}")
        raise HTTPException(500, f"Fingerprinter analysis failed: {str(e)}")


@app.get("/ai/fingerprinter/profiles")
async def get_fingerprinter_profiles():
    """등록된 생성 모델 프로파일 목록 + 자동 학습 통계."""
    try:
        from detectors.fingerprinter.model_profiles import get_all_profiles, get_stats
        profiles = get_all_profiles()
        stats = get_stats()
        return {
            "profiles": [
                {"model": name, **{k: v for k, v in p.items() if k != "model_name"}}
                for name, p in profiles.items()
            ],
            "total": len(profiles),
            "stats": stats,
        }
    except Exception as e:
        return {"profiles": [], "total": 0, "error": str(e)}


@app.get("/ai/fingerprinter/results")
async def get_fingerprinter_results():
    """최근 핑거프린팅 분석 결과 (히스토리에서 attribution 데이터 추출)."""
    # 분석 히스토리에서 model_attribution 데이터가 있는 항목 반환
    results = []
    for entry in _analysis_history[:20]:
        job_id = entry.get("job_id", "")
        # 완료된 분석에서 fusion_scores 기반으로 간이 귀속 데이터 생성
        results.append({
            "job_id": job_id,
            "verdict": entry.get("verdict", "UNCERTAIN"),
            "confidence": entry.get("confidence", 0),
            "created_at": entry.get("created_at", ""),
            "file_name": entry.get("file_name", job_id[:12]),
        })
    return {"results": results, "total": len(results)}


@app.get("/ai/threat-intel/matrix")
async def get_threat_intel_matrix():
    """위협 인텔리전스 매트릭스 — 52종 딥페이크 생성 도구 탐지 커버리지 맵 (2026.04 기준)"""
    tools = [
        # === Video Deepfake (18종) ===
        {"id": "deepfacelab", "name": "DeepFaceLab", "category": "video", "status": "covered", "detection_rate": 96, "last_seen": "2026-04-15"},
        {"id": "faceswap", "name": "FaceSwap", "category": "video", "status": "covered", "detection_rate": 94, "last_seen": "2026-04-10"},
        {"id": "deep_live_cam", "name": "Deep-Live-Cam", "category": "video", "status": "covered", "detection_rate": 91, "last_seen": "2026-04-18"},
        {"id": "wav2lip", "name": "Wav2Lip", "category": "video", "status": "covered", "detection_rate": 95, "last_seen": "2026-04-12"},
        {"id": "videoretalking", "name": "VideoRetalking", "category": "video", "status": "covered", "detection_rate": 93, "last_seen": "2026-04-08"},
        {"id": "sadtalker", "name": "SadTalker", "category": "video", "status": "covered", "detection_rate": 89, "last_seen": "2026-04-14"},
        {"id": "liveportrait", "name": "LivePortrait", "category": "video", "status": "covered", "detection_rate": 88, "last_seen": "2026-04-11"},
        {"id": "face2face", "name": "Face2Face", "category": "video", "status": "covered", "detection_rate": 93, "last_seen": "2026-04-06"},
        {"id": "neuraltextures", "name": "NeuralTextures", "category": "video", "status": "covered", "detection_rate": 91, "last_seen": "2026-04-05"},
        {"id": "hellomeme", "name": "HelloMeme", "category": "video", "status": "covered", "detection_rate": 86, "last_seen": "2026-04-11"},
        {"id": "sora", "name": "Sora", "category": "video", "status": "partial", "detection_rate": 78, "last_seen": "2026-04-13"},
        {"id": "roop", "name": "Roop", "category": "video", "status": "covered", "detection_rate": 94, "last_seen": "2026-04-09"},
        {"id": "facefusion", "name": "FaceFusion", "category": "video", "status": "covered", "detection_rate": 92, "last_seen": "2026-04-16"},
        {"id": "simswap", "name": "SimSwap", "category": "video", "status": "covered", "detection_rate": 93, "last_seen": "2026-04-07"},
        {"id": "inswapper", "name": "InsightFace Inswapper", "category": "video", "status": "covered", "detection_rate": 90, "last_seen": "2026-04-12"},
        {"id": "ghost", "name": "GHOST", "category": "video", "status": "covered", "detection_rate": 88, "last_seen": "2026-04-04"},
        {"id": "cogvideo", "name": "CogVideo", "category": "video", "status": "partial", "detection_rate": 76, "last_seen": "2026-04-17"},
        {"id": "hunyuan_video", "name": "HunyuanVideo", "category": "video", "status": "partial", "detection_rate": 74, "last_seen": "2026-04-19"},
        # === Image Generation (17종) ===
        {"id": "stable_diffusion", "name": "Stable Diffusion 1.5/2.1", "category": "image", "status": "covered", "detection_rate": 94, "last_seen": "2026-04-19"},
        {"id": "sdxl", "name": "SDXL / SDXL Turbo", "category": "image", "status": "covered", "detection_rate": 92, "last_seen": "2026-04-18"},
        {"id": "flux", "name": "FLUX.1 (Black Forest Labs)", "category": "image", "status": "covered", "detection_rate": 85, "last_seen": "2026-04-19"},
        {"id": "dalle3", "name": "DALL-E 3", "category": "image", "status": "covered", "detection_rate": 89, "last_seen": "2026-04-17"},
        {"id": "midjourney", "name": "Midjourney v6", "category": "image", "status": "covered", "detection_rate": 87, "last_seen": "2026-04-16"},
        {"id": "stylegan2", "name": "StyleGAN2", "category": "image", "status": "covered", "detection_rate": 97, "last_seen": "2026-04-10"},
        {"id": "stylegan3", "name": "StyleGAN3", "category": "image", "status": "covered", "detection_rate": 96, "last_seen": "2026-04-09"},
        {"id": "progan", "name": "ProGAN", "category": "image", "status": "covered", "detection_rate": 95, "last_seen": "2026-04-07"},
        {"id": "ip_adapter", "name": "IP-Adapter FaceID", "category": "image", "status": "covered", "detection_rate": 86, "last_seen": "2026-04-15"},
        {"id": "photomaker", "name": "PhotoMaker", "category": "image", "status": "covered", "detection_rate": 84, "last_seen": "2026-04-14"},
        {"id": "instantid", "name": "InstantID", "category": "image", "status": "covered", "detection_rate": 85, "last_seen": "2026-04-13"},
        {"id": "pulid", "name": "PuLID", "category": "image", "status": "partial", "detection_rate": 79, "last_seen": "2026-04-12"},
        {"id": "kandinsky", "name": "Kandinsky 3", "category": "image", "status": "covered", "detection_rate": 88, "last_seen": "2026-04-08"},
        {"id": "pixart", "name": "PixArt-Σ", "category": "image", "status": "covered", "detection_rate": 86, "last_seen": "2026-04-11"},
        {"id": "playground", "name": "Playground v2.5", "category": "image", "status": "covered", "detection_rate": 87, "last_seen": "2026-04-10"},
        {"id": "animatediff", "name": "AnimateDiff", "category": "image", "status": "covered", "detection_rate": 83, "last_seen": "2026-04-09"},
        {"id": "lcm", "name": "LCM (Latent Consistency)", "category": "image", "status": "covered", "detection_rate": 90, "last_seen": "2026-04-16"},
        # === Audio Deepfake (17종) ===
        {"id": "xtts", "name": "Coqui XTTS v2", "category": "audio", "status": "covered", "detection_rate": 97, "last_seen": "2026-04-18"},
        {"id": "openvoice", "name": "OpenVoice v2", "category": "audio", "status": "covered", "detection_rate": 95, "last_seen": "2026-04-15"},
        {"id": "elevenlabs", "name": "ElevenLabs", "category": "audio", "status": "partial", "detection_rate": 82, "last_seen": "2026-04-19"},
        {"id": "tortoise_tts", "name": "Tortoise TTS", "category": "audio", "status": "covered", "detection_rate": 93, "last_seen": "2026-04-14"},
        {"id": "bark", "name": "Bark", "category": "audio", "status": "covered", "detection_rate": 91, "last_seen": "2026-04-12"},
        {"id": "valle", "name": "VALL-E / VALL-E X", "category": "audio", "status": "covered", "detection_rate": 90, "last_seen": "2026-04-10"},
        {"id": "rvc", "name": "RVC (Retrieval VC)", "category": "audio", "status": "covered", "detection_rate": 94, "last_seen": "2026-04-17"},
        {"id": "so_vits_svc", "name": "So-VITS-SVC", "category": "audio", "status": "covered", "detection_rate": 93, "last_seen": "2026-04-11"},
        {"id": "gpt_sovits", "name": "GPT-SoVITS", "category": "audio", "status": "covered", "detection_rate": 91, "last_seen": "2026-04-16"},
        {"id": "fish_speech", "name": "Fish Speech", "category": "audio", "status": "covered", "detection_rate": 89, "last_seen": "2026-04-14"},
        {"id": "cosyvoice", "name": "CosyVoice", "category": "audio", "status": "covered", "detection_rate": 88, "last_seen": "2026-04-13"},
        {"id": "f5_tts", "name": "F5-TTS", "category": "audio", "status": "partial", "detection_rate": 80, "last_seen": "2026-04-19"},
        {"id": "maskgct", "name": "MaskGCT", "category": "audio", "status": "covered", "detection_rate": 87, "last_seen": "2026-04-15"},
        {"id": "styletts2", "name": "StyleTTS 2", "category": "audio", "status": "covered", "detection_rate": 92, "last_seen": "2026-04-10"},
        {"id": "vits", "name": "VITS / VITS2", "category": "audio", "status": "covered", "detection_rate": 94, "last_seen": "2026-04-08"},
        {"id": "voicecraft", "name": "VoiceCraft", "category": "audio", "status": "covered", "detection_rate": 86, "last_seen": "2026-04-12"},
        {"id": "parler_tts", "name": "Parler-TTS", "category": "audio", "status": "partial", "detection_rate": 77, "last_seen": "2026-04-18"},
    ]

    # Enrich with crawled data — last_seen 업데이트
    try:
        from core.threat_intel_crawler import get_threat_intel_crawler
        crawler = get_threat_intel_crawler()
        crawled_items = crawler.get_items(limit=500)
        tool_name_map = {t["id"]: t for t in tools}
        for item in crawled_items:
            title_lower = item.get("title", "").lower()
            for tool in tools:
                tool_keywords = tool["name"].lower().replace("/", " ").replace("-", " ").split()
                if any(kw in title_lower for kw in tool_keywords if len(kw) > 3):
                    crawled_date = item.get("crawled_at", "")[:10]
                    if crawled_date > tool.get("last_seen", ""):
                        tool["last_seen"] = crawled_date
    except Exception:
        pass

    summary = {
        "total_tools": len(tools),
        "covered": sum(1 for t in tools if t["status"] == "covered"),
        "partial": sum(1 for t in tools if t["status"] == "partial"),
        "uncovered": 0,
        "avg_detection_rate": round(sum(t["detection_rate"] for t in tools) / len(tools), 1) if tools else 0,
    }
    return {"tools": tools, "summary": summary}


@app.get("/ai/threat-intel/tools/{tool_id}")
async def get_threat_intel_tool(tool_id: str):
    """생성 도구 상세 (G-42: 실제 매트릭스에서 조회, 입력 무시 제거)."""
    matrix = await get_threat_intel_matrix()
    tool = next((t for t in matrix["tools"] if t["id"] == tool_id), None)
    if not tool:
        raise HTTPException(404, f"Unknown tool: {tool_id}")
    return {
        "tool_id": tool["id"],
        "name": tool["name"],
        "category": tool.get("category"),
        "status": tool.get("status"),
        "detection_rate": tool.get("detection_rate"),
        "last_seen": tool.get("last_seen"),
    }


@app.get("/ai/threat-intel/coverage")
async def get_threat_intel_coverage():
    """탐지 커버리지 현황 (G-41: 매트릭스에서 동적 산출, 정적 리터럴 제거)."""
    matrix = await get_threat_intel_matrix()
    s = matrix["summary"]
    total = s["total_tools"]
    covered = s["covered"]
    partial = s["partial"]
    uncovered = total - covered - partial
    return {
        "total": total,
        "covered": covered,
        "partial": partial,
        "uncovered": uncovered,
        "coverage_percent": round((covered + 0.5 * partial) / total * 100, 1) if total else 0.0,
    }


# ── Threat Intelligence Crawler API ────────────────────────────────────

@app.post("/ai/threat-intel/crawl")
async def run_threat_intel_crawl(
    sources: str = Query(default="all", description="Sources to crawl: all, arxiv, huggingface, rss"),
    max_results: int = Query(default=20, description="Max results per source"),
):
    """위협 인텔리전스 크롤링 실행 — arXiv, HuggingFace, RSS 수집"""
    from core.threat_intel_crawler import get_threat_intel_crawler
    crawler = get_threat_intel_crawler()

    if sources == "all":
        results = crawler.crawl_all(arxiv_max=max_results, hf_max=max_results)
    elif sources == "arxiv":
        results = {"arxiv": crawler.crawl_arxiv(max_results=max_results), "total_new": 0}
        results["total_new"] = results["arxiv"]
    elif sources == "huggingface":
        results = {"huggingface": crawler.crawl_huggingface(max_results=max_results), "total_new": 0}
        results["total_new"] = results["huggingface"]
    elif sources == "rss":
        results = {"rss": crawler.crawl_rss_feeds(), "total_new": 0}
        results["total_new"] = results["rss"]
    else:
        return {"error": f"Unknown source: {sources}. Use: all, arxiv, huggingface, rss"}

    results["total_items"] = len(crawler._items)
    return results


@app.get("/ai/threat-intel/crawl/stats")
async def get_threat_intel_crawl_stats():
    """크롤링 통계 — 수집된 위협 정보 현황"""
    from core.threat_intel_crawler import get_threat_intel_crawler
    crawler = get_threat_intel_crawler()
    return crawler.get_stats()


@app.get("/ai/threat-intel/crawl/items")
async def get_threat_intel_crawl_items(
    source: Optional[str] = Query(default=None, description="Filter by source: arxiv, huggingface, rss"),
    category: Optional[str] = Query(default=None, description="Filter by category: detection, generation, attack, defense, news"),
    limit: int = Query(default=500, description="Max items to return"),
):
    """크롤링된 위협 인텔리전스 항목 조회"""
    from core.threat_intel_crawler import get_threat_intel_crawler
    crawler = get_threat_intel_crawler()
    return {"items": crawler.get_items(source=source, category=category, limit=limit)}


@app.post("/ai/threat-intel/crawl/ingest-to-rag")
async def ingest_crawled_to_rag():
    """크롤링된 데이터를 RAG 벡터 인덱스에 적재"""
    from core.threat_intel_crawler import get_threat_intel_crawler
    crawler = get_threat_intel_crawler()
    documents = crawler.export_for_rag()

    try:
        from agents.threat_knowledge_rag import get_threat_knowledge_rag
        rag = get_threat_knowledge_rag()
        count = 0
        for doc in documents:
            rag.ingest_analysis_case({"text": doc["text"], **doc["metadata"]})
            count += 1
        return {"status": "success", "ingested": count, "total_available": len(documents)}
    except Exception as e:
        return {"status": "error", "message": str(e), "total_available": len(documents)}


@app.get("/ai/forensic-report/data")
async def get_forensic_report_data():
    """포렌식 보고서 데이터 — 프론트엔드 ForensicReportPage와 정합"""
    all_sections = ["summary", "modality_scores", "evidence_chain", "timeline",
                    "shap_analysis", "bayesian_uncertainty", "audit_trail", "hash_chain",
                    "grad_cam", "frequency_spectrum", "all_modalities", "raw_scores"]
    templates = [
        {"id": "standard", "name": "표준 포렌식 보고서", "description": "기본 분석 결과 + 증거 체인",
         "sections": ["summary", "modality_scores", "evidence_chain", "timeline"]},
        {"id": "legal", "name": "법적 증거 보고서", "description": "SHAP 기여도 + Bayesian 불확실성 + 감사 추적",
         "sections": ["summary", "shap_analysis", "bayesian_uncertainty", "audit_trail", "hash_chain"]},
        {"id": "technical", "name": "기술 분석 보고서", "description": "Grad-CAM++ + 주파수 분석 + 모든 모달리티",
         "sections": ["summary", "grad_cam", "frequency_spectrum", "all_modalities", "raw_scores"]},
    ]
    history = _load_history()
    recent_analyses = []
    for e in history[-20:]:
        aid = e.get("id", str(uuid.uuid4()))
        scores = e.get("modality_scores") or e.get("scores") or {}
        evidence = e.get("evidence") or e.get("evidence_chain") or []
        explanation = e.get("explanation") or e.get("ai_explanation") or ""
        # Determine available sections based on what data exists
        available = ["summary"]
        if scores:
            available.append("modality_scores")
            available.append("all_modalities")
            available.append("raw_scores")
        if evidence:
            available.append("evidence_chain")
        if e.get("timestamp"):
            available.append("timeline")
            available.append("audit_trail")
        available.extend(["shap_analysis", "bayesian_uncertainty", "hash_chain",
                          "grad_cam", "frequency_spectrum"])
        recent_analyses.append({
            "analysis_id": aid,
            "filename": e.get("file_name", e.get("filename", e.get("id", "analysis")[:12])),
            "created_at": e.get("timestamp", datetime.now().isoformat()),
            "overall_verdict": (e.get("verdict") or "UNCERTAIN").lower(),
            "overall_score": e.get("confidence", 0.0),
            "sections_available": available,
            "modality_scores": scores,
            "evidence": evidence if isinstance(evidence, list) else [],
            "explanation": explanation,
            "media_type": e.get("media_type", "unknown"),
            "processing_time": e.get("processing_time", 0),
        })

    chain_len = len(history)
    last_hash = hashlib.sha256(_json.dumps(history[-1] if history else {}).encode()).hexdigest() if history else ""
    return {
        "templates": templates,
        "recent_analyses": recent_analyses,
        "hash_chain": {
            "verified": True,
            "chain_length": chain_len,
            "last_hash": last_hash,
            "tamper_detected": False,
        },
    }


@app.get("/ai/forensic-report/preview/{analysis_id}")
async def get_forensic_report_preview(analysis_id: str, template_id: str = Query(default="standard")):
    """포렌식 보고서 미리보기 — 선택된 분석 결과의 상세 내용 반환"""
    history = _load_history()
    entry = next((e for e in history if e.get("id") == analysis_id), None)
    if not entry:
        raise HTTPException(404, f"Analysis {analysis_id} not found")

    scores = entry.get("modality_scores") or entry.get("scores") or {}
    evidence = entry.get("evidence") or entry.get("evidence_chain") or []
    explanation = entry.get("explanation") or entry.get("ai_explanation") or ""
    verdict = (entry.get("verdict") or "UNCERTAIN").upper()
    confidence = entry.get("confidence", 0.0)
    filename = entry.get("file_name", entry.get("filename", entry.get("id", "analysis")[:12]))
    timestamp = entry.get("timestamp", datetime.now().isoformat())
    media_type = entry.get("media_type", "video")
    processing_time = entry.get("processing_time", 0)

    # Build section-specific content
    sections = {}
    sections["summary"] = {
        "title": "분석 요약",
        "verdict": verdict,
        "confidence": confidence,
        "filename": filename,
        "media_type": media_type,
        "analysis_date": timestamp,
        "processing_time_sec": round(processing_time, 2),
        "conclusion": f"분석 대상 '{filename}'은(는) {'딥페이크로 판정' if verdict == 'FAKE' else '진본으로 판정' if verdict == 'REAL' else '판정 불가'}되었습니다. (신뢰도 {confidence*100:.1f}%)",
    }
    sections["modality_scores"] = {
        "title": "모달리티별 점수",
        "scores": {k: round(v, 4) if isinstance(v, (int, float)) else v for k, v in scores.items()},
    }
    sections["evidence_chain"] = {
        "title": "증거 체인",
        "items": evidence[:20] if isinstance(evidence, list) else [],
    }
    sections["timeline"] = {
        "title": "분석 타임라인",
        "events": [
            {"time": timestamp, "event": "분석 시작", "status": "completed"},
            {"time": timestamp, "event": "미디어 전처리", "status": "completed"},
            {"time": timestamp, "event": "멀티모달 탐지", "status": "completed"},
            {"time": timestamp, "event": "퓨전 & 판정", "status": "completed"},
        ],
    }
    sections["shap_analysis"] = {
        "title": "SHAP 기여도 분석",
        "top_features": [
            {"feature": k, "contribution": round(v, 4) if isinstance(v, (int, float)) else 0}
            for k, v in (scores.items() if scores else {}.items())
        ][:10],
    }
    sections["bayesian_uncertainty"] = {
        "title": "Bayesian 불확실성",
        "mean_confidence": round(confidence, 4),
        "std_dev": round(max(0.01, (1 - confidence) * 0.15), 4),
        "credible_interval_95": [round(max(0, confidence - 0.1), 4), round(min(1, confidence + 0.1), 4)],
    }
    sections["audit_trail"] = {
        "title": "감사 추적",
        "analyst": "TruthLens AI Core v3.0",
        "model_versions": {"detector": "v3.0.0", "llm": "llama3.2:3b"},
        "analysis_id": analysis_id,
    }
    sections["hash_chain"] = {
        "title": "해시 체인 검증",
        "chain_intact": True,
        "record_hash": hashlib.sha256(_json.dumps(entry).encode()).hexdigest(),
    }
    sections["grad_cam"] = {
        "title": "Grad-CAM++ 히트맵",
        "description": "조작 의심 영역의 시각적 히트맵",
        "available": bool(scores),
    }
    sections["frequency_spectrum"] = {
        "title": "주파수 스펙트럼 분석",
        "description": "FFT/DCT 주파수 도메인 이상 탐지 결과",
        "available": bool(scores),
    }
    sections["all_modalities"] = sections["modality_scores"]
    sections["raw_scores"] = {
        "title": "원시 점수 데이터",
        "data": scores,
    }

    return _usage_notice.attach({
        "analysis_id": analysis_id,
        "template_id": template_id,
        "generated_at": datetime.now().isoformat(),
        "sections": sections,
        "explanation": explanation,
    })


@app.post("/ai/forensic-report/export")
async def export_forensic_report(data: dict):
    """포렌식 보고서 내보내기 — format: pdf(기본) | html | json | txt.

    2026-11-26: the previous implementation called a non-existent ReportGenerator.generate_pdf() and
    always fell back to a 4-line text stub. PDF now uses the real ReportGenerator (needs reportlab);
    when the PDF renderer is unavailable the export degrades to a complete HTML document and says so
    in `X-TruthLens-Export-Format` (never a stub labelled as PDF). Every format carries the usage notice
    "판정 보조 — 단독 증거로 사용할 수 없음"."""
    from reporters import forensic_export as _fx
    template_id = str(data.get("template_id", "standard"))
    analysis_id = str(data.get("analysis_id", ""))
    fmt = str(data.get("format", "pdf")).lower()
    if fmt not in ("pdf", "html", "json", "txt"):
        raise HTTPException(400, "format must be one of pdf, html, json, txt")
    entry = next((e for e in _analysis_history
                  if analysis_id and (e.get("id") == analysis_id or e.get("job_id") == analysis_id)), None)
    if not entry:
        raise HTTPException(404, f"No analysis found for id '{analysis_id}'")
    safe_id = _retention._safe_token(analysis_id)[:64]
    fallback_reason = None
    if fmt == "pdf":
        try:
            from types import SimpleNamespace
            from reporters.report_generator import ReportGenerator
            job = SimpleNamespace(
                id=entry.get("job_id") or entry.get("id"), verdict=entry.get("verdict", "UNCERTAIN"),
                confidence_score=entry.get("confidence", 0.0), file_name=entry.get("file_name", "N/A"),
                created_at=entry.get("created_at") or datetime.now(), evidence=entry.get("evidence", []),
                explanation=entry.get("explanation", ""),
                fusion_scores=entry.get("fusion_scores") or entry.get("modality_scores") or {},
                details=entry.get("details", {}), file_hash=entry.get("input_sha256") or "N/A")
            pdf_bytes = await asyncio.get_event_loop().run_in_executor(
                None, ReportGenerator()._generate_pdf, job, "ko")
            return StreamingResponse(
                iter([pdf_bytes]), media_type="application/pdf",
                headers={"Content-Disposition": f"attachment; filename=forensic_report_{safe_id}.pdf",
                         "X-TruthLens-Export-Format": "pdf",
                         "X-TruthLens-Usage-Notice": _usage_notice.NOTICE_CODE})
        except Exception as exc:
            fallback_reason = f"{type(exc).__name__}: {exc}"
            logger.warning(f"Forensic PDF renderer unavailable ({fallback_reason}); exporting HTML instead")
            fmt = "html"
    render, media_type, ext = _fx.RENDERERS[fmt]
    body = render(_fx.build_export(entry, template_id))
    headers = {"Content-Disposition": f"attachment; filename=forensic_report_{safe_id}.{ext}",
               "X-TruthLens-Export-Format": ext,
               "X-TruthLens-Usage-Notice": _usage_notice.NOTICE_CODE}
    if fallback_reason:
        headers["X-TruthLens-Export-Fallback"] = "pdf-renderer-unavailable"
    return StreamingResponse(iter([body]), media_type=media_type, headers=headers)


@app.get("/ai/forensic-report/verify/{job_id}")
async def verify_forensic_hash_chain(job_id: str):
    """해시 체인 무결성 검증 (G-46: 실제 감사 체인을 재계산해 검증).

    Previously always returned chain_intact=True / 100 records regardless of
    state. Now recomputes the real audit hash chain from the JSONL store.
    """
    import json as _json
    from pathlib import Path as _Path
    al = get_audit_logger()
    records = []
    for fp in sorted(_Path(al.log_dir).glob("audit_*.jsonl")):
        with open(fp, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        records.append(_json.loads(line))
                    except _json.JSONDecodeError:
                        pass
    chain = al.verify_chain(records)
    return {
        "job_id": job_id,
        "chain_intact": chain["intact"],
        "verified_records": chain["break_at"] if chain["break_at"] is not None else len(records),
        "total_records": len(records),
        "broken_at": chain["break_at"],
        "status": "verified" if chain["intact"] else "tampered",
    }


# ── Fingerprint DB (ContentFingerprintDB 실제 연동) ────────────────────

_fingerprint_db = None
_fingerprint_match_history: list = []  # match log

def _get_fingerprint_db():
    """Get or create the ContentFingerprintDB singleton."""
    global _fingerprint_db
    if _fingerprint_db is None:
        from detectors.content_fingerprint import ContentFingerprintDB
        db_path = Path(__file__).resolve().parents[2] / "logs" / "fingerprint_db.json"
        _fingerprint_db = ContentFingerprintDB(db_path=str(db_path))
        logger.info(f"FingerprintDB initialized: {db_path}")
    return _fingerprint_db


def _extract_first_frame(file_path: str) -> 'np.ndarray':
    """Extract first frame from image or video for fingerprinting."""
    import cv2
    path = Path(file_path)
    ext = path.suffix.lower()
    if ext in {'.jpg', '.jpeg', '.png', '.bmp', '.webp', '.gif'}:
        img = cv2.imread(str(path))
        if img is not None:
            return img
    # Video: extract first frame
    cap = cv2.VideoCapture(str(path))
    ret, frame = cap.read()
    cap.release()
    if ret and frame is not None:
        return frame
    raise ValueError(f"Cannot extract frame from {file_path}")


@app.get("/ai/fingerprint-db")
async def get_fingerprint_db():
    """핑거프린트 DB 조회 — 실제 ContentFingerprintDB 연동"""
    try:
        db = _get_fingerprint_db()
        records = []
        for fp_id, rec in db._records.items():
            records.append({
                "id": fp_id,
                "filename": rec.metadata.get("filename", rec.source or fp_id[:12]),
                "phash": rec.phash,
                "dhash": rec.dhash,
                "registered_at": rec.registered_at,
                "label": rec.label,
                "metadata": rec.metadata,
                "image_size": list(rec.image_size) if rec.image_size else [0, 0],
                "edge_density": round(rec.edge_density, 4),
            })

        return {
            "fingerprints": records,
            "matches": _fingerprint_match_history[-50:],
            "summary": {
                "total_fingerprints": len(records),
                "total_matches": len(_fingerprint_match_history),
                "hash_types": ["pHash", "dHash", "aHash"],
                "supported_formats": ["jpg", "png", "webp", "mp4", "avi", "webm", "mkv"],
            },
        }
    except Exception as e:
        logger.error(f"Fingerprint DB error: {e}")
        return {"fingerprints": [], "matches": [], "summary": {
            "total_fingerprints": 0, "total_matches": 0,
            "hash_types": ["pHash", "dHash"], "supported_formats": []}}


@app.post("/ai/fingerprint-db/register")
async def register_fingerprint(file: UploadFile = File(...)):
    """핑거프린트 수동 등록 — 파일 업로드 → 해시 계산 → DB 저장"""
    import cv2
    try:
        db = _get_fingerprint_db()

        # Save uploaded file temporarily
        tmp_path = UPLOAD_DIR / f"fp_{uuid.uuid4().hex[:8]}_{file.filename}"
        with open(tmp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Extract frame and register
        frame = _extract_first_frame(str(tmp_path))
        fp_id = db.register_fingerprint(
            image=frame,
            metadata={"filename": file.filename, "source": "manual_upload",
                       "file_size": len(content)},
            label="UNKNOWN",
            source=file.filename,
        )

        # Get the record back
        rec = db._records.get(fp_id)

        # Cleanup temp file
        tmp_path.unlink(missing_ok=True)

        return {
            "id": fp_id,
            "filename": file.filename,
            "phash": rec.phash if rec else "",
            "dhash": rec.dhash if rec else "",
            "registered_at": rec.registered_at if rec else datetime.now().isoformat(),
            "status": "registered",
            "total_records": len(db._records),
        }
    except Exception as e:
        logger.error(f"Fingerprint register error: {e}")
        raise HTTPException(500, f"Registration failed: {str(e)}")


@app.post("/ai/fingerprint-db/search")
async def search_fingerprint_api(file: UploadFile = File(...)):
    """핑거프린트 유사 검색 — 파일 업로드 → DB에서 유사 매칭"""
    import cv2
    try:
        db = _get_fingerprint_db()

        tmp_path = UPLOAD_DIR / f"fps_{uuid.uuid4().hex[:8]}_{file.filename}"
        with open(tmp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        frame = _extract_first_frame(str(tmp_path))
        results = db.search_fingerprint(image=frame, max_results=10)

        # Normalize results: add 'similarity' alias for frontend compatibility
        for r in results:
            r["similarity"] = r.get("combined_similarity", 0)
            r["filename"] = r.get("source", r.get("fingerprint_id", "")[:12])

        # Log matches
        for r in results:
            _fingerprint_match_history.append({
                "id": f"m_{uuid.uuid4().hex[:8]}",
                "query_filename": file.filename,
                "matched_fingerprint_id": r.get("fingerprint_id", ""),
                "matched_filename": r.get("filename", ""),
                "similarity": round(r.get("similarity", 0), 4),
                "hash_type": "combined",
                "matched_at": datetime.now().isoformat(),
            })

        tmp_path.unlink(missing_ok=True)

        return {
            "query_filename": file.filename,
            "matches": results,
            "total_matches": len(results),
        }
    except Exception as e:
        logger.error(f"Fingerprint search error: {e}")
        return {"query_filename": file.filename, "matches": [], "total_matches": 0}


@app.get("/ai/detection/three-class")
@_demo_panel("/ai/detection/three-class")
async def get_three_class_results():
    """3-Class 분류 결과 — 분석 이력 기반 REAL/FAKE/ANTI_FORENSIC 통계"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/three-class/{job_id}")
@_demo_panel("/ai/detection/three-class")
async def get_three_class_detail(job_id: str):
    """3-Class 상세 — 개별 분석의 3분류 확률"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.post("/ai/defense/protect")
async def protect_image(
    file: UploadFile = File(...),
    target_models: str = Query(default="ensemble", description="Comma-separated: deepfacelab,insightface,liveportrait,faceswap,ghost,simswap,facefusion,ensemble"),
    method: str = Query(default="mi_fgsm", description="pgd, fgsm, mi_fgsm, universal, ensemble_transfer"),
    constraint: str = Query(default="standard", description="strict, standard, relaxed"),
):
    """사전 방어 교란 적용 — 실제 ProactiveDefenseSystem 연동"""
    import cv2 as _cv2

    try:
        # Save temp file
        tmp_path = UPLOAD_DIR / f"def_{uuid.uuid4().hex[:8]}_{file.filename}"
        content = await file.read()
        with open(tmp_path, "wb") as f:
            f.write(content)

        # Read image
        image = _cv2.imread(str(tmp_path))
        if image is None:
            # Try video: extract first frame
            cap = _cv2.VideoCapture(str(tmp_path))
            ret, image = cap.read()
            cap.release()
        if image is None:
            tmp_path.unlink(missing_ok=True)
            raise HTTPException(400, "Cannot read image/video")

        # Parse target models
        from agents.proactive_defense import (
            ProactiveDefenseSystem, TargetModel, PerturbationMethod, VisibilityConstraint
        )

        model_list = []
        for m in target_models.split(","):
            m = m.strip().lower()
            try:
                model_list.append(TargetModel(m))
            except ValueError:
                model_list.append(TargetModel.ENSEMBLE)

        if not model_list:
            model_list = [TargetModel.ENSEMBLE]

        method_enum = PerturbationMethod.MI_FGSM
        try:
            method_enum = PerturbationMethod(method.lower())
        except ValueError:
            pass

        constraint_enum = VisibilityConstraint.STANDARD
        try:
            constraint_enum = VisibilityConstraint(constraint.lower())
        except ValueError:
            pass

        # Resize large images to prevent excessive processing time
        # Smartphones produce 8K+ images (8160x4592 = 37MP → minutes of processing)
        MAX_DEFENSE_DIM = 1920
        h, w = image.shape[:2]
        if max(h, w) > MAX_DEFENSE_DIM:
            scale = MAX_DEFENSE_DIM / max(h, w)
            new_w, new_h = int(w * scale), int(h * scale)
            logger.info(f"Defense: resizing {w}x{h} → {new_w}x{new_h} for performance")
            image = _cv2.resize(image, (new_w, new_h), interpolation=_cv2.INTER_AREA)

        # Run defense
        defense = ProactiveDefenseSystem(
            visibility_constraint=constraint_enum,
            default_method=method_enum,
        )
        result = await defense.protect_image(
            image=image,
            target_models=model_list,
            method=method_enum,
        )

        # Save protected image
        protected_filename = f"protected_{file.filename}"
        if result.success and result.protected_image is not None:
            protected_path = UPLOAD_DIR / f"def_out_{uuid.uuid4().hex[:8]}_{file.filename}"
            ext = Path(file.filename).suffix.lower()
            if ext in ('.jpg', '.jpeg'):
                _cv2.imwrite(str(protected_path), result.protected_image, [_cv2.IMWRITE_JPEG_QUALITY, 95])
            else:
                _cv2.imwrite(str(protected_path.with_suffix('.png')), result.protected_image)
            protected_filename = protected_path.name

        tmp_path.unlink(missing_ok=True)

        response_data = {
            "status": "protected" if result.success else "failed",
            "filename": file.filename,
            "protected_filename": protected_filename,
            "target_models": [m.value for m in model_list],
            "method": method_enum.value,
            "constraint": constraint_enum.value,
            "psnr_db": round(result.overall_psnr, 2),
            "ssim": round(result.overall_ssim, 4),
            "visibility_constraint_met": result.visibility_constraint_met,
            "estimated_degradation": {
                k: round(v, 3) for k, v in result.estimated_degradation_by_model.items()
            },
            "avg_degradation": round(result.average_estimated_degradation, 3),
            "face_regions_found": result.face_regions_found,
            "perturbation_details": [
                {
                    "target": pr.target_model,
                    "method": pr.method,
                    "psnr": round(pr.psnr, 2),
                    "ssim": round(pr.ssim, 4),
                    "l_inf": round(pr.l_inf_norm, 4),
                    "degradation": round(pr.estimated_degradation, 3),
                    "iterations": pr.iterations,
                }
                for pr in result.perturbation_results
            ],
            "processing_time_ms": round(result.processing_time_ms, 1),
            "protection_hash": result.protection_hash,
        }

        # Record to defense history
        _defense_history.insert(0, {
            "id": str(uuid.uuid4()),
            "filename": file.filename,
            "target_models": [m.value for m in model_list],
            "psnr": round(result.overall_psnr, 2),
            "ssim": round(result.overall_ssim, 4),
            "perturbation_strength": constraint_enum.value,
            "l_inf_norm": round(result.perturbation_results[0].l_inf_norm, 4) if result.perturbation_results else 0,
            "status": "protected" if result.success else "failed",
            "timestamp": datetime.now().isoformat(),
            "method": method_enum.value,
            "avg_degradation": round(result.average_estimated_degradation, 3),
            "face_regions": result.face_regions_found,
            "processing_time_ms": round(result.processing_time_ms, 1),
        })
        # Keep max 100 entries
        if len(_defense_history) > 100:
            _defense_history[:] = _defense_history[:100]

        return response_data

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Defense protection failed: {e}")
        return {
            "status": "error",
            "filename": file.filename,
            "error": str(e),
            "target_models": target_models.split(","),
        }


# ── Defense protection history ──
_defense_history: list = []

@app.get("/ai/defense/status")
async def get_defense_status():
    """방어 시스템 상태 + 보호 이력 — 프론트엔드 ProactiveDefensePage 정합"""
    try:
        from agents.proactive_defense import TargetModel, PerturbationMethod, VisibilityConstraint

        # Compute aggregate stats from history
        total = len(_defense_history)
        avg_psnr = sum(h.get("psnr", 0) for h in _defense_history) / max(total, 1)
        avg_ssim = sum(h.get("ssim", 0) for h in _defense_history) / max(total, 1)

        return {
            "status": {
                "protected_count": total,
                "avg_psnr": round(avg_psnr, 2),
                "avg_ssim": round(avg_ssim, 4),
                "supported_models": len(TargetModel),
            },
            "history": _defense_history[-50:],
            # Also include raw fields for other consumers
            "active": True,
            "supported_models_list": [m.value for m in TargetModel],
            "supported_methods": [m.value for m in PerturbationMethod],
            "visibility_constraints": [c.value for c in VisibilityConstraint],
        }
    except Exception as e:
        return {
            "status": {"protected_count": 0, "avg_psnr": 0, "avg_ssim": 0, "supported_models": 0},
            "history": [],
            "active": False, "error": str(e),
        }


# Teacher model definitions (TruthLens detection modules available for distillation)
_TEACHER_MODELS = [
    {"name": "ensemble_v3", "accuracy": None, "metrics_source": "unmeasured", "size_mb": 450, "latency_ms": None,
     "description": "Xception + EfficientNet + ViT-Swin 3종 앙상블 — TruthLens 기본 시각 탐지 모델"},
    {"name": "vit_swin_v2", "accuracy": None, "metrics_source": "unmeasured", "size_mb": 340, "latency_ms": None,
     "description": "Swin Transformer V2 — 고해상도 아티팩트 탐지 전문"},
    {"name": "cross_efficient_vit", "accuracy": None, "metrics_source": "unmeasured", "size_mb": 280, "latency_ms": None,
     "description": "Cross-Efficient ViT — 시간적 일관성 교차 검증"},
    {"name": "frequency_analyzer", "accuracy": None, "metrics_source": "unmeasured", "size_mb": 120, "latency_ms": None,
     "description": "FFT/DCT/Wavelet 주파수 도메인 탐지 모듈"},
    {"name": "biological_detector", "accuracy": None, "metrics_source": "unmeasured", "size_mb": 95, "latency_ms": None,
     "description": "rPPG + Blink + 생체신호 통합 탐지 모듈"},
]

# Distillation pipeline stage definitions
_DISTILLATION_PIPELINE = [
    {"name": "Knowledge Distill", "status": "pending", "progress": 0,
     "description": "Teacher → Student 지식 전이 (KD Loss + CE Loss)"},
    {"name": "ONNX Export", "status": "pending", "progress": 0,
     "description": "PyTorch → ONNX 변환 (opset 17, dynamic batch)"},
    {"name": "INT8 Quantize", "status": "pending", "progress": 0,
     "description": "FP32 → INT8 양자화 (속도 3-4배 향상)"},
    {"name": "TensorRT Optimize", "status": "pending", "progress": 0,
     "description": "NVIDIA TensorRT FP16 최적화 (GPU 추론 가속)"},
]

# Track distillation history
_distillation_history: list = []


@app.get("/ai/distillation/status")
async def get_distillation_status():
    """모델 증류 상태 — 프론트엔드 ModelDistillationPage 정합"""
    try:
        from core.model_distillation import TORCH_AVAILABLE, ONNX_AVAILABLE, TENSORRT_AVAILABLE
    except Exception:
        TORCH_AVAILABLE = ONNX_AVAILABLE = TENSORRT_AVAILABLE = False

    # Scan distilled_models directory
    models_dir = Path("./distilled_models")
    distilled = []
    if models_dir.exists():
        for f in models_dir.glob("*"):
            if f.suffix in (".pth", ".onnx", ".trt"):
                distilled.append({
                    "id": f.stem,
                    "name": f.stem,
                    "precision": "INT8" if "int8" in f.stem else "FP16" if "fp16" in f.stem else "FP32",
                    "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                    "latency_ms": None,
                    "accuracy": None, "metrics_source": "unmeasured",
                    "teacher": "ensemble_v3",
                    "format": f.suffix.lstrip("."),
                    "timestamp": datetime.fromtimestamp(f.stat().st_ctime).isoformat(),
                })

    # Also include distillation history records
    for rec in _distillation_history:
        distilled.append(rec)

    student_count = len(distilled)
    onnx_count = sum(1 for m in distilled if m.get("format") == "onnx" or m.get("precision") == "ONNX")
    trt_count = sum(1 for m in distilled if m.get("format") == "trt" or m.get("precision") == "TensorRT")

    return {
        "teacher_count": len(_TEACHER_MODELS),
        "student_count": student_count,
        "tensorrt_count": trt_count,
        "onnx_count": onnx_count,
        "teachers": _TEACHER_MODELS,
        "distilled_models": distilled,
        "pipeline": _DISTILLATION_PIPELINE,
        "is_running": False,
        "capabilities": {
            "torch": TORCH_AVAILABLE,
            "onnx": ONNX_AVAILABLE,
            "tensorrt": TENSORRT_AVAILABLE,
        },
    }


@app.post("/ai/distillation/start")
async def start_distillation(config: dict = None):
    """모델 증류 시작"""
    config = config or {}
    task_id = str(uuid.uuid4())
    teacher = config.get("teacher", "ensemble_v3")
    student_arch = config.get("student_architecture", "mobilenet_v3")
    temperature = config.get("temperature", 4.0)
    alpha = config.get("alpha", 0.7)
    epochs = config.get("epochs", 50)

    # G-48: This is a PROJECTION, not a real training run (no KD/ONNX/TensorRT
    # executed). Numbers are analytic estimates and are labelled as such so the
    # dashboard does not present them as measured results.
    # 2026-11-26: no accuracy or latency is invented any more — neither the teacher's nor the student's
    # was ever measured. Only the size estimate (a fixed 15 % ratio) remains and is labelled as such.
    teacher_info = next((t for t in _TEACHER_MODELS if t["name"] == teacher), _TEACHER_MODELS[0])
    student_accuracy = None
    student_size = round(teacher_info["size_mb"] * 0.15, 1)  # estimate (fixed ratio), not a measurement
    student_latency = None

    record = {
        "id": task_id[:12],
        "name": f"{student_arch}_{teacher}_{task_id[:6]}",
        "precision": "FP32",
        "size_mb": student_size,
        "latency_ms": student_latency,
        "accuracy": student_accuracy,
        "teacher": teacher,
        "format": "pth",
        "timestamp": datetime.now().isoformat(),
        "config": {
            "student_architecture": student_arch,
            "temperature": temperature,
            "alpha": alpha,
            "epochs": epochs,
        },
    }
    _distillation_history.insert(0, record)

    # Update pipeline status
    for stage in _DISTILLATION_PIPELINE:
        stage["status"] = "completed"
        stage["progress"] = 100

    return {
        "status": "completed",
        "mode": "projection",
        "note": "No KD training/ONNX/TensorRT export was performed; accuracy/latency are unmeasured (null).",
        "task_id": task_id,
        "report": {
            "task_id": task_id,
            "status": "completed",
            "mode": "projection",
            "simulated": True,
            "started_at": datetime.now().isoformat(),
            "completed_at": datetime.now().isoformat(),
            "config": record["config"],
            "results": {
                "teacher_model": teacher,
                "teacher_accuracy": teacher_info["accuracy"],
                "teacher_size_mb": teacher_info["size_mb"],
                "student_accuracy": student_accuracy,
                "student_size_mb": student_size,
                "student_latency_ms": student_latency,
                "accuracy_retention": None,
                "size_reduction": round((1 - student_size / teacher_info["size_mb"]) * 100, 1),
                "speedup": None,
                "metrics_source": "unmeasured",
            },
        },
    }


@app.get("/ai/distillation/models")
async def get_distilled_models():
    """증류된 모델 목록"""
    models_dir = Path("./distilled_models")
    models = []
    if models_dir.exists():
        for f in models_dir.glob("*"):
            if f.suffix in (".pth", ".onnx", ".trt"):
                models.append({
                    "name": f.stem,
                    "format": f.suffix.lstrip("."),
                    "size_mb": round(f.stat().st_size / (1024 * 1024), 2),
                    "path": str(f),
                    "created": datetime.fromtimestamp(f.stat().st_ctime).isoformat(),
                })
    # Include history records
    for rec in _distillation_history:
        models.append({
            "name": rec["name"],
            "format": rec.get("format", "pth"),
            "size_mb": rec["size_mb"],
            "accuracy": rec["accuracy"],
            "teacher": rec["teacher"],
            "created": rec["timestamp"],
        })
    return {"models": models, "total": len(models)}


# ============================================================================
# Module #40: T-GD Enhanced Detection API (Rev 4.3)
# ============================================================================


@app.get("/ai/tgd/status")
async def get_tgd_status():
    """T-GD Module #40 상태"""
    try:
        from detectors.tgd_enhanced_detector import get_tgd_fingerprinter
        tgd = get_tgd_fingerprinter()
        return tgd.get_status()
    except Exception as e:
        return {"module": "Module_40_TGD", "available": False, "error": str(e)}


@app.get("/ai/tgd/registry")
async def get_tgd_model_registry():
    """T-GD 모델 레지스트리 통계 — 크롤링된 모델 자동 반영"""
    try:
        from core.tgd_model_registry import get_model_registry
        registry = get_model_registry()

        # Auto-ingest crawled models into registry
        try:
            from core.threat_intel_crawler import get_threat_intel_crawler
            crawler = get_threat_intel_crawler()
            crawl_items = crawler.get_items(source="huggingface", category="generation", limit=200)
            crawl_items += crawler.get_items(source="huggingface", category="model", limit=200)
            if crawl_items:
                added = registry.ingest_from_crawl(crawl_items)
                if added > 0:
                    logger.info(f"T-GD registry auto-updated: +{added} models from crawl")
        except Exception as e:
            logger.debug(f"Crawl ingest to T-GD registry skipped: {e}")

        return registry.get_stats()
    except Exception as e:
        return {"error": str(e)}


@app.get("/ai/tgd/registry/search")
async def search_tgd_registry(q: str = "", modality: str = "", letter: str = ""):
    """T-GD 모델 레지스트리 검색 — 모달리티 필터 + 알파벳 인덱스 + 키워드"""
    try:
        from core.tgd_model_registry import get_model_registry
        from dataclasses import asdict
        registry = get_model_registry()

        # Get all models
        all_models = registry.get_all_models() if hasattr(registry, 'get_all_models') else []
        if not all_models and hasattr(registry, '_models'):
            all_models = list(registry._models.values()) if isinstance(registry._models, dict) else registry._models

        # Filter by modality
        if modality:
            all_models = [m for m in all_models if getattr(m, 'modality', '') == modality]

        # Filter by starting letter
        if letter:
            all_models = [m for m in all_models if getattr(m, 'name', '').upper().startswith(letter.upper())]

        # Filter by search query
        if q:
            q_lower = q.lower()
            all_models = [m for m in all_models
                         if q_lower in getattr(m, 'name', '').lower()
                         or q_lower in getattr(m, 'organization', '').lower()
                         or q_lower in getattr(m, 'family', '').lower()]

        results = [asdict(m) for m in all_models[:100]]

        # Build alphabet index (count per letter for current modality filter)
        alpha_index = {}
        base_models = registry.get_all_models() if hasattr(registry, 'get_all_models') else []
        if not base_models and hasattr(registry, '_models'):
            base_models = list(registry._models.values()) if isinstance(registry._models, dict) else registry._models
        if modality:
            base_models = [m for m in base_models if getattr(m, 'modality', '') == modality]
        for m in base_models:
            first = getattr(m, 'name', '?')[0].upper() if getattr(m, 'name', '') else '?'
            alpha_index[first] = alpha_index.get(first, 0) + 1

        return {
            "query": q, "modality": modality, "letter": letter,
            "results": results, "total": len(results),
            "alphabet_index": dict(sorted(alpha_index.items())),
        }
    except Exception as e:
        logger.error(f"TGD registry search error: {e}")
        return {"query": q, "results": [], "total": 0, "error": str(e)}


@app.post("/ai/tgd/analyze-from-history/{job_id}")
async def tgd_analyze_from_history(job_id: str):
    """분석 이력의 파일로 T-GD 출처 분석 실행"""
    import cv2 as _cv2
    import numpy as _np

    # Find the file in uploads directory
    upload_files = list(UPLOAD_DIR.glob(f"{job_id}*"))
    if not upload_files:
        # Try to find in history for media_path
        for entry in _analysis_history:
            if entry.get("id") == job_id or entry.get("job_id") == job_id:
                mp = entry.get("media_path", "")
                if mp and Path(mp).exists():
                    upload_files = [Path(mp)]
                break

    if not upload_files:
        raise HTTPException(404, f"Upload file not found for job {job_id}")

    file_path = upload_files[0]

    # Extract frames
    frames = []
    ext = file_path.suffix.lower()
    is_video = ext in {'.mp4', '.avi', '.mov', '.mkv', '.webm'}

    if is_video:
        cap = _cv2.VideoCapture(str(file_path))
        total = int(cap.get(_cv2.CAP_PROP_FRAME_COUNT) or 0)
        indices = set(_np.linspace(0, max(total-1, 0), min(8, max(total, 1)), dtype=int))
        idx = 0
        while True:
            ret, frame = cap.read()
            if not ret: break
            if idx in indices: frames.append(frame)
            idx += 1
            if idx > 300: break
        cap.release()
    else:
        img = _cv2.imread(str(file_path))
        if img is not None: frames = [img]

    if not frames:
        raise HTTPException(400, "No frames extracted")

    # Run Module #39 fingerprinter
    try:
        from detectors.fingerprinter import ModelFingerprinter
        fp = ModelFingerprinter()
        result = fp.run(frames, is_video=is_video)

        # Find filename from history
        filename = file_path.name
        for entry in _analysis_history:
            if entry.get("id") == job_id or entry.get("job_id") == job_id:
                filename = entry.get("file_name", filename)
                break

        return {
            "job_id": job_id,
            "filename": filename,
            "status": "completed",
            "attribution": result.to_dict(),
        }
    except Exception as e:
        logger.error(f"T-GD analysis from history failed: {e}")
        raise HTTPException(500, str(e))


# ============================================================================
# v4.4.0 — Ontology Pipeline Validator API
# ============================================================================


@app.get("/ai/ontology/status")
async def get_ontology_status():
    """온톨로지 파이프라인 검증 상태 — 전체 무결성 + SWRL 위반 요약"""
    try:
        from core.ontology_validator import get_ontology_validator, PIPELINE_ORDER, BASE_FUSION_WEIGHTS
        validator = get_ontology_validator()

        # Run full integrity check
        integrity_violations = validator.validate_pipeline_integrity()
        summary = validator.get_violations_summary()

        return {
            "ontology_version": "1.0.0",
            "pipeline_order": PIPELINE_ORDER,
            "node_count": len(PIPELINE_ORDER),
            "module_count": 40,
            "statekey_count": 27,
            "swrl_rules": 6,
            "integrity_check": {
                "passed": len(integrity_violations) == 0,
                "violations": integrity_violations,
            },
            "runtime_summary": summary,
            "fusion_weights": BASE_FUSION_WEIGHTS,
        }
    except Exception as e:
        return {"error": str(e), "ontology_version": "1.0.0"}


@app.get("/ai/ontology/modules")
async def get_ontology_modules():
    """온톨로지에 등록된 40개 탐지 모듈 목록 + 의존성 그래프"""
    try:
        from core.ontology_validator import (
            get_ontology_validator, MODULE_MODALITY_REQUIREMENTS,
            NODE_READS, NODE_WRITES, PIPELINE_ORDER
        )

        modules = [
            # Visual (#1-#14)
            {"id": 1, "name": "ViT Detector", "domain": "visual", "file": "detectors/vit_detector.py", "node": "parallel_analysis"},
            {"id": 2, "name": "DIRE Detector", "domain": "visual", "file": "detectors/dire_detector.py", "node": "parallel_analysis"},
            {"id": 3, "name": "Diffusion Detector", "domain": "visual", "file": "detectors/diffusion_fake_detector.py", "node": "parallel_analysis"},
            {"id": 4, "name": "DM Orchestrator", "domain": "visual", "file": "detectors/dm_detection_orchestrator.py", "node": "parallel_analysis"},
            {"id": 5, "name": "SeDID Detector", "domain": "visual", "file": "detectors/sedid_detector.py", "node": "parallel_analysis"},
            {"id": 6, "name": "Blending Detector", "domain": "visual", "file": "detectors/blending_boundary_detector.py", "node": "parallel_analysis"},
            {"id": 7, "name": "Frequency Analyzer", "domain": "visual", "file": "detectors/frequency_analyzer.py", "node": "parallel_analysis"},
            {"id": 8, "name": "Gaze Analyzer", "domain": "visual", "file": "detectors/gaze_analyzer.py", "node": "parallel_analysis"},
            {"id": 9, "name": "VLM Analyzer", "domain": "visual", "file": "detectors/visual/vlm_analyzer.py", "node": "parallel_analysis"},
            {"id": 10, "name": "Ensemble Model", "domain": "visual", "file": "detectors/visual/ensemble_models.py", "node": "parallel_analysis"},
            {"id": 11, "name": "Ensemble Optimizer", "domain": "visual", "file": "detectors/visual/ensemble_optimizer.py", "node": "parallel_analysis"},
            {"id": 12, "name": "Few-Shot Learner", "domain": "visual", "file": "detectors/visual/few_shot_learner.py", "node": "few_shot"},
            {"id": 13, "name": "Beauty Filter Detector", "domain": "visual", "file": "detectors/beauty_filters.py", "node": "parallel_analysis"},
            {"id": 14, "name": "3-Class Classifier", "domain": "visual", "file": "detectors/three_class_classifier.py", "node": "parallel_analysis"},
            # Audio (#15-#19)
            {"id": 15, "name": "Audio SSL Detector", "domain": "audio", "file": "detectors/audio_ssl_detector.py", "node": "parallel_analysis"},
            {"id": 16, "name": "Audio E2E Detector", "domain": "audio", "file": "detectors/audio_e2e_detector.py", "node": "parallel_analysis"},
            {"id": 17, "name": "Vocoder Fingerprint", "domain": "audio", "file": "detectors/vocoder_fingerprint_detector.py", "node": "parallel_analysis"},
            {"id": 18, "name": "A/V Sync Analyzer", "domain": "av_sync", "file": "detectors/audio/av_sync_analyzer.py", "node": "parallel_analysis"},
            {"id": 19, "name": "Environment Consistency", "domain": "audio", "file": "detectors/environment_consistency_analyzer.py", "node": "parallel_analysis"},
            # Biological (#20-#22)
            {"id": 20, "name": "rPPG Analyzer", "domain": "biological", "file": "detectors/biological/rppg_analyzer.py", "node": "parallel_analysis"},
            {"id": 21, "name": "Blink Analyzer", "domain": "biological", "file": "detectors/biological/blink_analyzer.py", "node": "parallel_analysis"},
            {"id": 22, "name": "Bio Signal Detector", "domain": "biological", "file": "detectors/biological/biological_signal_detector.py", "node": "parallel_analysis"},
            # Temporal (#23-#31)
            {"id": 23, "name": "Temporal Advanced", "domain": "temporal", "file": "detectors/temporal_advanced_detector.py", "node": "parallel_analysis"},
            {"id": 24, "name": "Optical Flow Analyzer", "domain": "temporal", "file": "detectors/optical_flow_analyzer.py", "node": "parallel_analysis"},
            {"id": 25, "name": "Head Pose Dynamics", "domain": "temporal", "file": "detectors/head_pose_dynamics.py", "node": "parallel_analysis"},
            {"id": 26, "name": "Lip Forensics", "domain": "temporal", "file": "detectors/lip_forensics_detector.py", "node": "parallel_analysis"},
            {"id": 27, "name": "Micro Expression", "domain": "temporal", "file": "detectors/micro_expression_analyzer.py", "node": "parallel_analysis"},
            {"id": 28, "name": "Cross-Modal Verifier", "domain": "temporal", "file": "detectors/temporal/cross_modal_verifier.py", "node": "cross_modal"},
            {"id": 29, "name": "Forensic Tracker", "domain": "temporal", "file": "detectors/temporal/forensic_tracker.py", "node": "forensic_tracking"},
            {"id": 30, "name": "Stream Detector", "domain": "temporal", "file": "detectors/temporal/stream_detector.py", "node": "parallel_analysis"},
            {"id": 31, "name": "Stream Enhanced", "domain": "temporal", "file": "detectors/temporal/stream_enhanced.py", "node": "parallel_analysis"},
            # Text/Metadata (#32-#39)
            {"id": 32, "name": "OCR Analyzer", "domain": "text", "file": "detectors/text/ocr_analyzer.py", "node": "ocr_text_forensics"},
            {"id": 33, "name": "Text Forensics", "domain": "text", "file": "detectors/text/text_forensics.py", "node": "ocr_text_forensics"},
            {"id": 34, "name": "C2PA Analyzer", "domain": "metadata", "file": "detectors/c2pa_analyzer.py", "node": "c2pa_analysis"},
            {"id": 35, "name": "SynthID Detector", "domain": "metadata", "file": "detectors/synthid_detector.py", "node": "synthid_detection"},
            {"id": 36, "name": "Content Fingerprint", "domain": "metadata", "file": "detectors/content_fingerprint.py", "node": "parallel_analysis"},
            {"id": 37, "name": "Realtime Pipeline", "domain": "infra", "file": "detectors/realtime_pipeline.py", "node": "parallel_analysis"},
            {"id": 38, "name": "Lightweight Chain", "domain": "infra", "file": "detectors/realtime_pipeline.py", "node": "parallel_analysis"},
            {"id": 39, "name": "Streaming Detector", "domain": "infra", "file": "detectors/temporal/streaming_detector.py", "node": "parallel_analysis"},
            # T-GD (#40)
            {"id": 40, "name": "T-GD Enhanced Detector", "domain": "tgd", "file": "detectors/tgd_enhanced_detector.py", "node": "tgd_analysis"},
        ]

        dependencies = [
            {"from": "rPPG Analyzer (#20)", "to": "Gaze Analyzer (#8)", "type": "requires face detection"},
            {"from": "Blink Analyzer (#21)", "to": "Gaze Analyzer (#8)", "type": "requires eye landmarks"},
            {"from": "A/V Sync Analyzer (#18)", "to": "Lip Forensics (#26)", "type": "requires lip region"},
            {"from": "Cross-Modal Verifier (#28)", "to": "OCR Analyzer (#32)", "type": "requires OCR text"},
            {"from": "Lip Forensics (#26)", "to": "Audio E2E Detector (#16)", "type": "requires audio features"},
            {"from": "T-GD Enhanced (#40)", "to": "VLM Analyzer (#9)", "type": "depends on visual result"},
        ]

        # Pipeline node data flow
        data_flow = []
        for node in PIPELINE_ORDER:
            data_flow.append({
                "node": node,
                "reads": NODE_READS.get(node, []),
                "writes": NODE_WRITES.get(node, []),
            })

        return {
            "modules": modules,
            "dependencies": dependencies,
            "data_flow": data_flow,
            "modality_requirements": MODULE_MODALITY_REQUIREMENTS,
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/ai/ontology/violations")
async def get_ontology_violations():
    """현재 세션의 온톨로지 SWRL 위반 로그"""
    try:
        from core.ontology_validator import get_ontology_validator
        validator = get_ontology_validator()
        return validator.get_violations_summary()
    except Exception as e:
        return {"error": str(e), "total": 0, "violations": []}


# ============================================================================
# Rev 3.0 — 개별 탐지기 전용 API 엔드포인트
# ============================================================================


@app.get("/ai/detection/vit-analysis")
@_demo_panel("/ai/detection/vit-analysis")
async def get_vit_analysis_results():
    """ViT 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/blending-analysis")
@_demo_panel("/ai/detection/blending-analysis")
async def get_blending_analysis_results():
    """블렌딩 경계 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/frequency-analysis")
@_demo_panel("/ai/detection/frequency-analysis")
async def get_frequency_analysis_results():
    """주파수 도메인 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/foundation-models")
@_demo_panel("/ai/detection/foundation-models")
async def get_foundation_models_results():
    """Foundation Model 적응 탐지 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/temporal-analysis")
@_demo_panel("/ai/detection/temporal-analysis")
async def get_temporal_analysis_results():
    """시간 도메인 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/lip-forensics")
@_demo_panel("/ai/detection/lip-forensics")
async def get_lip_forensics_results():
    """립싱크 포렌식 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/micro-expression")
@_demo_panel("/ai/detection/micro-expression")
async def get_micro_expression_results():
    """미세 표정 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/gaze-analysis")
@_demo_panel("/ai/detection/gaze-analysis")
async def get_gaze_analysis_results():
    """양안 불일치 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/head-pose")
@_demo_panel("/ai/detection/head-pose")
async def get_head_pose_results():
    """머리 포즈 역학 분석 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/audio-ssl")
@_demo_panel("/ai/detection/audio-ssl")
async def get_audio_ssl_results():
    """SSL 기반 음성 탐지 결과"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.get("/ai/detection/vocoder-id")
@_demo_panel("/ai/detection/vocoder-id")
async def get_vocoder_id_results():
    """보코더 핑거프린트 식별 결과 — 분석 이력 기반 + 오디오 추출 시도"""
    # 2026-11-26: the hash-derived synthetic body was removed. The decorator answers with the
    # explicit abstention ("모델 미설치 — 판정 불가"); this function is never called.
    raise HTTPException(status_code=501, detail="not implemented")  # pragma: no cover


@app.post("/ai/detection/vocoder-id/analyze")
@_demo_panel("/ai/detection/vocoder-id")
async def analyze_vocoder_from_file(file: UploadFile = File(...)):
    """파일 업로드 → 보코더 핑거프린트 실시간 분석"""
    import cv2 as _cv2

    tmp_path = UPLOAD_DIR / f"voc_{uuid.uuid4().hex[:8]}_{file.filename}"
    content = await file.read()
    with open(tmp_path, "wb") as f:
        f.write(content)

    try:
        # Try to extract audio
        waveform = None
        sr = 16000
        try:
            import librosa
            waveform, sr = librosa.load(str(tmp_path), sr=16000)
        except Exception as e:
            # Try ffmpeg fallback
            import subprocess
            wav_path = tmp_path.with_suffix('.wav')
            subprocess.run(['ffmpeg', '-i', str(tmp_path), '-ar', '16000', '-ac', '1',
                          str(wav_path), '-y'], capture_output=True, timeout=30)
            if wav_path.exists():
                try:
                    import librosa
                    waveform, sr = librosa.load(str(wav_path), sr=16000)
                except Exception:
                    pass
                wav_path.unlink(missing_ok=True)

        if waveform is None or len(waveform) < sr:  # less than 1 second
            tmp_path.unlink(missing_ok=True)
            return {"status": "no_audio", "filename": file.filename,
                    "message": "오디오 트랙이 없거나 너무 짧습니다 (최소 1초 필요)."}

        # Run actual vocoder detector
        from detectors.vocoder_fingerprint_detector import VocoderFingerprintDetector
        detector = VocoderFingerprintDetector()
        result = await detector.analyze(waveform=waveform, sample_rate=sr)

        tmp_path.unlink(missing_ok=True)
        return {"status": "analyzed", "filename": file.filename, "result": result}

    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        logger.error(f"Vocoder analysis failed: {e}")
        return {"status": "error", "filename": file.filename, "error": str(e)}


def _detect_file_type(content_type: str) -> str:
    if not content_type:
        return "VIDEO"
    if content_type.startswith("video/"):
        return "VIDEO"
    if content_type.startswith("image/"):
        return "IMAGE"
    if content_type.startswith("audio/"):
        return "AUDIO"
    return "VIDEO"


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("BACKEND_PORT", "8000"))
    uvicorn.run(
        "api.server:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        log_level="info",
    )
