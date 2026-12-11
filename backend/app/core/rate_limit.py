"""Sliding-window API rate limiter backed by Redis with safe in-memory fallback."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from .config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis = None

    def set_redis(self, redis_client) -> None:
        self._redis = redis_client

    async def check(self, key: str, limit: int | None = None, window_sec: int | None = None) -> None:
        settings = get_settings()
        max_req = limit or settings.rate_limit_requests
        win = window_sec or settings.rate_limit_window_sec
        now = time.time()

        if self._redis is not None:
            try:
                rkey = f"forgeot:rl:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(rkey, 0, now - win)
                pipe.zadd(rkey, {f"{now}:{time.monotonic_ns()}": now})
                pipe.zcard(rkey)
                pipe.expire(rkey, win)
                _, _, count, _ = await pipe.execute()
                if count > max_req:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Retry shortly.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                # Fallback to local memory if Redis transiently unavailable
                pass

        q = self._buckets[key]
        cutoff = now - win
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= max_req:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Retry shortly.",
            )
        q.append(now)


rate_limiter = RateLimiter()


async def rate_limit_dependency(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    await rate_limiter.check(f"ip:{client_ip}:{request.url.path}")
