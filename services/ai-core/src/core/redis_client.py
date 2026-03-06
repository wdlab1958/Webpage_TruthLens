"""Redis client for caching, WebSocket pub/sub, and task progress tracking."""

import os
import json
from typing import Optional, Any
from loguru import logger

try:
    import redis.asyncio as aioredis
    import redis as sync_redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("redis package not installed")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")


class RedisClient:
    """Async Redis client for TruthLens."""

    def __init__(self):
        self._client = None
        self._sync_client = None

    async def connect(self):
        if not REDIS_AVAILABLE:
            return
        try:
            self._client = aioredis.from_url(REDIS_URL, decode_responses=True)
            await self._client.ping()
            logger.info("Redis connected")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}")
            self._client = None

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
        if not self._client:
            return
        data = json.dumps({"progress": progress, "step": step})
        await self._client.setex(f"progress:{task_id}", 3600, data)

    async def get_progress(self, task_id: str) -> Optional[dict]:
        """Get task progress."""
        if not self._client:
            return None
        data = await self._client.get(f"progress:{task_id}")
        if data:
            return json.loads(data)
        return None

    async def cache_set(self, key: str, value: Any, ttl: int = 3600):
        """Set cache value with TTL."""
        if not self._client:
            return
        await self._client.setex(f"cache:{key}", ttl, json.dumps(value))

    async def cache_get(self, key: str) -> Optional[Any]:
        """Get cached value."""
        if not self._client:
            return None
        data = await self._client.get(f"cache:{key}")
        if data:
            return json.loads(data)
        return None

    async def cache_delete(self, key: str):
        """Delete cached value."""
        if not self._client:
            return
        await self._client.delete(f"cache:{key}")

    async def set_auth_code(self, email: str, code: str, ttl: int = 600):
        """Store email verification code (10 min TTL)."""
        if not self._client:
            return
        await self._client.setex(f"auth_code:{email}", ttl, code)

    async def get_auth_code(self, email: str) -> Optional[str]:
        """Get email verification code."""
        if not self._client:
            return None
        return await self._client.get(f"auth_code:{email}")

    async def delete_auth_code(self, email: str):
        """Delete verification code after use."""
        if not self._client:
            return
        await self._client.delete(f"auth_code:{email}")

    async def publish(self, channel: str, message: dict):
        """Publish message to Redis pub/sub channel."""
        if not self._client:
            return
        await self._client.publish(channel, json.dumps(message))

    async def increment_usage(self, org_id: str, month_key: str) -> int:
        """Increment API usage counter."""
        if not self._client:
            return 0
        key = f"usage:{org_id}:{month_key}"
        count = await self._client.incr(key)
        if count == 1:
            await self._client.expire(key, 86400 * 35)
        return count

    async def set_stream_result(self, session_id: str, result: dict, ttl: int = 60):
        """Cache stream detection result."""
        if not self._client:
            return
        await self._client.setex(f"stream:{session_id}", ttl, json.dumps(result))

    async def get_stream_result(self, session_id: str) -> Optional[dict]:
        """Get cached stream detection result."""
        if not self._client:
            return None
        data = await self._client.get(f"stream:{session_id}")
        if data:
            return json.loads(data)
        return None


_redis_client: Optional[RedisClient] = None


async def get_redis_client() -> RedisClient:
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient()
        await _redis_client.connect()
    return _redis_client
