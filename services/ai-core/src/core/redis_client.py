"""Redis client for caching, WebSocket pub/sub, and task progress tracking.

When the real Redis backend is unavailable (package missing or connection
failure), this client degrades to an in-process TTL store instead of silently
dropping data. That keeps email-verification codes, usage counters and progress
tracking working in single-process/dev deployments. The degraded state is
reported truthfully via `is_real_backend()` (G-59/G-60 fix).
"""

import os
import json
import time
from typing import Optional, Any
from loguru import logger

try:
    import redis.asyncio as aioredis
    import redis as sync_redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("redis package not installed — using in-memory fallback store")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


class _InMemoryTTLStore:
    """Minimal TTL key/value + counter store as a Redis stand-in."""

    def __init__(self):
        self._data: dict = {}  # key -> (value, expires_at | None)

    def _alive(self, key):
        item = self._data.get(key)
        if item is None:
            return None
        value, exp = item
        if exp is not None and exp < time.time():
            self._data.pop(key, None)
            return None
        return value

    def setex(self, key, ttl, value):
        self._data[key] = (value, time.time() + ttl if ttl else None)

    def set(self, key, value):
        self._data[key] = (value, None)

    def get(self, key):
        return self._alive(key)

    def delete(self, key):
        self._data.pop(key, None)

    def incr(self, key):
        cur = self._alive(key)
        nxt = (int(cur) if cur is not None else 0) + 1
        exp = self._data.get(key, (None, None))[1]
        self._data[key] = (str(nxt), exp)
        return nxt

    def expire(self, key, ttl):
        if key in self._data:
            self._data[key] = (self._data[key][0], time.time() + ttl)


class RedisClient:
    """Async Redis client for TruthLens with in-memory degradation."""

    def __init__(self):
        self._client = None
        self._sync_client = None
        self._mem = _InMemoryTTLStore()
        self._using_memory = False

    def is_real_backend(self) -> bool:
        """True only when a live Redis server is actually connected."""
        return self._client is not None

    async def connect(self):
        if not REDIS_AVAILABLE:
            self._using_memory = True
            logger.warning("Redis package unavailable — degraded to in-memory store (NOT shared across processes)")
            return
        try:
            self._client = aioredis.from_url(REDIS_URL, decode_responses=True)
            await self._client.ping()
            logger.info("Redis connected")
        except Exception as e:
            self._client = None
            self._using_memory = True
            logger.warning(f"Redis connection failed ({e}) — degraded to in-memory store (NOT shared across processes)")

    def get_sync_client(self):
        if not REDIS_AVAILABLE:
            return None
        if self._sync_client is None:
            try:
                self._sync_client = sync_redis.from_url(REDIS_URL, decode_responses=True)
            except Exception:
                pass
        return self._sync_client

    async def close(self):
        if self._client:
            await self._client.close()

    async def set_progress(self, task_id: str, progress: int, step: str = ""):
        """Set task progress (0-100) with current step name."""
        data = json.dumps({"progress": progress, "step": step})
        if self._client:
            await self._client.setex(f"progress:{task_id}", 3600, data)
        else:
            self._mem.setex(f"progress:{task_id}", 3600, data)

    async def get_progress(self, task_id: str) -> Optional[dict]:
        """Get task progress."""
        data = await self._client.get(f"progress:{task_id}") if self._client \
            else self._mem.get(f"progress:{task_id}")
        return json.loads(data) if data else None

    async def cache_set(self, key: str, value: Any, ttl: int = 3600):
        """Set cache value with TTL."""
        payload = json.dumps(value)
        if self._client:
            await self._client.setex(f"cache:{key}", ttl, payload)
        else:
            self._mem.setex(f"cache:{key}", ttl, payload)

    async def cache_get(self, key: str) -> Optional[Any]:
        """Get cached value."""
        data = await self._client.get(f"cache:{key}") if self._client \
            else self._mem.get(f"cache:{key}")
        return json.loads(data) if data else None

    async def cache_delete(self, key: str):
        """Delete cached value."""
        if self._client:
            await self._client.delete(f"cache:{key}")
        else:
            self._mem.delete(f"cache:{key}")

    async def set_auth_code(self, email: str, code: str, ttl: int = 600):
        """Store email verification code (10 min TTL)."""
        if self._client:
            await self._client.setex(f"auth_code:{email}", ttl, code)
        else:
            self._mem.setex(f"auth_code:{email}", ttl, code)

    async def get_auth_code(self, email: str) -> Optional[str]:
        """Get email verification code."""
        if self._client:
            return await self._client.get(f"auth_code:{email}")
        return self._mem.get(f"auth_code:{email}")

    async def delete_auth_code(self, email: str):
        """Delete verification code after use."""
        if self._client:
            await self._client.delete(f"auth_code:{email}")
        else:
            self._mem.delete(f"auth_code:{email}")

    async def publish(self, channel: str, message: dict):
        """Publish message to Redis pub/sub channel (no-op without real Redis)."""
        if self._client:
            await self._client.publish(channel, json.dumps(message))

    async def increment_usage(self, org_id: str, month_key: str) -> int:
        """Increment API usage counter (works in-memory when Redis is absent)."""
        key = f"usage:{org_id}:{month_key}"
        if self._client:
            count = await self._client.incr(key)
            if count == 1:
                await self._client.expire(key, 86400 * 35)
            return count
        count = self._mem.incr(key)
        if count == 1:
            self._mem.expire(key, 86400 * 35)
        return count

    async def set_stream_result(self, session_id: str, result: dict, ttl: int = 60):
        """Cache stream detection result."""
        payload = json.dumps(result)
        if self._client:
            await self._client.setex(f"stream:{session_id}", ttl, payload)
        else:
            self._mem.setex(f"stream:{session_id}", ttl, payload)

    async def get_stream_result(self, session_id: str) -> Optional[dict]:
        """Get cached stream detection result."""
        data = await self._client.get(f"stream:{session_id}") if self._client \
            else self._mem.get(f"stream:{session_id}")
        return json.loads(data) if data else None


_redis_client: Optional[RedisClient] = None


async def get_redis_client() -> RedisClient:
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient()
        await _redis_client.connect()
    return _redis_client
