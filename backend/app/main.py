"""ForgeOT FastAPI application entrypoint with lifespan, health checks, security headers, and Prometheus metrics."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import from_url as redis_from_url
from sqlalchemy import text

from .api.router import api_router
from .core.config import get_settings
from .core.logging import logger
from .core.metrics import HTTP_REQUESTS_TOTAL
from .core.rate_limit import rate_limiter
from .db.session import get_engine, get_session_factory, init_db_schema
from .services.bootstrap import ensure_bootstrap_data
from .services.protocol_engine.service import modbus_runtime
from .services.simulation_engine.service import factory_manager

_redis_client = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _redis_client
    settings = get_settings()
    settings.ensure_dirs()
    await init_db_schema()
    async with get_session_factory()() as db:
        await ensure_bootstrap_data(db)

    try:
        _redis_client = redis_from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
        await _redis_client.ping()
        rate_limiter.set_redis(_redis_client)
        logger.info("Connected to Redis rate limiter & cache")
    except Exception as exc:
        logger.warning(f"Redis unavailable; using local rate-limit fallback: {exc}")
        _redis_client = None

    logger.info("ForgeOT control plane startup complete")
    yield

    logger.info("ForgeOT graceful shutdown initiated")
    await factory_manager.stop_all()
    await modbus_runtime.stop_all()
    if _redis_client is not None:
        await _redis_client.aclose()
    await get_engine().dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ForgeOT – Industrial Software, Network & OT Engineering Platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_and_metrics(request: Request, call_next) -> Response:
        t0 = time.perf_counter()
        if request.url.path.startswith("/api/"):
            client_ip = request.client.host if request.client else "local"
            try:
                is_auth = request.url.path in {"/api/v1/auth/login", "/api/v1/auth/register"}
                await rate_limiter.check(
                    f"{client_ip}:{'auth' if is_auth else 'api'}",
                    limit=60 if is_auth else None,
                )
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store"
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=request.url.path,
            status=str(response.status_code),
        ).inc()
        _ = time.perf_counter() - t0
        return response

    @app.get("/health")
    async def health() -> dict[str, Any]:
        db_ok = False
        try:
            async with get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        redis_ok = False
        if _redis_client is not None:
            try:
                await _redis_client.ping()
                redis_ok = True
            except Exception:
                redis_ok = False

        return {
            "status": "healthy" if db_ok else "degraded",
            "service": "forgeot-backend",
            "version": "0.1.0",
            "database": "connected" if db_ok else "error",
            "redis": "connected" if redis_ok else "fallback",
            "active_modbus_servers": len(modbus_runtime.list_active()),
        }

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
