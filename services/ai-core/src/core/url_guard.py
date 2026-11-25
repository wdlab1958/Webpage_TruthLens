"""
core/url_guard.py — URL 입력 SSRF 방어 (2026-11-26, 상용화 하드닝 T8)

`POST /detect/url` 은 사용자가 준 URL 을 서버가 내려받는다. 검증 없이 받으면 내부망·클라우드 메타데이터
(169.254.169.254)·localhost 서비스로의 요청 위조(SSRF)가 가능하다.

규칙 (기본값, fail-closed):
  * 스킴은 http/https 만. userinfo(`user:pass@`) 금지. 포트는 80/443/8080/8443 만(환경변수로 조정).
  * 호스트명을 해석한 **모든** 주소가 공인(global) 주소여야 한다 — 사설·루프백·링크로컬·CGNAT·멀티캐스트·
    예약·IPv4-mapped IPv6 내 사설 주소는 거부.
  * 리다이렉트는 자동 추적하지 않고 홉마다 다시 검증한다 (최대 5회).
  * 응답을 받은 뒤 실제 연결된 피어 주소도 다시 검사한다 (DNS rebinding 완화).
  * 본문은 스트리밍으로 받고 max_bytes 초과 시 중단.

  TRUTHLENS_URL_FETCH_ALLOWED_HOSTS=a.example.com,.cdn.example.com   설정 시 이 호스트(접미사)만 허용
  TRUTHLENS_URL_FETCH_ALLOWED_PORTS=80,443
  TRUTHLENS_URL_FETCH_ALLOW_PRIVATE=1     개발용: 사설/루프백 허용 (경고 로그). 운영 금지.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path
from typing import Callable, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

from loguru import logger

MAX_REDIRECTS = 5
_DEFAULT_PORTS = "80,443,8080,8443"

VIDEO_PLATFORM_HOSTS = (
    "youtube.com", "youtu.be", "youtube-nocookie.com", "vimeo.com", "dailymotion.com", "tiktok.com",
    "instagram.com", "twitter.com", "x.com",
)


class UnsafeUrlError(ValueError):
    """The URL (or a redirect hop) points somewhere the server must not fetch."""

    def __init__(self, message: str, code: str = "URL_NOT_ALLOWED"):
        super().__init__(message)
        self.code = code


def _allow_private() -> bool:
    return os.getenv("TRUTHLENS_URL_FETCH_ALLOW_PRIVATE", "0").strip().lower() in ("1", "true", "yes")


def _allowed_ports() -> set:
    out = set()
    for p in os.getenv("TRUTHLENS_URL_FETCH_ALLOWED_PORTS", _DEFAULT_PORTS).split(","):
        p = p.strip()
        if p.isdigit():
            out.add(int(p))
    return out or {80, 443}


def _allowed_hosts() -> List[str]:
    return [h.strip().lower() for h in os.getenv("TRUTHLENS_URL_FETCH_ALLOWED_HOSTS", "").split(",") if h.strip()]


def is_public_ip(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip.sixtofour is not None:
            ip = ip.sixtofour
        elif ip.teredo is not None:
            ip = ip.teredo[1]
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return False
    if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10"):  # CGNAT
        return False
    return bool(ip.is_global)


def _default_resolver(host: str, port: int) -> List[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({i[4][0] for i in infos})


def host_matches(host: str, suffixes) -> bool:
    host = (host or "").lower().rstrip(".")
    for s in suffixes:
        s = s.lower().lstrip(".")
        if host == s or host.endswith("." + s):
            return True
    return False


def is_video_platform_url(url: str) -> bool:
    """Platform detection by parsed hostname (never by substring search over the whole URL)."""
    try:
        host = urlsplit(url.strip()).hostname or ""
    except ValueError:
        return False
    return host_matches(host, VIDEO_PLATFORM_HOSTS)


def validate_public_url(url: str, resolver: Optional[Callable[[str, int], List[str]]] = None) -> Tuple[str, str, List[str]]:
    """Validate a user-supplied URL. Returns (normalized_url, host, resolved_addresses).

    Raises UnsafeUrlError when the URL must not be fetched."""
    if not isinstance(url, str) or not url.strip():
        raise UnsafeUrlError("URL 이 비어 있습니다", "URL_EMPTY")
    url = url.strip()
    if any(ord(c) < 0x20 or c in " \\" for c in url):
        raise UnsafeUrlError("URL 에 허용되지 않는 문자가 있습니다", "URL_MALFORMED")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as e:
        raise UnsafeUrlError(f"URL 형식 오류: {e}", "URL_MALFORMED") from e
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise UnsafeUrlError(f"허용되지 않는 스킴: {scheme or '(없음)'} (http/https 만 가능)", "URL_SCHEME")
    if parts.username is not None or parts.password is not None:
        raise UnsafeUrlError("URL 에 사용자 정보(user:pass@)를 포함할 수 없습니다", "URL_USERINFO")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeUrlError("호스트가 없습니다", "URL_HOST")
    port = port or (443 if scheme == "https" else 80)
    if port not in _allowed_ports():
        raise UnsafeUrlError(f"허용되지 않는 포트: {port}", "URL_PORT")
    allow = _allowed_hosts()
    if allow and not host_matches(host, allow):
        raise UnsafeUrlError(f"허용 목록에 없는 호스트: {host}", "URL_HOST_NOT_ALLOWLISTED")

    try:
        literal = ipaddress.ip_address(host.strip("[]"))
        addrs = [str(literal)]
    except ValueError:
        internal_name = host == "localhost" or host.endswith(
            (".localhost", ".local", ".internal", ".lan", ".home.arpa"))
        if internal_name and not _allow_private():
            raise UnsafeUrlError(f"내부 호스트명은 허용되지 않습니다: {host}", "URL_PRIVATE_HOST")
        try:
            addrs = (resolver or _default_resolver)(host, port)
        except OSError as e:
            raise UnsafeUrlError(f"호스트를 해석할 수 없습니다: {host} ({e})", "URL_DNS") from e
    if not addrs:
        raise UnsafeUrlError(f"호스트를 해석할 수 없습니다: {host}", "URL_DNS")
    bad = [a for a in addrs if not is_public_ip(a)]
    if bad:
        if _allow_private():
            logger.warning(f"[DEV] TRUTHLENS_URL_FETCH_ALLOW_PRIVATE=1 — fetching non-public address {bad} for {host}")
        else:
            raise UnsafeUrlError(f"공인 주소가 아닌 대상은 허용되지 않습니다: {host} → {', '.join(bad)}",
                                 "URL_PRIVATE_ADDRESS")
    return url, host, addrs


def _peer_ip(response) -> Optional[str]:
    try:
        stream = response.extensions.get("network_stream")
        addr = stream.get_extra_info("server_addr") if stream is not None else None
        return addr[0] if addr else None
    except Exception:
        return None


async def safe_download(url: str, dest: Path, max_bytes: int, timeout: float = 60.0,
                        resolver: Optional[Callable[[str, int], List[str]]] = None,
                        transport=None) -> Tuple[int, str]:
    """Download `url` to `dest` with per-hop validation. Returns (bytes_written, final_url)."""
    import httpx

    current = url
    async with httpx.AsyncClient(follow_redirects=False, timeout=timeout, transport=transport,
                                 trust_env=False) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            current, _host, _addrs = validate_public_url(current, resolver)
            async with client.stream("GET", current) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        raise UnsafeUrlError("리다이렉트 응답에 Location 이 없습니다", "URL_REDIRECT")
                    current = urljoin(current, loc)
                    continue
                peer = _peer_ip(resp)
                if peer and not is_public_ip(peer) and not _allow_private():
                    raise UnsafeUrlError(f"연결된 주소가 공인 주소가 아닙니다: {peer}", "URL_PRIVATE_ADDRESS")
                resp.raise_for_status()
                declared = resp.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > max_bytes:
                    raise UnsafeUrlError(f"파일이 너무 큽니다 ({declared} bytes > {max_bytes})", "URL_TOO_LARGE")
                written = 0
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with open(dest, "wb") as fh:
                        async for chunk in resp.aiter_bytes(1 << 16):
                            written += len(chunk)
                            if written > max_bytes:
                                raise UnsafeUrlError(f"파일이 너무 큽니다 (> {max_bytes} bytes)", "URL_TOO_LARGE")
                            fh.write(chunk)
                except BaseException:
                    try:
                        dest.unlink()
                    except OSError:
                        pass
                    raise
                return written, current
    raise UnsafeUrlError(f"리다이렉트가 너무 많습니다 (> {MAX_REDIRECTS})", "URL_REDIRECT")
