"""
security.py - Security hardening middleware for TruthLens Rev2.0

Implements:
1. Rate limiting per API key / IP
2. Input validation and sanitization
3. Security headers
4. Request size limits
5. File type validation
"""
import time
import hashlib
import re
from collections import defaultdict
from typing import Dict, Optional, Tuple
from loguru import logger
from pathlib import Path

# Allowed MIME types for upload
ALLOWED_MIME_TYPES = {
    "video/mp4", "video/avi", "video/quicktime", "video/x-matroska", "video/webm",
    "image/jpeg", "image/png", "image/gif", "image/webp",
    "audio/mpeg", "audio/wav", "audio/ogg", "audio/flac",
}

# File magic bytes for validation
FILE_SIGNATURES = {
    b'\xff\xd8\xff': 'image/jpeg',
    b'\x89PNG': 'image/png',
    b'GIF8': 'image/gif',
    b'RIFF': 'audio/wav',  # Also webm/avi but needs further check
    b'\x1aE\xdf\xa3': 'video/x-matroska',
    b'\x00\x00\x00': 'video/mp4',  # ftyp box (needs offset check)
    b'ID3': 'audio/mpeg',
    b'\xff\xfb': 'audio/mpeg',
    b'OggS': 'audio/ogg',
    b'fLaC': 'audio/flac',
}

MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB
MAX_REQUEST_SIZE = 512 * 1024 * 1024  # 512MB


class RateLimiter:
    """Token bucket rate limiter."""

    def __init__(self, requests_per_minute: int = 30, burst: int = 10):
        self.rate = requests_per_minute / 60.0  # tokens per second
        self.burst = burst
        self._buckets: Dict[str, Tuple[float, float]] = {}  # key -> (tokens, last_time)

    def allow(self, key: str) -> Tuple[bool, float]:
        """
        Check if request is allowed.

        Returns:
            (allowed, retry_after_seconds)
        """
        now = time.time()

        if key not in self._buckets:
            self._buckets[key] = (self.burst - 1, now)
            return True, 0

        tokens, last_time = self._buckets[key]
        elapsed = now - last_time
        tokens = min(self.burst, tokens + elapsed * self.rate)

        if tokens >= 1:
            self._buckets[key] = (tokens - 1, now)
            return True, 0
        else:
            retry_after = (1 - tokens) / self.rate
            return False, retry_after

    def cleanup(self, max_age: float = 3600):
        """Remove stale entries."""
        now = time.time()
        stale = [k for k, (_, t) in self._buckets.items() if now - t > max_age]
        for k in stale:
            del self._buckets[k]


# Global rate limiters
_api_limiter = RateLimiter(requests_per_minute=60, burst=20)
_upload_limiter = RateLimiter(requests_per_minute=10, burst=5)


def check_rate_limit(key: str, is_upload: bool = False) -> Tuple[bool, float]:
    """Check rate limit for a key (API key or IP)."""
    limiter = _upload_limiter if is_upload else _api_limiter
    return limiter.allow(key)


def validate_file_type(file_path: str, declared_mime: Optional[str] = None) -> Tuple[bool, str]:
    """
    Validate file type by checking magic bytes.

    Returns:
        (is_valid, detected_mime_type)
    """
    try:
        with open(file_path, 'rb') as f:
            header = f.read(32)

        detected_mime = None

        # Check magic bytes
        for sig, mime in FILE_SIGNATURES.items():
            if header[:len(sig)] == sig:
                detected_mime = mime
                break

        # Special case: MP4 ftyp box
        if detected_mime is None and len(header) >= 8:
            if header[4:8] == b'ftyp':
                detected_mime = 'video/mp4'

        if detected_mime is None:
            return False, 'unknown'

        if detected_mime not in ALLOWED_MIME_TYPES:
            return False, detected_mime

        # Cross-check with declared MIME
        if declared_mime and declared_mime != detected_mime:
            # Allow some flexibility (e.g., video/x-matroska vs video/mkv)
            logger.warning(f"MIME mismatch: declared={declared_mime}, detected={detected_mime}")

        return True, detected_mime

    except Exception as e:
        logger.error(f"File validation failed: {e}")
        return False, 'error'


def validate_file_size(file_path: str) -> Tuple[bool, int]:
    """
    Validate file size against limit.

    Returns:
        (is_valid, file_size_bytes)
    """
    try:
        size = Path(file_path).stat().st_size
        return size <= MAX_FILE_SIZE, size
    except Exception:
        return False, 0


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal and injection."""
    # Remove path components
    filename = Path(filename).name

    # Remove null bytes
    filename = filename.replace('\x00', '')

    # Only allow safe characters
    filename = re.sub(r'[^\w\-.]', '_', filename)

    # Prevent hidden files
    filename = filename.lstrip('.')

    # Limit length
    if len(filename) > 255:
        name, ext = Path(filename).stem, Path(filename).suffix
        filename = name[:255 - len(ext)] + ext

    return filename or 'unnamed_file'


def get_security_headers() -> Dict[str, str]:
    """Get security headers for HTTP responses."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "Content-Security-Policy": "default-src 'self'",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }


def hash_api_key(api_key: str) -> str:
    """Hash API key for safe logging."""
    return hashlib.sha256(api_key.encode()).hexdigest()[:16]
