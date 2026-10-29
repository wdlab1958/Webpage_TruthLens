"""
core/auth.py — Phase 0-1: JWT 인증 강제 + RBAC(ADMIN/ANALYST/VIEWER)

점검결과 C-01(인증 미적용) 해소.

설계 원칙 (fail-closed):
  * 화이트리스트(PUBLIC_PATHS)에 없는 모든 HTTP 경로는 유효한 JWT(또는 등록된 API Key)가 필요하다.
  * 권한 매트릭스(PERMISSION_RULES)에 명시되지 않은 쓰기 요청(POST/PUT/PATCH/DELETE)은 ADMIN 전용이다.
  * 명시되지 않은 읽기 요청(GET/HEAD)은 VIEWER 이상이면 허용된다.
  * 토큰 부재 → 401, 위조/만료 토큰 → 401, 권한 부족 → 403.

비밀키:
  TRUTHLENS_JWT_SECRET 환경변수 → 없으면 logs/.jwt_secret(0600)에 생성·영속.

비밀번호:
  PBKDF2-HMAC-SHA256(260k iters). 기존 평문 비밀번호는 최초 로그인 성공 시 해시로 이전된다.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import jwt
from loguru import logger

# ─────────────────────────────────────────────────────────────────────
# Roles
# ─────────────────────────────────────────────────────────────────────
ROLE_RANK: Dict[str, int] = {"VIEWER": 1, "ANALYST": 2, "ADMIN": 3}
VALID_ROLES = tuple(ROLE_RANK.keys())
DEFAULT_REGISTER_ROLE = os.getenv("TRUTHLENS_DEFAULT_REGISTER_ROLE", "ANALYST").upper()
if DEFAULT_REGISTER_ROLE not in ROLE_RANK:
    DEFAULT_REGISTER_ROLE = "ANALYST"

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "truthlens-ai-core"
JWT_EXPIRES_MIN = int(os.getenv("TRUTHLENS_JWT_EXPIRES_MIN", "720"))  # 12h


class AuthError(Exception):
    """Raised for 401-class failures."""

    def __init__(self, message: str, code: str = "unauthorized"):
        super().__init__(message)
        self.code = code


# ─────────────────────────────────────────────────────────────────────
# Secret handling
# ─────────────────────────────────────────────────────────────────────
_SECRET_CACHE: Optional[str] = None


def _secret_file() -> Path:
    # services/ai-core/src/core/auth.py → repo root is parents[4]
    root = Path(__file__).resolve().parents[4]
    return root / "logs" / ".jwt_secret"


def get_jwt_secret() -> str:
    global _SECRET_CACHE
    if _SECRET_CACHE:
        return _SECRET_CACHE
    env = os.getenv("TRUTHLENS_JWT_SECRET", "").strip()
    if env:
        _SECRET_CACHE = env
        return env
    path = _secret_file()
    try:
        if path.exists():
            val = path.read_text(encoding="utf-8").strip()
            if len(val) >= 32:
                _SECRET_CACHE = val
                return val
        path.parent.mkdir(parents=True, exist_ok=True)
        val = secrets.token_urlsafe(48)
        path.write_text(val, encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
        logger.warning(f"TRUTHLENS_JWT_SECRET not set — generated and persisted secret at {path}")
        _SECRET_CACHE = val
        return val
    except Exception as e:  # pragma: no cover - extremely unlikely
        logger.error(f"Could not persist JWT secret ({e}); using process-local secret")
        _SECRET_CACHE = secrets.token_urlsafe(48)
        return _SECRET_CACHE


# ─────────────────────────────────────────────────────────────────────
# Password hashing (PBKDF2, stdlib only)
# ─────────────────────────────────────────────────────────────────────
_PBKDF2_ITER = 260_000
_HASH_PREFIX = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITER)
    return "$".join([
        _HASH_PREFIX,
        str(_PBKDF2_ITER),
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(dk).decode("ascii"),
    ])


def is_hashed(stored: Optional[str]) -> bool:
    return bool(stored) and str(stored).startswith(_HASH_PREFIX + "$")


def verify_password(password: str, stored: Optional[str]) -> bool:
    """Verify a password against a stored hash. Legacy plaintext is accepted
    (constant-time compare) so that existing accounts can be migrated."""
    if stored is None or password is None:
        return False
    if not is_hashed(stored):
        return hmac.compare_digest(str(stored).encode("utf-8"), str(password).encode("utf-8"))
    try:
        _, iters, salt_b64, dk_b64 = str(stored).split("$", 3)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(dk_b64)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iters))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────
# JWT
# ─────────────────────────────────────────────────────────────────────
def create_access_token(user: Dict, expires_min: Optional[int] = None) -> str:
    now = int(time.time())
    exp = now + 60 * int(expires_min or JWT_EXPIRES_MIN)
    payload = {
        "sub": str(user["id"]),
        "email": user.get("email", ""),
        "name": user.get("name", ""),
        "role": str(user.get("role", "VIEWER")).upper(),
        "iss": JWT_ISSUER,
        "iat": now,
        "exp": exp,
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict:
    try:
        return jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "sub", "iat"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthError("Token expired", code="token_expired")
    except jwt.InvalidTokenError as e:
        raise AuthError(f"Invalid token: {e}", code="token_invalid")


# ─────────────────────────────────────────────────────────────────────
# Public (unauthenticated) paths
# ─────────────────────────────────────────────────────────────────────
PUBLIC_EXACT = {
    "/", "/health", "/health/modules", "/metrics",
    "/auth/login", "/auth/register", "/auth/request-code", "/auth/verify-code",
    "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect",
}
PUBLIC_PREFIXES = ("/static/",)


def is_public_path(path: str) -> bool:
    if path in PUBLIC_EXACT:
        return True
    return any(path.startswith(p) for p in PUBLIC_PREFIXES)


# ─────────────────────────────────────────────────────────────────────
# Permission matrix
#   (methods, path-regex, minimum role).  First match wins.
#   Unmatched GET/HEAD → VIEWER.  Unmatched write → ADMIN (fail-closed).
# ─────────────────────────────────────────────────────────────────────
_R = re.compile
PERMISSION_RULES: List[Tuple[Tuple[str, ...], re.Pattern, str]] = [
    # --- self-service (any authenticated user) ---
    (("GET",), _R(r"^/users/me$"), "VIEWER"),
    (("GET", "PUT"), _R(r"^/users/me/api-key$"), "VIEWER"),
    (("PUT",), _R(r"^/users/me/password$"), "VIEWER"),
    (("GET",), _R(r"^/organizations/me(/quota)?$"), "VIEWER"),
    (("POST",), _R(r"^/auth/logout$"), "VIEWER"),

    # --- user / org administration ---
    (("GET", "POST"), _R(r"^/users$"), "ADMIN"),
    (("GET", "PUT", "DELETE"), _R(r"^/users/[^/]+(/.*)?$"), "ADMIN"),
    (("GET",), _R(r"^/organizations$"), "ADMIN"),
    (("POST",), _R(r"^/organizations$"), "ADMIN"),
    (("PUT", "DELETE"), _R(r"^/organizations/[^/]+(/.*)?$"), "ADMIN"),

    # --- detection / analysis (ANALYST) ---
    (("POST",), _R(r"^/detect/.*$"), "ANALYST"),
    (("GET",), _R(r"^/detect/status/.*$"), "VIEWER"),
    (("POST", "PUT"), _R(r"^/ai/detect/history(/.*)?$"), "ANALYST"),
    (("DELETE",), _R(r"^/ai/detect/history(/.*)?$"), "ADMIN"),
    (("POST",), _R(r"^/report/generate/.*$"), "ANALYST"),
    (("POST",), _R(r"^/compliance/report$"), "ANALYST"),
    (("POST",), _R(r"^/ai/realtime/(select-model|start|stop|analyze-frame|landmarks)$"), "ANALYST"),
    (("POST",), _R(r"^/ai/fingerprinter/analyze$"), "ANALYST"),
    (("POST",), _R(r"^/ai/fingerprint-db/search$"), "ANALYST"),
    (("POST",), _R(r"^/ai/tgd/analyze-from-history/.*$"), "ANALYST"),
    (("POST",), _R(r"^/ai/forensic-report/export$"), "ANALYST"),
    (("POST",), _R(r"^/ai/mc-fusion/simulate$"), "ANALYST"),
    (("POST",), _R(r"^/ai/agents/benchmark$"), "ANALYST"),
    (("POST",), _R(r"^/ai/multi-agent/rag/query$"), "ANALYST"),
    (("POST",), _R(r"^/ai/detection/vocoder-id/analyze$"), "ANALYST"),
    (("POST",), _R(r"^/ai/defense/protect$"), "ANALYST"),

    # --- configuration & privileged operations (ADMIN) ---
    (("PUT",), _R(r"^/ai/.*/config$"), "ADMIN"),
    (("POST",), _R(r"^/ai/ollama/pull$"), "ADMIN"),
    (("DELETE",), _R(r"^/ai/ollama/models/.*$"), "ADMIN"),
    (("POST",), _R(r"^/ai/inference/switch$"), "ADMIN"),
    (("POST",), _R(r"^/ai/mc-fusion/apply$"), "ADMIN"),
    (("POST",), _R(r"^/ai/multi-agent/(dspy/optimize|rag/rebuild)$"), "ADMIN"),
    (("POST",), _R(r"^/ai/distillation/start$"), "ADMIN"),
    (("POST",), _R(r"^/ai/threat-intel/crawl(/.*)?$"), "ADMIN"),
    (("POST",), _R(r"^/ai/fingerprint-db/register$"), "ADMIN"),
    (("POST",), _R(r"^/ai/adag/run$"), "ADMIN"),
]

_READ_METHODS = ("GET", "HEAD")


def required_role(method: str, path: str) -> str:
    """Return the minimum role required for (method, path)."""
    m = method.upper()
    for methods, pattern, role in PERMISSION_RULES:
        if m in methods and pattern.match(path):
            return role
    return "VIEWER" if m in _READ_METHODS else "ADMIN"


def is_allowed(user_role: str, method: str, path: str) -> Tuple[bool, str]:
    need = required_role(method, path)
    have = ROLE_RANK.get(str(user_role).upper(), 0)
    return have >= ROLE_RANK[need], need


# ─────────────────────────────────────────────────────────────────────
# Principal resolution (JWT bearer or API key)
# ─────────────────────────────────────────────────────────────────────
@dataclass
class Principal:
    id: str
    email: str
    name: str
    role: str
    auth_method: str  # "jwt" | "api_key"

    def as_dict(self) -> Dict:
        return {"id": self.id, "email": self.email, "name": self.name,
                "role": self.role, "auth_method": self.auth_method}


UserLookup = Callable[[str], Optional[Dict]]
ApiKeyLookup = Callable[[str], Optional[Dict]]

_user_lookup: Optional[UserLookup] = None
_api_key_lookup: Optional[ApiKeyLookup] = None


def configure(user_lookup: UserLookup, api_key_lookup: ApiKeyLookup) -> None:
    """Inject store accessors (server.py owns the user store)."""
    global _user_lookup, _api_key_lookup
    _user_lookup = user_lookup
    _api_key_lookup = api_key_lookup


def _principal_from_user(user: Dict, method: str) -> Principal:
    return Principal(
        id=str(user.get("id")), email=str(user.get("email", "")),
        name=str(user.get("name", "")), role=str(user.get("role", "VIEWER")).upper(),
        auth_method=method,
    )


def resolve_principal(authorization: Optional[str], api_key: Optional[str]) -> Principal:
    """Resolve the caller from headers. Raises AuthError on failure."""
    if authorization:
        parts = authorization.strip().split(None, 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise AuthError("Malformed Authorization header", code="token_invalid")
        token = parts[1].strip()
        claims = decode_access_token(token)
        user = _user_lookup(claims["sub"]) if _user_lookup else None
        if not user:
            raise AuthError("Token subject no longer exists", code="user_not_found")
        if user.get("isActive") is False:
            raise AuthError("User is deactivated", code="user_inactive")
        # Role is always taken from the live store (role changes take effect immediately)
        return _principal_from_user(user, "jwt")

    if api_key:
        user = _api_key_lookup(api_key.strip()) if _api_key_lookup else None
        if not user:
            raise AuthError("Invalid API key", code="api_key_invalid")
        if user.get("isActive") is False:
            raise AuthError("User is deactivated", code="user_inactive")
        return _principal_from_user(user, "api_key")

    raise AuthError("Authentication required", code="missing_credentials")


def permission_matrix_doc() -> List[Dict]:
    """Machine-readable permission matrix (served by /auth/permissions, used in docs)."""
    return [
        {"methods": list(m), "path_pattern": p.pattern, "min_role": r}
        for m, p, r in PERMISSION_RULES
    ]
